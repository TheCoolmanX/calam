"""Whisper (con faster-whisper): il motore per le lingue che Cohere non conosce, e l'alternativa per le altre.

Impostazioni scelte per le lezioni lunghe:
- il VAD (Silero, incluso in faster-whisper) salta i silenzi, dove Whisper tende a inventare frasi;
- ogni tratto si trascrive senza il testo precedente come suggerimento, così un errore non si ripete in un anello;
- il glossario (facoltativo) passa come `hotwords`, che vale per ogni tratto: `initial_prompt` varrebbe solo per il
  primo, visto che il testo precedente non si porta avanti.
"""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

import numpy as np

from calam.segmenti import Segmento, unisci_pezzi


def _lingue() -> frozenset[str]:
    from faster_whisper.tokenizer import _LANGUAGE_CODES

    return frozenset(_LANGUAGE_CODES)


class MotoreWhisper:
    def __init__(self, cartella_modello: Path, nome: str, dispositivo: str = "cuda", riconosce_lingua: bool = False):
        if dispositivo == "cuda":
            import torch  # noqa: F401  carica le librerie CUDA (cuBLAS, cuDNN) che CTranslate2 cerca senza trovarle
        from faster_whisper import WhisperModel

        self.nome = nome
        self.lingue = _lingue()
        tipo = "float16" if dispositivo == "cuda" else "int8"
        self._modello = WhisperModel(str(cartella_modello), device=dispositivo, compute_type=tipo)
        # True per i Whisper grandi di Calam: riconoscono la lingua bene quanto il riconoscitore, che così non si
        # carica a parte. Non per Small (sbaglia di più) né per gli aggiunti (spesso ritoccati per una sola lingua).
        self.riconosce_lingua = riconosce_lingua

    @property
    def modello_whisper(self):
        """Il modello di faster-whisper, per riconoscere la lingua senza caricarne un altro; None se non va usato."""
        return self._modello if self.riconosce_lingua else None

    def trascrivi(
        self,
        audio: np.ndarray,
        lingua: str,
        pulita: bool = True,
        orari: bool = False,
        avanzamento: Callable[[int, int], None] | None = None,
        parziale: Callable[[list[Segmento]], None] | None = None,
        glossario: str = "",
    ) -> list[Segmento]:
        """Segmenti di Whisper (una frase o poco più). `pulita` non cambia niente: Whisper scrive già pulito.
        `glossario`: parole che Whisper deve aspettarsi, separate da virgole."""
        segmenti_whisper, info = self._modello.transcribe(
            audio,
            language=lingua,
            beam_size=5,
            vad_filter=True,
            condition_on_previous_text=False,
            word_timestamps=orari,
            hotwords=glossario.strip() or None,
        )
        totale = max(int(info.duration), 1)
        segmenti = []
        for s in segmenti_whisper:
            parole = unisci_pezzi([(w.start, w.end, w.word) for w in (s.words or ())])
            segmenti.append(Segmento(round(s.start, 2), round(s.end, 2), s.text.strip(), parole))
            if parziale:
                parziale(segmenti)
            if avanzamento:
                avanzamento(min(int(s.end), totale), totale)
        if avanzamento:
            avanzamento(totale, totale)
        return segmenti

    def chiudi(self) -> None:
        del self._modello
