"""La telemetria delle versioni 0.x: le annotazioni del rapporto di prova, mandate da sole a chi sviluppa Calam.

Parte solo se chi usa Calam la accende (Impostazioni, gruppo Prova): di base è spenta. Manda le stesse righe che
`prova.annota` scrive sul PC (tempi, velocità, modelli, errori; mai audio, testi o nomi di file), più il PC in breve
(Windows, processore, memoria, scheda video) e un numero a caso che distingue le installazioni senza dire di chi sono:
spegnendo la telemetria il numero si cancella, e se la si riaccende se ne fa uno nuovo.
Le righe aspettano in `~/.calam/telemetria.jsonl` e partono a gruppi, all'avvio e dopo ogni file; se la rete non c'è
restano lì per la volta dopo. Nella 1.0 sparisce, come il rapporto di prova. Il servizio che le riceve è in
`servizio/telemetria` (un Cloudflare Worker): tiene le righe senza l'indirizzo IP di chi le manda.
"""

from __future__ import annotations

import json
import os
import threading
import time
import urllib.request
import uuid
from collections.abc import Callable

from calam import __version__, impostazioni

INDIRIZZO = "https://calam-telemetria.gazlabs-main.workers.dev"  # il servizio (servizio/telemetria); vuoto: la scelta non compare
MASSIMO_ATTESA = 2000       # righe che aspettano di partire: oltre, si tengono le ultime
PER_VOLTA = 200             # righe per invio
PAUSA = 60.0                # secondi tra due invii fatti da soli
ATTESA_RETE = 10            # secondi prima di lasciar perdere un invio

_blocco = threading.Lock()
_ultimo_invio = 0.0
_pc: dict = {}


def indirizzo() -> str:
    return os.environ.get("CALAM_TELEMETRIA", INDIRIZZO).strip()


def disponibile() -> bool:
    """Se la scelta c'è: solo nelle versioni 0.x e solo quando il servizio è in linea."""
    return __version__.startswith("0.") and bool(indirizzo())


def accesa() -> bool:
    return disponibile() and impostazioni.leggi().get("telemetria") is True


def accendi(si: bool) -> None:
    """Accende o spegne. Spegnendo si cancellano il numero dell'installazione e le righe non ancora partite."""
    if si:
        impostazioni.salva(telemetria=True, installazione=impostazioni.leggi().get("installazione") or uuid.uuid4().hex)
    else:
        impostazioni.salva(telemetria=False, installazione=None)
        with _blocco:
            _file().unlink(missing_ok=True)


def pc(**dati) -> None:
    """Il PC in breve, quando la finestra l'ha riconosciuto: va con ogni invio."""
    _pc.update(dati)


def _file():
    return impostazioni.cartella_utente() / "telemetria.jsonl"


def metti(riga: dict) -> None:
    """Mette in attesa una riga (già pulita da `prova.annota`). Non fa mai fallire chi la chiama."""
    if not accesa():
        return
    try:
        with _blocco:
            file = _file()
            file.parent.mkdir(parents=True, exist_ok=True)
            with file.open("a", encoding="utf-8") as f:
                f.write(json.dumps(riga, ensure_ascii=False) + "\n")
            if file.stat().st_size > MASSIMO_ATTESA * 400:
                righe = file.read_text(encoding="utf-8").splitlines()[-MASSIMO_ATTESA:]
                file.write_text("\n".join(righe) + "\n", encoding="utf-8")
    except Exception:
        pass


def manda_presto() -> None:
    """Manda le righe in attesa in un filo a parte, se dall'ultimo invio è passato abbastanza."""
    global _ultimo_invio
    if not accesa() or time.monotonic() - _ultimo_invio < PAUSA:
        return
    _ultimo_invio = time.monotonic()
    threading.Thread(target=manda, name="calam-telemetria", daemon=True).start()


def pacco(eventi: list[dict]) -> dict:
    """Quello che parte: chi (un numero a caso), che versione, che PC, e le righe."""
    from calam import prova

    return {"installazione": impostazioni.leggi().get("installazione"), "versione": __version__,
            "pc": {"windows": prova._windows(), "processore": prova._processore(),
                   "processori": os.cpu_count(), **_pc},
            "eventi": eventi}


def manda(apri: Callable = urllib.request.urlopen) -> int:
    """Manda le righe in attesa, a gruppi. Restituisce quante ne sono partite; quelle che non partono restano.
    Mentre la rete lavora il file è libero: le righe nuove si accodano, e quelle non partite tornano davanti."""
    if not accesa():
        return 0
    with _blocco:
        try:
            righe = _file().read_text(encoding="utf-8").splitlines()
            _file().unlink()
        except OSError:
            return 0
    eventi = []
    for r in righe:
        try:
            eventi.append(json.loads(r))
        except ValueError:
            continue
    partite = 0
    try:
        while eventi:
            gruppo = eventi[:PER_VOLTA]
            richiesta = urllib.request.Request(
                indirizzo(), data=json.dumps(pacco(gruppo), ensure_ascii=False).encode("utf-8"), method="POST",
                headers={"Content-Type": "application/json", "User-Agent": f"Calam/{__version__}"})
            with apri(richiesta, timeout=ATTESA_RETE) as risposta:
                if not 200 <= risposta.status < 300:
                    break
            eventi = eventi[PER_VOLTA:]
            partite += len(gruppo)
    except Exception:
        pass  # niente rete o servizio giù: si riprova la volta dopo
    if eventi and accesa():  # spenta nel frattempo: le righe se ne vanno con lei
        with _blocco:
            try:
                nuove = _file().read_text(encoding="utf-8") if _file().exists() else ""
                vecchie = "".join(json.dumps(e, ensure_ascii=False) + "\n" for e in eventi)
                _file().write_text(vecchie + nuove, encoding="utf-8")
            except OSError:
                pass
    return partite
