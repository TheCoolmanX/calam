"""Quanto è veloce davvero questo PC: Calam lo impara dalle trascrizioni che fa.

Il catalogo dice quante volte il tempo reale va ogni modello sul PC dove è stato misurato (RTX 4060 8 GB e il
processore di un portatile). Qui si ricorda, per ogni modello e dispositivo, la velocità vista su questo PC
(`~/.calam/misure.json`). Le stime usano quella; per un modello mai usato qui usano il catalogo, corretto di quanto
questo PC si è mostrato più veloce o più lento con gli altri modelli. Prima di ogni trascrizione il fattore lo dà
la prova del PC (`prova_pc`), se è stata fatta.
"""

from __future__ import annotations

import json
import os
from datetime import datetime

from calam import catalogo, impostazioni

MINIMO = 60.0   # secondi di audio: sotto, il caricamento pesa troppo e la misura non dice niente
PESO_VECCHIE = 0.7  # a ogni misura nuova le vecchie contano un po' meno: il PC può cambiare


def _file():
    return impostazioni.cartella_utente() / "misure.json"


def leggi() -> dict[str, dict]:
    try:
        dati = json.loads(_file().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return dati if isinstance(dati, dict) else {}


def registra(modello: str, dispositivo: str, audio: float, lavoro: float) -> None:
    """Ricorda che `modello` ha trascritto `audio` secondi in `lavoro` secondi."""
    if audio < MINIMO or lavoro <= 0:
        return
    dati = leggi()
    vecchia = dati.get(f"{modello}:{dispositivo}") or {}
    dati[f"{modello}:{dispositivo}"] = {
        "audio": round(float(vecchia.get("audio", 0)) * PESO_VECCHIE + audio, 1),
        "lavoro": round(float(vecchia.get("lavoro", 0)) * PESO_VECCHIE + lavoro, 1),
        "file": int(vecchia.get("file", 0)) + 1}
    _scrivi(dati)


def _scrivi(dati: dict) -> None:
    file = _file()
    try:
        file.parent.mkdir(parents=True, exist_ok=True)
        temporaneo = file.with_suffix(".parziale")
        temporaneo.write_text(json.dumps(dati, ensure_ascii=False, indent=1), encoding="utf-8")
        os.replace(temporaneo, file)
    except OSError:
        pass  # una misura persa non deve fermare una trascrizione riuscita


def registra_prova(dispositivo: str, fattore_: float) -> None:
    """Ricorda il risultato della prova del PC su `dispositivo`."""
    dati = leggi()
    dati[f"prova:{dispositivo}"] = {"fattore": round(float(fattore_), 3), "quando": datetime.now().isoformat(timespec="seconds")}
    _scrivi(dati)


def prova(dispositivo: str, dati: dict | None = None) -> float | None:
    """Il fattore trovato dalla prova del PC su `dispositivo`; None se la prova non è stata fatta."""
    dati = leggi() if dati is None else dati
    try:
        valore = float(dati[f"prova:{dispositivo}"]["fattore"])
    except (KeyError, TypeError, ValueError):
        return None
    return valore if valore > 0 else None


def _misurata(dati: dict, modello: str, dispositivo: str) -> float | None:
    m = dati.get(f"{modello}:{dispositivo}")
    try:
        return m["audio"] / m["lavoro"] if m and m["lavoro"] > 0 and m["audio"] >= MINIMO else None
    except (KeyError, TypeError):
        return None


def fattore(dispositivo: str, dati: dict | None = None) -> float | None:
    """Quanto questo PC è più veloce (>1) o più lento (<1) di quello delle misure del catalogo; None se non si sa.

    Contano prima le trascrizioni fatte qui; senza, la prova del PC."""
    dati = leggi() if dati is None else dati
    rapporti, pesi = 0.0, 0.0
    for m in catalogo.CATALOGO:
        vista, attesa = _misurata(dati, m.nome, dispositivo), m.velocita(dispositivo)
        if vista and attesa:
            peso = dati[f"{m.nome}:{dispositivo}"]["audio"]
            rapporti += peso * vista / attesa
            pesi += peso
    return rapporti / pesi if pesi else prova(dispositivo, dati)


def velocita(modello: str, dispositivo: str, dati: dict | None = None) -> tuple[float | None, bool]:
    """(volte il tempo reale su questo PC, True se misurata qui con questo modello)."""
    dati = leggi() if dati is None else dati
    vista = _misurata(dati, modello, dispositivo)
    if vista:
        return vista, True
    try:
        attesa = catalogo.per_nome(modello).velocita(dispositivo)
    except catalogo.ModelloSconosciuto:
        attesa = None
    if not attesa:
        return None, False
    return attesa * (fattore(dispositivo, dati) or 1.0), False
