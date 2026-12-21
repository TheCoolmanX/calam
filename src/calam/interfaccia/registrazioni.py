"""La schermata Registrazioni, dal lato di Python: avviare e fermare, l'elenco che si ricorda, il recupero.

È un pezzo del ponte in un file suo: `Ponte` eredita da `Registrazioni`, così la pagina chiama questi metodi come gli
altri. Usa del ponte la coda (`_voci`, `_blocco`, `aggiungi`, `riprova`, `trascrivi`), le impostazioni (`_valori`) e
gli eventi (`_manda`). Come si registra davvero sta in `calam.registra`.

Una registrazione non è una seconda coda. Qui se ne tiene la riga, con lo stato che non dipende dalla coda:
  registra, pausa    si sta registrando;
  salvo              si sta unendo in un file solo;
  da_salvare         l'unione non è riuscita (disco pieno): le parti sono sul disco e si riprova;
  da_trascrivere, fatto, manca.
Finché il file è in coda la pagina mostra lo stato della sua riga lì (attesa, corso, errore…), che ha già.
"""

from __future__ import annotations

import contextlib
import json
import threading
import time
from collections.abc import Callable
from datetime import datetime
from pathlib import Path

import numpy as np

from calam import audio, impostazioni, prova, registra, sveglio
from calam.interfaccia.comuni import prima_riga, togli_archivio

INTERVALLO = 0.08     # secondi tra due livelli mandati alla pagina mentre si registra (l'onda che scorre)
# della riga che esce dalla coda si tiene quanto basta per riaprirne il testo (vedi _lascia_voce)
TENUTI_DELLA_VOCE = ("durata", "lingua", "motore", "titolo_motore", "uscite", "secondi", "incerte", "tratti",
                     "avviso", "persone", "archivio", "scelte_persone", "avviso_persone", "mancano")
ERRORI = (registra.ErroreRegistrazione, audio.AudioIllegibile, OSError)


def _errore(e: BaseException) -> dict:
    """Per la pagina: il codice, che si dice nella lingua dell'app, e il messaggio se il codice non c'è."""
    codice = "ffmpeg" if isinstance(e, audio.AudioIllegibile) else getattr(e, "codice", None)
    return {"errore": prima_riga(e), "codice": codice}


class Registrazioni:
    def _prepara_registrazioni(self, apri_fonte: Callable[[str, str | None], object]) -> None:
        self._apri_fonte = apri_fonte
        self._registrazione: registra.Registrazione | None = None   # quella in corso
        self._registrazione_id: str | None = None
        self._avvio = False                  # una registrazione sta partendo (aprire il microfono prende un po')
        self._salvo = False                  # quella appena fermata si sta unendo in un file
        self._anteprima: threading.Event | None = None   # il livello del microfono prima di registrare
        self._registrazioni: list[dict] = []   # quelle fatte con Calam, la più nuova prima
        self._carica_registrazioni()

    def _sto_registrando(self) -> bool:
        return self._avvio or self._salvo or self._registrazione is not None

    # --- l'elenco, che si ricorda ----------------------------------------------------------------------------------

    def _cartella_registrazioni(self) -> Path:
        scelta = self._valori()["cartella_registrazioni"]
        return Path(scelta) if scelta else registra.cartella_predefinita()

    def _file_registrazioni(self) -> Path:
        return impostazioni.cartella_utente() / "registrazioni.json"

    def _carica_registrazioni(self) -> None:
        try:
            dati = json.loads(self._file_registrazioni().read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return
        righe = dati.get("registrazioni") if isinstance(dati, dict) else None
        if isinstance(righe, list):
            self._registrazioni = [r for r in righe if isinstance(r, dict) and r.get("id") and r.get("file")]

    def _salva_registrazioni(self) -> None:
        file = self._file_registrazioni()
        try:
            file.parent.mkdir(parents=True, exist_ok=True)
            temporaneo = file.with_suffix(".tmp")
            temporaneo.write_text(json.dumps({"versione": 1, "registrazioni": self._registrazioni},
                                             ensure_ascii=False, indent=1), encoding="utf-8")
            temporaneo.replace(file)
        except OSError:
            pass   # l'elenco funziona lo stesso, solo non verrà ricordato

    def _riga_registrazione(self, id: str | None) -> dict | None:
        return next((r for r in self._registrazioni if r["id"] == id), None)

    def _lascia_voce(self, voce: dict) -> bool:
        """Una riga esce dalla coda. Di una registrazione trascritta si tiene quanto serve per riaprirne il testo
        (anche le parole: correggere e riascoltare); le altre righe lasciano andare le loro parole. True se era una
        registrazione: il suo stato è cambiato e la pagina va avvisata."""
        riga = next((r for r in self._registrazioni if r["file"] == voce["percorso"]), None)
        if riga is not None and voce["stato"] == "fatto":
            riga["voce"] = {k: voce.get(k) for k in TENUTI_DELLA_VOCE}
            self._salva_registrazioni()
        else:
            togli_archivio(voce)
        return riga is not None

    def _stato_registrazione(self, riga: dict) -> str:
        if riga["id"] == self._registrazione_id and self._registrazione is not None:
            return "pausa" if self._registrazione.in_pausa else "registra"
        if riga.get("in_corso"):
            return "da_salvare" if riga.get("non_salvata") else "salvo"
        if not Path(riga["file"]).is_file():
            return "manca"
        return "fatto" if riga.get("voce") else "da_trascrivere"

    def registrazioni(self) -> dict:
        """Le registrazioni fatte con Calam, la più nuova prima, ognuna con il suo stato fuori dalla coda."""
        with self._blocco:
            righe = [{**{k: r.get(k) for k in ("id", "nome", "file", "inizio", "secondi", "fonte", "recuperata")},
                      "stato": self._stato_registrazione(r)} for r in self._registrazioni]
            if self._registrazione is not None:
                for r in righe:
                    if r["id"] == self._registrazione_id:
                        r["secondi"] = round(self._registrazione.secondi, 1)
        cartella = self._cartella_registrazioni()
        with contextlib.suppress(OSError):
            cartella.mkdir(parents=True, exist_ok=True)   # «Apri la cartella» la trova anche prima della prima volta
        return {"registrazioni": righe, "cartella": str(cartella), "salvo": self._salvo}

    def _manda_registrazioni(self) -> None:
        self._manda({"tipo": "registrazioni", **self.registrazioni()})

    # --- il microfono prima di registrare --------------------------------------------------------------------------

    def microfoni(self) -> dict:
        return {"microfoni": registra.microfoni(), "scelto": self._valori()["microfono"]}

    def anteprima_microfono(self, si: bool) -> bool:
        """Prima di registrare: il livello del microfono scelto, per vedere che sente. Solo quando lo si chiede: il
        microfono non si accende da solo. Si spegne lasciando la schermata o quando si comincia a registrare."""
        if self._anteprima is not None:
            self._anteprima.set()
            self._anteprima = None
        if not si or self._sto_registrando():
            return True
        fermo = threading.Event()
        self._anteprima = fermo
        microfono = self._valori()["microfono"]

        def filo() -> None:
            try:
                with self._apri_fonte("microfono", microfono) as fonte:
                    while not fermo.is_set():
                        dati = np.asarray(fonte.record(numframes=registra.BLOCCO // 2), dtype=np.float32)
                        self._manda({"tipo": "livello_microfono", "livello": round(registra.livello(dati), 3)})
            except Exception:
                self._manda({"tipo": "livello_microfono", "livello": None})   # il microfono non si apre

        threading.Thread(target=filo, daemon=True, name="calam-anteprima").start()
        return True

    # --- registrare ------------------------------------------------------------------------------------------------

    def avvia_registrazione(self, fonte: str | None = None) -> dict:
        """Comincia a registrare nella cartella delle registrazioni (vedi registra.py)."""
        if fonte is not None and fonte not in registra.FONTI:
            return {"ok": False, "codice": "fonte"}
        with self._blocco:   # il posto si prende subito: aprire il microfono dura un secondo, e un doppio clic ci sta
            if self._sto_registrando():
                return {"ok": False, "codice": "gia"}
            if self._aggiorno:   # Calam sta per chiudersi e riaprirsi
                return {"ok": False, "codice": "aggiorno"}
            self._avvio = True
        try:
            if fonte is not None:
                impostazioni.salva(fonte_registrazione=fonte)
            valori = self._valori()
            self.anteprima_microfono(False)
            cartella = self._cartella_registrazioni()
            quando = datetime.now()
            cartella.mkdir(parents=True, exist_ok=True)
            file = registra.file_libero(cartella, registra.nome_per(quando, self._lingua_app()))
            reg = registra.Registrazione(file, valori["fonte_registrazione"], valori["microfono"], self._apri_fonte)
            reg.avvia()
            riga = {"id": f"r{int(quando.timestamp() * 1000)}", "nome": file.stem, "file": str(file),
                    "inizio": quando.isoformat(timespec="seconds"), "secondi": 0.0, "fonte": reg.fonte,
                    "in_corso": True}
            with self._blocco:
                self._registrazione, self._registrazione_id = reg, riga["id"]
                self._registrazioni.insert(0, riga)
                self._salva_registrazioni()
        except ERRORI as e:
            esito = _errore(e)
            return {"ok": False, "codice": esito["codice"] or "errore", "messaggio": esito["errore"]}
        finally:
            self._avvio = False
        prova.annota("registrazione", fonte=reg.fonte)
        threading.Thread(target=self._racconta_registrazione, args=(reg,), daemon=True, name="calam-registra").start()
        self._manda_registrazioni()
        return {"ok": True, "id": riga["id"]}

    def _racconta_registrazione(self, reg: registra.Registrazione) -> None:
        """Mentre si registra: tempo e livelli alla pagina, qualche volta al secondo. Se il microfono si stacca, la
        registrazione si ferma e si salva quello che c'è."""
        with sveglio.sveglio():
            while self._registrazione is reg:
                self._manda({"tipo": "registra", "stato": "pausa" if reg.in_pausa else "registra",
                             "secondi": round(reg.secondi, 2), "livelli": reg.livelli})
                if reg.errore is not None:
                    self._ferma_registrazione(reg.errore)
                    return
                time.sleep(INTERVALLO)

    def pausa_registrazione(self, si: bool) -> bool:
        reg = self._registrazione
        if reg is None:
            return False
        reg.pausa(bool(si))
        self._manda_registrazioni()
        return True

    def ferma_registrazione(self) -> dict:
        """Smette di registrare: il file si unisce, entra in coda e si trascrive da solo."""
        return self._ferma_registrazione(None)

    def _ferma_registrazione(self, errore: BaseException | None) -> dict:
        with self._blocco:
            reg, id_ = self._registrazione, self._registrazione_id
            if reg is None:
                return {"ok": False, "codice": "nessuna"}
            self._registrazione = self._registrazione_id = None
            self._salvo = True
        self._manda({"tipo": "registra", "stato": "salvo", "secondi": round(reg.secondi, 2)})

        def filo() -> None:
            file, esito = None, _errore(errore) if errore is not None else {}
            try:
                file = reg.ferma()
            except ERRORI as e:
                esito = _errore(e)
            with self._blocco:
                riga = self._riga_registrazione(id_)
                if riga is not None:
                    riga["secondi"] = round(reg.secondi, 1)
                    self._segna_salvata(riga, file is not None, esito.get("codice"))
                self._salvo = False
                self._salva_registrazioni()
            nuove = self.aggiungi([str(file)]) if file is not None else []
            if nuove:
                self._manda({"tipo": "aggiunte", "voci": nuove, "resta": True})   # la pagina resta sulle registrazioni
                self.trascrivi()
            self._manda({"tipo": "registra", "stato": "fermo", "salvata": file is not None, "id": id_, **esito})
            self._manda_registrazioni()

        threading.Thread(target=filo, daemon=True, name="calam-salva-registrazione").start()
        return {"ok": True, "id": id_}

    def _segna_salvata(self, riga: dict, salvata: bool, codice: str | None) -> None:
        """Com'è andata l'unione delle parti. Se non c'era niente da salvare la riga se ne va; se invece non è riuscita
        resta «in corso», così si riprova: dall'elenco, o da sola alla prossima apertura."""
        if salvata:
            riga["in_corso"] = False
            riga.pop("non_salvata", None)
        elif codice == "vuota":
            self._registrazioni.remove(riga)
        else:
            riga["non_salvata"] = True

    def _chiudi_registrazione(self) -> None:
        """La finestra si chiude: quella in corso si ferma e si salva (resta nell'elenco, da trascrivere). Se non ci
        riesce resta «in corso», e ci riprova l'apertura dopo."""
        if self._anteprima is not None:
            self._anteprima.set()
        reg = self._registrazione
        if reg is None:
            return
        salvata, codice = False, None
        try:
            reg.ferma()
            salvata = True
        except Exception as e:
            codice = getattr(e, "codice", None)
        with self._blocco:
            riga = self._riga_registrazione(self._registrazione_id)
            if riga is not None:
                riga["secondi"] = round(reg.secondi, 1)
                self._segna_salvata(riga, salvata, codice)
            self._salva_registrazioni()

    # --- riprendere quelle rimaste a metà --------------------------------------------------------------------------

    def _recupera_all_avvio(self) -> None:
        """Calam chiuso mentre registrava, o un'unione non riuscita: si rimettono insieme le parti."""
        with self._blocco:
            rimaste = [r for r in self._registrazioni if r.get("in_corso") and r["id"] != self._registrazione_id]
        if rimaste:
            threading.Thread(target=self._recupera_registrazioni, args=(rimaste,), daemon=True).start()

    def _recupera_registrazioni(self, righe: list[dict]) -> None:
        for riga in righe:
            file = Path(riga["file"])
            with self._blocco:
                riga.pop("non_salvata", None)   # intanto si vede «Salvo…»
            self._manda_registrazioni()
            codice = None
            try:
                if not file.parent.is_dir():   # il disco esterno staccato: non è una registrazione vuota
                    raise registra.ErroreRegistrazione(f"La cartella non c'è: {file.parent}", "scrittura")
                registra.unisci(file.parent / registra.CARTELLA_PARTI / file.stem, file)
            except ERRORI as e:
                codice = _errore(e)["codice"] or "unione"
            salvata = codice is None or (codice == "vuota" and file.is_file())   # unita, ma non si era fatto in tempo a segnarlo
            secondi = riga.get("secondi") or 0.0
            if salvata:
                with contextlib.suppress(Exception):
                    secondi = self._durata(file)
            with self._blocco:
                if riga not in self._registrazioni:   # tolta dall'elenco nel frattempo
                    continue
                riga["secondi"] = round(secondi, 1)
                if salvata:
                    riga["recuperata"] = True
                self._segna_salvata(riga, salvata, codice)
                self._salva_registrazioni()
        self._manda_registrazioni()

    def riprova_registrazione(self, id: str) -> dict:
        """Una registrazione che non si era salvata: si rimettono insieme le parti che sono sul disco."""
        with self._blocco:
            riga = self._riga_registrazione(id)
            if riga is None or not riga.get("in_corso") or not riga.get("non_salvata"):
                return {"ok": False}
        threading.Thread(target=self._recupera_registrazioni, args=([riga],), daemon=True).start()
        return {"ok": True}

    # --- dall'elenco alla coda, e al testo -------------------------------------------------------------------------

    def trascrivi_registrazione(self, id: str) -> dict:
        """Una registrazione da trascrivere (recuperata, tolta dalla coda o annullata): va in coda e parte."""
        with self._blocco:
            riga = self._riga_registrazione(id)
            if riga is None or riga.get("in_corso") or not Path(riga["file"]).is_file():
                return {"ok": False}
            voce = next((v for v in self._voci.values() if v["percorso"] == riga["file"]), None)
        if voce is None:
            nuove = self.aggiungi([riga["file"]])
            if nuove:
                self._manda({"tipo": "aggiunte", "voci": nuove, "resta": True})   # la pagina resta sulle registrazioni
        else:   # è già in coda, annullata o non riuscita: `aggiungi` la salterebbe
            nuova = self.riprova(voce["id"])
            if nuova is not None:
                self._manda({"tipo": "voce", "voce": nuova})
        self.trascrivi()
        self._manda_registrazioni()
        return {"ok": True}

    def apri_registrazione(self, id: str) -> dict:
        """Il testo di una registrazione nel pannello Testo: se la riga non è più in coda ci torna, già trascritta,
        con le parole tenute da parte (si può ancora correggere e riascoltare)."""
        with self._blocco:
            riga = self._riga_registrazione(id)
            if riga is None:
                return {"ok": False}
            voce = next((v for v in self._voci.values() if v["percorso"] == riga["file"]), None)
            if voce is not None:
                return {"ok": True, "voce": voce["id"]}
            tenuti = riga.get("voce")
            if not tenuti or not Path(riga["file"]).is_file():
                return {"ok": False}
            voce = self._voce_nuova(Path(riga["file"]))
            voce.update({k: tenuti.get(k, voce.get(k)) for k in TENUTI_DELLA_VOCE}, stato="fatto")
            if voce.get("archivio") and not Path(voce["archivio"]).is_file():
                voce["archivio"] = None
            self._voci[voce["id"]] = voce
            riga["voce"] = None
            self._salva_coda()
            self._salva_registrazioni()
        self._manda({"tipo": "aggiunte", "voci": [dict(voce)]})
        return {"ok": True, "voce": voce["id"]}

    def togli_registrazione(self, id: str) -> bool:
        """Toglie la registrazione dall'elenco; l'audio (o le parti, se non si era salvata) e i testi restano."""
        with self._blocco:
            riga = self._riga_registrazione(id)
            if riga is None or self._stato_registrazione(riga) in ("registra", "pausa", "salvo"):
                return False
            self._registrazioni.remove(riga)
            in_coda = any(v["percorso"] == riga["file"] for v in self._voci.values())
            self._salva_registrazioni()
        if riga.get("voce") and not in_coda:
            togli_archivio(riga["voce"])
        self._manda_registrazioni()
        return True
