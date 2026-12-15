"""Quale modello usa Calam per ogni lingua, secondo il profilo e la scheda video.

Ogni profilo è un ordine di preferenza: per ogni lingua si usa il primo modello che la conosce. Con la lingua
automatica (None) si usa il primo, sempre Cohere o nano, che la riconosce da sé. I nomi dei modelli sono quelli del
catalogo (cohere, parakeet, whisper-large, whisper-turbo, whisper-small).

Dal 15/12 i profili sono due, e contano solo senza scheda video: «il più veloce» (nano) e «il più preciso» (Cohere,
con almeno 16 GB di memoria). Con la scheda video Cohere è insieme il più veloce e il più preciso: nessuna scelta.
Per le lingue che Cohere non conosce: Parakeet per le europee sul processore, Whisper per tutte le altre (Large V3
con la scheda video, Turbo senza). Whisper small non è in nessun profilo: sul processore va come Turbo e scrive
molto peggio. Parakeet e Whisper non si scaricano più al primo avvio: solo se servono per una lingua scelta.

Misure del 12/12 (RTX 4060 8 GB, processore del portatile di prova), che decidono i profili:

- Scheda video: Cohere 70-90 volte il tempo reale; Whisper Turbo 30, Large V3 10. Turbo e Large V3 si discostano da
  Cohere allo stesso modo in inglese e in italiano (9% e 19-21% delle parole), quindi Turbo per Veloce ed
  Equilibrato; Large V3 resta in Preciso per le lingue meno diffuse, dove Turbo (decodificatore più piccolo) perde
  di più secondo OpenAI. Con la scheda video Cohere è il più veloce e il più preciso: i profili cambiano solo le
  lingue che Cohere non conosce.
- Processore (misure del 14/12, PC in carica, 10 minuti di una lezione in inglese con accento italiano, parole
  uguali a Cohere sulla scheda video): Cohere nano 13 volte il tempo reale e 83%; Cohere 5 volte, ma 8,5 GB di
  memoria; Whisper Turbo 4 volte e 78%; Whisper small 4 volte e 42%; Parakeet 17 volte ma 23%, perché su questo
  audio interi pezzi da 30 s escono vuoti (non dipende dai tagli, dai gruppi o dal volume). Quindi nano per le
  14 lingue di Cohere in tutti i profili, e Cohere in Preciso se il PC ha almeno 16 GB di memoria; per le altre
  lingue small (Veloce) o Turbo. Parakeet resta nel catalogo, fuori dai profili. (Il Parakeet di allora era quello
compresso: l'originale, dal 15/12, scrive come Cohere per numero di parole.)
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
PRECISO = "preciso"
PROFILI_NOMI = (VELOCE, PRECISO)  # «equilibrato», salvato da Calam fino alla 0.2.x, ora vale «veloce»

PROFILI: dict[tuple[str, str], tuple[str, ...]] = {
    ("cuda", PRECISO): (COHERE, WHISPER_LARGE),
    ("cuda", VELOCE): (COHERE, WHISPER_LARGE),
    ("cpu", PRECISO): (COHERE, PARAKEET, WHISPER_TURBO),
    ("cpu", VELOCE): (COHERE_NANO, PARAKEET, WHISPER_TURBO),
}
# Cohere sul processore usa circa 8,5 GB di memoria: sotto i 16 GB (che Windows mostra come circa 15,7) Preciso usa nano.
MEMORIA_PER_COHERE_CPU_MB = 15_000


def ordine(dispositivo: str, profilo: str | None = None, ram_mb: int | None = None) -> tuple[str, ...]:
    """I modelli del profilo su questo PC, nell'ordine di preferenza. `ram_mb` None: la memoria di questo PC."""
    modelli_ = PROFILI[(dispositivo, profilo or predefinito(dispositivo))]
    if dispositivo == "cpu" and COHERE in modelli_:
        if ram_mb is None:
            from calam import pc

            ram_mb = pc.ram_mb()
        if ram_mb < MEMORIA_PER_COHERE_CPU_MB:
            modelli_ = tuple(dict.fromkeys(COHERE_NANO if m == COHERE else m for m in modelli_))
    return modelli_

# Volte il tempo reale, dal catalogo (misure del 12/12 su questo PC).
VELOCITA: dict[tuple[str, str], float] = {
    (m.nome, d): v for m in catalogo.CATALOGO for d in ("cuda", "cpu") if (v := m.velocita(d)) is not None}


def predefinito(dispositivo: str) -> str:
    """Preciso con la scheda video (dove non cambia nulla), il più veloce senza (decisione del 15/12)."""
    return PRECISO if dispositivo == "cuda" else VELOCE


# Il consiglio dopo la prova del PC: la scelta più precisa che trascrive un'ora di audio entro questo tempo.
LIMITE_CONSIGLIO = 15 * 60
# Cohere intero sul processore usa circa 8,5 GB: lo consigliamo solo con memoria in abbondanza (24 GB, che Windows
# mostra come circa 23,7). Con meno Preciso resta possibile, ma non è il consiglio.
MEMORIA_CONSIGLIO_COHERE_CPU_MB = 23_000


def consigliata(dispositivo: str, secondi_per_ora: dict[str, float | None], ram_mb: int, verificato: bool) -> str:
    """Quale delle due scelte consigliare su questo PC.

    Senza la prova del PC (o trascrizioni fatte qui) il consiglio è quello generale, `predefinito`. Con la prova
    vince la scelta più precisa che resta entro `LIMITE_CONSIGLIO` per un'ora di audio; `secondi_per_ora` dà, per
    ogni scelta, il tempo del suo primo modello su questo PC.
    """
    if not verificato:
        return predefinito(dispositivo)
    for nome in (PRECISO, VELOCE):
        if dispositivo == "cpu" and COHERE in PROFILI[(dispositivo, nome)] and ram_mb < MEMORIA_CONSIGLIO_COHERE_CPU_MB:
            continue
        secondi = secondi_per_ora.get(nome)
        if secondi and secondi <= LIMITE_CONSIGLIO:
            return nome
    return VELOCE


def lingue_whisper() -> frozenset[str]:
    from faster_whisper.tokenizer import _LANGUAGE_CODES

    return frozenset(_LANGUAGE_CODES)


def conosce(modello: str, lingua: str | None, whisper: frozenset[str]) -> bool:
    """Se il modello sa trascrivere la lingua. Con la lingua automatica (None) tutti: la riconoscono da sé."""
    if lingua is None:
        return True
    if modello in (COHERE, COHERE_NANO):
        return lingua in cohere.LINGUE
    if modello == PARAKEET:
        return lingua in parakeet.LINGUE
    return lingua in whisper


def motore_per(lingua: str | None, dispositivo: str, profilo: str | None = None, forzato: str | None = None,
               whisper: frozenset[str] | None = None, presenti: frozenset[str] | None = None,
               ram_mb: int | None = None) -> str | None:
    """Il modello da usare per `lingua`, o None se nessuno la conosce. `forzato` vale solo se conosce la lingua.
    Con la lingua automatica (None), il primo del profilo: Cohere o nano.

    Con `presenti` (i modelli sul disco) si preferisce, nell'ordine del profilo, un modello che c'è già; se nessuno
    c'è, si sceglie quello del profilo (e Calam dirà di scaricarlo).
    """
    whisper = lingue_whisper() if whisper is None else whisper
    ordine_ = ordine(dispositivo, profilo, ram_mb)
    if forzato == WHISPER:
        forzato = next(m for m in ordine_ + (WHISPER_TURBO,) if m in WHISPER_TUTTI)
    if forzato:
        return forzato if conosce(forzato, lingua, whisper) else None
    if lingua is None:
        return ordine_[0]
    # Dopo il profilo, qualunque Whisper: una lingua che solo Whisper conosce non resta mai senza modello.
    candidati = [m for m in dict.fromkeys(ordine_ + WHISPER_TUTTI) if conosce(m, lingua, whisper)]
    if not candidati:
        return None
    return next((m for m in candidati if presenti is None or m in presenti), candidati[0])


def stima_secondi(durata: float, modello: str, dispositivo: str) -> float | None:
    """Quanto ci mette `modello` a trascrivere `durata` secondi di audio su questo PC; None se non si sa.

    Usa la velocità vista su questo PC (vedi `misure`); per un modello mai usato qui, quella del catalogo.
    """
    from calam import misure

    velocita, _ = misure.velocita(modello, dispositivo)
    return durata / velocita if velocita else None


def voto_velocita(secondi_per_ora: float | None) -> int | None:
    """Da 1 a 5: quanto in fretta si trascrive un'ora di audio."""
    if not secondi_per_ora:
        return None
    return next((voto for limite, voto in ((120, 5), (360, 4), (720, 3), (1800, 2)) if secondi_per_ora <= limite), 1)
