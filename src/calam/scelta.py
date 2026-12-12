"""Quale modello usa Calam per ogni lingua, secondo il profilo (Veloce, Equilibrato, Preciso) e la scheda video.

Ogni profilo è un ordine di preferenza: per ogni lingua si usa il primo modello che la conosce. I nomi dei modelli
sono quelli del catalogo (cohere, parakeet, whisper-large, whisper-turbo, whisper-small).

Misure del 12/12 (RTX 4060 8 GB, processore del portatile di prova), che decidono i profili:

- Scheda video: Cohere 70-90 volte il tempo reale; Whisper Turbo 30, Large V3 10. Turbo e Large V3 si discostano da
  Cohere allo stesso modo in inglese e in italiano (9% e 19-21% delle parole), quindi Turbo per Veloce ed
  Equilibrato; Large V3 resta in Preciso per le lingue meno diffuse, dove Turbo (decodificatore più piccolo) perde
  di più secondo OpenAI. Con la scheda video Cohere è il più veloce e il più preciso: i profili cambiano solo le
  lingue che Cohere non conosce.
- Processore: Turbo 3 volte il tempo reale e vicino a Cohere (Preciso, per tutte le lingue: 1 ora in circa 20
  minuti); Whisper small 6-8 volte, lontano da Cohere il 15% in inglese e il 37% in italiano (Equilibrato);
  Parakeet 12 volte, 41% in inglese e 31% in italiano, perché salta parole (Veloce, per le sue lingue europee).
  Cohere nano è nel catalogo ma non ancora misurato.
"""

from __future__ import annotations

from calam import catalogo, cohere, parakeet

COHERE = "cohere"
COHERE_NANO = "cohere-nano"
PARAKEET = "parakeet"
WHISPER_LARGE = "whisper-large"
WHISPER_TURBO = "whisper-turbo"
WHISPER_SMALL = "whisper-small"
WHISPER = "whisper"  # per --modello: il Whisper del profilo
TRASCRITTORI = (COHERE, COHERE_NANO, PARAKEET, WHISPER_LARGE, WHISPER_TURBO, WHISPER_SMALL)
WHISPER_TUTTI = (WHISPER_LARGE, WHISPER_TURBO, WHISPER_SMALL)

VELOCE = "veloce"
EQUILIBRATO = "equilibrato"
PRECISO = "preciso"
PROFILI_NOMI = (VELOCE, EQUILIBRATO, PRECISO)

PROFILI: dict[tuple[str, str], tuple[str, ...]] = {
    ("cuda", PRECISO): (COHERE, WHISPER_LARGE),
    ("cuda", EQUILIBRATO): (COHERE, WHISPER_TURBO),
    ("cuda", VELOCE): (COHERE, WHISPER_TURBO),
    ("cpu", PRECISO): (WHISPER_TURBO,),
    ("cpu", EQUILIBRATO): (WHISPER_SMALL,),
    ("cpu", VELOCE): (PARAKEET, WHISPER_SMALL),
}

# Volte il tempo reale, dal catalogo (misure del 12/12 su questo PC).
VELOCITA: dict[tuple[str, str], float] = {
    (m.nome, d): v for m in catalogo.CATALOGO for d in ("cuda", "cpu") if (v := m.velocita(d)) is not None}


def predefinito(dispositivo: str) -> str:
    """Preciso con la scheda video, Equilibrato senza (decisione del progetto)."""
    return PRECISO if dispositivo == "cuda" else EQUILIBRATO


def lingue_whisper() -> frozenset[str]:
    from faster_whisper.tokenizer import _LANGUAGE_CODES

    return frozenset(_LANGUAGE_CODES)


def conosce(modello: str, lingua: str, whisper: frozenset[str]) -> bool:
    if modello in (COHERE, COHERE_NANO):
        return lingua in cohere.LINGUE
    if modello == PARAKEET:
        return lingua in parakeet.LINGUE
    return lingua in whisper


def motore_per(lingua: str, dispositivo: str, profilo: str | None = None, forzato: str | None = None,
               whisper: frozenset[str] | None = None, presenti: frozenset[str] | None = None) -> str | None:
    """Il modello da usare per `lingua`, o None se nessuno la conosce. `forzato` vale solo se conosce la lingua.

    Con `presenti` (i modelli sul disco) si preferisce, nell'ordine del profilo, un modello che c'è già; se nessuno
    c'è, si sceglie quello del profilo (e Calam dirà di scaricarlo).
    """
    whisper = lingue_whisper() if whisper is None else whisper
    ordine = PROFILI[(dispositivo, profilo or predefinito(dispositivo))]
    if forzato == WHISPER:
        forzato = next(m for m in ordine + (WHISPER_TURBO,) if m in WHISPER_TUTTI)
    if forzato:
        return forzato if conosce(forzato, lingua, whisper) else None
    # Dopo il profilo, qualunque Whisper: una lingua che solo Whisper conosce non resta mai senza modello.
    candidati = [m for m in dict.fromkeys(ordine + WHISPER_TUTTI) if conosce(m, lingua, whisper)]
    if not candidati:
        return None
    return next((m for m in candidati if presenti is None or m in presenti), candidati[0])


def stima_secondi(durata: float, modello: str, dispositivo: str) -> float | None:
    """Quanto ci mette `modello` a trascrivere `durata` secondi di audio (caricamento escluso); None se non misurato."""
    velocita = VELOCITA.get((modello, dispositivo))
    return durata / velocita if velocita else None
