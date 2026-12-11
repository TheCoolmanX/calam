"""Quale motore usa Calam per ogni lingua (i predefiniti decisi nel progetto; le preferenze arrivano più avanti).

- Con la scheda video: Cohere per le sue 14 lingue, Whisper Large V3 per le altre.
- Senza: Whisper (Parakeet compresso arriva con il suo motore).
"""

from __future__ import annotations

from calam import cohere

COHERE = "cohere"
WHISPER = "whisper"
MOTORI = (COHERE, WHISPER)


def lingue_whisper() -> frozenset[str]:
    from faster_whisper.tokenizer import _LANGUAGE_CODES

    return frozenset(_LANGUAGE_CODES)


def motore_per(lingua: str, dispositivo: str, forzato: str | None = None,
               whisper: frozenset[str] | None = None) -> str | None:
    """Il motore da usare per `lingua`, o None se nessuno la conosce. `forzato` vale solo se conosce la lingua."""
    whisper = lingue_whisper() if whisper is None else whisper
    conosce = {COHERE: lingua in cohere.LINGUE, WHISPER: lingua in whisper}
    if forzato:
        return forzato if conosce[forzato] else None
    if conosce[COHERE] and dispositivo == "cuda":
        return COHERE
    if conosce[WHISPER]:
        return WHISPER
    return COHERE if conosce[COHERE] else None
