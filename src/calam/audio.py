"""Legge audio e video con ffmpeg: 16 kHz, mono, numeri decimali da -1 a 1 (il formato che vogliono tutti i modelli)."""

from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

import numpy as np

FREQUENZA = 16_000

ESTENSIONI = frozenset(
    {".mp3", ".m4a", ".wav", ".flac", ".ogg", ".opus", ".aac", ".wma",
     ".mp4", ".mkv", ".mov", ".webm", ".avi", ".m4v"}
)


SENZA_FINESTRA = getattr(subprocess, "CREATE_NO_WINDOW", 0)  # dalla finestra di Calam: niente console nera


class AudioIllegibile(Exception):
    """Il file non si apre o non contiene audio."""


def _programma(nome: str) -> str:
    percorso = shutil.which(nome)
    if percorso is None:
        raise AudioIllegibile(f"{nome} non è installato: serve per leggere audio e video.")
    return percorso


def durata(file: Path) -> float:
    """Durata in secondi, letta senza decodificare il file."""
    esito = subprocess.run(
        [_programma("ffprobe"), "-v", "error", "-select_streams", "a:0",
         "-show_entries", "format=duration", "-of", "default=nw=1:nk=1", str(file)],
        capture_output=True, text=True, timeout=60, creationflags=SENZA_FINESTRA,
    )
    try:
        secondi = float(esito.stdout.strip())
    except ValueError:
        raise AudioIllegibile(f"Non riesco a leggere {file.name}: {_motivo(esito.stderr)}") from None
    if secondi <= 0:
        raise AudioIllegibile(f"{file.name} non contiene audio.")
    return secondi


def carica(file: Path, inizio: float = 0.0, lunghezza: float | None = None) -> np.ndarray:
    """Decodifica il file (o solo un tratto, da `inizio` per `lunghezza` secondi) in un array float32 a 16 kHz."""
    comando = [_programma("ffmpeg"), "-v", "error", "-nostdin"]
    if inizio > 0:
        comando += ["-ss", f"{inizio:.3f}"]
    comando += ["-i", str(file)]
    if lunghezza is not None:
        comando += ["-t", f"{lunghezza:.3f}"]
    comando += ["-vn", "-ac", "1", "-ar", str(FREQUENZA), "-f", "f32le", "-"]
    esito = subprocess.run(comando, capture_output=True, creationflags=SENZA_FINESTRA)
    if esito.returncode != 0:
        raise AudioIllegibile(f"Non riesco a leggere {file.name}: {_motivo(esito.stderr.decode('utf-8', 'replace'))}")
    audio = np.frombuffer(esito.stdout, dtype=np.float32)
    if audio.size == 0:
        raise AudioIllegibile(f"{file.name} non contiene audio.")
    return audio


def raccogli(percorsi: list[Path]) -> list[Path]:
    """File audio e video da trascrivere: i file indicati più quelli dentro le cartelle indicate (senza sottocartelle).
    I file che non sono audio o video (per esempio le trascrizioni già fatte) restano fuori."""
    trovati: list[Path] = []
    for p in percorsi:
        if p.is_dir():
            trovati += sorted(f for f in p.iterdir() if f.is_file() and f.suffix.lower() in ESTENSIONI)
        elif p.suffix.lower() in ESTENSIONI or not p.exists():
            trovati.append(p)
    visti: set[Path] = set()
    unici = []
    for f in trovati:
        chiave = f.resolve()
        if chiave not in visti:
            visti.add(chiave)
            unici.append(f)
    return unici


def _motivo(stderr: str) -> str:
    righe = [r.strip() for r in stderr.strip().splitlines() if r.strip()]
    return righe[-1] if righe else "formato non riconosciuto"
