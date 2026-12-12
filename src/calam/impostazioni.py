"""Le impostazioni di Calam, in un file JSON nella cartella dell'utente (`~/.calam/impostazioni.json`).

Per ora contiene solo la cartella dei modelli; le altre impostazioni arrivano con l'interfaccia.
"""

from __future__ import annotations

import json
import os
from pathlib import Path


def cartella_utente() -> Path:
    return Path(os.environ.get("CALAM_HOME", Path.home() / ".calam"))


def file_impostazioni() -> Path:
    return cartella_utente() / "impostazioni.json"


def leggi() -> dict:
    try:
        dati = json.loads(file_impostazioni().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return dati if isinstance(dati, dict) else {}


def salva(**valori) -> None:
    """Aggiorna le chiavi date e riscrive il file in modo sicuro (prima un file temporaneo, poi lo scambio)."""
    dati = leggi() | valori
    file = file_impostazioni()
    file.parent.mkdir(parents=True, exist_ok=True)
    temporaneo = file.with_suffix(".parziale")
    temporaneo.write_text(json.dumps(dati, ensure_ascii=False, indent=1), encoding="utf-8")
    os.replace(temporaneo, file)
