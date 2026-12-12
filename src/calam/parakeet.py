"""Parakeet TDT 0.6B v3 (NVIDIA), versione compressa int8 con onnx-asr: il motore per i PC senza scheda video.

- 25 lingue europee, riconosciute da sole (non si può indicare la lingua);
- l'audio si taglia nelle pause in pezzi di al massimo 30 secondi: sui tratti lunghi smette di mettere la punteggiatura;
- su questo PC: 12 volte il tempo reale sul processore, 19 sulla scheda video (dove Cohere è molto più veloce).
Licenza del modello: CC-BY-4.0 (va citata NVIDIA).
"""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

import numpy as np

from calam import pause
from calam.audio import FREQUENZA
from calam.segmenti import Segmento, unisci_pezzi

NOME = "Parakeet TDT 0.6B v3"
LINGUE = frozenset({"bg", "hr", "cs", "da", "nl", "en", "et", "fi", "fr", "de", "el", "hu", "it", "lv", "lt", "mt",
                    "pl", "pt", "ro", "sk", "sl", "es", "sv", "ru", "uk"})
GRUPPO = 8  # pezzi riconosciuti insieme


class MotoreParakeet:
    nome = NOME
    lingue = LINGUE

    def __init__(self, cartella_modello: Path, dispositivo: str = "cpu"):
        import onnx_asr
        import onnxruntime

        onnxruntime.set_default_logger_severity(3)  # niente avvisi tecnici nel terminale
        if dispositivo == "cuda":
            import torch  # noqa: F401  carica le librerie CUDA che ONNX Runtime cerca
            fornitori = ["CUDAExecutionProvider", "CPUExecutionProvider"]
        else:
            fornitori = ["CPUExecutionProvider"]
        self._modello = onnx_asr.load_model("nemo-parakeet-tdt-0.6b-v3", cartella_modello, quantization="int8",
                                            providers=fornitori).with_timestamps()

    def trascrivi(
        self,
        audio: np.ndarray,
        lingua: str,
        pulita: bool = True,
        orari: bool = False,
        avanzamento: Callable[[int, int], None] | None = None,
        parziale: Callable[[list[Segmento]], None] | None = None,
    ) -> list[Segmento]:
        """Un segmento per pezzo di parlato, con l'orario di ogni parola (Parakeet lo dà sempre, senza costi)."""
        tagli = pause.pezzi(audio)
        segmenti: list[Segmento] = []
        for da in range(0, len(tagli), GRUPPO):
            gruppo = tagli[da:da + GRUPPO]
            risultati = self._modello.recognize([audio[i:f] for i, f in gruppo])
            for (i, f), r in zip(gruppo, risultati):
                inizio = i / FREQUENZA
                fini = r.end_timestamps or r.timestamps or []
                parole = unisci_pezzi(list(zip(r.timestamps or [], fini, r.tokens or [])), inizio)
                segmenti.append(Segmento(round(inizio, 2), round(f / FREQUENZA, 2), r.text.strip(), parole))
            if parziale:
                parziale(segmenti)
            if avanzamento:
                avanzamento(min(da + GRUPPO, len(tagli)), len(tagli))
        return segmenti

    def chiudi(self) -> None:
        del self._modello
