"""Scrive le trascrizioni accanto all'audio, con lo stesso nome, senza mai sovrascrivere."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from pathlib import Path


@dataclass(frozen=True)
class Intestazione:
    modello: str
    lingua: str
    quando: datetime
    file: str

    def testo(self) -> str:
        return (f"Trascritto con Calam · {self.modello} · lingua {self.lingua} · "
                f"{self.quando:%d/%m/%Y %H:%M} · {self.file}\n\n")


def percorso_libero(audio: Path, estensione: str = ".txt", cartella: Path | None = None) -> Path:
    """`nome.txt` accanto all'audio (o in `cartella`); se esiste già, `nome (2).txt`, `nome (3).txt` e così via."""
    base = (cartella or audio.parent) / audio.stem
    candidato = base.with_name(base.name + estensione)
    n = 2
    while candidato.exists():
        candidato = base.with_name(f"{base.name} ({n}){estensione}")
        n += 1
    return candidato


def testo_semplice(pezzi: list[str], intestazione: Intestazione | None = None) -> str:
    """Un paragrafo per pezzo di parlato; i pezzi vuoti (silenzio) spariscono."""
    corpo = "\n\n".join(p.strip() for p in pezzi if p.strip())
    return (intestazione.testo() if intestazione else "") + corpo + "\n"


def scrivi(percorso: Path, testo: str) -> Path:
    """Scrive in un file temporaneo e poi lo rinomina: se Calam si interrompe, non resta un testo a metà."""
    percorso.parent.mkdir(parents=True, exist_ok=True)
    temporaneo = percorso.with_name(percorso.name + ".parziale")
    temporaneo.write_text(testo, encoding="utf-8")
    temporaneo.replace(percorso)
    return percorso
