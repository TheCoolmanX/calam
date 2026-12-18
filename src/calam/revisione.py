"""Rivedere una trascrizione fatta, nel pannello Testo: i paragrafi con i tratti in cui il modello era poco sicuro, e
le correzioni a mano (anche «cerca e sostituisci») che cambiano le parole dell'archivio. Poi `persone.riscrivi` rifà
testo, orari e sottotitoli dall'archivio corretto.

Una correzione tocca un paragrafo (da `inizio` a `fine`): le sue parole lasciano il posto a quelle nuove, con gli orari
divisi in proporzione alla lunghezza, dentro lo stesso tempo. Così il paragrafo resta dov'era, i sottotitoli restano
a tempo e chi parla resta chi parlava."""

from __future__ import annotations

from calam import fiducia
from calam.segmenti import SENZA_SPAZI, Parola, Segmento, raggruppa, separatore

MARGINE = 1e-3


def incerto(s: Segmento) -> bool:
    """Un pezzo d'audio da riascoltare: come i tratti dell'avviso (vedi `fiducia`)."""
    return s.incerte is not None and s.incerte >= fiducia.SOGLIA_TRATTO


def _unita(segmenti: list[Segmento]) -> tuple[list[Parola], dict[int, bool]]:
    """Le unità dei paragrafi (parole, o segmenti interi senza parole), con chi è incerta."""
    unita: list[Parola] = []
    incerte: dict[int, bool] = {}
    for s in segmenti:
        dubbio = incerto(s)
        pezzi = list(s.parole) if s.parole else ([Parola(s.inizio, s.fine, s.testo.strip())] if s.testo.strip() else [])
        for p in pezzi:
            unita.append(p)
            incerte[id(p)] = dubbio
    return unita, incerte


def paragrafi(segmenti: list[Segmento], lingua: str, etichetta=lambda persona: None) -> list[dict]:
    """I paragrafi del testo, ognuno con i suoi pezzi: [testo, incerto]. `etichetta(persona)` dà il nome da
    mostrare (None senza Chi parla). Gli stessi paragrafi dei file scritti (vedi `segmenti.blocchi`)."""
    sep = separatore(lingua)
    unita, incerte = _unita(segmenti)
    risultato = []
    for gruppo in raggruppa(unita):
        pezzi: list[list] = []
        for p in gruppo:
            dubbio = incerte[id(p)]
            if pezzi and pezzi[-1][1] == dubbio:
                pezzi[-1][0] += sep + p.testo
            elif pezzi:
                pezzi[-1][0] += sep
                pezzi.append([p.testo, dubbio])
            else:
                pezzi.append([p.testo, dubbio])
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


def correggi(segmenti: list[Segmento], lingua: str, inizio: float, fine: float, testo: str) -> list[Segmento]:
    """Mette `testo` al posto delle parole del paragrafo da `inizio` a `fine` (in secondi). Testo vuoto: il
    paragrafo sparisce. ValueError se lì non c'è niente."""
    toccate: list[tuple[int, int]] = []   # (segmento, unità)
    for i, s in enumerate(segmenti):
        pezzi = s.parole if s.parole else ((Parola(s.inizio, s.fine, s.testo),) if s.testo.strip() else ())
        for j, p in enumerate(pezzi):
            mezzo = (p.inizio + p.fine) / 2
            if inizio - MARGINE <= mezzo <= fine + MARGINE:
                toccate.append((i, j))
    if not toccate:
        raise ValueError("nessuna parola in questo tratto")
    i0, j0 = toccate[0]
    i1, j1 = toccate[-1]
    sep = separatore(lingua)
    primo, ultimo = segmenti[i0], segmenti[i1]
    con_parole = any(segmenti[i].parole for i in range(i0, i1 + 1))
    if con_parole:
        vecchie = [p for i in range(i0, i1 + 1) for p in segmenti[i].parole]
        tutte = [(i, j) for i in range(i0, i1 + 1) for j in range(len(segmenti[i].parole))]
        dentro = set(toccate)
        prima = [vecchie[k] for k, ij in enumerate(tutte) if ij < (i0, j0)]
        dopo = [vecchie[k] for k, ij in enumerate(tutte) if ij > (i1, j1)]
        via = [vecchie[k] for k, ij in enumerate(tutte) if ij in dentro]
        nuove = _parole_nuove(testo, via[0].inizio, via[-1].fine, via[0].persona, lingua)
        parole = prima + nuove + dopo
        nuovo = None if not parole else Segmento(
            min(primo.inizio, parole[0].inizio), max(ultimo.fine, parole[-1].fine),
            sep.join(p.testo for p in parole), tuple(parole), None)
    else:   # segmenti senza parole: il paragrafo è fatto di segmenti interi
        testo = testo.strip()
        nuovo = Segmento(primo.inizio, ultimo.fine, testo, (), None) if testo else None
    return segmenti[:i0] + ([nuovo] if nuovo else []) + segmenti[i1 + 1:]


def correggi_tutti(segmenti: list[Segmento], lingua: str, modifiche: list) -> list[Segmento]:
    """Più correzioni insieme ([inizio, fine, testo] per paragrafo), per «Sostituisci tutti»."""
    for inizio, fine, testo in modifiche:
        segmenti = correggi(segmenti, lingua, float(inizio), float(fine), str(testo))
    return segmenti

