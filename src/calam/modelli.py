"""Dove sono i modelli sul disco.

Calam li cerca nella sua cartella e, se non li trova, nelle cache che ci sono già sul PC (Hugging Face e Buzz).
Scaricarli e spostarli dentro Calam è il lavoro del gestore dei modelli (`calam.gestore`).
"""

from __future__ import annotations

import json
import os
from pathlib import Path

COHERE = "CohereLabs/cohere-transcribe-2.0"
COHERE_NANO = "CohereLabs/cohere-transcribe-2.0-nano"
# Per la lingua, Large V3 Turbo: prova del 12/12 su 9 file con inglese dall'accento italiano, Turbo 9 giusti su 9
# (sicuro al 97-100%), Large V3 9 su 9 (73-94%), small 2 su 9 (lo scambia per latino). Turbo e Large V3 hanno lo
# stesso codificatore, quindi la stessa velocità (2 s a file sulla scheda video, 35 s sul processore), ma Turbo pesa
# la metà (1,6 GB). Il repository di Turbo è passato da mobiuslabsgmbh a dropbox-dash: valgono entrambi i nomi.
WHISPER_TURBO = ("dropbox-dash/faster-whisper-large-v3-turbo", "mobiuslabsgmbh/faster-whisper-large-v3-turbo",
                 "deepdml/faster-whisper-large-v3-turbo-ct2")
WHISPER_LINGUA = WHISPER_TURBO + ("Systran/faster-whisper-large-v3", "Systran/faster-whisper-small",
                                  "Systran/faster-whisper-base")
WHISPER_TRASCRIZIONE = ("Systran/faster-whisper-large-v3",)
WHISPER_SMALL = ("Systran/faster-whisper-small",)
PARAKEET = "nvidia/parakeet-tdt-0.6b-v3"
# Modelli che Calam usava e non usa più: se sono ancora nella sua cartella, li toglie (la 0.2.0 usava Parakeet
# compresso, che sulle lezioni difficili perdeva metà delle parole).
VECCHI = ("istupakov/parakeet-tdt-0.6b-v3-onnx",)


class ModelloMancante(Exception):
    """Il modello non è in nessuna cartella conosciuta."""

    def __init__(self, messaggio: str, repos: tuple[str, ...] = ()):
        super().__init__(messaggio)
        self.repos = repos


def cartella_calam() -> Path:
    """La cartella dei modelli di Calam: quella scelta nelle impostazioni, altrimenti `~/.calam/models`."""
    from calam import impostazioni

    if os.environ.get("CALAM_MODELLI"):
        return Path(os.environ["CALAM_MODELLI"])
    scelta = impostazioni.leggi().get("cartella_modelli")
    return Path(scelta) if scelta else impostazioni.cartella_utente() / "models"


def cartelle_note() -> list[Path]:
    """Dove cercare, in ordine: Calam, cache di Hugging Face, cache di Buzz."""
    cartelle = [cartella_calam()]
    hf = os.environ.get("HF_HUB_CACHE") or os.environ.get("HUGGINGFACE_HUB_CACHE")
    cartelle.append(Path(hf) if hf else Path.home() / ".cache" / "huggingface" / "hub")
    locale = os.environ.get("LOCALAPPDATA")
    if locale:
        cartelle.append(Path(locale) / "Buzz" / "Buzz" / "Cache" / "models")
    return cartelle


def trova(repo: str, cartelle: list[Path] | None = None) -> Path:
    """Cartella completa del modello `repo` (formato cache di Hugging Face), cercando nelle cartelle note."""
    nome = "models--" + repo.replace("/", "--")
    for base in cartelle if cartelle is not None else cartelle_note():
        snapshot = _snapshot(base / nome)
        if snapshot is not None:
            return snapshot
    raise ModelloMancante(f"Il modello {repo} non è sul disco.", (repo,))


def trova_primo(repos: tuple[str, ...], cartelle: list[Path] | None = None) -> tuple[str, Path]:
    """Il primo modello della lista che è sul disco."""
    for repo in repos:
        try:
            return repo, trova(repo, cartelle)
        except ModelloMancante:
            continue
    raise ModelloMancante("Nessuno di questi modelli è sul disco: " + ", ".join(repos), repos)


def _snapshot(cartella: Path, completo: bool = True) -> Path | None:
    """La versione del modello da usare (`refs/main`, se no la più recente); con `completo`, solo se ha config e pesi."""
    if not cartella.is_dir():
        return None
    candidati = []
    ref = cartella / "refs" / "main"
    if ref.is_file():
        candidati.append(cartella / "snapshots" / ref.read_text(encoding="utf-8").strip())
    snapshots = cartella / "snapshots"
    if snapshots.is_dir():
        candidati += sorted(snapshots.iterdir(), key=lambda p: p.stat().st_mtime, reverse=True)
    for c in candidati:
        if c.is_dir() and (not completo or (c / "config.json").is_file() and _ha_pesi(c)):
            return c
    return None


def _ha_pesi(cartella: Path) -> bool:
    """I pesi principali ci sono tutti. Hugging Face mette nella cartella un file solo quando è arrivato per intero,
    ma un download interrotto lascia i file piccoli senza quello grande: per esempio per Cohere fp8_scales.safetensors (18 KB)
    senza model.safetensors."""
    indice = cartella / "model.safetensors.index.json"
    if indice.is_file():
        try:
            pezzi = set(json.loads(indice.read_text(encoding="utf-8")).get("weight_map", {}).values())
        except (OSError, ValueError, AttributeError):
            return False
        return bool(pezzi) and all((cartella / p).is_file() for p in pezzi)
    if (cartella / "model.safetensors").is_file() or (cartella / "model.bin").is_file():
        return True
    return False
