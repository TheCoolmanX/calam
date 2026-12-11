"""Whisper (con faster-whisper): il motore per le lingue che Cohere non conosce, e l'alternativa per le altre.

Impostazioni scelte per le lezioni lunghe:
- il VAD (Silero, incluso in faster-whisper) salta i silenzi, dove Whisper tende a inventare frasi;
- ogni tratto si trascrive senza il testo precedente come suggerimento, così un errore non si ripete in un anello.
"""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

import numpy as np

from calam.segmenti import Parola, Segmento


def _lingue() -> frozenset[str]:
    from faster_whisper.tokenizer import _LANGUAGE_CODES

    return frozenset(_LANGUAGE_CODES)


def unisci_pezzi(pezzi: list[tuple[float, float, str]]) -> tuple[Parola, ...]:
    """Le parole di Whisper cominciano con uno spazio; un pezzo senza spazio continua la parola prima
    (per esempio « l» + «'esperto» = «l'esperto»)."""
    parole: list[Parola] = []
    for inizio, fine, testo in pezzi:
        if not testo.strip():
            continue
        if parole and not testo[:1].isspace():
            ultima = parole[-1]
            parole[-1] = Parola(ultima.inizio, round(fine, 2), ultima.testo + testo.strip())
        else:
            parole.append(Parola(round(inizio, 2), round(fine, 2), testo.strip()))
    return tuple(parole)


class MotoreWhisper:
    def __init__(self, cartella_modello: Path, nome: str, dispositivo: str = "cuda"):
        if dispositivo == "cuda":
            import torch  # noqa: F401  carica le librerie CUDA (cuBLAS, cuDNN) che CTranslate2 cerca senza trovarle
        from faster_whisper import WhisperModel

        self.nome = nome
        self.lingue = _lingue()
        tipo = "float16" if dispositivo == "cuda" else "int8"
        self._modello = WhisperModel(str(cartella_modello), device=dispositivo, compute_type=tipo)

    def trascrivi(
        self,
        audio: np.ndarray,
        lingua: str,
        pulita: bool = True,
        orari: bool = False,
        avanzamento: Callable[[int, int], None] | None = None,
    ) -> list[Segmento]:
        """Segmenti di Whisper (una frase o poco più). `pulita` non cambia niente: Whisper scrive già pulito."""
        segmenti_whisper, info = self._modello.transcribe(
            audio,
            language=lingua,
            beam_size=5,
            vad_filter=True,
            condition_on_previous_text=False,
            word_timestamps=orari,
        )
        totale = max(int(info.duration), 1)
        segmenti = []
        for s in segmenti_whisper:
            parole = unisci_pezzi([(w.start, w.end, w.word) for w in (s.words or ())])
            segmenti.append(Segmento(round(s.start, 2), round(s.end, 2), s.text.strip(), parole))
            if avanzamento:
                avanzamento(min(int(s.end), totale), totale)
        if avanzamento:
            avanzamento(totale, totale)
        return segmenti

    def chiudi(self) -> None:
        del self._modello
