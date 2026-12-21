"""Testo con gli orari: il formato comune a tutti i motori e a tutte le uscite.

Ogni motore restituisce segmenti (un pezzo di parlato con inizio e fine), con le parole e i loro orari quando li
ha calcolati. Da qui nascono i blocchi (paragrafi con un orario ciascuno) e i sottotitoli.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

# Un blocco di parlato (un paragrafo con un orario) si chiude:
PAUSA_LUNGA = 6.0  # dopo un silenzio lungo, sempre;
PAUSA_BLOCCO = 1.5  # dopo una pausa breve, se dura già almeno…
DURATA_MINIMA_BLOCCO = 15.0  # …15 secondi (chi spiega si ferma spesso un attimo, per esempio per scrivere);
DURATA_BLOCCO = 30.0  # alla prima fine di frase dopo 30 secondi;
DURATA_MASSIMA_BLOCCO = 90.0  # comunque dopo 90.

CARATTERI_RIGA = 42  # misure classiche dei sottotitoli
RIGHE = 2
DURATA_SOTTOTITOLO = 6.0
PAUSA_SOTTOTITOLO = 1.0

FINE_FRASE = (".", "?", "!", "…", "。", "？", "！")
SENZA_SPAZI = frozenset({"zh", "ja"})


@dataclass(frozen=True)
class Parola:
    inizio: float
    fine: float
    testo: str
    persona: int | None = None  # chi la dice (0, 1, …), se Calam ha riconosciuto chi parla (vedi `persone`)


@dataclass(frozen=True)
class Segmento:
    inizio: float
    fine: float
    testo: str
    parole: tuple[Parola, ...] = field(default=())
    incerte: float | None = None  # quota dei pezzi di parola scritti con poca sicurezza (solo Cohere); None se non si sa
    # la stessa quota frase per frase: (dove finisce, contando i caratteri senza gli spazi; quota). Vuoto se non si sa
    frasi: tuple[tuple[int, float], ...] = ()


@dataclass(frozen=True)
class Blocco:
    inizio: float
    fine: float
    testo: str
    persona: int | None = None


def senza_spazi(testo: str) -> int:
    """Quanti caratteri ha un testo senza contare gli spazi: una misura uguale per il testo, le parole e i pezzi di
    parola del modello, che gli spazi li mettono ognuno a modo suo."""
    return sum(not c.isspace() for c in testo)


def fini_frase(testo: str) -> list[int]:
    """Dove finisce ogni frase del testo, contando i caratteri senza gli spazi."""
    fini = [senza_spazi(testo[:m.end()]) for m in re.finditer(r"[.?!…]+(?=\s|$)|[。？！]+", testo)]
    totale = senza_spazi(testo)
    return fini if fini and fini[-1] == totale else fini + ([totale] if totale else [])


def separatore(lingua: str) -> str:
    return "" if lingua in SENZA_SPAZI else " "


def unisci_pezzi(pezzi: list[tuple[float, float, str]], scarto: float = 0.0) -> tuple[Parola, ...]:
    """Le parole di Whisper cominciano con uno spazio; un pezzo senza spazio continua la parola prima
    (per esempio « l» + «'esperto» = «l'esperto»).
    Vale per Whisper e Parakeet; `scarto` sposta gli orari (inizio del pezzo nel file)."""
    parole: list[Parola] = []
    for inizio, fine, testo in pezzi:
        if not testo.strip():
            continue
        if parole and not testo[:1].isspace():
            ultima = parole[-1]
            parole[-1] = Parola(ultima.inizio, round(scarto + fine, 2), ultima.testo + testo.strip())
        else:
            parole.append(Parola(round(scarto + inizio, 2), round(scarto + fine, 2), testo.strip()))
    return tuple(parole)


def parole_stimate(s: Segmento, lingua: str = "") -> tuple[Parola, ...]:
    """Parole con orari stimati in proporzione alla loro lunghezza, quando il motore non li ha dati."""
    if s.parole:
        return s.parole
    pezzi = list(s.testo.strip()) if lingua in SENZA_SPAZI else s.testo.split()
    pezzi = [p for p in pezzi if p.strip()]
    if not pezzi:
        return ()
    pesi = [len(p) + 1 for p in pezzi]
    totale, durata = sum(pesi), max(s.fine - s.inizio, 0.0)
    parole, t = [], s.inizio
    for p, w in zip(pezzi, pesi):
        dt = durata * w / totale
        parole.append(Parola(round(t, 2), round(t + dt, 2), p))
        t += dt
    return tuple(parole)


def unita_di(s: Segmento) -> list[Parola]:
    """Le parole con orari se ci sono, altrimenti il segmento intero come se fosse una parola."""
    if s.parole:
        return list(s.parole)
    return [Parola(s.inizio, s.fine, s.testo.strip())] if s.testo.strip() else []


def blocchi(segmenti: list[Segmento], lingua: str = "") -> list[Blocco]:
    """Paragrafi di parlato: si chiudono a una pausa, o a una fine di frase quando sono già lunghi."""
    sep = separatore(lingua)
    return [Blocco(g[0].inizio, g[-1].fine, sep.join(p.testo for p in g), g[0].persona)
            for g in raggruppa([u for s in segmenti for u in unita_di(s)])]


def raggruppa(unita: list[Parola]) -> list[list[Parola]]:
    """Le parole (o i segmenti senza parole) divise nei paragrafi di `blocchi`, con gli stessi oggetti."""
    risultato: list[list[Parola]] = []
    corrente: list[Parola] = []

    def chiudi() -> None:
        if corrente:
            risultato.append(list(corrente))
            corrente.clear()

    for u in unita:
        if corrente and u.persona != corrente[-1].persona:
            chiudi()  # parla un'altra persona: paragrafo nuovo
        if corrente:
            pausa = u.inizio - corrente[-1].fine
            durata = corrente[-1].fine - corrente[0].inizio
            fine_frase = corrente[-1].testo.endswith(FINE_FRASE)
            if (pausa >= PAUSA_LUNGA or (pausa >= PAUSA_BLOCCO and durata >= DURATA_MINIMA_BLOCCO)
                    or (durata >= DURATA_BLOCCO and fine_frase) or durata >= DURATA_MASSIMA_BLOCCO):
                chiudi()
        corrente.append(u)
    chiudi()
    return risultato


def sottotitoli(segmenti: list[Segmento], lingua: str = "") -> list[Blocco]:
    """Sottotitoli brevi (al massimo due righe e sei secondi), spezzati alle pause e alle fini di frase."""
    sep = separatore(lingua)
    parole = [p for s in segmenti for p in parole_stimate(s, lingua)]
    massimo = CARATTERI_RIGA * RIGHE
    risultato: list[Blocco] = []
    corrente: list[Parola] = []

    def chiudi() -> None:
        if corrente:
            testo = _due_righe(sep.join(p.testo for p in corrente), sep)
            # una parola «allungata» su un silenzio non deve tenere il sottotitolo sullo schermo
            fine = min(corrente[-1].fine, corrente[0].inizio + DURATA_SOTTOTITOLO)
            risultato.append(Blocco(corrente[0].inizio, fine, testo, corrente[0].persona))
            corrente.clear()

    for p in parole:
        if corrente and p.persona != corrente[-1].persona:
            chiudi()
        if corrente:
            testo = sep.join(x.testo for x in corrente + [p])
            if (len(testo) > massimo or p.fine - corrente[0].inizio > DURATA_SOTTOTITOLO
                    or p.inizio - corrente[-1].fine >= PAUSA_SOTTOTITOLO or corrente[-1].testo.endswith(FINE_FRASE)):
                chiudi()
        corrente.append(p)
    chiudi()
    return risultato


def _due_righe(testo: str, sep: str) -> str:
    """Va a capo vicino a metà, tra due parole, se il testo non sta su una riga."""
    if len(testo) <= CARATTERI_RIGA or not sep:
        return testo
    meta = len(testo) // 2
    spazi = [i for i, c in enumerate(testo) if c == " "]
    if not spazi:
        return testo
    taglio = min(spazi, key=lambda i: abs(i - meta))
    return testo[:taglio] + "\n" + testo[taglio + 1:]
