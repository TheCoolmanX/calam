"""Cohere Transcribe 2.0: il modello principale per le sue 14 lingue.

Cose imparate nelle prove:
- su Windows, caricare il modello direttamente nella scheda video con il caricamento in parallelo fallisce
  («file di paging troppo piccolo») quando la RAM è occupata: si carica in RAM un pezzo alla volta e poi si sposta;
- il processore taglia l'audio nelle pause in pezzi da circa 35 s, che vanno mandati alla scheda video a gruppi;
- ogni pezzo in più nel gruppo costa circa 0,11 GB di scheda video: il gruppo si sceglie dalla memoria libera
  (altre app, come Chrome, ne usano una parte), e se la memoria finisce lo stesso si riprova con metà dei pezzi.
"""

from __future__ import annotations

import importlib.util
import os
from collections.abc import Callable
from pathlib import Path

import numpy as np

from calam import giri
from calam.segmenti import Parola, Segmento, fini_frase, senza_spazi

LINGUE = frozenset({"ar", "de", "el", "en", "es", "fr", "it", "ja", "ko", "nl", "pl", "pt", "vi", "zh"})
NOME = "Cohere Transcribe 2.0"
GRUPPO = 16  # pezzi per volta al massimo
# Pezzo incastrato in un giro («acidic acidic acidic…», vedi `giri`): si rifà vietando di ripetere 4 parole di fila,
# che sul caso del 14/12 recupera il testo vero; se non basta, 3 parole e una piccola penalità. Il resto lo toglie
# `giri.senza_giri` per tutti i motori.
RIPROVE_GIRO = ({"no_repeat_ngram_size": 4}, {"no_repeat_ngram_size": 3, "repetition_penalty": 1.2})
# Un pezzo di parola è «incerto» se Cohere lo sceglie con probabilità sotto e^-1 (circa 37%). Con una lingua che non
# conosce (russo, turco) ne scrive incerti circa la metà; sull'audio buono 7-22% (prova del 15/12).
INCERTO = -1.0
MEMORIA_PEZZO = 0.13 * 2**30  # misurato 0,11 GB a pezzo su RTX 4060, più un po' di scorta
MARGINE = 1.0 * 2**30  # memoria da lasciare libera per cuBLAS e il resto del sistema
# Il processore di Cohere prepara l'audio tutto insieme: oltre le 2h35 circa torch.stft si chiudeva di colpo
# (access violation su una riunione di 2h39, 15/12), e con lui Calam. Quindi l'audio lungo si divide in blocchi da
# un'ora, tagliando nel punto più silenzioso dell'ultimo minuto.
BLOCCO = 3600.0
# Mentre prepara, il processore usa 64 MB di memoria per ogni minuto (22/12): quasi 4 GB per un blocco. Ogni blocco si
# prepara quindi a porzioni di questi pezzi (circa 9 minuti, 0,6 GB). Blocchi più corti non andavano bene: spostavano
# i tagli tra i pezzi e cambiava il 4% delle parole.
PEZZI_PORZIONE = 16


def gruppo_per_memoria(libera: float, massimo: int = GRUPPO) -> int:
    """Quanti pezzi mandare insieme con `libera` byte di scheda video liberi (modello già caricato)."""
    return max(1, min(massimo, int((libera - MARGINE) // MEMORIA_PEZZO)))


def memoria_finita(e: BaseException) -> bool:
    """Errori che vogliono dire «scheda video piena», qualunque sia il nome con cui arrivano."""
    testo = str(e)
    return (type(e).__name__ == "OutOfMemoryError" or "out of memory" in testo.lower()
            or "CUBLAS_STATUS_ALLOC_FAILED" in testo)


class MemoriaEsaurita(Exception):
    """La scheda video non ha memoria nemmeno per un pezzo alla volta."""
    codice = "memoria"


def _parole(allineato: dict, inizio: float) -> tuple[Parola, ...]:
    """Parole con l'orario dall'inizio del file. Se l'allineamento ha lasciato fuori parole, nessun orario:
    le uscite li stimeranno sul pezzo intero, meglio che orari sbagliati."""
    if allineato.get("unaligned_words") or allineato.get("alignment_error"):
        return ()
    return tuple(Parola(round(inizio + a, 2), round(inizio + b, 2), w["text"])
                 for w in allineato["chunks"] for a, b in [w["timestamp"]])


def _registro(torch):
    """Un LogitsProcessor che non cambia nulla: annota, passo per passo, quanto Cohere era sicuro del pezzo scelto."""
    from transformers import LogitsProcessor

    class Registro(LogitsProcessor):
        def __init__(self) -> None:
            self.passi: list = []
            self._prima = None
            self._pezzi: list[list[tuple[int, bool]]] = []   # per ogni pezzo d'audio: (pezzo di parola, incerto)

        def __call__(self, input_ids, scores):
            if self._prima is not None:  # il pezzo scelto al passo prima è l'ultimo arrivato
                self.passi.append(self._prima.gather(1, input_ids[:, -1:]).squeeze(1))
            self._prima = torch.log_softmax(scores.float(), -1)
            return scores

        def quote(self, sequenze, speciali: set[int]) -> list[float | None]:
            """Per ogni pezzo d'audio, la quota di pezzi di parola incerti (None se non ha scritto nulla)."""
            if self._prima is not None:
                self.passi.append(self._prima.gather(1, sequenze[:, -1:]).squeeze(1))
                self._prima = None
            if not self.passi:
                self._pezzi = [[] for _ in range(sequenze.shape[0])]
                return [None] * sequenze.shape[0]
            sicurezze = torch.stack(self.passi, 1)
            scelti = sequenze[:, -sicurezze.shape[1]:]
            veri = torch.ones_like(scelti, dtype=torch.bool)
            for s in speciali:
                veri &= scelti != s
            self._pezzi = [[(int(x), bool(i)) for x, i, v in zip(*riga) if v] for riga in
                           zip(scelti.tolist(), (sicurezze < INCERTO).tolist(), veri.tolist())]
            contati = veri.sum(1)
            incerti = ((sicurezze < INCERTO) & veri).sum(1)
            return [round(i / c, 3) if c else None for i, c in zip(incerti.tolist(), contati.tolist())]

        def frasi(self, k: int, testo: str, scrivi: Callable[[list[int]], list[str]]) -> tuple[tuple[int, float], ...]:
            """Dopo `quote`: la quota di incerti in ogni frase del testo del pezzo `k` (vedi `Segmento.frasi`).
            `scrivi` dà il testo di ogni pezzo di parola. Vuoto se i pezzi, messi in fila, non fanno quel testo."""
            pezzi = self._pezzi[k]
            lunghi = [senza_spazi(x) for x in scrivi([x for x, _ in pezzi])]
            if sum(lunghi) != senza_spazi(testo):
                return ()
            fuori, i, qui = [], 0, 0
            for fine in fini_frase(testo):
                n = incerti = 0
                while i < len(pezzi) and (qui < fine or not lunghi[i]):   # la frase è quella in cui il pezzo comincia
                    n, incerti = n + 1, incerti + pezzi[i][1]
                    qui, i = qui + lunghi[i], i + 1
                fuori.append((fine, round(incerti / n, 3) if n else 0.0))
            return tuple(fuori)

    return Registro()


def blocchi(audio: np.ndarray, frequenza: int, blocco: float = BLOCCO, cerca: float = 60.0) -> list[np.ndarray]:
    """L'audio in pezzi contigui di al massimo `blocco` secondi; ognuno finisce nel punto più silenzioso (a passi di
    0,1 s) degli ultimi `cerca` secondi, così il taglio non cade in mezzo a una parola."""
    passo, finestra = int(blocco * frequenza), max(1, int(0.1 * frequenza))
    parti, inizio = [], 0
    while len(audio) - inizio > passo:
        fine = inizio + passo
        da = max(inizio + 1, fine - int(cerca * frequenza))
        n = (fine - da) // finestra
        energia = (audio[da:da + n * finestra].astype(np.float32).reshape(n, finestra) ** 2).mean(1)
        taglio = da + int(energia.argmin()) * finestra + finestra // 2
        parti.append(audio[inizio:taglio])
        inizio = taglio
    parti.append(audio[inizio:])
    return parti


def porzioni(torch, estrattore, blocco: np.ndarray, pezzi: int = PEZZI_PORZIONE) -> list[np.ndarray]:
    """Il blocco diviso dove lo taglia comunque il processore, ogni `pezzi` pezzi. Lui sceglie ogni taglio guardando solo
    l'audio dopo il taglio prima: preparando una porzione alla volta i pezzi escono identici."""
    dividi = getattr(estrattore, "_split_audio_chunks_energy", None)
    if dividi is None:   # un transformers diverso: si prepara il blocco intero, con più memoria
        return [blocco]
    fini = np.cumsum([len(x) for x in dividi(torch.from_numpy(blocco))])[pezzi - 1::pezzi]
    return [x for x in np.split(blocco, fini) if len(x)]


def unisci(torch, parti: list[dict], vuoto: float = 0.0) -> dict:
    """Mette insieme i pezzi preparati blocco per blocco, come se il processore li avesse preparati tutti insieme:
    le caratteristiche più corte si allungano con `vuoto`, fuori dalla maschera."""
    if len(parti) == 1:
        return parti[0]
    lunga = max(x["input_features"].shape[1] for x in parti)

    def allunga(v, valore):
        manca = lunga - v.shape[1]
        if not manca:
            return v
        coda = torch.full((v.shape[0], manca, *v.shape[2:]), valore, dtype=v.dtype)
        return torch.cat([v, coda], 1)

    return {
        "input_features": torch.cat([allunga(x["input_features"], vuoto) for x in parti]),
        "attention_mask": torch.cat([allunga(x["attention_mask"], False) for x in parti]),
        **{k: torch.cat([x[k] for x in parti]) for k in parti[0]
           if k not in ("input_features", "attention_mask", "audio_chunk_index")},
    }


def a_gruppi[T](
    n: int,
    gruppo: int,
    esegui: Callable[[int, int], list[T]],
    e_memoria: Callable[[BaseException], bool] = memoria_finita,
    libera: Callable[[], None] = lambda: None,
    avanzamento: Callable[[int, int], None] | None = None,
) -> list[T]:
    """Esegue `esegui(inizio, fine)` su n pezzi a gruppi; se la memoria finisce, dimezza il gruppo e riprova."""
    testi: list[T] = []
    inizio = 0
    while inizio < n:
        fine = min(inizio + gruppo, n)
        try:
            testi += esegui(inizio, fine)
        except Exception as e:
            if not e_memoria(e):
                raise
            libera()
            if gruppo == 1:
                raise MemoriaEsaurita("La scheda video non ha abbastanza memoria libera.") from None
            gruppo = max(1, gruppo // 2)
            continue
        inizio = fine
        if avanzamento:
            avanzamento(inizio, n)
    return testi


class MotoreCohere:
    nome = NOME
    lingue = LINGUE

    def __init__(self, cartella_modello: Path, dispositivo: str = "cuda", gruppo: int = GRUPPO):
        os.environ.setdefault("HF_ENABLE_PARALLEL_LOADING", "false")
        # niente HF_HUB_OFFLINE: vale per tutto il processo e, con Cohere caricato, faceva fallire ogni download
        # dalla schermata Modelli fino alla chiusura di Calam (14/12). Qui basta non cercare nulla in rete.
        os.environ.setdefault("HF_HUB_DISABLE_TELEMETRY", "1")
        import torch
        from transformers import AutoModelForSpeechSeq2Seq, AutoProcessor
        from transformers.utils import logging as hf_logging

        hf_logging.set_verbosity_error()
        hf_logging.disable_progress_bar()
        self._torch = torch
        # gli orari delle parole li dà l'allineamento forzato di torchaudio; senza, le uscite li stimano sul pezzo
        self.allinea = importlib.util.find_spec("torchaudio") is not None
        self.dispositivo = dispositivo
        # sul processore un pezzo alla volta: 16 insieme finivano la memoria (Cohere si chiudeva di colpo, 14/12),
        # e uno alla volta non è più lento
        self.gruppo = gruppo if dispositivo == "cuda" else 1
        self.ultimo_gruppo = gruppo  # quanti pezzi per volta nell'ultimo file, scelti dalla memoria libera
        tipo = torch.bfloat16 if dispositivo == "cuda" else torch.float32
        self._processore = AutoProcessor.from_pretrained(str(cartella_modello), local_files_only=True)
        # prima in RAM, poi nella scheda video (vedi sopra)
        self._modello = AutoModelForSpeechSeq2Seq.from_pretrained(
            str(cartella_modello), dtype=tipo, local_files_only=True).to(dispositivo).eval()

    def trascrivi(
        self,
        audio: np.ndarray,
        lingua: str | None,
        pulita: bool = True,
        orari: bool = False,
        avanzamento: Callable[[int, int], None] | None = None,
        parziale: Callable[[list[Segmento]], None] | None = None,
    ) -> list[Segmento]:
        """Un segmento per pezzo (circa 35 s, tagliato nelle pause); con `orari`, anche l'orario di ogni parola.
        `parziale` riceve, dopo ogni gruppo, tutti i segmenti scritti finora. `lingua` None: la riconosce Cohere
        (va bene sui pezzi di almeno 4 s; sui ritagli più corti a volte sbaglia lingua).
        Ogni segmento porta la quota di pezzi di parola incerti, in tutto (`Segmento.incerte`) e per frase (`frasi`)."""
        torch = self._torch
        p = self._processore
        estrattore = p.feature_extractor
        ingressi = unisci(torch, [
            p.apply_transcription_request(x, language=lingua, transcript_mode="clean" if pulita else "verbatim")
            for b in blocchi(audio, estrattore.sampling_rate) for x in porzioni(torch, estrattore, b)],
            estrattore.padding_value)
        n = ingressi["input_features"].shape[0]
        maschera = ingressi["attention_mask"]
        passo = estrattore.hop_length / estrattore.sampling_rate
        durate = (maschera.sum(-1) * passo).tolist()  # i pezzi sono contigui: l'inizio è la somma dei precedenti
        inizi = [sum(durate[:i]) for i in range(n)]
        tensori = {k: v for k, v in ingressi.items() if k != "audio_chunk_index"}
        speciali = set(p.tokenizer.all_special_ids)
        finora: list[Segmento] = []
        orari = orari and self.allinea

        def scrivi(pezzi: list[int]) -> list[str]:
            return p.tokenizer.batch_decode([[x] for x in pezzi])

        def genera(da: int, a: int, **divieti) -> tuple[list[str], list[tuple[Parola, ...]], list[float | None], list]:
            gruppo = {
                k: v[da:a].to(self.dispositivo, dtype=self._modello.dtype) if v.is_floating_point()
                else v[da:a].to(self.dispositivo)
                for k, v in tensori.items()
            }
            registro = _registro(torch)
            with torch.inference_mode():
                uscita = self._modello.generate(**gruppo, return_alignment_logits=orari, logits_processor=[registro],
                                                **divieti)
            sequenze = uscita.sequences if orari else uscita
            testi = p.decode(sequenze, skip_special_tokens=True)
            incerte = registro.quote(sequenze, speciali)
            frasi = [registro.frasi(k, testo, scrivi) for k, testo in enumerate(testi)]
            parole: list[tuple[Parola, ...]] = [()] * len(testi)
            if orari and self.allinea:
                try:
                    allineati = p.align_word_timestamps(testi, uscita.alignment_logits, maschera[da:a], language=lingua)
                    parole = [_parole(x, inizi[da + k]) for k, x in enumerate(allineati)]
                except (ImportError, OSError, RuntimeError, AttributeError):
                    # torchaudio manca o non si carica: il file si scrive lo stesso, con gli orari stimati
                    self.allinea = False
            return testi, parole, incerte, frasi

        def esegui(da: int, a: int) -> list[Segmento]:
            testi, parole, incerte, frasi = genera(da, a)
            for k, testo in enumerate(testi):
                # un pezzo incastrato in un giro si rifà da solo, vietando di ripetere 4 parole di fila (poi 3)
                for divieti in RIPROVE_GIRO:
                    if not giri.ha_giro(testo):
                        break
                    altri, altre_parole, altre_incerte, altre_frasi = genera(da + k, da + k + 1, **divieti)
                    testo, testi[k], parole[k], incerte[k] = altri[0], altri[0], altre_parole[0], altre_incerte[0]
                    frasi[k] = altre_frasi[0]
            nuovi = [Segmento(round(inizi[da + k], 2), round(inizi[da + k] + durate[da + k], 2), t.strip(), parole[k],
                              incerte[k], frasi[k])
                     for k, t in enumerate(testi)]
            if parziale:
                finora.extend(nuovi)
                parziale(finora)
            return nuovi

        def libera() -> None:
            if self.dispositivo == "cuda":
                torch.cuda.empty_cache()

        gruppo = self.gruppo
        if self.dispositivo == "cuda":
            libera()
            gruppo = gruppo_per_memoria(torch.cuda.mem_get_info()[0], self.gruppo)
        self.ultimo_gruppo = gruppo
        return a_gruppi(n, gruppo, esegui, memoria_finita, libera, avanzamento)

    def chiudi(self) -> None:
        del self._modello
        if self.dispositivo == "cuda":
            self._torch.cuda.empty_cache()
