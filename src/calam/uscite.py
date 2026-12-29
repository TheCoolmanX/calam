"""Scrive le trascrizioni accanto all'audio, con lo stesso nome, senza mai sovrascrivere.

Tre formati: testo semplice (`nome.txt`), testo con un orario per blocco di parlato (`nome - orari.txt`)
e sottotitoli (`nome.srt`). Se Calam ha riconosciuto chi parla, ogni paragrafo comincia con il suo nome
(«Persona 1: …»); nei sottotitoli il nome compare quando cambia chi parla. Se chiesto, una riga prima e una dopo
segnano i tratti in cui il modello era poco sicuro (non nei sottotitoli: comparirebbero sul video).
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from calam import fiducia
from calam.segmenti import Blocco, Segmento, blocchi, sottotitoli


@dataclass(frozen=True)
class Intestazione:
    modello: str
    lingua: str | None  # None: riconosciuta dal modello
    quando: datetime
    file: str

    def testo(self) -> str:
        return (f"Trascritto con Calam · {self.modello} · lingua {self.lingua or 'automatica'} · "
                f"{self.quando:%d/%m/%Y %H:%M} · {self.file}\n\n")


@dataclass(frozen=True)
class Segni:
    """I tratti da ricontrollare (vedi `fiducia`) da segnare nel testo, con le righe nella lingua dell'app."""
    tratti: tuple[tuple[float, float], ...]
    lingua: str = "it"

    def prima(self, inizio: float, fine: float) -> str:
        if self.lingua == "it":
            return f"[Da {orario(inizio)} a {orario(fine)} audio poco chiaro: testo da ricontrollare]"
        return f"[From {orario(inizio)} to {orario(fine)} unclear audio: check this text]"

    def dopo(self) -> str:
        return "[Fine del tratto poco chiaro]" if self.lingua == "it" else "[End of the unclear part]"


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


MARGINE_SEGNO = 1.0  # secondi: un paragrafo che tocca il tratto per meno non conta

Etichette = Callable[[int | None], str | None]   # persona → nome da scrivere (None: nessun nome)


def _con_nomi(lista: list[Blocco], etichette: Etichette | None) -> list[str]:
    """Il testo di ogni blocco, con davanti il nome di chi parla quando cambia rispetto al blocco prima."""
    testi, prima = [], None
    for b in lista:
        nome = etichette(b.persona) if etichette else None
        testi.append(f"{nome}: {b.testo}" if nome and nome != prima else b.testo)
        prima = nome
    return testi


def _con_segni(lista: list[Blocco], testi: list[str], segmenti: list[Segmento], segni: Segni | None) -> list[str]:
    """I paragrafi con una riga prima e una dopo ogni tratto da ricontrollare. I paragrafi non si spezzano: il tratto
    comprende per intero quelli che tocca. Un tratto corretto a mano non è più incerto, e perde le sue righe."""
    if segni is None:
        return testi
    prima: dict[int, list[str]] = {}
    dopo: dict[int, list[str]] = {}
    for a, b in fiducia.ancora_incerti(segmenti, segni.tratti):
        toccati = [i for i, x in enumerate(lista) if min(x.fine, b) - max(x.inizio, a) > MARGINE_SEGNO]
        if toccati:
            prima.setdefault(toccati[0], []).append(segni.prima(a, b))
            dopo.setdefault(toccati[-1], []).append(segni.dopo())
    return [r for i, t in enumerate(testi) for r in (*prima.get(i, ()), t, *dopo.get(i, ()))]


def testo_semplice(segmenti: list[Segmento], lingua: str = "", intestazione: Intestazione | None = None,
                   etichette: Etichette | None = None, segni: Segni | None = None) -> str:
    """Un paragrafo per blocco di parlato."""
    lista = blocchi(segmenti, lingua)
    corpo = "\n\n".join(_con_segni(lista, _con_nomi(lista, etichette), segmenti, segni))
    return (intestazione.testo() if intestazione else "") + corpo + "\n"


def testo_orari(segmenti: list[Segmento], lingua: str = "", intestazione: Intestazione | None = None,
                etichette: Etichette | None = None, segni: Segni | None = None) -> str:
    """Un paragrafo per blocco di parlato, con l'orario d'inizio: `[00:12:31] …`."""
    lista = blocchi(segmenti, lingua)
    testi = [f"[{orario(b.inizio)}] {t}" for b, t in zip(lista, _con_nomi(lista, etichette))]
    corpo = "\n\n".join(_con_segni(lista, testi, segmenti, segni))
    return (intestazione.testo() if intestazione else "") + corpo + "\n"


def testo_srt(segmenti: list[Segmento], lingua: str = "", intestazione: Intestazione | None = None,
              etichette: Etichette | None = None, segni: Segni | None = None) -> str:
    """Sottotitoli SRT. L'intestazione e i segni non ci sono: i lettori li mostrerebbero come sottotitoli."""
    voci = []
    lista = sottotitoli(segmenti, lingua)
    for i, (b, testo) in enumerate(zip(lista, _con_nomi(lista, etichette)), 1):
        fine = max(b.fine, b.inizio + 0.5)
        voci.append(f"{i}\n{orario_srt(b.inizio)} --> {orario_srt(fine)}\n{testo}\n")
    return "\n".join(voci)


@dataclass(frozen=True)
class Formato:
    nome: str
    estensione: str
    suffisso: str
    scrivi_testo: Callable[..., str]   # (segmenti, lingua, intestazione, etichette, segni) → testo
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


class FileOccupato(OSError):
    """Un file da riscrivere è aperto in un altro programma (Word, per esempio) che non lo lascia toccare."""

    def __init__(self, file: Path):
        super().__init__(f"{file.name} è aperto in un altro programma.")
        self.file = file


def scrivi_tutti(testi: list[tuple[Path, str]]) -> None:
    """Riscrive più file insieme: se uno non si può, anche gli altri tornano com'erano. Così il testo, quello con gli
    orari e i sottotitoli dicono sempre la stessa cosa."""
    pronti = [(f, f.with_name(f.name + ".parziale")) for f, _ in testi]
    fatti: list[tuple[Path, bytes | None]] = []
    try:
        for (_, temporaneo), (_, testo) in zip(pronti, testi):
            temporaneo.write_text(testo, encoding="utf-8")
        for f, temporaneo in pronti:
            prima = f.read_bytes() if f.exists() else None
            try:
                temporaneo.replace(f)
            except PermissionError as e:
                raise FileOccupato(f) from e
            fatti.append((f, prima))
    except OSError:
        for f, prima in fatti:
            if prima is None:
                f.unlink(missing_ok=True)
            else:
                f.write_bytes(prima)
        raise
    finally:
        for _, temporaneo in pronti:
            temporaneo.unlink(missing_ok=True)
