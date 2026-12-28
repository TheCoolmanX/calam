"""Com'è fatto il PC (scheda video, memoria, spazio libero) e quali modelli conviene scaricare.

La scheda video si legge con `nvidia-smi`, che c'è con il driver NVIDIA: così Calam la riconosce anche prima di avere
PyTorch, e può scegliere quale PyTorch installare. Con la scheda a riposo `nvidia-smi` impiega oltre due secondi: la
finestra parte dalle schede dell'ultima volta (`~/.calam/schede.json`) e le ricontrolla in sottofondo.
"""

from __future__ import annotations

import ctypes
import json
import os
import shutil
import subprocess
import sys
from dataclasses import asdict, dataclass
from pathlib import Path

from calam import catalogo, impostazioni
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


def chiedi_schede() -> tuple[SchedaVideo, ...] | None:
    """Le schede NVIDIA; None se `nvidia-smi` c'è ma non ha risposto bene: allora non vuol dire che la scheda non
    c'è (il 18/12 è capitato, e Calam ha lavorato con il processore)."""
    try:
        uscita = subprocess.run(
            ["nvidia-smi", "--query-gpu=name,memory.total,driver_version", "--format=csv,noheader,nounits"],
            capture_output=True, text=True, timeout=15,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    except FileNotFoundError:   # niente driver NVIDIA
        return ()
    except (OSError, subprocess.SubprocessError):
        return None
    return leggi_nvidia_smi(uscita.stdout) if uscita.returncode == 0 else None


def schede_nvidia() -> tuple[SchedaVideo, ...]:
    return chiedi_schede() or ()


def _file_schede() -> Path:
    return impostazioni.cartella_utente() / "schede.json"


def schede_ricordate() -> tuple[SchedaVideo, ...]:
    """Le schede viste l'ultima volta; vuoto se non si sa o non ce n'erano."""
    try:
        return tuple(SchedaVideo(str(s["nome"]), int(s["memoria_mb"]), str(s["driver"]))
                     for s in json.loads(_file_schede().read_text(encoding="utf-8")))
    except (OSError, ValueError, TypeError, KeyError):
        return ()


def ricorda_schede(schede: tuple[SchedaVideo, ...]) -> None:
    file = _file_schede()
    try:
        file.parent.mkdir(parents=True, exist_ok=True)
        temporaneo = file.with_suffix(".parziale")
        temporaneo.write_text(json.dumps([asdict(s) for s in schede], ensure_ascii=False), encoding="utf-8")
        os.replace(temporaneo, file)
    except OSError:
        pass   # la prossima apertura le chiede di nuovo


def ram_mb() -> int:
    return _memoria()[0]


def memoria_libera_mb() -> int:
    """Quanta memoria Windows può ancora dare ai programmi, contando anche il file di paging."""
    return _memoria()[1]


def _memoria() -> tuple[int, int]:
    """Memoria del PC e memoria ancora disponibile (con il file di paging), in MB."""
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
            return m.ullTotalPhys // 2**20, m.ullAvailPageFile // 2**20
        return 0, 0
    pagina = os.sysconf("SC_PAGE_SIZE")
    return pagina * os.sysconf("SC_PHYS_PAGES") // 2**20, pagina * os.sysconf("SC_AVPHYS_PAGES") // 2**20


def libero_mb(cartella: Path) -> int:
    cartella = cartella.resolve()
    while not cartella.exists() and cartella != cartella.parent:
        cartella = cartella.parent
    return shutil.disk_usage(cartella).free // 2**20


def riconosci(cartella_modelli: Path, schede: tuple[SchedaVideo, ...] | None = None) -> PC:
    """`schede`: quelle già note; senza, le chiede a `nvidia-smi`."""
    return PC(schede_nvidia() if schede is None else schede, ram_mb(), libero_mb(cartella_modelli))


def consigliati(pc: PC, lingue: list[str] | tuple[str, ...] = (), profilo: str | None = None,
                ) -> tuple[tuple[Modello, ...], tuple[Modello, ...]]:
    """(modelli che servono, modelli facoltativi) per questo PC, secondo i predefiniti del progetto.

    Serve il primo modello del profilo: Cohere con una scheda video che lo regge, nano senza (o Cohere nel profilo
    più preciso, se la memoria basta). Con la lingua automatica non serve altro. Per le `lingue` segnate nel benvenuto
    che Cohere non conosce servono anche Parakeet o Whisper; gli altri modelli del profilo sono facoltativi.
    """
    from calam import scelta

    dispositivo = "cuda" if pc.regge_cohere else "cpu"
    ordine = scelta.ordine(dispositivo, profilo, pc.ram_mb)
    nomi = [ordine[0]]
    for lingua in lingue:
        nome = scelta.motore_per(lingua, dispositivo, profilo, ram_mb=pc.ram_mb)
        if nome and nome not in nomi:
            nomi.append(nome)
    altri = list(ordine[1:])
    if dispositivo == "cpu" and pc.ram_mb >= scelta.MEMORIA_PER_COHERE_CPU_MB:
        altri.insert(0, scelta.COHERE)
    facoltativi = [n for n in dict.fromkeys(altri) if n not in nomi]
    return tuple(catalogo.per_nome(n) for n in nomi), tuple(catalogo.per_nome(n) for n in facoltativi)
