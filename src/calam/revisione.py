"""Rivedere una trascrizione fatta, nel pannello Testo: i paragrafi con i tratti in cui il modello era poco sicuro, e
le correzioni a mano (anche «cerca e sostituisci») che cambiano le parole dell'archivio. Poi `persone.riscrivi` rifà
testo, orari e sottotitoli dall'archivio corretto.

Una correzione tocca un paragrafo (da `inizio` a `fine`): le sue parole lasciano il posto a quelle nuove, con gli orari
divisi in proporzione alla lunghezza, dentro lo stesso tempo. Così il paragrafo resta dov'era, i sottotitoli restano
a tempo e chi parla resta chi parlava."""

from __future__ import annotations

import re

from calam import fiducia
from calam.segmenti import SENZA_SPAZI, Parola, Segmento, raggruppa, senza_spazi, separatore, unita_di

MARGINE = 1e-3


def _frasi(s: Segmento, unita: list[Parola]) -> tuple[tuple[int, float], ...]:
    """Le frasi del segmento con la loro quota di incerti (vedi `Segmento.frasi`). Se non si sanno (archivi delle prime
    versioni, testo cambiato dopo) è una sola, lunga come il segmento: vale la quota di tutto il pezzo d'audio."""
    lungo = sum(senza_spazi(p.testo) for p in unita)
    if s.frasi and s.frasi[-1][0] == lungo:
        return s.frasi
    return ((lungo, s.incerte or 0.0),)


def _spezza(testo: str, da: int, frasi: tuple[tuple[int, float], ...]) -> list[list]:
    """Il testo di un'unità, che comincia al carattere `da` del segmento, nei suoi pezzi [testo, incerto]. Una parola
    sta tutta nella frase in cui comincia; un segmento senza parole si divide alle fini di frase."""
    pezzi: list[list] = []
    qui = da
    for parola in re.findall(r"\s*\S+", testo):
        quota = next((q for fine, q in frasi if qui < fine), 0.0)
        dubbio = quota >= fiducia.SOGLIA_TRATTO
        if pezzi and pezzi[-1][1] == dubbio:
            pezzi[-1][0] += parola
        else:
            pezzi.append([parola, dubbio])
        qui += senza_spazi(parola)
    return pezzi


def _unita(segmenti: list[Segmento]) -> tuple[list[Parola], dict[int, list[list]]]:
    """Le unità dei paragrafi (vedi `segmenti.unita_di`), ognuna con i suoi pezzi [testo, incerto]."""
    unita: list[Parola] = []
    pezzi: dict[int, list[list]] = {}
    for s in segmenti:
        sue = unita_di(s)
        frasi, qui = _frasi(s, sue), 0
        for p in sue:
            unita.append(p)
            pezzi[id(p)] = _spezza(p.testo, qui, frasi)
            qui += senza_spazi(p.testo)
    return unita, pezzi


def paragrafi(segmenti: list[Segmento], lingua: str, etichetta=lambda persona: None) -> list[dict]:
    """I paragrafi del testo, ognuno con i suoi pezzi: [testo, incerto]. `etichetta(persona)` dà il nome da
    mostrare (None senza Chi parla). Gli stessi paragrafi dei file scritti (vedi `segmenti.blocchi`)."""
    sep = separatore(lingua)
    unita, spezzate = _unita(segmenti)
    risultato = []
    for gruppo in raggruppa(unita):
        pezzi: list[list] = []
        for p in gruppo:
            if pezzi:
                pezzi[-1][0] += sep
            for testo, dubbio in spezzate[id(p)]:
                if pezzi and pezzi[-1][1] == dubbio:
                    pezzi[-1][0] += testo
                else:
                    pezzi.append([testo, dubbio])
        risultato.append({"inizio": round(gruppo[0].inizio, 3), "fine": round(gruppo[-1].fine, 3),
                          "persona": gruppo[0].persona, "chi": etichetta(gruppo[0].persona), "pezzi": pezzi})
    return risultato


def tratti_incerti(paragrafi_: list[dict]) -> int:
    """Quanti tratti da riascoltare: pezzi incerti, contando una volta quelli di fila tra un paragrafo e l'altro."""
    tratti, prima = 0, False
    for par in paragrafi_:
        for _, dubbio in par["pezzi"]:
            if dubbio and not prima:
                tratti += 1
            prima = dubbio
    return tratti


def _parole_nuove(testo: str, inizio: float, fine: float, persona: int | None, lingua: str) -> list[Parola]:
    pezzi = list(testo.strip()) if lingua in SENZA_SPAZI else testo.split()
    pezzi = [p for p in pezzi if p.strip()]
    if not pezzi:
        return []
    pesi = [len(p) + 1 for p in pezzi]
    totale, durata = sum(pesi), max(fine - inizio, 0.0)
    parole, t = [], inizio
    for p, w in zip(pezzi, pesi):
        dt = durata * w / totale
        parole.append(Parola(round(t, 3), round(t + dt, 3), p, persona))
        t += dt
    return parole


def _parte(s: Segmento, da: int, fino: int, lingua: str) -> list[Segmento]:
    """Le parole di un segmento da `da` a `fino`, in un segmento loro, con la sicurezza delle loro frasi."""
    parole = s.parole[da:fino]
    if not parole:
        return []
    prima = sum(senza_spazi(p.testo) for p in s.parole[:da])
    lungo = sum(senza_spazi(p.testo) for p in parole)
    frasi, inizio = [], 0
    for fine, quota in _frasi(s, list(s.parole)):
        if fine > prima and inizio < prima + lungo:
            frasi.append((min(fine - prima, lungo), quota))
        inizio = fine
    return [Segmento(s.inizio if da == 0 else parole[0].inizio, s.fine if fino == len(s.parole) else parole[-1].fine,
                     separatore(lingua).join(p.testo for p in parole), parole, s.incerte,
                     tuple(frasi) if s.incerte is not None else ())]


def correggi(segmenti: list[Segmento], lingua: str, inizio: float, fine: float, testo: str) -> list[Segmento]:
    """Mette `testo` al posto delle parole del paragrafo da `inizio` a `fine` (in secondi). Testo vuoto: il
    paragrafo sparisce. ValueError se lì non c'è niente. Il testo nuovo non è più incerto; quello intorno, anche nello
    stesso segmento, resta com'era."""
    toccate: list[tuple[int, int]] = []   # (segmento, unità)
    for i, s in enumerate(segmenti):
        for j, p in enumerate(unita_di(s)):
            mezzo = (p.inizio + p.fine) / 2
            if inizio - MARGINE <= mezzo <= fine + MARGINE:
                toccate.append((i, j))
    if not toccate:
        raise ValueError("nessuna parola in questo tratto")
    i0, j0 = toccate[0]
    i1, j1 = toccate[-1]
    primo, ultimo = segmenti[i0], segmenti[i1]
    via = [unita_di(segmenti[i])[j] for i, j in toccate]
    if any(segmenti[i].parole for i in range(i0, i1 + 1)):
        parole = tuple(_parole_nuove(testo, via[0].inizio, via[-1].fine, via[0].persona, lingua))
        testo = separatore(lingua).join(p.testo for p in parole)
    else:   # senza parole con gli orari il paragrafo è fatto di segmenti interi, e resta così
        parole, testo = (), testo.strip()
    nuovo = [Segmento(via[0].inizio, via[-1].fine, testo, parole)] if testo else []
    return [*segmenti[:i0], *_parte(primo, 0, j0, lingua), *nuovo,
            *_parte(ultimo, j1 + 1, len(ultimo.parole), lingua), *segmenti[i1 + 1:]]


def correggi_tutti(segmenti: list[Segmento], lingua: str, modifiche: list) -> list[Segmento]:
    """Più correzioni insieme ([inizio, fine, testo] per paragrafo), per «Sostituisci tutti»."""
    for inizio, fine, testo in modifiche:
        segmenti = correggi(segmenti, lingua, float(inizio), float(fine), str(testo))
    return segmenti

