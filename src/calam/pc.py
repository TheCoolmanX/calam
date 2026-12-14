"""Com'è fatto il PC (scheda video, memoria, spazio libero) e quali modelli conviene scaricare.

La scheda video si legge con `nvidia-smi`, che c'è con il driver NVIDIA: così Calam la riconosce anche prima di avere
PyTorch, e può scegliere quale PyTorch installare.
"""

from __future__ import annotations

import ctypes
import os
import shutil
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

from calam import catalogo
from calam.catalogo import Modello

# Cohere occupa 4 GB della scheda video e lavora a gruppi di pezzi: sotto i 6 GB resterebbe troppo poco spazio.
MEMORIA_PER_COHERE_MB = 6 * 1024


@dataclass(frozen=True)
class SchedaVideo:
    nome: str
    memoria_mb: int
    driver: str


@dataclass(frozen=True)
class PC:
    schede: tuple[SchedaVideo, ...]
    ram_mb: int
    libero_mb: int          # spazio libero sul disco della cartella dei modelli

    @property
    def scheda(self) -> SchedaVideo | None:
        """La scheda video NVIDIA con più memoria, se c'è."""
        return max(self.schede, key=lambda s: s.memoria_mb, default=None)

    @property
    def regge_cohere(self) -> bool:
        return self.scheda is not None and self.scheda.memoria_mb >= MEMORIA_PER_COHERE_MB


def leggi_nvidia_smi(testo: str) -> tuple[SchedaVideo, ...]:
    schede = []
    for riga in testo.strip().splitlines():
        parti = [p.strip() for p in riga.split(",")]
        if len(parti) >= 3 and parti[1].isdigit():
            schede.append(SchedaVideo(parti[0], int(parti[1]), parti[2]))
    return tuple(schede)


def schede_nvidia() -> tuple[SchedaVideo, ...]:
    try:
        uscita = subprocess.run(
            ["nvidia-smi", "--query-gpu=name,memory.total,driver_version", "--format=csv,noheader,nounits"],
            capture_output=True, text=True, timeout=15,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    except (OSError, subprocess.SubprocessError):
        return ()
    return leggi_nvidia_smi(uscita.stdout) if uscita.returncode == 0 else ()


def ram_mb() -> int:
    if sys.platform == "win32":
        class Memoria(ctypes.Structure):
            _fields_ = [("dwLength", ctypes.c_ulong), ("dwMemoryLoad", ctypes.c_ulong),
                        ("ullTotalPhys", ctypes.c_ulonglong), ("ullAvailPhys", ctypes.c_ulonglong),
                        ("ullTotalPageFile", ctypes.c_ulonglong), ("ullAvailPageFile", ctypes.c_ulonglong),
                        ("ullTotalVirtual", ctypes.c_ulonglong), ("ullAvailVirtual", ctypes.c_ulonglong),
                        ("ullAvailExtendedVirtual", ctypes.c_ulonglong)]
        m = Memoria()
        m.dwLength = ctypes.sizeof(Memoria)
        if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(m)):
            return m.ullTotalPhys // 2**20
        return 0
    return os.sysconf("SC_PAGE_SIZE") * os.sysconf("SC_PHYS_PAGES") // 2**20


def libero_mb(cartella: Path) -> int:
    cartella = cartella.resolve()
    while not cartella.exists() and cartella != cartella.parent:
        cartella = cartella.parent
    return shutil.disk_usage(cartella).free // 2**20


def riconosci(cartella_modelli: Path) -> PC:
    return PC(schede_nvidia(), ram_mb(), libero_mb(cartella_modelli))


def consigliati(pc: PC) -> tuple[tuple[Modello, ...], tuple[Modello, ...]]:
    """(modelli che servono, modelli facoltativi) per questo PC, secondo i predefiniti del progetto.

    Con una scheda video che regge Cohere: Cohere per le sue 14 lingue e Turbo per la lingua e le altre lingue;
    Whisper Large V3 facoltativo (profilo Preciso per le altre lingue). Senza: Cohere nano per le 14 lingue e Turbo
    per la lingua e le altre lingue (Equilibrato, il predefinito); facoltativi Cohere per Preciso, se la memoria
    basta, e Whisper small per Veloce.
    """
    if pc.regge_cohere:
        return (catalogo.COHERE, catalogo.WHISPER_TURBO), (catalogo.WHISPER_LARGE,)
    from calam import scelta

    facoltativi = ((catalogo.COHERE,) if pc.ram_mb >= scelta.MEMORIA_PER_COHERE_CPU_MB else ()) + (catalogo.WHISPER_SMALL,)
    return (catalogo.COHERE_NANO, catalogo.WHISPER_TURBO), facoltativi
