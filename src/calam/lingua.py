"""Riconosce la lingua di un file ascoltando Whisper (Large V3 Turbo) su tre tratti: inizio, metà e fine.

Cohere non dice quale lingua ha riconosciuto, quindi Calam la trova prima e gliela passa.
In un audio misto vince la lingua prevalente; se la sicurezza è bassa, chi usa Calam deve confermarla.
"""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from calam import audio as _audio

TRATTO = 60.0  # secondi ascoltati per ogni punto, in due finestre da 30 s
FINESTRA = 30.0  # quanto ascolta Whisper per volta
PUNTI = (0.1, 0.5, 0.9)  # inizio, metà e fine, lontano da sigle e saluti
SPOSTAMENTI = (0.0, -0.05, 0.05, -0.1, 0.1)  # se il punto è muto (lezione finita, pausa) si prova un po' più in là
SILENZIO = 0.003  # volume medio sotto cui un tratto è considerato muto
QUOTA_MINIMA = 0.6  # la lingua deve vincere almeno il 60% delle finestre ascoltate…
SICUREZZA_MINIMA = 0.4  # …con una probabilità media di almeno il 40%; sotto, Calam chiede


@dataclass(frozen=True)
class Lingua:
    codice: str  # codice ISO 639-1, per esempio "it"
    sicurezza: float  # da 0 a 1: media della probabilità sui tratti ascoltati
    tratti: tuple[str, ...] = ()  # lingua trovata in ogni finestra, per capire se l'audio è misto

    @property
    def quota(self) -> float:
        """Quante finestre ha vinto questa lingua, da 0 a 1."""
        return self.tratti.count(self.codice) / len(self.tratti) if self.tratti else 1.0

    @property
    def incerta(self) -> bool:
        """Nessuna lingua prevale chiaramente. Un audio misto con una lingua prevalente non è incerto."""
        return self.quota < QUOTA_MINIMA or self.sicurezza < SICUREZZA_MINIMA

    @property
    def mista(self) -> bool:
        return len(set(self.tratti)) > 1


def tratti(durata: float, lunghezza: float = TRATTO) -> list[list[tuple[float, float]]]:
    """Per ogni punto da ascoltare, i tratti (inizio, lunghezza) da provare in ordine finché uno non è muto."""
    if durata <= lunghezza * len(PUNTI):
        return [[(0.0, durata)]]
    punti = []
    for p in PUNTI:
        prove = []
        for s in SPOSTAMENTI:
            q = min(max(p + s, 0.0), 1.0)
            inizio = round(min(max(q * durata - lunghezza / 2, 0.0), durata - lunghezza), 3)
            if (inizio, lunghezza) not in prove:
                prove.append((inizio, lunghezza))
        punti.append(prove)
    return punti


def muto(audio: np.ndarray) -> bool:
    return audio.size == 0 or float(np.sqrt(np.mean(audio.astype(np.float64) ** 2))) < SILENZIO


def combina(risultati: list[list[tuple[str, float]]]) -> Lingua:
    """Unisce le probabilità per lingua di ogni tratto: vince la lingua con la media più alta."""
    if not risultati:
        raise ValueError("nessun tratto ascoltato")
    somme: dict[str, float] = defaultdict(float)
    for probabilita in risultati:
        for codice, p in probabilita:
            somme[codice] += p
    codice = max(somme, key=somme.__getitem__)
    migliori = tuple(max(r, key=lambda x: x[1])[0] for r in risultati if r)
    return Lingua(codice, somme[codice] / len(risultati), migliori)


class RiconoscitoreLingua:
    """Whisper (faster-whisper) usato solo per riconoscere la lingua."""

    def __init__(self, cartella_modello: Path, dispositivo: str = "cuda"):
        if dispositivo == "cuda":
            import torch  # noqa: F401  carica le librerie CUDA (cuBLAS, cuDNN) che CTranslate2 cerca senza trovarle
        from faster_whisper import WhisperModel

        tipo = "float16" if dispositivo == "cuda" else "int8"
        self._modello = WhisperModel(str(cartella_modello), device=dispositivo, compute_type=tipo)
        self._suo = True

    @classmethod
    def da_modello(cls, modello) -> RiconoscitoreLingua:
        """Usa un Whisper già caricato per trascrivere: niente secondo modello in memoria. chiudi() non lo libera."""
        r = cls.__new__(cls)
        r._modello, r._suo = modello, False
        return r

    def rileva_audio(self, audio: np.ndarray) -> list[list[tuple[str, float]]]:
        """Probabilità di ogni lingua per ogni finestra da 30 s non muta di un tratto a 16 kHz."""
        passo = int(FINESTRA * _audio.FREQUENZA)
        risultati = []
        for i in range(0, max(audio.size, 1), passo):
            pezzo = audio[i:i + passo]
            if muto(pezzo) or (i > 0 and pezzo.size < passo // 3):  # avanzo corto in coda: poco da ascoltare
                continue
            _, _, probabilita = self._modello.detect_language(audio=pezzo)
            risultati.append(probabilita)
        return risultati

    def rileva(self, file: Path, durata: float) -> Lingua:
        risultati = []
        for prove in tratti(durata):
            for inizio, lunghezza in prove:
                trovati = self.rileva_audio(_audio.carica(file, inizio, lunghezza))
                if trovati:
                    risultati += trovati
                    break
        if not risultati:
            raise _audio.AudioIllegibile(f"In {file.name} non trovo parlato.")
        return combina(risultati)

    def chiudi(self) -> None:
        if self._suo:
            del self._modello
        else:
            self._modello = None
