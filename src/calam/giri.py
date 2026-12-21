"""Giri: quando un modello si incastra e ripete la stessa parola o frase decine di volte.

Succede a tutti i modelli che scrivono una parola alla volta (Cohere, Whisper), su pezzi difficili: per esempio una
lezione del 14/12 con «acidic» scritto 75 volte di fila dove il professore leggeva una tabella. Cohere rifà il pezzo
con un divieto di ripetizione (vedi `cohere`); quello che resta lo toglie `senza_giri`, per tutti i motori, tenendo
la frase una volta sola.

Un giro è una frase da 1 a 3 parole ripetuta di fila almeno 6 volte, o da 4 a 8 parole almeno 3 volte: chi parla
può dire «much, much, much, much» o ripetere una domanda, ma non sei volte di fila.
"""

from __future__ import annotations

import re
from dataclasses import replace
from typing import TypeVar

from calam.segmenti import Segmento

LUNGHEZZA_MASSIMA = 8
VOLTE_CORTA = 6  # frasi da 1 a 3 parole
VOLTE_LUNGA = 3  # frasi da 4 a 8 parole

_NON_LETTERE = re.compile(r"[^\w]+")
T = TypeVar("T")


def _norma(parola: str) -> str:
    return _NON_LETTERE.sub("", parola.lower())


def _volte(chiavi: list[str], i: int, n: int) -> int:
    frase = chiavi[i:i + n]
    if len(frase) < n or not all(frase):
        return 1
    volte = 1
    while chiavi[i + volte * n:i + (volte + 1) * n] == frase:
        volte += 1
    return volte


def _e_giro(n: int, volte: int) -> bool:
    return volte >= (VOLTE_CORTA if n <= 3 else VOLTE_LUNGA)


def tieni(parole: list[str]) -> list[int]:
    """Gli indici delle parole da tenere: di ogni giro resta la prima volta."""
    chiavi = [_norma(p) for p in parole]
    tenute: list[int] = []
    i = 0
    while i < len(parole):
        migliore = None  # (parole coperte, n, volte)
        for n in range(1, LUNGHEZZA_MASSIMA + 1):
            volte = _volte(chiavi, i, n)
            if _e_giro(n, volte) and (migliore is None or n * volte > migliore[0]):
                migliore = (n * volte, n, volte)
        if migliore:
            _, n, volte = migliore
            tenute.extend(range(i, i + n))
            i += n * volte
        else:
            tenute.append(i)
            i += 1
    return tenute


def _filtra(elementi: list[T], testi: list[str]) -> list[T]:
    # più passate: togliere un giro può avvicinarne due uguali («acidic … acid acid acid …»)
    for _ in range(3):
        indici = tieni(testi)
        if len(indici) == len(testi):
            break
        elementi = [elementi[k] for k in indici]
        testi = [testi[k] for k in indici]
    return elementi


def ha_giro(testo: str) -> bool:
    parole = testo.split()
    return len(tieni(parole)) < len(parole)


def togli(testo: str) -> str:
    parole = testo.split()
    return " ".join(_filtra(parole, parole))


def senza_giri(segmenti: list[Segmento]) -> list[Segmento]:
    """I segmenti senza giri; le parole con gli orari si filtrano allo stesso modo."""
    puliti = []
    for s in segmenti:
        if not ha_giro(s.testo):
            puliti.append(s)
            continue
        parole = tuple(_filtra(list(s.parole), [p.testo for p in s.parole])) if s.parole else s.parole
        puliti.append(replace(s, testo=togli(s.testo), parole=parole, frasi=()))   # le frasi non tornano più
    return puliti
