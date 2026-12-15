"""Parakeet TDT 0.6B v3 (NVIDIA), il modello originale con transformers: veloce sul processore e sulla scheda video.

- 25 lingue europee, riconosciute da sole (non si può indicare la lingua);
- l'audio si taglia nelle pause in pezzi di al massimo 30 secondi: sui tratti lunghi smette di mettere la punteggiatura;
- la versione compressa (int8, ONNX) usata fino alla 0.2.0 sulle lezioni difficili perdeva da metà a tre quarti
  delle parole; l'originale no (15/12: Gambarotti 1089 parole contro 367, Cohere 1130), ed è anche più veloce
  sul processore (circa 15 volte il tempo reale, misurato con i tagli e gli orari delle parole);
- sulla scheda video si usa in bf16, sul processore in fp32.
Licenza del modello: CC-BY-4.0 (va citata NVIDIA).
"""

from __future__ import annotations

import warnings
from collections.abc import Callable
from pathlib import Path

import numpy as np

from calam import pause
from calam.audio import FREQUENZA
from calam.cohere import a_gruppi
from calam.segmenti import Segmento, unisci_pezzi

NOME = "Parakeet TDT 0.6B v3"
LINGUE = frozenset({"bg", "hr", "cs", "da", "nl", "en", "et", "fi", "fr", "de", "el", "hu", "it", "lv", "lt", "mt",
                    "pl", "pt", "ro", "sk", "sl", "es", "sv", "ru", "uk"})
GRUPPO = {"cuda": 8, "cpu": 4}  # pezzi riconosciuti insieme


class MotoreParakeet:
    nome = NOME
    lingue = LINGUE

    def __init__(self, cartella_modello: Path, dispositivo: str = "cpu"):
        import torch
        from transformers import AutoProcessor, ParakeetForTDT
        from transformers.utils import logging

        logging.set_verbosity_error()  # niente avvisi tecnici nel terminale
        self._torch = torch
        self._dispositivo = dispositivo
        self._tipo = torch.bfloat16 if dispositivo == "cuda" else torch.float32
        self._processore = AutoProcessor.from_pretrained(cartella_modello)
        self._modello = ParakeetForTDT.from_pretrained(cartella_modello, dtype=self._tipo).to(dispositivo).eval()

    def _riconosci(self, pezzi: list[np.ndarray]) -> list[tuple[str, list[dict]]]:
        """Testo e orari dei pezzetti di parola, per ogni pezzo."""
        torch = self._torch
        ingresso = self._processore(pezzi, sampling_rate=FREQUENZA, return_tensors="pt")
        ingresso = ingresso.to(self._dispositivo, dtype=self._tipo)
        with torch.inference_mode(), warnings.catch_warnings():
            warnings.simplefilter("ignore")  # «max_length» e «RNN weights»: avvisi di transformers e torch, innocui
            uscita = self._modello.generate(**ingresso, return_dict_in_generate=True)
        risultati = []
        for sequenza, durate in zip(uscita.sequences, uscita.durations):
            testo, orari = self._processore.decode(sequenza.unsqueeze(0), durations=durate.unsqueeze(0),
                                                   skip_special_tokens=True)
            risultati.append(((testo[0] if isinstance(testo, list) else testo).strip(), orari[0]))
        return risultati

    def _libera(self) -> None:
        if self._dispositivo == "cuda":
            self._torch.cuda.empty_cache()

    def trascrivi(
        self,
        audio: np.ndarray,
        lingua: str | None,
        pulita: bool = True,
        orari: bool = False,
        avanzamento: Callable[[int, int], None] | None = None,
        parziale: Callable[[list[Segmento]], None] | None = None,
    ) -> list[Segmento]:
        """Un segmento per pezzo di parlato, con l'orario di ogni parola (Parakeet lo dà sempre, senza costi)."""
        tagli = pause.pezzi(audio)
        segmenti: list[Segmento] = []

        def esegui(da: int, a: int) -> list[Segmento]:
            nuovi = []
            for (i, f), (testo, pezzetti) in zip(tagli[da:a], self._riconosci([audio[i:f] for i, f in tagli[da:a]])):
                inizio = i / FREQUENZA
                parole = unisci_pezzi([(p["start"], p["end"], p["token"]) for p in pezzetti], inizio)
                nuovi.append(Segmento(round(inizio, 2), round(f / FREQUENZA, 2), testo, parole))
            segmenti.extend(nuovi)
            if parziale:
                parziale(segmenti)
            return nuovi

        a_gruppi(len(tagli), GRUPPO.get(self._dispositivo, 4), esegui, libera=self._libera, avanzamento=avanzamento)
        return segmenti

    def chiudi(self) -> None:
        del self._modello
        self._libera()
