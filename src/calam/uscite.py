"""Scrive le trascrizioni accanto all'audio, con lo stesso nome, senza mai sovrascrivere.

Tre formati: testo semplice (`nome.txt`), testo con un orario per blocco di parlato (`nome - orari.txt`)
e sottotitoli (`nome.srt`).
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from calam.segmenti import Segmento, blocchi, sottotitoli


@dataclass(frozen=True)
class Intestazione:
    modello: str
    lingua: str | None  # None: riconosciuta dal modello
    quando: datetime
    file: str

    def testo(self) -> str:
        return (f"Trascritto con Calam · {self.modello} · lingua {self.lingua or 'automatica'} · "
                f"{self.quando:%d/%m/%Y %H:%M} · {self.file}\n\n")


def percorso_libero(audio: Path, estensione: str = ".txt", cartella: Path | None = None, suffisso: str = "") -> Path:
    """`nome<suffisso><estensione>` accanto all'audio (o in `cartella`); se esiste già, `… (2)`, `… (3)` e così via."""
    base = (cartella or audio.parent) / (audio.stem + suffisso)
    candidato = base.with_name(base.name + estensione)
    n = 2
    while candidato.exists():
        candidato = base.with_name(f"{base.name} ({n}){estensione}")
        n += 1
    return candidato


def orario(secondi: float) -> str:
    s = int(secondi)
    return f"{s // 3600:02d}:{s % 3600 // 60:02d}:{s % 60:02d}"


def orario_srt(secondi: float) -> str:
    ms = round(max(secondi, 0.0) * 1000)
    return f"{ms // 3_600_000:02d}:{ms % 3_600_000 // 60_000:02d}:{ms % 60_000 // 1000:02d},{ms % 1000:03d}"


def testo_semplice(segmenti: list[Segmento], lingua: str = "", intestazione: Intestazione | None = None) -> str:
    """Un paragrafo per blocco di parlato."""
    corpo = "\n\n".join(b.testo for b in blocchi(segmenti, lingua))
    return (intestazione.testo() if intestazione else "") + corpo + "\n"


def testo_orari(segmenti: list[Segmento], lingua: str = "", intestazione: Intestazione | None = None) -> str:
    """Un paragrafo per blocco di parlato, con l'orario d'inizio: `[00:12:31] …`."""
    corpo = "\n\n".join(f"[{orario(b.inizio)}] {b.testo}" for b in blocchi(segmenti, lingua))
    return (intestazione.testo() if intestazione else "") + corpo + "\n"


def testo_srt(segmenti: list[Segmento], lingua: str = "", intestazione: Intestazione | None = None) -> str:
    """Sottotitoli SRT. L'intestazione non c'è: i lettori la mostrerebbero come sottotitolo."""
    voci = []
    for i, b in enumerate(sottotitoli(segmenti, lingua), 1):
        fine = max(b.fine, b.inizio + 0.5)
        voci.append(f"{i}\n{orario_srt(b.inizio)} --> {orario_srt(fine)}\n{b.testo}\n")
    return "\n".join(voci)


@dataclass(frozen=True)
class Formato:
    nome: str
    estensione: str
    suffisso: str
    scrivi_testo: Callable[[list[Segmento], str, Intestazione | None], str]
    servono_orari: bool


FORMATI = {
    "txt": Formato("txt", ".txt", "", testo_semplice, False),
    "orari": Formato("orari", ".txt", " - orari", testo_orari, True),
    "srt": Formato("srt", ".srt", "", testo_srt, True),
}


def scrivi(percorso: Path, testo: str) -> Path:
    """Scrive in un file temporaneo e poi lo rinomina: se Calam si interrompe, non resta un testo a metà."""
    percorso.parent.mkdir(parents=True, exist_ok=True)
    temporaneo = percorso.with_name(percorso.name + ".parziale")
    temporaneo.write_text(testo, encoding="utf-8")
    temporaneo.replace(percorso)
    return percorso
