"""Cohere Transcribe 2.0: il modello principale per le sue 14 lingue.

Cose imparate nelle prove:
- su Windows, caricare il modello direttamente nella scheda video con il caricamento in parallelo fallisce
  («file di paging troppo piccolo») quando la RAM è occupata: si carica in RAM un pezzo alla volta e poi si sposta;
- il processore taglia l'audio nelle pause in pezzi da circa 35 s, che vanno mandati alla scheda video a gruppi;
- ogni pezzo in più nel gruppo costa circa 0,11 GB di scheda video: il gruppo si sceglie dalla memoria libera
  (altre app, come Chrome, ne usano una parte), e se la memoria finisce lo stesso si riprova con metà dei pezzi.
"""

from __future__ import annotations

import os
from collections.abc import Callable
from pathlib import Path

import numpy as np

from calam import giri
from calam.segmenti import Parola, Segmento

LINGUE = frozenset({"ar", "de", "el", "en", "es", "fr", "it", "ja", "ko", "nl", "pl", "pt", "vi", "zh"})
NOME = "Cohere Transcribe 2.0"
GRUPPO = 16  # pezzi per volta al massimo
# Pezzo incastrato in un giro («acidic acidic acidic…», vedi `giri`): si rifà vietando di ripetere 4 parole di fila,
# che sul caso del 14/12 recupera il testo vero; se non basta, 3 parole e una piccola penalità. Il resto lo toglie
# `giri.senza_giri` per tutti i motori.
RIPROVE_GIRO = ({"no_repeat_ngram_size": 4}, {"no_repeat_ngram_size": 3, "repetition_penalty": 1.2})
MEMORIA_PEZZO = 0.13 * 2**30  # misurato 0,11 GB a pezzo su RTX 4060, più un po' di scorta
MARGINE = 1.0 * 2**30  # memoria da lasciare libera per cuBLAS e il resto del sistema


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


def _parole(allineato: dict, inizio: float) -> tuple[Parola, ...]:
    """Parole con l'orario dall'inizio del file. Se l'allineamento ha lasciato fuori parole, nessun orario:
    le uscite li stimeranno sul pezzo intero, meglio che orari sbagliati."""
    if allineato.get("unaligned_words") or allineato.get("alignment_error"):
        return ()
    return tuple(Parola(round(inizio + a, 2), round(inizio + b, 2), w["text"])
                 for w in allineato["chunks"] for a, b in [w["timestamp"]])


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
        lingua: str,
        pulita: bool = True,
        orari: bool = False,
        avanzamento: Callable[[int, int], None] | None = None,
        parziale: Callable[[list[Segmento]], None] | None = None,
    ) -> list[Segmento]:
        """Un segmento per pezzo (circa 35 s, tagliato nelle pause); con `orari`, anche l'orario di ogni parola.
        `parziale` riceve, dopo ogni gruppo, tutti i segmenti scritti finora."""
        torch = self._torch
        p = self._processore
        ingressi = p.apply_transcription_request(
            audio, language=lingua, transcript_mode="clean" if pulita else "verbatim"
        )
        n = ingressi["input_features"].shape[0]
        maschera = ingressi["attention_mask"]
        passo = p.feature_extractor.hop_length / p.feature_extractor.sampling_rate
        durate = (maschera.sum(-1) * passo).tolist()  # i pezzi sono contigui: l'inizio è la somma dei precedenti
        inizi = [sum(durate[:i]) for i in range(n)]
        tensori = {k: v for k, v in ingressi.items() if k != "audio_chunk_index"}
        finora: list[Segmento] = []

        def genera(da: int, a: int, **divieti) -> tuple[list[str], list[tuple[Parola, ...]]]:
            gruppo = {
                k: v[da:a].to(self.dispositivo, dtype=self._modello.dtype) if v.is_floating_point()
                else v[da:a].to(self.dispositivo)
                for k, v in tensori.items()
            }
            with torch.inference_mode():
                uscita = self._modello.generate(**gruppo, return_alignment_logits=orari, **divieti)
            sequenze = uscita.sequences if orari else uscita
            testi = p.decode(sequenze, skip_special_tokens=True)
            parole: list[tuple[Parola, ...]] = [()] * len(testi)
            if orari:
                allineati = p.align_word_timestamps(testi, uscita.alignment_logits, maschera[da:a], language=lingua)
                parole = [_parole(x, inizi[da + k]) for k, x in enumerate(allineati)]
            return testi, parole

        def esegui(da: int, a: int) -> list[Segmento]:
            testi, parole = genera(da, a)
            for k, testo in enumerate(testi):
                # un pezzo incastrato in un giro si rifà da solo, vietando di ripetere 4 parole di fila (poi 3)
                for divieti in RIPROVE_GIRO:
                    if not giri.ha_giro(testo):
                        break
                    altri, altre_parole = genera(da + k, da + k + 1, **divieti)
                    testo, testi[k], parole[k] = altri[0], altri[0], altre_parole[0]
            nuovi = [Segmento(round(inizi[da + k], 2), round(inizi[da + k] + durate[da + k], 2), t.strip(), parole[k])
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
