"""Quanto il modello era sicuro di quello che ha scritto: serve ad avvisare quando una trascrizione va ricontrollata.

Cohere dice, per ogni pezzo d'audio (circa 35 s), quanti pezzi di parola ha scritto con poca sicurezza
(`Segmento.incerte`). Con una lingua che non conosce, che la lingua automatica non può escludere, scrive testo
sbagliato senza dare errori: russo in un finto polacco, turco in caratteri giapponesi (prova del 15/12). In quei casi
le parole incerte sono molte di più che sull'audio vero, anche difficile. Due avvisi:
- «lingua»: quasi tutto il file è incerto, quindi probabilmente la lingua non è tra quelle del modello;
- «difficile»: il file nel complesso va, ma alcuni tratti sono incerti (audio disturbato, un'altra lingua in mezzo).

Taratura del 15/12 (Cohere e nano in automatico sulla scheda video; quota di pezzi di parola incerti, pesata sulle
parole). Audio vero, 15 file da 10 minuti in inglese e italiano (anche difficili) e 5 registrazioni intere da 29
minuti a 2h39: sul file al massimo 1,8% con Cohere e 4,8% con nano, su un pezzo al massimo 14% e 28%. Lingue che
Cohere non conosce (turco, ungherese, russo, rumeno, ucraino, 2-6 minuti l'una): sul file almeno 7,4% con Cohere e
6,5% con nano. Quindi «lingua» dal 6%; «difficile» dal 3% (con nano lo prendono la lezione con i numeri e quella di
chimica, i due audio più difficili) o con almeno un minuto di fila sopra il 15%. Il margine con nano è stretto:
l'avviso è una rete, non una garanzia.
"""

from __future__ import annotations

from dataclasses import dataclass

from calam.segmenti import Segmento

# Soglie dalla taratura del 15/12 (vedi sopra): quota di pezzi di parola incerti.
SOGLIA_LINGUA = 0.06  # sul file intero
SOGLIA_DIFFICILE = 0.03  # sul file intero
SOGLIA_TRATTO = 0.15  # su un pezzo d'audio, per segnare i tratti da ricontrollare
TRATTO_MINIMO = 60.0  # secondi: un pezzo incerto isolato (un applauso, un rumore) non basta
PAROLE_MINIME = 30  # sotto, troppo poco testo per giudicare


@dataclass(frozen=True)
class Giudizio:
    avviso: str | None  # "lingua", "difficile" o None
    incerte: float  # quota sul file intero, da 0 a 1
    tratti: tuple[tuple[float, float], ...] = ()  # (inizio, fine) in secondi dei tratti da ricontrollare

    @property
    def sul_file(self) -> bool:
        """Incerto nel complesso, e non solo in qualche tratto."""
        return self.incerte >= SOGLIA_DIFFICILE


def ancora_incerti(segmenti: list[Segmento], tratti) -> list[tuple[float, float]]:
    """I tratti che hanno ancora parole incerte: quelli corretti a mano non ne hanno più."""
    return [(a, b) for a, b in tratti
            if any((s.incerte or 0.0) >= SOGLIA_TRATTO and min(s.fine, b) > max(s.inizio, a) for s in segmenti)]


def giudica(segmenti: list[Segmento]) -> Giudizio | None:
    """None se il modello non dice quanto era sicuro (Whisper, Parakeet) o se il testo è troppo poco."""
    pesati = [(len(s.testo.split()), s) for s in segmenti if s.incerte is not None]
    parole = sum(n for n, _ in pesati)
    if parole < PAROLE_MINIME:
        return None
    quota = sum(n * s.incerte for n, s in pesati) / parole
    tratti: list[list[float]] = []
    for _, s in pesati:
        if s.incerte >= SOGLIA_TRATTO:
            if tratti and s.inizio - tratti[-1][1] < 1.0:
                tratti[-1][1] = s.fine
            else:
                tratti.append([s.inizio, s.fine])
    lunghi = tuple((a, b) for a, b in tratti if b - a >= TRATTO_MINIMO)
    if quota >= SOGLIA_LINGUA:
        avviso = "lingua"
    elif quota >= SOGLIA_DIFFICILE or lunghi:
        avviso = "difficile"
    else:
        avviso = None
    return Giudizio(avviso, round(quota, 3), lunghi if avviso == "difficile" else ())
