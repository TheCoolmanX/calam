"""Il PC resta sveglio mentre Calam lavora: una coda di lezioni lunghe o lo scaricamento di un modello non si fermano
perché Windows va in sospensione. Lo schermo può spegnersi lo stesso; chiudere il coperchio del portatile segue le
impostazioni di Windows."""

from __future__ import annotations

import contextlib
import sys
from collections.abc import Iterator

ES_CONTINUOUS = 0x80000000
ES_SYSTEM_REQUIRED = 0x00000001


def _imposta(stato: int) -> bool:
    if sys.platform != "win32":
        return False
    try:
        import ctypes

        return bool(ctypes.windll.kernel32.SetThreadExecutionState(stato))
    except (AttributeError, OSError):
        return False


@contextlib.contextmanager
def sveglio() -> Iterator[bool]:
    """Dentro il `with` il PC non va in sospensione da solo. Vale per il filo che lo chiama: va usato nel filo che
    lavora. Dice se Windows ha accettato."""
    acceso = _imposta(ES_CONTINUOUS | ES_SYSTEM_REQUIRED)
    try:
        yield acceso
    finally:
        if acceso:
            _imposta(ES_CONTINUOUS)
