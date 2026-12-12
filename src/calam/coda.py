"""La coda: trascrive una lista di file uno alla volta, e se uno si rompe passa al successivo.

Lavora in due giri, per tenere nella scheda video un solo modello alla volta:
1. riconosce la lingua di tutti i file (Whisper Large V3 Turbo), poi lo chiude;
2. per ogni motore che serve (Cohere per le sue lingue, Whisper per le altre) lo carica, trascrive i suoi file
   uno dopo l'altro e lo chiude.
Chi usa la coda (riga di comando, finestra) decide cosa fare con le lingue incerte e come mostrare l'avanzamento.
"""

from __future__ import annotations

import time
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
from pathlib import Path
from typing import Protocol

import numpy as np

from calam import audio as _audio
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
                  avanzamento: Callable[[int, int], None] | None = None) -> list[Segmento]: ...
    def chiudi(self) -> None: ...


class Stato(Enum):
    FATTO = "fatto"
    SALTATO = "saltato"
    ERRORE = "errore"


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


@dataclass(frozen=True)
class Opzioni:
    lingua: str | None = None  # se indicata, nessun riconoscimento
    pulita: bool = True
    intestazione: bool = False
    cartella_uscita: Path | None = None
    formati: tuple[str, ...] = ("txt",)  # chiavi di uscite.FORMATI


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
               ascoltatore: Ascoltatore | None = None, ferma: Callable[[], bool] | None = None) -> list[Voce]:
        """`ferma`, se restituisce True, ferma la coda prima del file successivo: i file non iniziati restano
        senza stato (None), da rifare."""
        a = ascoltatore or AscoltatoreMuto()
        voci = [Voce(f) for f in file]
        self._riconosci(voci, opzioni, a)
        self._trascrivi(voci, opzioni, a, ferma or (lambda: False))
        return voci

    def _riconosci(self, voci: list[Voce], opzioni: Opzioni, a: Ascoltatore) -> None:
        riconoscitore: Riconoscitore | None = None
        try:
            for v in voci:
                try:
                    v.durata = self.durata(v.file)
                    if opzioni.lingua:
                        v.lingua = Lingua(opzioni.lingua, 1.0)
                        continue
                    if riconoscitore is None:
                        riconoscitore = self.crea_riconoscitore()
                    v.lingua = riconoscitore.rileva(v.file, v.durata)
                except _audio.AudioIllegibile as e:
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
                v.motore = self.scegli(v.lingua.codice)
                if v.motore is None:
                    _chiudi_voce(v, Stato.SALTATO, f"Nessun modello conosce la lingua «{v.lingua.codice}».", a)

    def _trascrivi(self, voci: list[Voce], opzioni: Opzioni, a: Ascoltatore, ferma: Callable[[], bool]) -> None:
        da_fare = [v for v in voci if v.stato is None]
        formati = [uscite.FORMATI[f] for f in opzioni.formati]
        orari = any(f.servono_orari for f in formati)
        indice = 0
        for motore in dict.fromkeys(v.motore for v in da_fare):  # un motore alla volta, nell'ordine della coda
            if ferma():
                return
            trascrittore = self.motori[motore]()
            try:
                for v in (v for v in da_fare if v.motore == motore):
                    if ferma():
                        return
                    indice += 1
                    a.inizio(v, indice, len(da_fare))
                    inizio = time.monotonic()
                    try:
                        audio = self.carica(v.file)
                        segmenti = trascrittore.trascrivi(
                            audio, v.lingua.codice, opzioni.pulita, orari,
                            avanzamento=lambda fatti, n, v=v: a.avanzamento(v, fatti, n),
                        )
                        del audio
                        intestazione = uscite.Intestazione(trascrittore.nome, v.lingua.codice, datetime.now(),
                                                           v.file.name) if opzioni.intestazione else None
                        for f in formati:
                            percorso = uscite.percorso_libero(v.file, f.estensione, opzioni.cartella_uscita, f.suffisso)
                            v.uscite.append(uscite.scrivi(percorso, f.scrivi_testo(segmenti, v.lingua.codice,
                                                                                   intestazione)))
                        v.secondi = time.monotonic() - inizio
                        _chiudi_voce(v, Stato.FATTO, "", a)
                    except Exception as e:  # un file rotto non ferma la coda
                        v.secondi = time.monotonic() - inizio
                        _chiudi_voce(v, Stato.ERRORE, _spiega(e), a)
            finally:
                trascrittore.chiudi()


def _chiudi_voce(v: Voce, stato: Stato, messaggio: str, a: Ascoltatore) -> None:
    v.stato, v.messaggio = stato, messaggio
    a.fine(v)


def _spiega(e: Exception) -> str:
    testo = str(e).strip() or type(e).__name__
    return testo.splitlines()[0][:300]
