"""Quale motore usa Calam per ogni lingua (i predefiniti decisi nel progetto; le preferenze arrivano più avanti).

- Con la scheda video: Cohere per le sue 14 lingue, Whisper Large V3 per le altre.
- Senza: Parakeet compresso per le sue 25 lingue europee, Whisper per le altre.
"""

from __future__ import annotations

from calam import cohere, parakeet

COHERE = "cohere"
WHISPER = "whisper"
PARAKEET = "parakeet"
MOTORI = (COHERE, WHISPER, PARAKEET)


def lingue_whisper() -> frozenset[str]:
    from faster_whisper.tokenizer import _LANGUAGE_CODES

    return frozenset(_LANGUAGE_CODES)


def motore_per(lingua: str, dispositivo: str, forzato: str | None = None,
               whisper: frozenset[str] | None = None) -> str | None:
    """Il motore da usare per `lingua`, o None se nessuno la conosce. `forzato` vale solo se conosce la lingua."""
    whisper = lingue_whisper() if whisper is None else whisper
    conosce = {COHERE: lingua in cohere.LINGUE, WHISPER: lingua in whisper, PARAKEET: lingua in parakeet.LINGUE}
    if forzato:
        return forzato if conosce[forzato] else None
    preferiti = (COHERE, WHISPER, PARAKEET) if dispositivo == "cuda" else (PARAKEET, WHISPER, COHERE)
    return next((m for m in preferiti if conosce[m]), None)
