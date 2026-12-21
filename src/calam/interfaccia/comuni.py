"""Le piccole cose che servono sia al ponte sia alle registrazioni."""

from __future__ import annotations

from pathlib import Path


def prima_riga(e: BaseException) -> str:
    testo = str(e).strip()
    return testo.splitlines()[0][:300] if testo else type(e).__name__


def prima_della_correzione(archivio: Path) -> Path:
    """La copia dell'archivio prima dell'ultima correzione a mano."""
    return archivio.with_name(archivio.stem + ".prima.json")


def togli_archivio(voce: dict) -> None:
    """L'archivio delle parole serve finché il file è in coda: quando la riga se ne va, se ne va anche lui."""
    if voce.get("archivio"):
        Path(voce["archivio"]).unlink(missing_ok=True)
        prima_della_correzione(Path(voce["archivio"])).unlink(missing_ok=True)
