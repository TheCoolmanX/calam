"""Taglia l'audio in pezzi di al massimo 30 secondi, nelle pause, saltando i silenzi.

Serve ai motori che non lo fanno da soli (Parakeet). Usa il riconoscitore di voce Silero incluso in faster-whisper.
"""

from __future__ import annotations

import numpy as np

from calam.audio import FREQUENZA

MASSIMO = 30.0  # secondi per pezzo
PAUSA_MINIMA = 0.5  # secondi di silenzio per considerarla una pausa


def unisci(parlato: list[tuple[int, int]], massimo: int) -> list[tuple[int, int]]:
    """Unisce i tratti di parlato vicini in pezzi che non superano `massimo` campioni (pause comprese)."""
    pezzi: list[tuple[int, int]] = []
    for inizio, fine in parlato:
        if pezzi and fine - pezzi[-1][0] <= massimo:
            pezzi[-1] = (pezzi[-1][0], fine)
        else:
            pezzi.append((inizio, fine))
    return pezzi


def pezzi(audio: np.ndarray, massimo: float = MASSIMO) -> list[tuple[int, int]]:
    """Pezzi (inizio, fine) in campioni a 16 kHz, che contengono tutto il parlato e niente silenzi lunghi."""
    from faster_whisper.vad import VadOptions, get_speech_timestamps

    opzioni = VadOptions(max_speech_duration_s=massimo, min_silence_duration_ms=int(PAUSA_MINIMA * 1000),
                         speech_pad_ms=200)
    parlato = [(t["start"], t["end"]) for t in get_speech_timestamps(audio, opzioni, sampling_rate=FREQUENZA)]
    return unisci(parlato, int(massimo * FREQUENZA))
