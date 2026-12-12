"""Il ponte tra la finestra (HTML e JavaScript) e il motore di Calam.

pywebview espone a JavaScript i metodi pubblici di `Ponte` come `window.pywebview.api.<nome>()`; ogni chiamata
restituisce una promessa. Quello che succede durante la trascrizione arriva alla pagina come eventi:
`calam.evento({tipo: ...})`. Tutto lo stato interno ha nomi con il trattino basso, così pywebview non lo espone.
"""

from __future__ import annotations

import json
import os
import subprocess
import threading
import time
from collections.abc import Callable
from itertools import count
from pathlib import Path

from calam import __version__, audio, catalogo, gestore, impostazioni, modelli, pc, scelta
from calam.coda import Coda, Opzioni, Stato, Voce

TEMI = ("chiaro", "scuro", "sistema")
MODALITA = ("facile", "esperto")
INTERVALLO_AVANZAMENTO = 0.4  # secondi tra due aggiornamenti della barra, per non intasare la pagina


def _dispositivo_di(p: pc.PC) -> str:
    return "cuda" if p.regge_cohere else "cpu"


class Ponte:
    def __init__(self, crea_coda: Callable[[str, str], Coda] | None = None,
                 durata: Callable[[Path], float] = audio.durata,
                 riconosci: Callable[[], pc.PC] | None = None):
        self._crea_coda = crea_coda
        self._durata = durata
        self._riconosci = riconosci or (lambda: pc.riconosci(modelli.cartella_calam()))
        self._finestra = None
        self._voci: dict[str, dict] = {}
        self._numeri = count(1)
        self._pc: pc.PC | None = None
        self._lavora = threading.Lock()
        self._ferma = threading.Event()
        self._ultimo = 0.0

    # --- collegamento con la finestra ----------------------------------------------------------------------------

    def _collega(self, finestra) -> None:
        self._finestra = finestra

    def _manda(self, evento: dict) -> None:
        if self._finestra is not None:
            self._finestra.evaluate_js(f"window.calam && calam.evento({json.dumps(evento, ensure_ascii=False)})")

    def _computer(self) -> pc.PC:
        if self._pc is None:
            self._pc = self._riconosci()
        return self._pc

    def _profilo(self, dispositivo: str) -> str:
        scelto = impostazioni.leggi().get("profilo")
        return scelto if scelto in scelta.PROFILI_NOMI else scelta.predefinito(dispositivo)

    # --- quello che chiede la pagina -----------------------------------------------------------------------------

    def stato_iniziale(self) -> dict:
        p = self._computer()
        dispositivo = _dispositivo_di(p)
        valori = impostazioni.leggi()
        return {
            "versione": __version__,
            "scheda": p.scheda.nome.replace("NVIDIA GeForce ", "") if p.scheda else None,
            "memoria_scheda_gb": round(p.scheda.memoria_mb / 1024) if p.scheda else None,
            "dispositivo": dispositivo,
            "profilo": self._profilo(dispositivo),
            "profili": list(scelta.PROFILI_NOMI),
            "tema": valori.get("tema") if valori.get("tema") in TEMI else "sistema",
            "modalita": valori.get("modalita") if valori.get("modalita") in MODALITA else "facile",
            "voci": list(self._voci.values()),
        }

    def imposta(self, chiave: str, valore: str) -> bool:
        validi = {"tema": TEMI, "modalita": MODALITA, "profilo": scelta.PROFILI_NOMI}
        if valore not in validi.get(chiave, ()):
            return False
        impostazioni.salva(**{chiave: valore})
        if chiave == "profilo":
            self._ristima()
        return True

    def scegli_file(self) -> list[dict]:
        import webview

        if self._finestra is None:
            return []
        tipi = "Audio e video (" + ";".join(f"*{e}" for e in sorted(audio.ESTENSIONI)) + ")"
        scelti = self._finestra.create_file_dialog(webview.FileDialog.OPEN, allow_multiple=True,
                                                   file_types=(tipi, "Tutti i file (*.*)"))
        return self.aggiungi(list(scelti or []))

    def aggiungi(self, percorsi: list[str]) -> list[dict]:
        """Aggiunge file o cartelle intere alla coda; restituisce le voci nuove."""
        presenti = {v["percorso"] for v in self._voci.values()}
        nuove = []
        for f in audio.raccogli([Path(p) for p in percorsi]):
            if str(f) in presenti or not f.is_file():
                continue
            voce = {"id": f"v{next(self._numeri)}", "nome": f.name, "percorso": str(f), "durata": 0.0,
                    "stima": None, "stato": "attesa", "lingua": None, "sicurezza": None, "motore": None,
                    "fatti": 0, "pezzi": 0, "uscite": [], "messaggio": "", "secondi": 0.0}
            try:
                voce["durata"] = self._durata(f)
            except audio.AudioIllegibile as e:
                voce.update(stato="errore", messaggio=str(e))
            self._voci[voce["id"]] = voce
            presenti.add(str(f))
            nuove.append(voce)
        self._ristima()
        return nuove

    def togli(self, id: str) -> bool:
        voce = self._voci.get(id)
        if voce is None or voce["stato"] in ("lingua", "corso"):
            return False
        del self._voci[id]
        return True

    def svuota_fatti(self) -> int:
        via = [i for i, v in self._voci.items() if v["stato"] in ("fatto", "errore", "saltato")]
        for i in via:
            del self._voci[i]
        return len(via)

    def modelli(self) -> list[dict]:
        righe = []
        for s in gestore.stato():
            m = s.modello
            righe.append({
                "nome": m.nome, "titolo": m.titolo, "uso": m.uso, "lingue": m.lingue, "qualita": m.qualita,
                "licenza": m.licenza, "mega": m.mega,
                "ora_gpu": round(3600 / m.gpu) if m.gpu else None, "ora_cpu": round(3600 / m.cpu) if m.cpu else None,
                "dove": "calam" if s.in_calam else "altrove" if s.altrove else "manca",
                "fonte": s.altrove[0].fonte if s.altrove and not s.in_calam else None,
            })
        return righe

    def testo(self, id: str) -> str:
        voce = self._voci.get(id)
        for u in (voce or {}).get("uscite", []):
            if u.endswith(".txt"):
                try:
                    return Path(u).read_text(encoding="utf-8")
                except OSError:
                    return ""
        return ""

    def apri(self, percorso: str) -> bool:
        if not Path(percorso).exists():
            return False
        os.startfile(percorso)  # noqa: S606 (apre il testo con il programma di Windows)
        return True

    def mostra_nella_cartella(self, percorso: str) -> bool:
        if not Path(percorso).exists():
            return False
        subprocess.Popen(["explorer", "/select,", str(Path(percorso))])
        return True

    def trascrivi(self) -> bool:
        """Parte con i file in attesa, in un filo a parte; restituisce False se sta già lavorando.
        I file aggiunti mentre lavora entrano nel giro successivo, senza ripremere Trascrivi."""
        da_fare = [v for v in self._voci.values() if v["stato"] == "attesa"]
        if not da_fare or not self._lavora.acquire(blocking=False):
            return False
        self._ferma.clear()
        threading.Thread(target=self._lavoro, args=(da_fare,), daemon=True, name="calam-coda").start()
        return True

    def ferma(self) -> bool:
        """Ferma la coda alla fine del file in corso; quelli non iniziati restano in attesa."""
        if not self._lavora.locked():
            return False
        self._ferma.set()
        return True

    # --- il lavoro -----------------------------------------------------------------------------------------------

    def _ristima(self) -> None:
        dispositivo = _dispositivo_di(self._computer())
        primo = scelta.PROFILI[(dispositivo, self._profilo(dispositivo))][0]
        for v in self._voci.values():
            if v["stato"] == "attesa":
                v["stima"] = scelta.stima_secondi(v["durata"], v["motore"] or primo, dispositivo)

    def _lavoro(self, voci: list[dict]) -> None:
        giro = voci
        try:
            if self._crea_coda is None:
                from calam import cli

                dispositivo = cli._dispositivo(False)
                coda = cli.crea_coda(dispositivo, self._profilo(dispositivo))
            else:
                dispositivo = _dispositivo_di(self._computer())
                coda = self._crea_coda(dispositivo, self._profilo(dispositivo))
            while giro and not self._ferma.is_set():
                per_percorso = {v["percorso"]: v for v in giro}
                for v in giro:
                    v["stato"] = "lingua"
                self._manda({"tipo": "via", "ids": [v["id"] for v in giro]})
                coda.esegui([Path(v["percorso"]) for v in giro], Opzioni(),
                            _Racconta(self, per_percorso, dispositivo), ferma=self._ferma.is_set)
                for v in giro:  # fermata: i file non iniziati tornano in attesa
                    if v["stato"] in ("lingua", "attesa"):
                        v["stato"] = "attesa"
                        self._manda({"tipo": "voce", "voce": v})
                giro = [v for v in self._voci.values() if v["stato"] == "attesa" and v not in giro]
        except Exception as e:  # un modello che manca o un errore di caricamento: lo dice alla pagina
            for v in giro:
                if v["stato"] in ("attesa", "lingua", "corso"):
                    v.update(stato="errore", messaggio=str(e).splitlines()[0][:300] if str(e) else type(e).__name__)
                    self._manda({"tipo": "voce", "voce": v})
        finally:
            self._ferma.clear()
            self._lavora.release()
            self._manda({"tipo": "finito"})


class _Racconta:
    """L'ascoltatore della coda: aggiorna le voci e le manda alla pagina."""

    def __init__(self, ponte: Ponte, voci: dict[str, dict], dispositivo: str):
        self.ponte, self.voci, self.dispositivo = ponte, voci, dispositivo

    def _voce(self, v: Voce) -> dict:
        return self.voci[str(v.file)]

    def _manda(self, voce: dict) -> None:
        self.ponte._manda({"tipo": "voce", "voce": voce})

    def lingua_trovata(self, v: Voce) -> None:
        d = self._voce(v)
        d.update(lingua=v.lingua.codice, sicurezza=round(v.lingua.sicurezza, 2), durata=v.durata, stato="attesa")
        self._manda(d)

    def conferma_lingua(self, v: Voce) -> str | None:
        return v.lingua.codice if v.lingua else None  # per ora tiene la lingua più probabile

    def inizio(self, v: Voce, indice: int, totale: int) -> None:
        d = self._voce(v)
        d.update(stato="corso", motore=v.motore, fatti=0, pezzi=0,
                 stima=scelta.stima_secondi(v.durata, v.motore, self.dispositivo) if v.motore else None)
        d["titolo_motore"] = catalogo.per_nome(v.motore).titolo if v.motore in catalogo.NOMI else v.motore
        d["partito"] = time.time()
        self._manda(d)

    def avanzamento(self, v: Voce, fatti: int, pezzi: int) -> None:
        adesso = time.monotonic()
        if fatti != pezzi and adesso - self.ponte._ultimo < INTERVALLO_AVANZAMENTO:
            return
        self.ponte._ultimo = adesso
        d = self._voce(v)
        d.update(fatti=fatti, pezzi=pezzi)
        self.ponte._manda({"tipo": "avanzamento", "id": d["id"], "fatti": fatti, "pezzi": pezzi})

    def fine(self, v: Voce) -> None:
        d = self._voce(v)
        stati = {Stato.FATTO: "fatto", Stato.ERRORE: "errore", Stato.SALTATO: "saltato"}
        d.update(stato=stati[v.stato], messaggio=v.messaggio, uscite=[str(u) for u in v.uscite],
                 secondi=round(v.secondi, 1), motore=v.motore)
        self._manda(d)
