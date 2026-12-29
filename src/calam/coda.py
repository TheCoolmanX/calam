"""La coda: trascrive una lista di file uno alla volta, e se uno si rompe passa al successivo.

Per tenere nella scheda video un solo modello alla volta, prima sceglie il motore di ogni file (secondo la lingua,
se è indicata; con la lingua automatica quello del profilo, Cohere o nano, che la riconosce da sé), poi per ogni
motore che serve lo carica, trascrive i suoi file uno dopo l'altro e lo chiude.
Alla fine di ogni file guarda quanto il modello era sicuro di quello che ha scritto (vedi `fiducia`) e, se richiesto,
chi parla (vedi `persone`): il modello per riconoscere le persone è piccolo, resta caricato accanto al trascrittore per
tutta la coda e si chiude alla fine.

Chi ascolta può anche ricevere, se ha i metodi: `audio_caricato(voce, audio)` (per disegnare la forma d'onda) e
`testo(voce, segmenti)` (i segmenti scritti finora, mentre il file è ancora in corso). Per annullare il file in corso
basta che `avanzamento` sollevi `Annullata`: il file resta segnato come annullato e la coda passa al successivo.
"""

from __future__ import annotations

import inspect
import time
import uuid
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
from pathlib import Path
from typing import Protocol

import numpy as np

from calam import audio as _audio
from calam import fiducia, giri, persone
from calam import uscite
from calam.segmenti import Segmento

# Sotto questa durata la lingua automatica sbaglia spesso (prova del 15/12: ritagli da 2-3 s scritti in portoghese o
# vuoti): per i file così corti si usa `Opzioni.lingua_breve`, se c'è.
BREVE = 4.0


class Trascrittore(Protocol):
    nome: str
    lingue: frozenset[str]
    def trascrivi(self, audio: np.ndarray, lingua: str | None, pulita: bool = True, orari: bool = False,
                  avanzamento: Callable[[int, int], None] | None = None,
                  parziale: Callable[[list[Segmento]], None] | None = None) -> list[Segmento]: ...
    def chiudi(self) -> None: ...


class Riconoscitore(Protocol):
    """Chi parla e quando: tratti (inizio, fine, persona) sull'audio di un file."""
    def chi_parla(self, audio: np.ndarray, avanzamento: Callable[[int, int], None] | None = None
                  ) -> list[tuple[float, float, int]]: ...
    def chiudi(self) -> None: ...


class Stato(Enum):
    FATTO = "fatto"
    SALTATO = "saltato"
    ERRORE = "errore"
    ANNULLATO = "annullato"


class Annullata(Exception):
    """Chi ascolta ha chiesto di lasciar perdere il file in corso."""


@dataclass
class Voce:
    file: Path
    durata: float = 0.0
    lingua: str | None = None  # None: la riconosce il modello
    motore: str | None = None
    stato: Stato | None = None
    uscite: list[Path] = field(default_factory=list)
    messaggio: str = ""
    secondi: float = 0.0
    # "illeggibile", "senza_audio", "memoria" (della scheda video) o "memoria_pc", quando si sa: la finestra lo spiega
    tipo_errore: str | None = None
    mancano: float = 0.0  # secondi che il file dichiara ma non si leggono: è rovinato o troncato (vedi audio.mancano)
    giudizio: fiducia.Giudizio | None = None  # quanto il modello era sicuro (solo per i modelli che lo dicono)
    persone: int = 0  # quante persone parlano, se Calam le ha riconosciute
    archivio: Path | None = None  # parole e persone, per riscrivere i file con i nomi (vedi `persone.riscrivi`)
    avviso_persone: str = ""  # perché non è riuscito a riconoscere chi parla (il testo c'è lo stesso)


@dataclass(frozen=True)
class Opzioni:
    lingua: str | None = None  # per tutti i file; None: automatica (o quella data file per file)
    lingua_breve: str | None = None  # per i file sotto i 4 s con la lingua automatica
    pulita: bool = True
    intestazione: bool = False
    cartella_uscita: Path | None = None
    formati: tuple[str, ...] = ("txt",)  # chiavi di uscite.FORMATI
    glossario: str = ""  # parole da scrivere giuste (nomi, termini tecnici): la usa solo chi la accetta (Whisper)
    chi_parla: bool = False  # riconosce chi parla e lo scrive nei testi («Persona 1: …»)
    parola_persona: str = "Persona"  # «Persona 1»; in inglese «Speaker 1»
    segna_incerti: str = ""  # segna nei testi i tratti da ricontrollare, in questa lingua (it, en); vuoto: no
    archivio: Path | None = None  # cartella dove tenere le parole di ogni file (per correggerle o rinominare chi parla)


class Ascoltatore(Protocol):
    """Quello che la coda racconta mentre lavora. Tutti i metodi hanno un comportamento vuoto di base."""
    def inizio(self, voce: Voce, indice: int, totale: int) -> None: ...
    def avanzamento(self, voce: Voce, fatti: int, pezzi: int) -> None: ...
    def fine(self, voce: Voce) -> None: ...


class AscoltatoreMuto:
    def inizio(self, voce: Voce, indice: int, totale: int) -> None: pass
    def avanzamento(self, voce: Voce, fatti: int, pezzi: int) -> None: pass
    def fine(self, voce: Voce) -> None: pass


@dataclass
class Coda:
    motori: dict[str, Callable[[], Trascrittore]]  # nome del motore → come caricarlo
    scegli: Callable[[str | None], str | None]  # lingua (None: automatica) → motore, None se nessuno la conosce
    durata: Callable[[Path], float] = _audio.durata
    carica: Callable[[Path], np.ndarray] = _audio.carica
    riconoscitore: Callable[[], Riconoscitore] | None = None  # il modello per chi parla, caricato solo se serve

    def esegui(self, file: list[Path], opzioni: Opzioni = Opzioni(),
               ascoltatore: Ascoltatore | None = None, ferma: Callable[[], bool] | None = None,
               lingue: dict[Path, str] | None = None,
               prossimo: Callable[[list[Voce]], Voce | None] | None = None,
               modelli: dict[Path, str] | None = None) -> list[Voce]:
        """`ferma`, se restituisce True, ferma la coda prima del file successivo: i file non iniziati restano
        senza stato (None), da rifare. `lingue` dà la lingua scelta a mano per un file (gli altri: automatica,
        o `opzioni.lingua`). `prossimo` sceglie quale file
        fare tra quelli che restano per il modello caricato (di base il primo); con None li lascia tutti, da rifare:
        serve a chi lascia cambiare l'ordine o togliere file mentre la coda lavora. `modelli` dà il modello scelto a
        mano per un file: vale al posto di quello che sceglierebbe `scegli`."""
        a = ascoltatore or AscoltatoreMuto()
        voci = [Voce(f) for f in file]
        self._prepara(voci, opzioni, a, lingue or {}, ferma or (lambda: False), modelli or {})
        self._trascrivi(voci, opzioni, a, ferma or (lambda: False), prossimo or (lambda restanti: restanti[0]))
        return voci

    def _prepara(self, voci: list[Voce], opzioni: Opzioni, a: Ascoltatore, lingue: dict[Path, str],
                 ferma: Callable[[], bool], modelli: dict[Path, str]) -> None:
        """Durata, lingua e motore di ogni file."""
        for v in voci:
            if ferma():
                break
            try:
                v.durata = self.durata(v.file)
            except _audio.AudioIllegibile as e:
                v.tipo_errore = e.codice
                _chiudi_voce(v, Stato.ERRORE, str(e), a)
                continue
            v.lingua = lingue.get(v.file) or opzioni.lingua
            if v.lingua is None and v.durata < BREVE:
                v.lingua = opzioni.lingua_breve
            a_mano = modelli.get(v.file)
            v.motore = a_mano if a_mano in self.motori else self.scegli(v.lingua)
            if v.motore is None:
                _chiudi_voce(v, Stato.SALTATO, f"Nessun modello conosce la lingua «{v.lingua}».", a)

    def _trascrivi(self, voci: list[Voce], opzioni: Opzioni, a: Ascoltatore, ferma: Callable[[], bool],
                   prossimo: Callable[[list[Voce]], Voce | None]) -> None:
        da_fare = [v for v in voci if v.stato is None and v.motore]  # i file non preparati (coda fermata) restano
        formati = [uscite.FORMATI[f] for f in opzioni.formati]
        chi_parla = opzioni.chi_parla and self.riconoscitore is not None
        orari = any(f.servono_orari for f in formati) or chi_parla   # le persone si assegnano parola per parola
        riconoscitore: list[Riconoscitore] = []   # caricato al primo file che serve, chiuso alla fine della coda
        try:
            self._trascrivi_con(da_fare, opzioni, a, ferma, prossimo, formati, orari, chi_parla, riconoscitore)
        finally:
            for r in riconoscitore:
                r.chiudi()

    def _trascrivi_con(self, da_fare: list[Voce], opzioni: Opzioni, a: Ascoltatore, ferma: Callable[[], bool],
                       prossimo: Callable[[list[Voce]], Voce | None], formati: list, orari: bool, chi_parla: bool,
                       riconoscitore: list) -> None:
        indice = 0
        for motore in dict.fromkeys(v.motore for v in da_fare):  # un motore alla volta, nell'ordine della coda
            if ferma():
                return
            if prossimo([v for v in da_fare if v.motore == motore]) is None:
                continue   # per questo modello non c'è più niente da fare adesso (file tolti, coda cambiata): non lo carica
            trascrittore = self.motori[motore]()
            in_piu = {}
            parametri = inspect.signature(trascrittore.trascrivi).parameters
            if hasattr(a, "testo") and "parziale" in parametri:
                in_piu["parziale"] = None  # riempito per ogni file, qui sotto
            if opzioni.glossario.strip() and "glossario" in parametri:
                in_piu["glossario"] = opzioni.glossario.strip()
            try:
                restanti = [v for v in da_fare if v.motore == motore]
                while restanti:
                    if ferma():
                        return
                    v = prossimo(restanti)
                    if v is None:
                        break
                    restanti.remove(v)
                    indice += 1
                    a.inizio(v, indice, len(da_fare))
                    inizio = time.monotonic()
                    try:
                        audio = self.carica(v.file)
                        if isinstance(audio, np.ndarray):
                            v.mancano = _audio.mancano_davvero(v.file, v.durata, audio.size / _audio.FREQUENZA)
                        if hasattr(a, "audio_caricato"):
                            a.audio_caricato(v, audio)
                        if "parziale" in in_piu:
                            in_piu["parziale"] = lambda finora, v=v: a.testo(v, finora)
                        segmenti = trascrittore.trascrivi(
                            audio, v.lingua, opzioni.pulita, orari,
                            avanzamento=lambda fatti, n, v=v: a.avanzamento(v, fatti, n), **in_piu,
                        )
                        segmenti = giri.senza_giri(segmenti)
                        v.giudizio = fiducia.giudica(segmenti)
                        if chi_parla:
                            segmenti = self._persone(v, audio, segmenti, a, riconoscitore)
                        del audio
                        intestazione = uscite.Intestazione(trascrittore.nome, v.lingua, datetime.now(),
                                                           v.file.name) if opzioni.intestazione else None
                        scelte = persone.Persone()
                        etichette = (lambda p: scelte.etichetta(p, opzioni.parola_persona)) if v.persone else None
                        segni = uscite.Segni(v.giudizio.tratti, opzioni.segna_incerti) \
                            if opzioni.segna_incerti and v.giudizio and v.giudizio.tratti else None
                        for f in formati:
                            percorso = uscite.percorso_libero(v.file, f.estensione, opzioni.cartella_uscita, f.suffisso)
                            v.uscite.append(uscite.scrivi(percorso, f.scrivi_testo(segmenti, v.lingua or "",
                                                                                   intestazione, etichette, segni)))
                        if opzioni.archivio is not None:   # per tutti: serve anche a correggere e riascoltare
                            testa = None if intestazione is None else {
                                "modello": intestazione.modello, "lingua": intestazione.lingua,
                                "quando": intestazione.quando.isoformat(), "file": intestazione.file}
                            v.archivio = persone.salva_archivio(opzioni.archivio / f"{uuid.uuid4().hex}.json",
                                                                segmenti, v.lingua or "", testa, segni)
                        v.secondi = time.monotonic() - inizio
                        _chiudi_voce(v, Stato.FATTO, "", a)
                    except Annullata:
                        v.secondi = time.monotonic() - inizio
                        _chiudi_voce(v, Stato.ANNULLATO, "Annullato.", a)
                    except Exception as e:  # un file rotto non ferma la coda
                        v.secondi = time.monotonic() - inizio
                        v.tipo_errore = _tipo(e)
                        _chiudi_voce(v, Stato.ERRORE, _spiega(e), a)
            finally:
                trascrittore.chiudi()


    def _persone(self, v: Voce, audio: np.ndarray, segmenti: list[Segmento], a: Ascoltatore,
                 riconoscitore: list) -> list[Segmento]:
        """Chi parla, parola per parola. Se non riesce, il testo resta senza nomi e la voce lo dice."""
        if hasattr(a, "fase"):
            a.fase(v, "persone")
        try:
            if not riconoscitore:
                riconoscitore.append(self.riconoscitore())
            tratti = riconoscitore[0].chi_parla(audio, avanzamento=lambda fatti, n: a.avanzamento(v, fatti, n))
            segmenti, v.persone = persone.assegna(segmenti, tratti, v.lingua or "")
        except Annullata:
            raise
        except Exception as e:
            v.avviso_persone = _spiega(e)
        return segmenti


def _chiudi_voce(v: Voce, stato: Stato, messaggio: str, a: Ascoltatore) -> None:
    v.stato, v.messaggio = stato, messaggio
    a.fine(v)


def _tipo(e: Exception) -> str | None:
    if codice := getattr(e, "codice", None):   # gli errori di Calam lo dicono da soli
        return codice
    testo = str(e).lower()
    if isinstance(e, MemoryError) or "defaultcpuallocator" in testo:   # la seconda è di PyTorch, sul processore
        return "memoria_pc"
    if getattr(e, "winerror", None) in _audio.ERRORI_MEMORIA:   # «il file di paging è troppo piccolo»
        return "memoria_pc"
    return "memoria" if "out of memory" in testo else None


def _spiega(e: Exception) -> str:
    testo = str(e).strip() or type(e).__name__
    return testo.splitlines()[0][:300]
