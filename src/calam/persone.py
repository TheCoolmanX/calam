"""Chi parla: mette insieme le parole del trascrittore e i tratti di parlato di ogni persona (vedi `sortformer`).

Ogni parola prende la persona che parla a metà della parola. Un pezzetto di una o due parole attribuito a un'altra
persona in mezzo a uno stesso discorso è quasi sempre un errore di confine, e torna a chi parlava. Le persone si
numerano nell'ordine in cui parlano la prima volta: «Persona 1» è chi apre la registrazione.

Dopo, chi usa Calam può dare un nome alle persone e unirne due che sono la stessa (per esempio chi si è tolto le
cuffie a metà chiamata e il modello ha preso per una voce nuova): `Persone` ricorda nomi e unioni e li applica.
"""

from __future__ import annotations

import json
from bisect import bisect_right
from dataclasses import dataclass, field, replace
from datetime import datetime
from pathlib import Path

from calam.segmenti import Parola, Segmento, parole_stimate

Tratto = tuple[float, float, int]   # inizio, fine (secondi), persona

VICINO = 1.0   # una parola fuori da ogni tratto prende la persona del tratto più vicino, se è entro un secondo
CORTO = 2      # parole: un pezzetto così corto tra due tratti della stessa persona torna a lei…
CORTO_SECONDI = 1.0  # …se dura meno di così


def _chi(tratti: list[Tratto], inizi: list[float], t: float) -> int | None:
    i = bisect_right(inizi, t)
    # i tratti si possono sovrapporre (due persone insieme): vince il più corto che contiene t, il più preciso
    dentro = [x for x in tratti[max(0, i - 50):i] if x[0] <= t <= x[1]]
    if dentro:
        return min(dentro, key=lambda x: x[1] - x[0])[2]
    vicini = [tratti[j] for j in (i - 1, i) if 0 <= j < len(tratti)]
    if not vicini:
        return None
    migliore = min(vicini, key=lambda x: min(abs(x[0] - t), abs(x[1] - t)))
    return migliore[2] if min(abs(migliore[0] - t), abs(migliore[1] - t)) <= VICINO else None


def _liscia(persone: list[int | None], parole: list[Parola]) -> list[int | None]:
    """Toglie i pezzetti brevi in mezzo al discorso di un'altra persona e riempie i buchi con chi parlava prima."""
    fuori = [p for p in persone]
    n = len(fuori)
    i = 0
    while i < n:
        j = i
        while j + 1 < n and fuori[j + 1] == fuori[i]:
            j += 1
        prima = fuori[i - 1] if i > 0 else None
        dopo = fuori[j + 1] if j + 1 < n else None
        corto = j - i + 1 <= CORTO and parole[j].fine - parole[i].inizio < CORTO_SECONDI
        if prima is not None and prima == dopo and fuori[i] != prima and corto:
            for k in range(i, j + 1):
                fuori[k] = prima
        i = j + 1
    ultima = next((p for p in fuori if p is not None), None)
    for k, p in enumerate(fuori):   # le parole senza persona (silenzio tra i tratti): chi parlava prima
        if p is None:
            fuori[k] = ultima
        else:
            ultima = p
    return fuori


def assegna(segmenti: list[Segmento], tratti: list[Tratto], lingua: str = "") -> tuple[list[Segmento], int]:
    """I segmenti con la persona su ogni parola (le parole senza orario li ricevono stimati), e quante persone parlano.
    Senza tratti, i segmenti restano come sono."""
    tratti = sorted(tratti)
    if not tratti:
        return segmenti, 0
    inizi = [x[0] for x in tratti]
    per_segmento = [parole_stimate(s, lingua) for s in segmenti]
    tutte = [p for parole in per_segmento for p in parole]
    persone = _liscia([_chi(tratti, inizi, (p.inizio + p.fine) / 2) for p in tutte], tutte)
    ordine: dict[int, int] = {}
    for p in persone:
        if p is not None and p not in ordine:
            ordine[p] = len(ordine)
    k = 0
    nuovi = []
    for s, parole in zip(segmenti, per_segmento):
        con = tuple(replace(p, persona=ordine.get(persone[k + i])) for i, p in enumerate(parole))
        k += len(parole)
        nuovi.append(replace(s, parole=con))
    return nuovi, len(ordine)


@dataclass
class Persone:
    """Nomi, unioni e correzioni scelti da chi usa Calam. Le persone sono numerate come le ha numerate `assegna` (0, 1, …).

    Una correzione dice «da questo secondo a quest'altro parla questa persona»: vale per le parole che stanno in mezzo
    (a metà parola), e quelle fatte dopo vincono su quelle fatte prima."""
    nomi: dict[int, str] = field(default_factory=dict)
    uniti: dict[int, int] = field(default_factory=dict)   # persona → quella a cui è stata unita
    cambi: list[tuple[float, float, int]] = field(default_factory=list)  # (inizio, fine, persona), in ordine

    def vera(self, persona: int | None) -> int | None:
        visti = set()
        while persona in self.uniti and persona not in visti:
            visti.add(persona)
            persona = self.uniti[persona]
        return persona

    def etichetta(self, persona: int | None, parola: str = "Persona") -> str | None:
        """Il nome da scrivere davanti a quello che dice: quello scelto, o «Persona 1», «Persona 2»…"""
        if persona is None:
            return None
        vera = self.vera(persona)
        return (self.nomi.get(vera) or "").strip() or f"{parola} {vera + 1}"

    def corretti(self, segmenti: list[Segmento]) -> list[Segmento]:
        """I segmenti con le correzioni fatte a mano (ma senza le unioni)."""
        if not self.cambi:
            return segmenti

        def chi(p: Parola) -> int | None:
            if p.persona is None:
                return None
            mezzo, persona = (p.inizio + p.fine) / 2, p.persona
            for inizio, fine, scelta in self.cambi:
                if inizio - 1e-3 <= mezzo <= fine + 1e-3:
                    persona = scelta
            return persona
        return [replace(s, parole=tuple(replace(p, persona=chi(p)) for p in s.parole)) for s in segmenti]

    def applica(self, segmenti: list[Segmento]) -> list[Segmento]:
        """I segmenti con le correzioni a mano e con le persone unite al posto di quelle tolte."""
        segmenti = self.corretti(segmenti)
        if not self.uniti:
            return segmenti
        return [replace(s, parole=tuple(replace(p, persona=self.vera(p.persona)) for p in s.parole)) for s in segmenti]

    @classmethod
    def da_dict(cls, d: dict | None) -> Persone:
        d = d or {}
        nomi = {int(k): str(v)[:60] for k, v in (d.get("nomi") or {}).items() if str(k).lstrip("-").isdigit()}
        uniti = {int(k): int(v) for k, v in (d.get("uniti") or {}).items()
                 if str(k).lstrip("-").isdigit() and str(v).lstrip("-").isdigit() and int(k) != int(v)}
        cambi = []
        for c in d.get("cambi") or []:
            try:
                inizio, fine, persona = float(c[0]), float(c[1]), int(c[2])
            except (TypeError, ValueError, IndexError):
                continue
            if fine >= inizio and persona >= 0:
                cambi.append((inizio, fine, persona))
        return cls(nomi, uniti, cambi)

    def a_dict(self) -> dict:
        return {"nomi": {str(k): v for k, v in self.nomi.items()}, "uniti": {str(k): v for k, v in self.uniti.items()},
                "cambi": [list(c) for c in self.cambi]}


def paragrafi(segmenti: list[Segmento], lingua: str, scelte: Persone) -> list[dict]:
    """I paragrafi come li scrive il testo, ognuno con chi lo dice (dopo correzioni e unioni): per correggerli a mano."""
    from calam.segmenti import blocchi
    return [{"inizio": round(b.inizio, 3), "fine": round(b.fine, 3), "persona": b.persona, "testo": b.testo}
            for b in blocchi(scelte.applica(segmenti), lingua)]


def riassunto(segmenti: list[Segmento], prima: list[Segmento] | None = None) -> list[dict]:
    """Per ogni persona: quanto parla e la prima frase un po' lunga che dice, per riconoscerla. Con `prima` (i segmenti
    prima delle correzioni a mano) ci sono anche le persone a cui le correzioni hanno tolto tutto, a zero secondi."""
    durate: dict[int, float] = {}
    esempi: dict[int, tuple[float, str]] = {}
    corrente: list[Parola] = []

    def chiudi() -> None:
        if corrente:
            chi = corrente[0].persona
            testo = " ".join(p.testo for p in corrente)
            if chi is not None and chi not in esempi and len(testo.split()) >= 6:
                esempi[chi] = (corrente[0].inizio, testo if len(testo) <= 140 else testo[:137].rsplit(" ", 1)[0] + "…")
            corrente.clear()

    for s in segmenti:
        for p in s.parole:
            if p.persona is not None:
                durate[p.persona] = durate.get(p.persona, 0.0) + max(p.fine - p.inizio, 0.0)
            if corrente and p.persona != corrente[-1].persona:
                chiudi()
            corrente.append(p)
    chiudi()
    for s in prima or []:
        for p in s.parole:
            if p.persona is not None:
                durate.setdefault(p.persona, 0.0)
    return [{"persona": k, "secondi": round(durate[k], 1),
             "inizio": esempi.get(k, (None, ""))[0], "esempio": esempi.get(k, (None, ""))[1]}
            for k in sorted(durate)]


# --- archivio: le parole con orari, persone e sicurezza, per riscrivere i file quando cambiano nomi, unioni o testo --

def salva_archivio(percorso: Path, segmenti: list[Segmento], lingua: str, intestazione: dict | None,
                   segni: uscite.Segni | None = None) -> Path:
    """Le parole con orario e persona (e quanto il modello era sicuro, per segmento), in JSON compatto, accanto alle
    impostazioni di Calam (non accanto all'audio). `segni`: i tratti da ricontrollare, se il testo li segna."""
    dati = {"versione": 2, "lingua": lingua, "intestazione": intestazione,
            "segmenti": [[s.inizio, s.fine, s.testo, [[p.inizio, p.fine, p.testo, p.persona] for p in s.parole],
                          s.incerte, [list(f) for f in s.frasi]] for s in segmenti]}
    if segni is not None:
        dati["segni"] = {"tratti": [list(t) for t in segni.tratti], "lingua": segni.lingua}
    percorso.parent.mkdir(parents=True, exist_ok=True)
    temporaneo = percorso.with_name(percorso.name + ".parziale")
    temporaneo.write_text(json.dumps(dati, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    temporaneo.replace(percorso)
    return percorso


def leggi_archivio(percorso: Path) -> tuple[list[Segmento], str, dict | None]:
    dati = json.loads(percorso.read_text(encoding="utf-8"))
    segmenti = []
    for a, b, t, parole, *resto in dati["segmenti"]:   # versione 1: senza le parole incerte; le prime 2: senza le frasi
        incerte, frasi = (resto + [None, None])[:2]
        segmenti.append(Segmento(a, b, t, tuple(Parola(x, y, z, p) for x, y, z, p in parole), incerte,
                                 tuple((int(fine), float(quota)) for fine, quota in frasi or ())))
    return segmenti, dati.get("lingua") or "", dati.get("intestazione")


def leggi_segni(percorso: Path) -> uscite.Segni | None:
    """I tratti che il testo di questo archivio segna; None se non li segna."""
    from calam import uscite

    dati = json.loads(percorso.read_text(encoding="utf-8")).get("segni")
    return uscite.Segni(tuple((float(a), float(b)) for a, b in dati["tratti"]), dati["lingua"]) if dati else None


def formato_di(percorso: Path) -> str:
    """Quale formato di Calam è un file che Calam ha scritto, dal nome: `… - orari.txt`, `….srt`, `….txt`."""
    if percorso.suffix.lower() == ".srt":
        return "srt"
    return "orari" if " - orari" in percorso.stem else "txt"


def riscrivi(archivio: Path, file: list[Path], scelte: Persone, parola: str = "Persona") -> list[Path]:
    """Riscrive i file di una trascrizione con i nomi e le unioni scelti: tutti, o nessuno (`uscite.FileOccupato` se uno
    è aperto in un altro programma). Restituisce quelli riscritti."""
    from calam import uscite

    segmenti, lingua, intestazione = leggi_archivio(archivio)
    segni = leggi_segni(archivio)
    segmenti = scelte.applica(segmenti)
    testa = None
    if intestazione:
        testa = uscite.Intestazione(intestazione["modello"], intestazione.get("lingua"),
                                    datetime.fromisoformat(intestazione["quando"]), intestazione["file"])
    uscite.scrivi_tutti([(f, uscite.FORMATI[formato_di(f)].scrivi_testo(segmenti, lingua, testa,
                                                                         lambda p: scelte.etichetta(p, parola), segni))
                         for f in file])
    return list(file)
