"""Una finestra sola di Calam. Chi la apre di nuovo (dal menu Start, o con «Trascrivi con Calam» dal tasto destro in
Esplora file) non ne apre un'altra: passa i file a quella già aperta, che li mette in coda e torna davanti.

La finestra aperta tiene un mutex di Windows (c'è, o si sta aprendo) e ascolta su una named pipe dell'utente. I file
viaggiano come JSON ({"file": [...]}) con send_bytes: niente pickle. Fuori da Windows non fa niente."""

from __future__ import annotations

import hashlib
import json
import sys
import threading
import time
from collections.abc import Callable
from pathlib import Path

MUTEX = "Local\\CalamFinestra"
ATTESA = 30.0   # quanto aspetta una finestra che si sta ancora aprendo (al primo avvio carica PyTorch)

_tenuto = None   # il mutex della finestra aperta: resta finché il processo vive


def nome_pipe() -> str:
    """Una per utente: le pipe di Windows valgono per tutto il PC."""
    chi = hashlib.sha1(str(Path.home()).lower().encode("utf-8")).hexdigest()[:12]
    return rf"\\.\pipe\calam-finestra-{chi}"


def prendi() -> bool:
    """Prova a essere la finestra di Calam: True se non ce n'è un'altra (aperta o che si sta aprendo)."""
    global _tenuto
    if sys.platform != "win32":
        return True
    try:
        import ctypes

        k = ctypes.windll.kernel32
        k.CreateMutexW.restype = ctypes.c_void_p
        maniglia = k.CreateMutexW(None, False, MUTEX)
        if not maniglia:
            return True
        if k.GetLastError() == 183:   # ERROR_ALREADY_EXISTS
            k.CloseHandle(ctypes.c_void_p(maniglia))
            return False
        _tenuto = maniglia
        return True
    except (AttributeError, OSError):
        return True


def manda(file: list[str], attesa: float = ATTESA) -> bool:
    """Passa i file alla finestra già aperta (anche nessuno: allora torna solo davanti). True se l'ha raggiunta."""
    if sys.platform != "win32":
        return False
    from multiprocessing.connection import Client

    try:   # la finestra potrà venire davanti: è chi la apre che ne ha il diritto
        import ctypes

        ctypes.windll.user32.AllowSetForegroundWindow(-1)   # ASFW_ANY
    except (AttributeError, OSError):
        pass
    fine = time.monotonic() + attesa
    while True:
        try:
            with Client(nome_pipe(), family="AF_PIPE") as c:
                c.send_bytes(json.dumps({"file": [str(f) for f in file]}, ensure_ascii=False).encode("utf-8"))
            return True
        except (OSError, EOFError):
            if time.monotonic() >= fine:
                return False
            time.sleep(0.25)


def leggi(dati: bytes) -> list[str]:
    """I file di un messaggio; quello che non torna si ignora."""
    try:
        file = json.loads(dati.decode("utf-8")).get("file")
    except (ValueError, UnicodeDecodeError, AttributeError):
        return []
    return [f for f in file if isinstance(f, str) and f.strip()] if isinstance(file, list) else []


def ascolta(ricevuti: Callable[[list[str]], None]) -> threading.Thread | None:
    """Nella finestra aperta: un filo che riceve i file dalle altre aperture e li passa a `ricevuti`."""
    if sys.platform != "win32":
        return None
    from multiprocessing.connection import Listener

    try:
        ascoltatore = Listener(nome_pipe(), family="AF_PIPE")
    except OSError:
        return None

    def giro() -> None:
        while True:
            try:
                with ascoltatore.accept() as c:
                    file = leggi(c.recv_bytes(1 << 20))
            except (OSError, EOFError):
                time.sleep(0.1)   # un'apertura andata male: si torna ad ascoltare, senza girare a vuoto
                continue
            try:
                ricevuti(file)
            except Exception:  # un messaggio storto non spegne l'ascolto
                pass

    filo = threading.Thread(target=giro, daemon=True, name="calam-unica")
    filo.start()
    return filo
