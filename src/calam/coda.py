"""La coda: trascrive una lista di file uno alla volta, e se uno si rompe passa al successivo.

Lavora in due giri, per tenere nella scheda video un solo modello alla volta:
1. riconosce la lingua di tutti i file (Whisper Large V3 Turbo), poi lo chiude;
2. per ogni motore che serve (Cohere per le sue lingue, Whisper per le altre) lo carica, trascrive i suoi file
   uno dopo l'altro e lo chiude.
Chi usa la coda (riga di comando, finestra) decide cosa fare con le lingue incerte e come mostrare l'avanzamento.

Chi ascolta può anche ricevere, se ha i metodi: `audio_caricato(voce, audio)` (per disegnare la forma d'onda) e
`testo(voce, segmenti)` (i segmenti scritti finora, mentre il file è ancora in corso). Per annullare il file in corso
basta che `avanzamento` sollevi `Annullata`: il file resta segnato come annullato e la coda passa al successivo.
"""

from __future__ import annotations

import inspect
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
from pathlib import Path
from typing import Protocol

import numpy as np

from calam import audio as _audio
from calam import giri
from calam import uscite
from calam.lingua import Lingua
from calam.segmenti import Segmento


class Riconoscitore(Protocol):
    def rileva(self, file: Path, durata: float) -> Lingua: ...
    def chiudi(self) -> None: ...


class Trascrittore(Protocol):
    nome: str
    lingue: frozenset[str]
    def trascrivi(self, audio: np.ndarray, lingua: str, pulita: bool = True, orari: bool = False,
                  avanzamento: Callable[[int, int], None] | None = None,
                  parziale: Callable[[list[Segmento]], None] | None = None) -> list[Segmento]: ...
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
    lingua: Lingua | None = None
    motore: str | None = None
    stato: Stato | None = None
    uscite: list[Path] = field(default_factory=list)
    messaggio: str = ""
    secondi: float = 0.0
    tipo_errore: str | None = None  # "illeggibile" o "memoria", quando si sa: la finestra lo spiega con parole sue


@dataclass(frozen=True)
class Opzioni:
    lingua: str | None = None  # se indicata, nessun riconoscimento
    pulita: bool = True
    intestazione: bool = False
    cartella_uscita: Path | None = None
    formati: tuple[str, ...] = ("txt",)  # chiavi di uscite.FORMATI
    glossario: str = ""  # parole da scrivere giuste (nomi, termini tecnici): la usa solo chi la accetta (Whisper)


class Ascoltatore(Protocol):
    """Quello che la coda racconta mentre lavora. Tutti i metodi hanno un comportamento vuoto di base."""
    def lingua_trovata(self, voce: Voce) -> None: ...
    def conferma_lingua(self, voce: Voce) -> str | None: ...
    def inizio(self, voce: Voce, indice: int, totale: int) -> None: ...
    def avanzamento(self, voce: Voce, fatti: int, pezzi: int) -> None: ...
    def fine(self, voce: Voce) -> None: ...


class AscoltatoreMuto:
    def lingua_trovata(self, voce: Voce) -> None: pass
    def conferma_lingua(self, voce: Voce) -> str | None:
        return voce.lingua.codice if voce.lingua else None
    def inizio(self, voce: Voce, indice: int, totale: int) -> None: pass
    def avanzamento(self, voce: Voce, fatti: int, pezzi: int) -> None: pass
    def fine(self, voce: Voce) -> None: pass


@dataclass
class Coda:
    crea_riconoscitore: Callable[[], Riconoscitore]
    motori: dict[str, Callable[[], Trascrittore]]  # nome del motore → come caricarlo
    scegli: Callable[[str], str | None]  # lingua → nome del motore, None se nessuno la conosce
    durata: Callable[[Path], float] = _audio.durata
    carica: Callable[[Path], np.ndarray] = _audio.carica

    def esegui(self, file: list[Path], opzioni: Opzioni = Opzioni(),
               ascoltatore: Ascoltatore | None = None, ferma: Callable[[], bool] | None = None,
               lingue: dict[Path, str] | None = None,
               prossimo: Callable[[list[Voce]], Voce | None] | None = None,
               modelli: dict[Path, str] | None = None) -> list[Voce]:
        """`ferma`, se restituisce True, ferma la coda prima del file successivo: i file non iniziati restano
        senza stato (None), da rifare. `lingue` dà la lingua dei file per cui si sa già (scelta a mano o
        riconosciuta in un giro precedente): per quelli il riconoscimento si salta. `prossimo` sceglie quale file
        fare tra quelli che restano per il modello caricato (di base il primo); con None li lascia tutti, da rifare:
        serve a chi lascia cambiare l'ordine o togliere file mentre la coda lavora. `modelli` dà il modello scelto a
        mano per un file: vale al posto di quello che sceglierebbe `scegli`."""
        a = ascoltatore or AscoltatoreMuto()
        voci = [Voce(f) for f in file]
        self._riconosci(voci, opzioni, a, lingue or {}, ferma or (lambda: False), modelli or {})
        self._trascrivi(voci, opzioni, a, ferma or (lambda: False), prossimo or (lambda restanti: restanti[0]))
        return voci

    def _riconosci(self, voci: list[Voce], opzioni: Opzioni, a: Ascoltatore, lingue: dict[Path, str],
                   ferma: Callable[[], bool], modelli: dict[Path, str]) -> None:
        riconoscitore: Riconoscitore | None = None
        try:
            for v in voci:
                if ferma():
                    break
                try:
                    v.durata = self.durata(v.file)
                    nota = opzioni.lingua or lingue.get(v.file)
                    if nota:
                        v.lingua = Lingua(nota, 1.0)
                        continue
                    if riconoscitore is None:
                        riconoscitore = self.crea_riconoscitore()
                    v.lingua = riconoscitore.rileva(v.file, v.durata)
                except _audio.AudioIllegibile as e:
                    v.tipo_errore = "illeggibile"
                    _chiudi_voce(v, Stato.ERRORE, str(e), a)
                    continue
                a.lingua_trovata(v)
                if v.lingua.incerta:
                    scelta = a.conferma_lingua(v)
                    if not scelta:
                        _chiudi_voce(v, Stato.SALTATO, "Lingua incerta, non confermata.", a)
                        continue
                    v.lingua = Lingua(scelta, 1.0, v.lingua.tratti)
        finally:
            if riconoscitore is not None:
                riconoscitore.chiudi()
        for v in voci:
            if v.stato is None and v.lingua:
                a_mano = modelli.get(v.file)
                v.motore = a_mano if a_mano in self.motori else self.scegli(v.lingua.codice)
                if v.motore is None:
                    _chiudi_voce(v, Stato.SALTATO, f"Nessun modello conosce la lingua «{v.lingua.codice}».", a)

    def _trascrivi(self, voci: list[Voce], opzioni: Opzioni, a: Ascoltatore, ferma: Callable[[], bool],
                   prossimo: Callable[[list[Voce]], Voce | None]) -> None:
        da_fare = [v for v in voci if v.stato is None and v.motore]
        formati = [uscite.FORMATI[f] for f in opzioni.formati]
        orari = any(f.servono_orari for f in formati)
        indice = 0
        for motore in dict.fromkeys(v.motore for v in da_fare):  # un motore alla volta, nell'ordine della coda
            if ferma():
                return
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
                        if hasattr(a, "audio_caricato"):
                            a.audio_caricato(v, audio)
                        if "parziale" in in_piu:
                            in_piu["parziale"] = lambda finora, v=v: a.testo(v, finora)
                        segmenti = trascrittore.trascrivi(
                            audio, v.lingua.codice, opzioni.pulita, orari,
                            avanzamento=lambda fatti, n, v=v: a.avanzamento(v, fatti, n), **in_piu,
                        )
                        segmenti = giri.senza_giri(segmenti)
                        del audio
                        intestazione = uscite.Intestazione(trascrittore.nome, v.lingua.codice, datetime.now(),
                                                           v.file.name) if opzioni.intestazione else None
                        for f in formati:
                            percorso = uscite.percorso_libero(v.file, f.estensione, opzioni.cartella_uscita, f.suffisso)
                            v.uscite.append(uscite.scrivi(percorso, f.scrivi_testo(segmenti, v.lingua.codice,
                                                                                   intestazione)))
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


def _chiudi_voce(v: Voce, stato: Stato, messaggio: str, a: Ascoltatore) -> None:
    v.stato, v.messaggio = stato, messaggio
    a.fine(v)


def _tipo(e: Exception) -> str | None:
    if isinstance(e, _audio.AudioIllegibile):
        return "illeggibile"
    if isinstance(e, MemoryError) or "out of memory" in str(e).lower():
        return "memoria"
    return None


def _spiega(e: Exception) -> str:
    testo = str(e).strip() or type(e).__name__
    return testo.splitlines()[0][:300]
