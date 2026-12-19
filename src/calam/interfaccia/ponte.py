"""Il ponte tra la finestra (HTML e JavaScript) e il motore di Calam.

pywebview espone a JavaScript i metodi pubblici di `Ponte` come `window.pywebview.api.<nome>()`; ogni chiamata
restituisce una promessa. Quello che succede durante il lavoro arriva alla pagina come eventi:
`calam.evento({tipo: ...})`. Tutto lo stato interno ha nomi con il trattino basso, così pywebview non lo espone.

Stati di un file in coda: attesa, corso, fatto, errore, saltato, annullato. La lingua di un file è quella scelta a
mano, oppure None: la riconosce il modello (Cohere) mentre trascrive.
"""

from __future__ import annotations

import base64
import contextlib
import json
import os
import subprocess
import threading
import time
import webbrowser
from collections.abc import Callable
from itertools import count
from pathlib import Path

import numpy as np

from calam import (__version__, audio, catalogo, cohere, gestore, impostazioni, misure, modelli, pc, persone, prova,
                   prova_pc, registra, revisione, scelta, segmenti, sveglio, telemetria, uscite)
from calam.coda import Annullata, Coda, Opzioni, Stato, Voce
from calam.interfaccia import servizi

TEMI = ("chiaro", "scuro", "sistema")
MODALITA = ("facile", "esperto")
LINGUE_APP = ("sistema", "it", "en")
INTERVALLO_AVANZAMENTO = 0.4  # secondi tra due aggiornamenti della barra, per non intasare la pagina
INTERVALLO_TESTO = 0.6        # e tra due pezzi di testo in diretta
BARRE_ONDA = 110
PEZZO_ASCOLTO = 300.0          # secondi d'audio per ogni pezzo da riascoltare nel pannello Testo
INTERVALLO_REGISTRA = 0.08     # secondi tra due livelli mandati alla pagina mentre si registra (l'onda che scorre)
# della riga di una registrazione che esce dalla coda si tiene quanto basta per riaprirne il testo (vedi _lascia_voce)
TENUTI_DELLA_VOCE = ("durata", "lingua", "motore", "titolo_motore", "uscite", "secondi", "incerte", "tratti",
                     "avviso", "persone", "archivio", "scelte_persone", "avviso_persone", "mancano")

# Le impostazioni che la pagina può cambiare: valori ammessi (o bool) e valore di partenza.
SCELTE: dict[str, tuple] = {
    "tema": (TEMI, "sistema"),
    "modalita": (MODALITA, "facile"),
    "lingua_app": (LINGUE_APP, "sistema"),
    "profilo": (scelta.PROFILI_NOMI, None),          # di base dipende dal PC
    "modello": (("auto",) + scelta.TRASCRITTORI, "auto"),
    "pulita": (bool, True),
    "intestazione": (bool, False),
    "notifica_file": (bool, False),
    "notifica_coda": (bool, True),
    "aggiornamenti": (bool, True),
    "anteprime": (bool, False),  # offre anche le versioni di prova (pre-release)
    "benvenuto_fatto": (bool, False),
    "prepara": (bool, True),   # carica il modello appena ci sono file in coda
    "chi_parla": (bool, False),   # riconosce chi parla (Sortformer, fino a 4 persone)
    "telemetria": (bool, False),  # manda da sola le annotazioni di prova (solo 0.x, vedi telemetria.py)
    "telemetria_chiesta": ((0, 1, 2), 0),  # 1: chiesta al benvenuto; 2: anche dopo il primo file (poi basta)
    "fonte_registrazione": (registra.FONTI, "microfono"),   # solo il microfono, o anche l'audio del PC
}
LINGUE_MAX = 20  # quante lingue si possono segnare nel benvenuto («Che lingue trascrivi?»)
RIPOSO = 600.0  # secondi senza lavorare dopo i quali il modello tenuto caricato si lascia (libera la scheda video)
FORMATI_BASE = ("txt",)
GLOSSARIO_MAX = 600  # caratteri: Whisper ne usa comunque al massimo metà della sua finestra di suggerimento
TRANSITORI = ("onda", "partito")  # campi di una voce che non si ricordano alla chiusura

_PAROLE = {
    "it": {"file": "Trascritto: {nome}", "coda": "Coda finita", "coda_testo": "{n} file trascritti.",
           "coda_uno": "1 file trascritto.", "coda_errori": " {n} da controllare."},
    "en": {"file": "Transcribed: {nome}", "coda": "Queue finished", "coda_testo": "{n} files transcribed.",
           "coda_uno": "1 file transcribed.", "coda_errori": " {n} to check."},
}


def _codice(c) -> bool:
    """Un codice di lingua ammesso: due o tre lettere minuscole (it, en, yue)."""
    return isinstance(c, str) and 2 <= len(c) <= 3 and c.isascii() and c.isalpha() and c.islower()


def _codici(modello: str) -> list[str] | None:
    """Le lingue che il modello conosce; None per Whisper, che le conosce quasi tutte."""
    from calam import cohere, parakeet

    if modello in (scelta.COHERE, scelta.COHERE_NANO):
        return sorted(cohere.LINGUE)
    if modello == scelta.PARAKEET:
        return sorted(parakeet.LINGUE)
    return None


_torch_cuda: bool | None = None


def _torch_per_la_scheda() -> bool:
    """Se il PyTorch installato è quello per la scheda video. Lo legge dal suo file di versione, senza importarlo
    (importarlo costa secondi all'apertura). Nel dubbio dice sì: decide poi il lavoro vero."""
    global _torch_cuda
    if _torch_cuda is None:
        _torch_cuda = True
        try:
            import importlib.util

            origine = importlib.util.find_spec("torch")
            testo = (Path(origine.origin).parent / "version.py").read_text(encoding="utf-8")
            for riga in testo.splitlines():
                if riga.startswith("cuda") and "=" in riga:
                    _torch_cuda = "None" not in riga.split("=", 1)[1]
        except Exception:
            pass
    return _torch_cuda


def _prima_riga(e: BaseException) -> str:
    testo = str(e).strip()
    return testo.splitlines()[0][:300] if testo else type(e).__name__


class _Caldi:
    """Tiene caricato l'ultimo modello usato per trascrivere, così il giro dopo parte subito. Uno solo alla volta:
    prima di caricarne un altro lascia quello di prima (la memoria della scheda video è poca)."""

    def __init__(self) -> None:
        self.nome: str | None = None
        self._motore = None
        self._chiudi: Callable[[], None] | None = None

    def prendi(self, nome: str, crea: Callable[[], object]):
        if self._motore is None or self.nome != nome:
            self.lascia()
            motore = crea()
            self._chiudi, motore.chiudi = motore.chiudi, lambda: None  # la coda lo «chiude» a fine giro: resta qui
            self.nome, self._motore = nome, motore
        return self._motore

    @property
    def motore(self):
        return self._motore

    def lascia(self) -> None:
        chiudi, self._motore, self.nome, self._chiudi = self._chiudi, None, None, None
        if chiudi is not None:
            try:
                chiudi()
            except Exception:
                pass


SESSIONE_MAX = 50   # righe di questa sessione che partono quando si accende la telemetria


def _righe_della_sessione() -> list[dict]:
    """Le annotazioni dall'ultimo avvio di Calam: quelle che «Vedi cosa manda» mostra e che partono con il sì."""
    righe = prova.annotazioni()
    inizio = max((n for n, r in enumerate(righe) if r.get("tipo") == "avvio"), default=0)
    return righe[inizio:][-SESSIONE_MAX:]


class Ponte:
    def __init__(self, crea_coda: Callable[[str, str], Coda] | None = None,
                 durata: Callable[[Path], float] = audio.durata,
                 riconosci: Callable[[], pc.PC] | None = None,
                 scaricatore: Callable[[catalogo.Modello, Path, Callable[[int], None], threading.Event], None]
                 = servizi.scarica_in_un_processo,
                 pesa: Callable[[catalogo.Modello], tuple[int, int]] = gestore.da_scaricare,
                 notifica: Callable[[str, str], None] = servizi.notifica_windows,
                 ultima_versione: Callable[[], dict | None] = servizi.ultima_versione,
                 scarica_aggiornamento: Callable[[str, str, Callable[[int], None]], Path] = servizi.scarica_aggiornamento,
                 installa: Callable[[Path, Path], None] = servizi.installa_e_riapri,
                 calam_installata: Callable[[], Path | None] = servizi.calam_installata,
                 apri_fonte: Callable[[str, str | None], object] = registra.apri_fonte,
                 prepara: bool = False):
        self._crea_coda = crea_coda
        self._prepara_attiva = prepara       # la finestra vera si porta avanti; nelle prove solo dove serve
        self._motori = threading.Lock()      # chi carica o usa i modelli: il lavoro o la preparazione, mai insieme
        self._prepara_ferma = threading.Event()
        self._prepara_filo: threading.Thread | None = None
        self._prepara_ancora = False
        self._prova_filo: threading.Thread | None = None   # la prova del PC, mentre gira
        self._prova_ferma = threading.Event()
        self._caldi = _Caldi()
        self._coda_pronta: tuple | None = None   # (chiave, coda): la coda costruita per queste impostazioni
        self._riposo: threading.Timer | None = None
        self._da_lasciare = False            # un errore nel giro: meglio ricaricare il modello la prossima volta
        self._durata = durata
        self._riconosci = riconosci or (lambda: pc.riconosci(modelli.cartella_calam()))
        self._scaricatore = scaricatore
        self._pesa = pesa
        self._notifica = notifica
        self._ultima_versione = ultima_versione
        self._scarica_aggiornamento = scarica_aggiornamento
        self._installa = installa
        self._calam_installata = calam_installata
        self._aggiorno = False
        self._finestra = None
        self._voci: dict[str, dict] = {}
        self._numeri = count(1)
        self._pc: pc.PC | None = None
        self._blocco = threading.RLock()     # protegge _voci e il file della coda
        self._lavora = threading.Lock()      # preso mentre la coda trascrive
        self._ferma = threading.Event()
        self._pausa = threading.Event()
        self._annulla: str | None = None     # id del file in corso da lasciar perdere
        self._rimetti = False                # il file annullato torna in attesa (coda fermata) invece di «annullato»
        self._ultimo = 0.0
        self._a_fuoco = True
        self._lavori: dict[str, dict] = {}   # nome del modello → lavoro in corso (scarico, verifico, importo)
        self._annulla_lavori: dict[str, threading.Event] = {}
        self._whisper: frozenset[str] | None = None
        self._ancora = False   # durante il lavoro è cambiato qualcosa: serve un altro giro
        self._giro_fatti: set[str] = set()   # i file toccati da quando è partita la coda, per l'avviso finale
        self._partito: float | None = None   # quando è partita la finestra (per il rapporto di prova)
        self._apri_fonte = apri_fonte
        self._registrazione: registra.Registrazione | None = None   # quella in corso
        self._registrazione_id: str | None = None
        self._salvo = False                  # la registrazione appena fermata si sta unendo in un file
        self._anteprima: threading.Event | None = None   # il livello del microfono prima di registrare
        self._registrazioni: list[dict] = []   # le registrazioni fatte con Calam, la più nuova prima
        self._carica_coda()
        self._carica_registrazioni()

    # --- collegamento con la finestra ----------------------------------------------------------------------------

    def _collega(self, finestra) -> None:
        self._finestra = finestra
        self._prepara()
        if any(x.get("in_corso") for x in self._registrazioni):   # Calam chiuso mentre registrava: si rimette insieme
            threading.Thread(target=self._recupera_registrazioni, daemon=True).start()

    def _chiudi(self) -> None:
        """La finestra si chiude: i download in corso si fermano (ripartiranno da dove erano); una registrazione in
        corso si chiude e si salva (resta nell'elenco, da trascrivere)."""
        if self._anteprima is not None:
            self._anteprima.set()
        if self._registrazione is not None:
            with contextlib.suppress(Exception):
                self._registrazione.ferma()
            with self._blocco:
                riga = self._riga_registrazione(self._registrazione_id)
                if riga is not None:
                    riga.update(in_corso=False, secondi=round(self._registrazione.secondi, 1))
                self._salva_registrazioni()
        for evento in list(self._annulla_lavori.values()):
            evento.set()
        self._prepara_ferma.set()
        self._prova_ferma.set()
        if self._riposo is not None:
            self._riposo.cancel()

    def _manda(self, evento: dict) -> None:
        if self._finestra is not None:
            try:
                self._finestra.evaluate_js(f"window.calam && calam.evento({json.dumps(evento, ensure_ascii=False)})")
            except Exception:  # la finestra si sta chiudendo
                pass

    def _computer(self) -> pc.PC:
        if self._pc is None:
            self._pc = self._riconosci()
            telemetria.pc(memoria_gb=round(self._pc.ram_mb / 1024),
                          schede=[{"nome": s.nome, "memoria_mb": s.memoria_mb, "driver": s.driver}
                                  for s in self._pc.schede])
        return self._pc

    def _dispositivo(self) -> str:
        """Dove lavora davvero: la scheda video solo se regge Cohere e il PyTorch installato sa usarla."""
        if not self._computer().regge_cohere:
            return "cpu"
        if self._crea_coda is None and not _torch_per_la_scheda():
            return "cpu"
        return "cuda"

    # --- impostazioni --------------------------------------------------------------------------------------------

    def _valori(self) -> dict:
        salvati = impostazioni.leggi()
        valori = {}
        for chiave, (ammessi, base) in SCELTE.items():
            v = salvati.get(chiave)
            valori[chiave] = v if self._ammesso(chiave, v) else base
        valori["profilo"] = valori["profilo"] or scelta.predefinito(self._dispositivo())
        # il testo (.txt) si salva sempre; orari e sottotitoli si aggiungono
        formati = [f for f in uscite.FORMATI if f in (salvati.get("formati") or ()) or f in FORMATI_BASE]
        valori["formati"] = formati
        uscita = salvati.get("cartella_uscita")
        valori["cartella_uscita"] = uscita if isinstance(uscita, str) and uscita else None
        glossario = salvati.get("glossario")
        valori["glossario"] = glossario[:GLOSSARIO_MAX] if isinstance(glossario, str) else ""
        lingue = salvati.get("lingue")
        valori["lingue"] = [c for c in lingue if _codice(c)][:LINGUE_MAX] if isinstance(lingue, list) else []
        microfono = salvati.get("microfono")
        valori["microfono"] = microfono if isinstance(microfono, str) and microfono else None
        cartella = salvati.get("cartella_registrazioni")
        valori["cartella_registrazioni"] = cartella if isinstance(cartella, str) and cartella else None
        return valori

    def _trascrittori(self) -> tuple[str, ...]:
        """I modelli con cui si può trascrivere: quelli di Calam e quelli aggiunti dall'utente."""
        return scelta.TRASCRITTORI + tuple(m.nome for m in catalogo.aggiunti())

    def _ammesso(self, chiave: str, valore) -> bool:
        ammessi = SCELTE[chiave][0]
        if ammessi is bool:
            return isinstance(valore, bool)
        if isinstance(valore, bool):  # True == 1 per Python, ma non è una scelta tra numeri
            return False
        return valore in ammessi or (chiave == "modello" and valore in self._trascrittori())

    def _profilo(self, dispositivo: str | None = None) -> str:
        return self._valori()["profilo"]

    def _lingua_breve(self) -> str | None:
        """La lingua per i file cortissimi, dove la lingua automatica sbaglia: la prima che Cohere conosce tra quelle
        segnate nel benvenuto, altrimenti quella di Calam."""
        from calam import cohere

        return next((c for c in self._valori()["lingue"] + [self._lingua_app()] if c in cohere.LINGUE), None)

    def _lingua_app(self) -> str:
        scelta_ = self._valori()["lingua_app"]
        return servizi.lingua_di_windows() if scelta_ == "sistema" else scelta_

    def _opzioni(self) -> Opzioni:
        v = self._valori()
        return Opzioni(pulita=v["pulita"], intestazione=v["intestazione"], lingua_breve=self._lingua_breve(),
                       cartella_uscita=Path(v["cartella_uscita"]) if v["cartella_uscita"] else None,
                       formati=tuple(v["formati"]), glossario=v["glossario"], chi_parla=v["chi_parla"],
                       parola_persona=self._parola_persona(), archivio=self._cartella_persone())

    def _parola_persona(self) -> str:
        return "Persona" if self._lingua_app() == "it" else "Speaker"

    @staticmethod
    def _cartella_persone() -> Path:
        """Dove Calam tiene parole e persone dei file trascritti con «Chi parla», per rinominarle dopo."""
        return impostazioni.cartella_utente() / "persone"

    def stato_iniziale(self) -> dict:
        p = self._computer()
        if self._partito is not None:   # la prima volta: quanto ci ha messo la finestra ad aprirsi
            prova.annota("finestra_pronta", secondi=round(time.monotonic() - self._partito, 1),
                         dispositivo=self._dispositivo())
            self._partito = None
        dispositivo = self._dispositivo()
        valori = self._valori()
        with self._blocco:
            voci = [dict(v) for v in self._voci.values()]
        return {
            "versione": __version__,
            "prova": prova.ATTIVA,
            "telemetria_disponibile": telemetria.disponibile(),
            "scheda": p.scheda.nome.replace("NVIDIA GeForce ", "") if p.scheda else None,
            "memoria_scheda_gb": round(p.scheda.memoria_mb / 1024) if p.scheda else None,
            "ram_gb": round(p.ram_mb / 1024),
            "dispositivo": dispositivo,
            "profili": list(scelta.PROFILI_NOMI),
            "profilo_di_base": scelta.predefinito(dispositivo),
            **valori,
            "lingua_sistema": servizi.lingua_di_windows(),
            "lingue_cohere": sorted(cohere.LINGUE),
            "cartella_modelli": str(modelli.cartella_calam()),
            "lavora": self._lavora.locked(),
            "in_pausa": self._pausa.is_set(),
            "voci": voci,
        }

    def imposta(self, chiave: str, valore) -> bool:
        if chiave == "telemetria":
            if not isinstance(valore, bool) or not telemetria.disponibile():
                return False
            impostazioni.salva(telemetria_chiesta=2)   # chi sceglie da sé non va più richiesto
            if valore:   # prima si accende, poi si annota: così la scelta stessa parte con le altre righe
                telemetria.accendi(True)
                for riga in _righe_della_sessione():   # quelle che «Vedi cosa manda» ha appena mostrato
                    telemetria.metti(riga)
                prova.annota("impostazione", chiave=chiave, valore=True)
                telemetria.manda_presto()
            else:
                prova.annota("impostazione", chiave=chiave, valore=False)
                telemetria.accendi(False)
            return True
        if chiave == "formati":
            if not isinstance(valore, list):
                return False
            if not all(f in uscite.FORMATI for f in valore):
                return False
            formati = [f for f in uscite.FORMATI if f in valore or f in FORMATI_BASE]
            impostazioni.salva(formati=formati)
            return True
        if chiave == "lingue":
            if not isinstance(valore, list) or not all(_codice(c) for c in valore):
                return False
            impostazioni.salva(lingue=list(dict.fromkeys(valore))[:LINGUE_MAX])
            prova.annota("impostazione", chiave=chiave, valore=list(dict.fromkeys(valore))[:LINGUE_MAX])
            return True
        if chiave == "glossario":
            if not isinstance(valore, str):
                return False
            impostazioni.salva(glossario=" ".join(valore.split())[:GLOSSARIO_MAX])
            return True
        if chiave == "microfono":   # l'id di Windows del microfono, o None per quello predefinito
            if valore is not None and not (isinstance(valore, str) and len(valore) < 400):
                return False
            impostazioni.salva(microfono=valore)
            return True
        if chiave == "cartella_registrazioni":  # qui solo per tornare a quella di base; la cartella si sceglie a parte
            if valore is not None:
                return False
            impostazioni.salva(cartella_registrazioni=None)
            return True
        if chiave == "cartella_uscita":  # qui solo per tornare «accanto all'audio»; la cartella si sceglie a parte
            if valore is not None:
                return False
            impostazioni.salva(cartella_uscita=None)
            return True
        if chiave not in SCELTE:
            return False
        if not self._ammesso(chiave, valore):
            return False
        impostazioni.salva(**{chiave: valore})
        if chiave in ("profilo", "modello", "modalita", "benvenuto_fatto", "prepara"):
            prova.annota("impostazione", chiave=chiave, valore=valore)
        if chiave in ("profilo", "modello", "prepara"):
            self._ristima()
        return True

    def anteprima_telemetria(self) -> str:
        """Quello che partirebbe con la telemetria, con le ultime righe vere di questo PC: per «Vedi cosa manda»."""
        self._computer()   # il PC in breve entra nel pacco
        righe = [f for f in _righe_della_sessione() if f.get("tipo") in ("file", "avvio", "modello_caricato")][-4:]
        pacco = telemetria.pacco(righe or [{"quando": time.strftime("%Y-%m-%dT%H:%M:%S"), "tipo": "avvio"}])
        pacco["installazione"] = "…"  # il numero a caso nasce solo se si accetta
        return json.dumps(pacco, ensure_ascii=False, indent=1)

    def salva_rapporto(self) -> dict:
        """Scrive il rapporto di prova sul Desktop e lo mostra in Esplora file (solo nelle versioni 0.x)."""
        if not prova.ATTIVA:
            return {"ok": False}
        try:
            presenti = [s.modello.nome + ("" if s.in_calam else " (fuori da Calam)") for s in gestore.stato()
                        if s.in_calam or s.altrove]
        except Exception:
            presenti = None
        try:
            testo = prova.rapporto(self._computer(), self._valori(), presenti)
            file = prova.salva(testo)
        except Exception as e:
            return {"ok": False, "messaggio": prova.pulisci(_prima_riga(e))}
        self.mostra_nella_cartella(str(file))
        return {"ok": True, "percorso": str(file), "nome": file.name}

    def scegli_cartella(self, cosa: str) -> dict:
        """Apre la finestra di Windows per scegliere una cartella: «uscita» (dove salvare i testi) o «modelli»
        (sposta lì tutti i modelli). Restituisce {"ok", "cartella", "messaggio"}."""
        import webview

        if self._finestra is None or cosa not in ("uscita", "modelli", "registrazioni"):
            return {"ok": False}
        scelta_ = self._finestra.create_file_dialog(webview.FileDialog.FOLDER)
        if not scelta_:
            return {"ok": False}
        return self._usa_cartella(cosa, Path(scelta_[0]))

    def _usa_cartella(self, cosa: str, cartella: Path) -> dict:
        if cosa == "registrazioni":
            impostazioni.salva(cartella_registrazioni=str(cartella))
            return {"ok": True, "cartella": str(cartella)}
        if cosa == "uscita":
            impostazioni.salva(cartella_uscita=str(cartella))
            return {"ok": True, "cartella": str(cartella)}
        if self._lavora.locked() or self._lavori:
            return {"ok": False, "codice": "occupato"}
        if os.environ.get("CALAM_MODELLI"):
            return {"ok": False, "codice": "fissata"}
        self._lascia_i_modelli()
        try:
            nuova = gestore.sposta_cartella(cartella)
        except gestore.ErroreGestore as e:
            return {"ok": False, "messaggio": str(e)}
        self._pc = self._coda_pronta = None  # lo spazio libero è cambiato
        return {"ok": True, "cartella": str(nuova)}

    def fuoco(self, si: bool) -> None:
        """La pagina dice se la finestra è in primo piano: le notifiche servono solo quando non lo è."""
        self._a_fuoco = bool(si)

    def _cerca_versione(self) -> dict | None:
        if self._valori()["anteprime"]:
            return self._ultima_versione(anteprime=True)
        return self._ultima_versione()

    def controlla_aggiornamenti(self) -> dict | None:
        """La versione nuova se c'è; None se questa è l'ultima; {"errore": True} se non si è riusciti a saperlo
        (senza rete, GitHub che non risponde): non è la stessa cosa di «hai l'ultima»."""
        trovata = self._cerca_versione()
        if not trovata:
            return {"errore": True}
        if servizi.piu_nuova(trovata["versione"], __version__):
            return trovata
        return None

    def aggiorna_ora(self) -> dict:
        """Il pulsante «Aggiorna»: scarica la versione nuova, la installa e riapre Calam. Mai mentre trascrive o
        scarica un modello. Se non c'è un installer da usare (copia di sviluppo, release senza impronta) apre la
        pagina delle release."""
        if self._aggiorno:
            return {"ok": True, "codice": "scarico"}
        if self._lavora.locked() or self._lavori:
            return {"ok": False, "codice": "occupato"}
        trovata = self._cerca_versione()
        if not trovata or not servizi.piu_nuova(trovata["versione"], __version__):
            return {"ok": False, "codice": "nessuna"}
        exe = self._calam_installata()
        if exe is None or not trovata.get("installer"):
            self.apri_pagina_rilasci()
            return {"ok": True, "codice": "pagina"}
        self._aggiorno = True
        threading.Thread(target=self._aggiorna, args=(trovata, exe), daemon=True).start()
        return {"ok": True, "codice": "scarico", "versione": trovata["versione"]}

    def _aggiorna(self, trovata: dict, exe: Path) -> None:
        totale = trovata.get("byte") or 0
        try:
            installer = self._scarica_aggiornamento(
                trovata["installer"], trovata["sha256"],
                lambda fatti: self._manda({"tipo": "aggiorno", "fatti": fatti, "totale": totale}))
        except Exception as e:  # rete caduta, impronta sbagliata: si riprova dal pulsante
            self._aggiorno = False
            prova.annota("aggiornamento", esito="errore", tipo_errore=type(e).__name__)
            self._manda({"tipo": "aggiorno", "errore": "impronta" if isinstance(e, servizi.ImprontaSbagliata) else "rete"})
            return
        prova.annota("aggiornamento", esito="installo", da=__version__, a=trovata["versione"])
        self._manda({"tipo": "aggiorno", "installo": True})
        self._installa(installer, exe)
        if self._finestra is not None:
            time.sleep(1)
            self._finestra.destroy()
            # l'installer aspetta che Calam sia chiusa del tutto: se un filo la tiene in vita, si chiude comunque
            threading.Timer(8, self._esci, args=(0,)).start()

    @staticmethod
    def _esci(codice: int) -> None:
        """Chiude il processo anche se un filo lo tiene in vita (dopo l'aggiornamento). Nei test si sostituisce."""
        os._exit(codice)

    def apri_pagina_rilasci(self) -> bool:
        webbrowser.open(servizi.PAGINA_RILASCI)
        return True

    # --- la coda: aggiungere, togliere, ordinare -----------------------------------------------------------------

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
        with self._blocco:
            presenti = {v["percorso"] for v in self._voci.values()}
        lette = []  # le durate si leggono fuori dal lucchetto: ffprobe su un disco lento non ferma la coda
        for f in audio.raccogli([Path(p) for p in percorsi]):
            if str(f) in presenti or not f.is_file():
                continue
            presenti.add(str(f))
            try:
                lette.append((f, self._durata(f), None))
            except Exception as e:  # file rovinato, ffprobe che manca o che non risponde
                lette.append((f, 0.0, e))
        nuove = []
        with self._blocco:
            gia = {v["percorso"] for v in self._voci.values()}
            for f, durata, errore in lette:
                if str(f) in gia:
                    continue
                voce = self._voce_nuova(f)
                voce["durata"] = durata
                if errore is not None:
                    voce.update(stato="errore", messaggio=_prima_riga(errore),
                                codice=errore.codice if isinstance(errore, audio.AudioIllegibile) else None)
                self._voci[voce["id"]] = voce
                nuove.append(voce)
            self._ristima()
            self._salva_coda()
            return [dict(v) for v in nuove]

    def _voce_nuova(self, f: Path) -> dict:
        return {"id": f"v{next(self._numeri)}", "nome": f.name, "percorso": str(f), "durata": 0.0,
                "stima": None, "stato": "attesa", "lingua": None, "lingua_scelta": False,
                "motore": None, "titolo_motore": None, "fatti": 0, "pezzi": 0, "uscite": [],
                "messaggio": "", "codice": None, "secondi": 0.0, "onda": None, "partito": None, "modello_scelto": None,
                "avviso": None, "incerte": None, "tratti": [], "mancano": 0,
                "fase": None, "persone": 0, "archivio": None, "avviso_persone": None, "scelte_persone": None}

    def togli(self, id: str) -> bool:
        with self._blocco:
            voce = self._voci.get(id)
            if voce is None or voce["stato"] == "corso":
                return False
            del self._voci[id]
            self._salva_coda()
            self._lascia_voce(voce)
        return True

    def svuota_fatti(self) -> int:
        with self._blocco:
            via = [i for i, v in self._voci.items() if v["stato"] in ("fatto", "errore", "saltato", "annullato")]
            for i in via:
                self._lascia_voce(self._voci.pop(i))
            self._salva_coda()
        return len(via)

    def sposta(self, id: str, posizione: int) -> bool:
        """Mette il file alla posizione data (0 = primo). Vale anche mentre la coda lavora, per i file in attesa."""
        with self._blocco:
            if id not in self._voci:
                return False
            ordine = [i for i in self._voci if i != id]
            ordine.insert(max(0, min(int(posizione), len(ordine))), id)
            self._voci = {i: self._voci[i] for i in ordine}
            self._salva_coda()
        return True

    @staticmethod
    def _si_cambia(voce: dict | None) -> bool:
        """Lingua e modello si cambiano nei file non ancora trascritti, e in quelli fatti con un avviso (la
        trascrizione sembra sbagliata): cambiandoli il file torna in attesa e si trascrive di nuovo."""
        return voce is not None and (voce["stato"] in ("attesa", "saltato", "errore", "annullato")
                                     or (voce["stato"] == "fatto" and bool(voce.get("avviso"))))

    @staticmethod
    def _da_rifare(voce: dict) -> dict:
        """Quello che si azzera quando un file fatto torna in attesa."""
        if voce["stato"] != "fatto":
            return {}
        _togli_archivio(voce)
        return {"fatti": 0, "pezzi": 0, "uscite": [], "secondi": 0.0, "avviso": None, "incerte": None, "tratti": [],
                "mancano": 0, "persone": 0, "archivio": None, "avviso_persone": None, "scelte_persone": None}

    def imposta_lingua(self, id: str, codice: str | None) -> dict | None:
        """Sceglie a mano la lingua di un file (None = automatica: la riconosce il modello). Vedi _si_cambia."""
        with self._blocco:
            voce = self._voci.get(id)
            if not self._si_cambia(voce):
                return None
            if codice is not None and not _codice(codice):
                return None
            if self._lavora.locked():
                # una copia: il giro in corso, che ha già preparato questo file con la lingua vecchia, lo salta
                # e lo riprende il giro dopo con quella nuova
                voce = self._voci[id] = dict(voce)
                self._ancora = True
            a_mano = voce.get("modello_scelto")
            if a_mano and codice and not scelta.conosce(a_mano, codice, self._lingue_whisper()):
                voce["modello_scelto"] = None  # il modello scelto a mano non conosce la lingua nuova
            voce.update(lingua=codice, lingua_scelta=codice is not None, messaggio="", codice=None,
                        motore=None, titolo_motore=None, stima=None, **self._da_rifare(voce), stato="attesa")
            self._ristima()
            self._salva_coda()
            return dict(voce)

    def imposta_modello(self, id: str, nome: str | None) -> dict | None:
        """Sceglie a mano il modello di un file (None = lo sceglie Calam, secondo lingua e profilo). Deve conoscere
        la lingua del file, se la lingua è scelta. Vedi _si_cambia."""
        with self._blocco:
            voce = self._voci.get(id)
            if not self._si_cambia(voce):
                return None
            if nome is not None:
                if nome not in self._trascrittori():
                    return None
                if voce["lingua"] and not scelta.conosce(nome, voce["lingua"], self._lingue_whisper()):
                    return None
            if self._lavora.locked():  # come per la lingua: una copia, che il giro in corso salta
                voce = self._voci[id] = dict(voce)
                self._ancora = True
            voce.update(modello_scelto=nome, motore=None, titolo_motore=None, stima=None, messaggio="", codice=None,
                        **self._da_rifare(voce), stato="attesa")
            self._ristima()
            self._salva_coda()
            return dict(voce)

    def _lingue_whisper(self) -> frozenset[str]:
        if self._whisper is None:
            self._whisper = scelta.lingue_whisper()
        return self._whisper

    def riprova(self, id: str) -> dict | None:
        """Rimette in attesa un file non riuscito, saltato o annullato."""
        with self._blocco:
            voce = self._voci.get(id)
            if voce is None or voce["stato"] not in ("errore", "saltato", "annullato"):
                return None
            if not Path(voce["percorso"]).is_file():
                return None
            if not voce["durata"]:
                try:
                    voce["durata"] = self._durata(Path(voce["percorso"]))
                except audio.AudioIllegibile as e:
                    voce.update(stato="errore", messaggio=str(e), codice=e.codice)
                    return dict(voce)
            voce.update(stato="attesa", messaggio="", codice=None, fatti=0, pezzi=0, uscite=[], secondi=0.0)
            self._ristima()
            self._salva_coda()
            return dict(voce)

    # --- la coda: i testi ----------------------------------------------------------------------------------------

    def testo(self, id: str) -> str | None:
        """Il testo trascritto: il .txt semplice se c'è, altrimenti quello con gli orari o i sottotitoli.
        None se Calam aveva scritto dei file ma non ce n'è più nessuno (spostati o cancellati)."""
        with self._blocco:
            scritte = list((self._voci.get(id) or {}).get("uscite", []))
        ordine = sorted(scritte, key=lambda u: (not u.endswith(".txt"), u.endswith(" - orari.txt")))
        for u in ordine:
            try:
                return Path(u).read_text(encoding="utf-8")
            except OSError:
                continue
        return None if scritte else ""

    def persone(self, id: str) -> dict | None:
        """Chi parla in un file fatto: per ogni persona quanto parla e una frase per riconoscerla, con i nomi e le
        unioni scelti finora. None se il file non ha le persone (o il loro archivio non c'è più)."""
        with self._blocco:
            voce = dict(self._voci.get(id) or {})
        if not voce.get("archivio"):
            return None
        try:
            segmenti_, lingua, _ = persone.leggi_archivio(Path(voce["archivio"]))
        except (OSError, ValueError, KeyError, TypeError):
            return None
        scelte = persone.Persone.da_dict(voce.get("scelte_persone"))
        return {"parola": self._parola_persona(), "nomi": {str(k): v for k, v in scelte.nomi.items()},
                "uniti": {str(k): v for k, v in scelte.uniti.items()},
                "righe": persone.riassunto(scelte.corretti(segmenti_), segmenti_),
                "paragrafi": persone.paragrafi(segmenti_, lingua, scelte), "cambi": len(scelte.cambi)}

    def cambia_persona(self, id: str, inizio: float, fine: float, persona: int) -> dict:
        """Corregge a mano chi dice un paragrafo (da `inizio` a `fine`, in secondi), poi riscrive i file. Restituisce
        anche le persone e i paragrafi aggiornati, come `persone`."""
        with self._blocco:
            voce = self._voci.get(id)
            if voce is None or not voce.get("archivio") or voce["stato"] != "fatto":
                return {"ok": False, "codice": "nessuno"}
            scelte = persone.Persone.da_dict(voce.get("scelte_persone"))
        try:
            scelte.cambi.append((float(inizio), float(fine), int(persona)))
        except (TypeError, ValueError):
            return {"ok": False, "codice": "errore", "messaggio": "persona o orari non validi"}
        r = self._riscrivi_persone(id, scelte)
        if r["ok"]:
            r["persone"] = self.persone(id)
        return r

    def annulla_cambio(self, id: str) -> dict:
        """Toglie l'ultima correzione fatta a mano e riscrive i file."""
        with self._blocco:
            voce = self._voci.get(id)
            if voce is None or not voce.get("archivio") or voce["stato"] != "fatto":
                return {"ok": False, "codice": "nessuno"}
            scelte = persone.Persone.da_dict(voce.get("scelte_persone"))
        if scelte.cambi:
            scelte.cambi.pop()
        r = self._riscrivi_persone(id, scelte)
        if r["ok"]:
            r["persone"] = self.persone(id)
        return r

    def imposta_persone(self, id: str, nomi: dict, uniti: dict) -> dict:
        """Dà i nomi alle persone e unisce quelle che sono la stessa, poi riscrive i file del file trascritto. Le
        correzioni fatte a mano restano."""
        with self._blocco:
            voce = self._voci.get(id)
            if voce is None or not voce.get("archivio") or voce["stato"] != "fatto":
                return {"ok": False, "codice": "nessuno"}
            cambi = persone.Persone.da_dict(voce.get("scelte_persone")).cambi
        scelte = persone.Persone.da_dict({"nomi": nomi, "uniti": uniti})
        scelte.cambi = cambi
        return self._riscrivi_persone(id, scelte)

    def revisione(self, id: str) -> dict | None:
        """Il testo di un file fatto, da rivedere nel pannello: i paragrafi con i tratti incerti e chi parla. None se
        il file non ha l'archivio (trascritto con una versione vecchia, o l'archivio non c'è più): allora il pannello
        mostra il file di testo, da cercare ma non da correggere né riascoltare."""
        with self._blocco:
            voce = dict(self._voci.get(id) or {})
        if voce.get("stato") != "fatto" or not voce.get("archivio"):
            return None
        try:
            segmenti_, lingua, _ = persone.leggi_archivio(Path(voce["archivio"]))
        except (OSError, ValueError, KeyError, TypeError):
            return None
        scelte = persone.Persone.da_dict(voce.get("scelte_persone"))
        parola = self._parola_persona()
        etichetta = (lambda p: scelte.etichetta(p, parola)) if voce.get("persone") else (lambda p: None)
        paragrafi = revisione.paragrafi(scelte.applica(segmenti_), lingua, etichetta)
        return {"paragrafi": paragrafi, "incerti": revisione.tratti_incerti(paragrafi)}

    def correggi(self, id: str, modifiche: list) -> dict:
        """Corregge a mano uno o più paragrafi ([inizio, fine, testo nuovo]) e riscrive testo, orari e sottotitoli.
        Restituisce anche il testo aggiornato, come `revisione`."""
        with self._blocco:
            voce = self._voci.get(id)
            if voce is None or not voce.get("archivio") or voce["stato"] != "fatto":
                return {"ok": False, "codice": "nessuno"}
            archivio = Path(voce["archivio"])
            scelte = persone.Persone.da_dict(voce.get("scelte_persone"))
        try:
            segmenti_, lingua, testa = persone.leggi_archivio(archivio)
            segmenti_ = revisione.correggi_tutti(segmenti_, lingua, list(modifiche or []))
            _prima(archivio).write_bytes(archivio.read_bytes())   # per «Annulla»: una correzione indietro
            persone.salva_archivio(archivio, segmenti_, lingua, testa)
        except (OSError, ValueError, KeyError, TypeError) as e:
            return {"ok": False, "codice": "errore", "messaggio": _prima_riga(e)}
        prova.annota("correzione", paragrafi=len(modifiche or []))
        r = self._riscrivi_persone(id, scelte)
        if r["ok"]:
            r["revisione"] = self.revisione(id)
        return r

    def annulla_correzione(self, id: str) -> dict:
        """Rimette il testo com'era prima dell'ultima correzione (o sostituzione) e riscrive i file."""
        with self._blocco:
            voce = self._voci.get(id)
            if voce is None or not voce.get("archivio") or voce["stato"] != "fatto":
                return {"ok": False, "codice": "nessuno"}
            archivio = Path(voce["archivio"])
            scelte = persone.Persone.da_dict(voce.get("scelte_persone"))
        try:
            _prima(archivio).replace(archivio)
        except OSError:
            return {"ok": False, "codice": "nessuno"}
        r = self._riscrivi_persone(id, scelte)
        if r["ok"]:
            r["revisione"] = self.revisione(id)
        return r

    def ascolta(self, id: str, da: float = 0.0) -> dict:
        """Un pezzo dell'audio del file da `da` secondi, in MP3 (base64), per riascoltarlo dal pannello Testo."""
        with self._blocco:
            voce = dict(self._voci.get(id) or {})
        if not voce:
            return {"ok": False, "codice": "nessuno"}
        try:
            dati = audio.pezzo_mp3(Path(voce["percorso"]), float(da), PEZZO_ASCOLTO)
        except (OSError, ValueError, audio.AudioIllegibile) as e:
            return {"ok": False, "codice": "errore", "messaggio": _prima_riga(e)}
        return {"ok": True, "da": float(da), "pezzo": PEZZO_ASCOLTO, "durata": voce.get("durata") or 0.0,
                "audio": base64.b64encode(dati).decode("ascii")}

    def _riscrivi_persone(self, id: str, scelte: persone.Persone) -> dict:
        with self._blocco:
            voce = self._voci.get(id)
            if voce is None or not voce.get("archivio") or voce["stato"] != "fatto":
                return {"ok": False, "codice": "nessuno"}
            archivio, scritte = Path(voce["archivio"]), [Path(u) for u in voce.get("uscite", [])]
        esistenti = [u for u in scritte if u.exists()]
        try:
            persone.riscrivi(archivio, esistenti, scelte, self._parola_persona())
        except (OSError, ValueError, KeyError, TypeError) as e:
            return {"ok": False, "codice": "errore", "messaggio": _prima_riga(e)}
        with self._blocco:
            voce = self._voci.get(id)
            if voce is not None:
                voce["scelte_persone"] = scelte.a_dict()
                self._salva_coda()
                self._manda({"tipo": "voce", "voce": voce})
        return {"ok": True, "riscritti": len(esistenti), "mancano": len(scritte) - len(esistenti)}

    # --- registrazioni ---------------------------------------------------------------------------------------------

    def _cartella_registrazioni(self) -> Path:
        scelta_ = self._valori()["cartella_registrazioni"]
        return Path(scelta_) if scelta_ else registra.cartella_predefinita()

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

    def _lascia_voce(self, voce: dict) -> None:
        """Una riga esce dalla coda. Di una registrazione trascritta si tiene quanto serve per riaprirne il testo
        (anche le parole: correggere e riascoltare); le altre righe lasciano andare le loro parole."""
        riga = next((r for r in self._registrazioni if r["file"] == voce["percorso"]), None)
        if riga is not None and voce["stato"] == "fatto":
            riga["voce"] = {k: voce.get(k) for k in TENUTI_DELLA_VOCE}
            self._salva_registrazioni()
            return
        _togli_archivio(voce)

    def _stato_registrazione(self, riga: dict, per_file: dict[str, dict]) -> dict:
        fuori = {k: riga.get(k) for k in ("id", "nome", "file", "inizio", "secondi", "fonte", "recuperata")}
        if riga["id"] == self._registrazione_id and self._registrazione is not None:
            fuori.update(stato="pausa" if self._registrazione.in_pausa else "registra",
                         secondi=round(self._registrazione.secondi, 1))
            return fuori
        if riga.get("in_corso"):
            fuori["stato"] = "salvo"
            return fuori
        voce = per_file.get(riga["file"])
        if voce is not None:
            stato = voce["stato"]
            fuori["voce"] = voce["id"]
            if stato in ("attesa", "corso", "fatto", "errore"):
                fuori["stato"] = stato
                if stato == "corso":
                    fuori["parte"] = round(voce["fatti"] / voce["pezzi"], 3) if voce["pezzi"] else 0.0
                if stato == "errore":
                    fuori["messaggio"] = voce.get("messaggio") or ""
                return fuori
        if not Path(riga["file"]).is_file():
            fuori["stato"] = "manca"
        elif riga.get("voce"):
            fuori["stato"] = "fatto"
        else:
            fuori["stato"] = "da_trascrivere"
        return fuori

    def registrazioni(self) -> dict:
        """Le registrazioni fatte con Calam, la più nuova prima, ognuna con il suo stato nella coda."""
        with self._blocco:
            per_file = {v["percorso"]: v for v in self._voci.values()}
            righe = [self._stato_registrazione(r, per_file) for r in self._registrazioni]
        cartella = self._cartella_registrazioni()
        with contextlib.suppress(OSError):
            cartella.mkdir(parents=True, exist_ok=True)   # «Apri la cartella» la trova anche prima della prima volta
        return {"registrazioni": righe, "cartella": str(cartella), "salvo": self._salvo}

    def _manda_registrazioni(self) -> None:
        self._manda({"tipo": "registrazioni", **self.registrazioni()})

    def microfoni(self) -> dict:
        return {"microfoni": registra.microfoni(), "scelto": self._valori()["microfono"]}

    def anteprima_microfono(self, si: bool) -> bool:
        """Prima di registrare: il livello del microfono scelto, per vedere che sente (si spegne lasciando la
        schermata o quando si comincia a registrare)."""
        if self._anteprima is not None:
            self._anteprima.set()
            self._anteprima = None
        if not si or self._registrazione is not None:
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

    def avvia_registrazione(self, fonte: str | None = None) -> dict:
        """Comincia a registrare nella cartella delle registrazioni (vedi registra.py)."""
        with self._blocco:
            if self._registrazione is not None or self._salvo:
                return {"ok": False, "codice": "gia"}
        if fonte is not None:
            if fonte not in registra.FONTI:
                return {"ok": False, "codice": "fonte"}
            impostazioni.salva(fonte_registrazione=fonte)
        valori = self._valori()
        self.anteprima_microfono(False)
        cartella = self._cartella_registrazioni()
        quando = registra.datetime.now()
        try:
            cartella.mkdir(parents=True, exist_ok=True)
            file = registra.file_libero(cartella, registra.nome_per(quando, self._lingua_app()))
            reg = registra.Registrazione(file, valori["fonte_registrazione"], valori["microfono"], self._apri_fonte)
            reg.avvia()
        except (registra.ErroreRegistrazione, audio.AudioIllegibile, OSError) as e:
            return {"ok": False, "codice": "errore", "messaggio": _prima_riga(e)}
        riga = {"id": f"r{int(quando.timestamp() * 1000)}", "nome": file.stem, "file": str(file),
                "inizio": quando.isoformat(timespec="seconds"), "secondi": 0.0, "fonte": reg.fonte, "in_corso": True}
        with self._blocco:
            self._registrazione, self._registrazione_id = reg, riga["id"]
            self._registrazioni.insert(0, riga)
            self._salva_registrazioni()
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
                    self.ferma_registrazione(errore=_prima_riga(reg.errore))
                    return
                time.sleep(INTERVALLO_REGISTRA)

    def pausa_registrazione(self, si: bool) -> bool:
        reg = self._registrazione
        if reg is None:
            return False
        reg.pausa(bool(si))
        self._manda_registrazioni()
        return True

    def ferma_registrazione(self, errore: str | None = None) -> dict:
        """Smette di registrare: il file si unisce, entra in coda e si trascrive da solo."""
        with self._blocco:
            reg, id_ = self._registrazione, self._registrazione_id
            if reg is None:
                return {"ok": False, "codice": "nessuna"}
            self._registrazione = self._registrazione_id = None
            self._salvo = True
        self._manda({"tipo": "registra", "stato": "salvo", "secondi": round(reg.secondi, 2), "errore": errore})

        def filo() -> None:
            messaggio = errore
            try:
                file = reg.ferma()
            except (registra.ErroreRegistrazione, audio.AudioIllegibile, OSError) as e:
                file, messaggio = None, _prima_riga(e)
            with self._blocco:
                riga = self._riga_registrazione(id_)
                if riga is not None:
                    riga.update(in_corso=False, secondi=round(reg.secondi, 1))
                    if file is None:   # niente da salvare: la riga se ne va
                        self._registrazioni.remove(riga)
                self._salvo = False
                self._salva_registrazioni()
            nuove = self.aggiungi([str(file)]) if file is not None else []
            if nuove:
                self._manda({"tipo": "aggiunte", "voci": nuove, "resta": True})   # la pagina resta sulle registrazioni
                self.trascrivi()
            self._manda({"tipo": "registra", "stato": "fermo", "errore": messaggio, "id": id_})
            self._manda_registrazioni()

        threading.Thread(target=filo, daemon=True, name="calam-salva-registrazione").start()
        return {"ok": True, "id": id_}

    def _recupera_registrazioni(self) -> None:
        """Registrazioni rimaste a metà (Calam chiuso di colpo): si uniscono le parti e restano da trascrivere."""
        with self._blocco:
            rimaste = [r for r in self._registrazioni if r.get("in_corso") and r["id"] != self._registrazione_id]
        for riga in rimaste:
            file = Path(riga["file"])
            try:
                registra.unisci(file.parent / registra.CARTELLA_PARTI / file.stem, file)
                secondi = self._durata(file)
            except (registra.ErroreRegistrazione, audio.AudioIllegibile, OSError):
                secondi = None
            with self._blocco:
                riga["in_corso"] = False
                if secondi is None and not file.is_file():
                    self._registrazioni.remove(riga)
                else:
                    riga.update(secondi=round(secondi or 0.0, 1), recuperata=True)
                self._salva_registrazioni()
        self._manda_registrazioni()

    def trascrivi_registrazione(self, id: str) -> dict:
        """Una registrazione che non è in coda (recuperata, o tolta prima della fine): la rimette in coda e parte."""
        riga = self._riga_registrazione(id)
        if riga is None or riga.get("in_corso") or not Path(riga["file"]).is_file():
            return {"ok": False}
        nuove = self.aggiungi([riga["file"]])
        if nuove:
            self._manda({"tipo": "aggiunte", "voci": nuove, "resta": True})   # la pagina resta sulle registrazioni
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
        """Toglie la registrazione dall'elenco; l'audio e i testi restano nella cartella."""
        with self._blocco:
            riga = self._riga_registrazione(id)
            if riga is None or riga["id"] == self._registrazione_id or riga.get("in_corso"):
                return False
            self._registrazioni.remove(riga)
            in_coda = any(v["percorso"] == riga["file"] for v in self._voci.values())
            self._salva_registrazioni()
        if riga.get("voce") and not in_coda:
            _togli_archivio(riga["voce"])
        self._manda_registrazioni()
        return True

    def apri(self, percorso: str) -> bool:
        if not Path(percorso).exists():
            return False
        os.startfile(percorso)  # noqa: S606 (apre il testo o la cartella con il programma di Windows)
        return True

    def mostra_nella_cartella(self, percorso: str) -> bool:
        if not Path(percorso).exists():
            return False
        subprocess.Popen(["explorer", "/select,", str(Path(percorso))])
        return True

    # --- la coda: partire, pausa, fermare ------------------------------------------------------------------------

    def trascrivi(self) -> bool:
        """Parte con i file in attesa, in un filo a parte; restituisce False se sta già lavorando.
        I file aggiunti mentre lavora entrano senza ripremere Trascrivi: in fondo aspettano il loro turno, spostati
        più in alto passano davanti (vedi `_Racconta.prossimo`)."""
        with self._blocco:
            attesa = any(v["stato"] == "attesa" for v in self._voci.values())
        if not attesa or not self._lavora.acquire(blocking=False):
            return False
        self._ferma.clear()
        self._pausa.clear()
        threading.Thread(target=self._lavoro, daemon=True, name="calam-coda").start()
        return True

    def pausa(self) -> bool:
        """Sospende il lavoro al prossimo pezzo, senza perdere quello già fatto. Il modello resta caricato."""
        if not self._lavora.locked():
            return False
        self._pausa.set()
        self._manda({"tipo": "pausa", "si": True})
        return True

    def riprendi(self) -> bool:
        if not self._pausa.is_set():
            return False
        self._pausa.clear()
        self._manda({"tipo": "pausa", "si": False})
        return True

    def ferma(self) -> bool:
        """Ferma la coda alla fine del file in corso; quelli non iniziati restano in attesa."""
        if not self._lavora.locked():
            return False
        self._ferma.set()
        self._pausa.clear()
        return True

    def ferma_subito(self) -> bool:
        """Ferma la coda adesso e libera la scheda video: il file in corso torna in attesa e ripartirà da capo."""
        if not self._lavora.locked():
            return False
        with self._blocco:
            corrente = next((v["id"] for v in self._voci.values() if v["stato"] == "corso"), None)
        self._rimetti = True
        self._annulla = corrente
        self._ferma.set()
        self._pausa.clear()
        return True

    def annulla(self, id: str) -> bool:
        """Lascia perdere il file in corso: la coda passa al successivo."""
        voce = self._voci.get(id)
        if voce is None or voce["stato"] != "corso":
            return False
        self._annulla = id
        return True

    # --- il lavoro -----------------------------------------------------------------------------------------------

    def _modello_scelto(self) -> str | None:
        scelto = self._valori()["modello"]
        return None if scelto == "auto" else scelto

    def _coda(self) -> tuple[Coda, str]:
        """La coda per le impostazioni di adesso, costruita una volta e riusata: i suoi modelli restano caricati
        tra un giro e l'altro (vedi _Caldi)."""
        if self._crea_coda is None:
            from calam import cli

            dispositivo = "cuda" if self._dispositivo() == "cuda" and cli._dispositivo(False) == "cuda" else "cpu"
            chiave = (dispositivo, self._profilo(), self._modello_scelto(), self._trascrittori())
            crea = lambda: cli.crea_coda(dispositivo, self._profilo(), self._modello_scelto())  # noqa: E731
        else:
            dispositivo = self._dispositivo()
            chiave = (dispositivo, self._profilo())
            crea = lambda: self._crea_coda(dispositivo, self._profilo())  # noqa: E731
        pronta = self._coda_pronta
        if pronta is None or pronta[0] != chiave:
            coda = crea()
            coda.motori = {nome: (lambda nome=nome, f=f: self._caldi.prendi(nome, f)) for nome, f in coda.motori.items()}
            pronta = self._coda_pronta = (chiave, coda)
        return pronta[1], dispositivo

    # --- portarsi avanti -----------------------------------------------------------------------------------------

    def _prepara(self) -> None:
        """Si porta avanti in un filo a parte: carica il modello del primo file in attesa, così «Trascrivi» parte
        subito. È solo un anticipo: se qualcosa non va, se ne occupa il giro vero."""
        if not self._prepara_attiva or self._lavora.locked() or not self._valori()["prepara"]:
            return
        with self._blocco:
            if self._prepara_filo is not None:
                self._prepara_ancora = True   # sta già lavorando: quando finisce rifà un giro
                return
            self._prepara_ancora = False
            self._prepara_ferma.clear()
            self._prepara_filo = threading.Thread(target=self._prepara_lavoro, daemon=True, name="calam-prepara")
            self._prepara_filo.start()

    def _prepara_lavoro(self) -> None:
        try:
            with self._motori:
                if not self._prepara_ferma.is_set() and not self._lavora.locked():
                    self._prepara_un_giro()
        except Exception:
            pass
        finally:
            with self._blocco:
                ancora, self._prepara_filo = self._prepara_ancora, None
            self._manda({"tipo": "prepara", "cosa": None, "pronta": self._caldi.nome is not None})
            self._riposa()
            if ancora:
                self._prepara()

    def _prepara_un_giro(self) -> None:
        fermo = self._prepara_ferma.is_set
        coda, dispositivo = self._coda()   # la prima volta prepara anche la scheda video (qualche secondo)
        with self._blocco:
            prima = next((dict(v) for v in self._voci.values() if v["stato"] == "attesa"), None)
        if prima is None or fermo():
            return
        a_mano = prima.get("modello_scelto")
        nome = a_mano if a_mano in coda.motori else coda.scegli(prima["lingua"])
        if nome in coda.motori and self._caldi.nome != nome:
            self._manda({"tipo": "prepara", "cosa": "modello"})
            with prova.Cronometro() as c:
                coda.motori[nome]()
            prova.annota("modello_caricato", modello=nome, dispositivo=dispositivo, secondi=c.secondi)

    def _riposa(self) -> None:
        """Dopo un po' che non si lavora il modello tenuto caricato si lascia: la scheda video torna libera."""
        if self._riposo is not None:
            self._riposo.cancel()
        self._riposo = threading.Timer(RIPOSO, self._lascia_se_fermo)
        self._riposo.daemon = True
        self._riposo.start()

    def _lascia_se_fermo(self) -> None:
        if not self._lavora.locked() and self._motori.acquire(blocking=False):
            try:
                self._caldi.lascia()
                self._manda({"tipo": "prepara", "cosa": None, "pronta": False})
            finally:
                self._motori.release()

    def _lascia_i_modelli(self) -> None:
        """Prima di cancellare o spostare modelli: niente deve tenerli aperti."""
        self._prepara_ferma.set()
        with self._motori:
            self._caldi.lascia()

    def _ristima(self) -> None:
        self._prepara()
        dispositivo = self._dispositivo()
        forzato = self._modello_scelto()
        primo = forzato or scelta.ordine(dispositivo, self._profilo(), self._computer().ram_mb)[0]
        for v in self._voci.values():
            if v["stato"] == "attesa":
                v["stima"] = scelta.stima_secondi(v["durata"], v.get("modello_scelto") or v["motore"] or primo, dispositivo)

    def _ferma_o_aspetta(self) -> bool:
        """Tra un file e l'altro: in pausa aspetta qui; poi dice se la coda va fermata."""
        while self._pausa.is_set() and not self._ferma.is_set():
            time.sleep(0.1)
        return self._ferma.is_set()

    def _lavoro(self) -> None:
        self._prepara_ferma.set()   # la preparazione si ferma al primo punto utile; quello che ha caricato resta
        with self._motori, sveglio.sveglio():   # finché trascrive il PC non va in sospensione
            self._lavoro_vero()
        self._riposa()

    def _lavoro_vero(self) -> None:
        giro: list[dict] = []
        self._giro_fatti = set()
        self._da_lasciare = False
        try:
            coda, dispositivo = self._coda()
            if self._valori()["chi_parla"]:
                modelli.trova(modelli.SORTFORMER)   # se manca: errore «modello mancante», con il pulsante per scaricarlo
            while not self._ferma.is_set():
                with self._blocco:
                    giro = [v for v in self._voci.values() if v["stato"] == "attesa"]
                if not giro:
                    break
                self._ancora = False
                self._manda({"tipo": "via", "voci": giro})
                per_percorso = {v["percorso"]: v for v in giro}
                racconta = _Racconta(self, per_percorso, dispositivo)
                coda.esegui([Path(v["percorso"]) for v in giro], self._opzioni(), racconta,
                            ferma=self._ferma_o_aspetta,
                            lingue={Path(v["percorso"]): v["lingua"] for v in giro if v["lingua"]},
                            prossimo=racconta.prossimo,
                            modelli={Path(v["percorso"]): v["modello_scelto"] for v in giro if v.get("modello_scelto")})
                with self._blocco:
                    self._salva_coda()
                if not racconta.cambiate and not self._ancora:  # niente è andato avanti: meglio fermarsi
                    break
        except Exception as e:  # un modello che manca o un errore di caricamento: lo dice alla pagina
            self._da_lasciare = True
            prova.annota("errore_giro", tipo_errore=type(e).__name__, messaggio=_prima_riga(e))
            mancano = [m.nome for m in catalogo.tutti() if set(m.repos) & set(getattr(e, "repos", ()))]
            with self._blocco:
                for v in giro or list(self._voci.values()):  # senza giro: non è partito niente, vale per tutti
                    if v["stato"] in ("attesa", "corso"):
                        v.update(stato="errore", messaggio=_prima_riga(e),
                                 codice="modello_mancante" if isinstance(e, modelli.ModelloMancante) else None)
                        if mancano:
                            v["mancano"] = mancano
                        self._manda({"tipo": "voce", "voce": v})
                self._salva_coda()
        finally:
            if self._da_lasciare:
                self._caldi.lascia()
            fermata = self._ferma.is_set()
            self._ferma.clear()
            self._pausa.clear()
            self._annulla, self._rimetti = None, False
            self._lavora.release()
            self._manda({"tipo": "finito"})
            if not fermata:
                self._avvisa_fine_coda()

    def _avvisa(self, chiave: str, titolo: str, testo: str) -> None:
        if self._a_fuoco or not self._valori().get(chiave, True):
            return
        try:
            self._notifica(titolo, testo)
        except Exception:
            pass

    def _avvisa_fine_coda(self) -> None:
        p = _PAROLE[self._lingua_app()]
        with self._blocco:
            stati = [v["stato"] for v in self._voci.values() if v["id"] in self._giro_fatti]
        fatti = stati.count("fatto")
        guasti = stati.count("errore")
        if not fatti and not guasti:
            return
        testo = p["coda_uno"] if fatti == 1 else p["coda_testo"].format(n=fatti)
        if guasti:
            testo += p["coda_errori"].format(n=guasti)
        self._avvisa("notifica_coda", p["coda"], testo)

    # --- la memoria della coda -----------------------------------------------------------------------------------

    def _file_coda(self) -> Path:
        return impostazioni.cartella_utente() / "coda.json"

    def _salva_coda(self) -> None:
        with self._blocco:
            voci = [{k: v for k, v in voce.items() if k not in TRANSITORI} for voce in self._voci.values()]
        file = self._file_coda()
        try:
            file.parent.mkdir(parents=True, exist_ok=True)
            temporaneo = file.with_suffix(".parziale")
            temporaneo.write_text(json.dumps(voci, ensure_ascii=False), encoding="utf-8")
            os.replace(temporaneo, file)
        except OSError:
            pass  # la coda funziona lo stesso, solo non verrà ricordata

    def _carica_coda(self) -> None:
        try:
            salvate = json.loads(self._file_coda().read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return
        if not isinstance(salvate, list):
            return
        massimo = 0
        for s in salvate:
            if not isinstance(s, dict) or not isinstance(s.get("percorso"), str):
                continue
            f = Path(s["percorso"])
            voce = self._voce_nuova(f) | {k: v for k, v in s.items() if k not in TRANSITORI}
            if voce["stato"] in ("lingua", "corso", "chiedi"):  # chiusa a metà (o stati della 0.2.x): da capo
                voce.update(stato="attesa", fatti=0, pezzi=0)
            if not voce.get("lingua_scelta"):  # fino alla 0.2.x la lingua la riconosceva Whisper: ora è automatica
                voce["lingua"] = None
            for vecchia in ("sicurezza", "candidate"):
                voce.pop(vecchia, None)
            if voce["stato"] != "fatto" and not f.is_file():
                continue  # il file non c'è più
            numero = str(voce["id"]).lstrip("v")
            massimo = max(massimo, int(numero) if numero.isdigit() else 0)
            self._voci[voce["id"]] = voce
        self._numeri = count(massimo + 1)

    # --- i modelli -----------------------------------------------------------------------------------------------

    def modelli(self) -> dict:
        p = self._computer()
        dispositivo = self._dispositivo()
        servono, facoltativi = pc.consigliati(p, self._valori()["lingue"], self._profilo())
        cartella = modelli.cartella_calam()
        viste = misure.leggi()

        def ora(nome: str, su: str) -> int | None:
            velocita, _ = misure.velocita(nome, su, viste)
            return round(3600 / velocita) if velocita else None

        righe = []
        chi_parla = self._valori()["chi_parla"]
        for s in gestore.stato():
            m = s.modello
            righe.append({
                "nome": m.nome, "titolo": m.titolo, "uso": m.uso, "lingue": m.lingue, "qualita": m.qualita,
                "licenza": m.licenza, "mega": m.mega, "repo": m.repo,
                "ora_gpu": ora(m.nome, "cuda"), "ora_cpu": ora(m.nome, "cpu"),
                "misurato": misure.velocita(m.nome, dispositivo, viste)[1], "aggiunto": m.aggiunto,
                "misurato_gpu": misure.velocita(m.nome, "cuda", viste)[1], "misurato_cpu": misure.velocita(m.nome, "cpu", viste)[1],
                "dove": "calam" if s.in_calam else "altrove" if s.altrove else "manca",
                "fonte": s.altrove[0].fonte if s.altrove else None,
                "byte": s.in_calam.byte if s.in_calam else s.altrove[0].byte if s.altrove else 0,
                "doppie": len(s.altrove) if s.in_calam else max(0, len(s.altrove) - 1),
                "consiglio": ("serve" if m in servono or (m.tipo == "persone" and chi_parla)
                              else "facoltativo" if m in facoltativi else None),
                "tipo": m.tipo,
                "profili": [nome for nome in scelta.PROFILI_NOMI if m.nome in scelta.PROFILI[(dispositivo, nome)]],
                "codici": _codici(m.nome),
                "lavoro": self._lavori.get(m.nome),
            })
        return {"cartella": str(cartella), "libero_gb": round(pc.libero_mb(cartella) / 1024, 1),
                "fissata": bool(os.environ.get("CALAM_MODELLI")), "avviso_buzz": gestore.AVVISO_BUZZ,
                "scelte": {nome: list(scelta.ordine(dispositivo, nome, self._computer().ram_mb)) for nome in scelta.PROFILI_NOMI},
                "servono": {nome: [m.nome for m in pc.consigliati(p, self._valori()["lingue"], nome)[0]]
                            for nome in scelta.PROFILI_NOMI},
                "lingue_pronte": self._lingue_pronte(),
                **self._voti(dispositivo, ora, viste), "corretti": misure.fattore(dispositivo, viste) is not None,
                "prova": {"fattore": misure.prova(dispositivo, viste), "in_corso": self._prova_filo is not None},
                "righe": righe}

    def _lingue_pronte(self) -> list[str] | None:
        """Le lingue che i modelli sul disco sanno trascrivere (quelle di Cohere sempre: è il modello di base).
        None se c'è un Whisper: le conosce quasi tutte."""
        from calam import cohere, parakeet

        presenti = {s.modello.nome for s in gestore.stato() if s.in_calam or s.altrove}
        if presenti & set(scelta.WHISPER_TUTTI) or any(m.nome in presenti for m in catalogo.aggiunti()):
            return None
        return sorted(cohere.LINGUE | (parakeet.LINGUE if scelta.PARAKEET in presenti else frozenset()))

    def _voti(self, dispositivo: str, ora: Callable[[str, str], int | None], viste: dict) -> dict:
        """Per le due scelte pronte: voto di qualità e di velocità (da 1 a 5) su questo PC, quale consigliamo, e se
        fuori dalle scelte pronte c'è un modello più preciso di quello di Preciso (si sceglie in Esperto).

        Il consiglio è quello generale finché non si sa quanto è veloce questo PC: dalla prova del PC o dalle
        trascrizioni fatte qui."""
        ram_mb = self._computer().ram_mb
        voti, secondi = {}, {}
        for nome in scelta.PROFILI_NOMI:
            primo = catalogo.per_nome(scelta.ordine(dispositivo, nome, ram_mb)[0])
            secondi[nome] = ora(primo.nome, dispositivo)
            voti[nome] = {"qualita": catalogo.QUALITA_VOTO.get(primo.qualita),
                          "velocita": scelta.voto_velocita(secondi[nome])}
        migliore = max(catalogo.QUALITA_VOTO.get(m.qualita, 0) for m in catalogo.CATALOGO)
        verificato = misure.fattore(dispositivo, viste) is not None
        return {"voti": voti, "consigliata": scelta.consigliata(dispositivo, secondi, ram_mb, verificato),
                "generale": scelta.predefinito(dispositivo), "verificato": verificato,
                "oltre": migliore > (voti[scelta.PRECISO]["qualita"] or 0)}

    # --- la prova del PC ---------------------------------------------------------------------------------------

    def prova_pc(self) -> dict:
        """Fa partire la prova del PC (pochi secondi, in sottofondo). Non parte mentre Calam trascrive o prepara."""
        if self._prova_filo is not None:
            return {"ok": True, "codice": "in_corso"}
        if self._lavora.locked() or (self._prepara_filo is not None and self._prepara_filo.is_alive()):
            return {"ok": False, "codice": "occupato"}
        dispositivo = self._dispositivo()

        def filo() -> None:
            ultimo = [0.0]

            def avanza(quanto: float) -> None:
                if quanto - ultimo[0] >= 0.05:
                    ultimo[0] = quanto
                    self._manda({"tipo": "prova_pc", "avanzamento": round(quanto, 2)})

            try:
                fattore_ = prova_pc.fattore(dispositivo, avanza=avanza, ferma=self._prova_ferma)
            except prova_pc.Fermata:
                esito = {"ok": False, "codice": "annullato"}
            except Exception as errore:  # la prova non deve mai fermare Calam
                prova.annota("prova_pc", esito="errore", tipo_errore=type(errore).__name__)
                esito = {"ok": False, "codice": "errore"}
            else:
                misure.registra_prova(dispositivo, fattore_)
                prova.annota("prova_pc", esito="fatta", dispositivo=dispositivo, fattore=round(fattore_, 3))
                esito = {"ok": True, "fattore": round(fattore_, 3)}
            finally:
                self._prova_filo = None
            self._manda({"tipo": "prova_pc", "esito": esito})

        self._prova_ferma.clear()
        self._prova_filo = threading.Thread(target=filo, daemon=True, name="calam-prova-pc")
        self._prova_filo.start()
        return {"ok": True, "codice": "partita"}

    def controlla_modello(self, testo: str) -> dict:
        """Guarda su Hugging Face se il modello indicato (indirizzo o «autore/nome») si può aggiungere. Non scarica."""
        repo = gestore.repo_da(testo or "")
        if repo is None:
            return {"ok": False, "codice": "forma"}
        if any(repo.lower() in [r.lower() for r in m.repos] for m in catalogo.tutti()):
            return {"ok": False, "codice": "gia", "repo": repo}
        return gestore.esamina(repo)

    def aggiungi_modello(self, repo: str, mega: int, licenza: str | None = None) -> dict:
        """Mette nell'elenco un modello già controllato. Il download parte solo quando l'utente preme Scarica."""
        try:
            m = gestore.aggiungi(str(repo), int(mega), licenza if isinstance(licenza, str) else None)
        except (gestore.ErroreGestore, TypeError, ValueError):
            return {"ok": False, "codice": "forma"}
        return {"ok": True, "nome": m.nome}

    def togli_modello(self, nome: str) -> dict:
        """Toglie dall'elenco un modello aggiunto dall'utente e ne cancella i file."""
        if self._lavora.locked():
            return {"ok": False, "codice": "occupato"}
        m = self._modello(nome)
        if m is None or not m.aggiunto or nome in self._lavori:
            return {"ok": False}
        self._lascia_i_modelli()
        liberati = gestore.togli(m)
        if self._valori()["modello"] == nome:
            impostazioni.salva(modello="auto")
        with self._blocco:
            for v in self._voci.values():
                if v.get("modello_scelto") == nome:
                    v["modello_scelto"] = None
            self._ristima()
            self._salva_coda()
        self._pc = self._coda_pronta = None
        return {"ok": True, "byte": liberati}

    @staticmethod
    def _modello(nome: str) -> catalogo.Modello | None:
        try:
            return catalogo.per_nome(nome) if isinstance(nome, str) else None
        except catalogo.ModelloSconosciuto:
            return None

    def _avvia_lavoro(self, nome: str, cosa: str, fai: Callable[[catalogo.Modello, dict], str | None]) -> bool:
        """Fa partire un lavoro lungo su un modello in un filo a parte. `fai` restituisce un messaggio se non va."""
        m = self._modello(nome)
        if m is None or nome in self._lavori:
            return False
        lavoro = {"cosa": cosa, "fatti": 0, "totale": 0}
        annulla = threading.Event()
        self._lavori[nome] = lavoro

        def filo() -> None:
            esito = {"ok": True, "cosa": cosa}
            inizio = time.monotonic()
            try:
                with sveglio.sveglio():   # uno scaricamento lungo non si ferma per la sospensione
                    problema = fai(m, lavoro | {"_annulla": annulla})
                if annulla.is_set():
                    esito = {"ok": False, "cosa": cosa, "codice": "annullato"}
                elif problema:
                    esito = {"ok": False, "cosa": cosa, "messaggio": problema}
            except Exception as e:  # "errore": il lavoro non è riuscito (diverso da: ha trovato dei problemi)
                esito = {"ok": False, "cosa": cosa, "codice": "errore", "messaggio": _prima_riga(e)}
            finally:
                prova.annota("modello_" + cosa, modello=nome, secondi=round(time.monotonic() - inizio, 1),
                             mega=round((lavoro.get("totale") or 0) / 2**20), **esito)
                self._lavori.pop(nome, None)
                self._annulla_lavori.pop(nome, None)
                self._pc = self._coda_pronta = None
                self._manda({"tipo": "modello", "nome": nome, "lavoro": None, "esito": esito})

        self._annulla_lavori[nome] = annulla
        threading.Thread(target=filo, daemon=True, name=f"calam-{cosa}-{nome}").start()
        return True

    def _avanza_lavoro(self, nome: str, fatti: int, totale: int) -> None:
        lavoro = self._lavori.get(nome)
        if lavoro is None:
            return
        lavoro.update(fatti=fatti, totale=totale)
        self._manda({"tipo": "modello", "nome": nome, "lavoro": lavoro})

    def scarica_modello(self, nome: str, da_capo: bool = False) -> bool:
        def fai(m: catalogo.Modello, lavoro: dict) -> str | None:
            cartella = modelli.cartella_calam()
            totale, manca = self._pesa(m)  # chiede a internet: se non risponde ci si ferma qui, senza toccare niente
            if da_capo:
                gestore.cancella(m)
                totale, manca = self._pesa(m)
            if manca and pc.libero_mb(cartella) * 2**20 < manca * 1.05:
                return "spazio"
            self._avanza_lavoro(m.nome, totale - manca, totale)
            if manca:
                self._scaricatore(m, cartella, lambda arrivati: self._avanza_lavoro(
                    m.nome, min(totale, totale - manca + arrivati), totale), lavoro["_annulla"])
            return None

        return self._avvia_lavoro(nome, "scarico", fai)

    def riscarica_modello(self, nome: str) -> bool:
        if self._lavora.locked():
            return False
        return self.scarica_modello(nome, da_capo=True)

    def annulla_lavoro(self, nome: str) -> bool:
        evento = self._annulla_lavori.get(nome)
        if evento is None:
            return False
        evento.set()
        return True

    def verifica_modello(self, nome: str) -> bool:
        def fai(m: catalogo.Modello, lavoro: dict) -> str | None:
            totale = next((s.in_calam.byte for s in gestore.stato() if s.modello == m and s.in_calam), 0)
            letti = 0
            ultimo = 0.0

            def avanza(n: int) -> None:
                nonlocal letti, ultimo
                letti += n
                if time.monotonic() - ultimo > 0.3:
                    ultimo = time.monotonic()
                    self._avanza_lavoro(m.nome, min(letti, totale), totale)

            problemi = gestore.verifica(m, online=False, avanzamento=avanza)
            return "; ".join(problemi) if problemi else None

        return self._avvia_lavoro(nome, "verifico", fai)

    def importa_modello(self, nome: str) -> bool:
        """Porta in Calam un modello già sul PC (cache di Hugging Face o Buzz) e toglie le copie doppie."""
        def fai(m: catalogo.Modello, lavoro: dict) -> str | None:
            porta, doppie = gestore.piano_importazione([s for s in gestore.stato() if s.modello == m])
            for c in porta:
                gestore.importa(c)
            if any(s.in_calam for s in gestore.stato() if s.modello == m):
                for c in doppie:
                    gestore.togli_copia(c)
            return None

        return self._avvia_lavoro(nome, "importo", fai)

    def cancella_modello(self, nome: str) -> dict:
        if self._lavora.locked():
            return {"ok": False, "codice": "occupato"}
        m = self._modello(nome)
        if m is None or nome in self._lavori:
            return {"ok": False}
        self._lascia_i_modelli()
        liberati = gestore.cancella(m)
        self._pc = self._coda_pronta = None
        return {"ok": True, "byte": liberati}


class _Racconta:
    """L'ascoltatore della coda: aggiorna le voci e le manda alla pagina."""

    def __init__(self, ponte: Ponte, voci: dict[str, dict], dispositivo: str):
        self.ponte, self.voci, self.dispositivo = ponte, voci, dispositivo
        self.cambiate = 0
        self._mandati: list[list] = []   # i blocchi di testo già mandati per il file in corso
        self._ultimo_testo = 0.0

    def _voce(self, v: Voce) -> dict:
        return self.voci[str(v.file)]

    def _manda(self, voce: dict) -> None:
        self.ponte._manda({"tipo": "voce", "voce": voce})

    def prossimo(self, restanti: list[Voce]) -> Voce | None:
        """Il primo, nell'ordine della coda di adesso, tra i file ancora in attesa (qualcuno può essere stato tolto).
        Se più in alto c'è un file in attesa che questo giro non ha (aggiunto, o con lingua o modello cambiati, mentre
        la coda lavorava), il giro finisce qui: quello dopo riparte dall'ordine nuovo, con dentro anche lui."""
        per_percorso = {str(v.file): v for v in restanti}
        with self.ponte._blocco:
            for d in self.ponte._voci.values():
                if d["stato"] != "attesa":
                    continue
                if self.voci.get(d["percorso"]) is not d:
                    self.ponte._ancora = True
                    return None
                if d["percorso"] in per_percorso:   # gli altri sono di questo giro ma per un altro modello
                    return per_percorso[d["percorso"]]
        return None

    def _aspetta(self, d: dict) -> None:
        """La pausa: aspetta qui finché non si riprende; poi, se il file è stato annullato, lo lascia."""
        while self.ponte._pausa.is_set() and self.ponte._annulla != d["id"]:
            time.sleep(0.1)
        if self.ponte._annulla == d["id"]:
            raise Annullata

    def inizio(self, v: Voce, indice: int, totale: int) -> None:
        d = self._voce(v)
        self._mandati = []
        d.update(stato="corso", motore=v.motore, fatti=0, pezzi=0, codice=None, avviso=None, incerte=None, tratti=[],
                 mancano=0, fase=None, persone=0, avviso_persone=None,
                 stima=scelta.stima_secondi(v.durata, v.motore, self.dispositivo) if v.motore else None)
        m = Ponte._modello(v.motore)
        d["titolo_motore"] = m.titolo if m else v.motore
        d["partito"] = time.time()
        self._manda(d)

    def audio_caricato(self, v: Voce, suono) -> None:
        if not isinstance(suono, np.ndarray) or suono.size < BARRE_ONDA:
            return
        d = self._voce(v)
        d["onda"] = onda(suono)
        self.ponte._manda({"tipo": "onda", "id": d["id"], "onda": d["onda"]})

    def avanzamento(self, v: Voce, fatti: int, pezzi: int) -> None:
        d = self._voce(v)
        self._aspetta(d)
        adesso = time.monotonic()
        if fatti != pezzi and adesso - self.ponte._ultimo < INTERVALLO_AVANZAMENTO:
            return
        self.ponte._ultimo = adesso
        d.update(fatti=fatti, pezzi=pezzi)
        self.ponte._manda({"tipo": "avanzamento", "id": d["id"], "fatti": fatti, "pezzi": pezzi})

    def fase(self, v: Voce, fase: str) -> None:
        """Il file è passato a un'altra fase: «persone» quando, finito il testo, Calam riconosce chi parla."""
        d = self._voce(v)
        d.update(fase=fase, fatti=0, pezzi=0)
        self.ponte._manda({"tipo": "voce", "voce": d})

    def testo(self, v: Voce, finora: list) -> None:
        adesso = time.monotonic()
        if adesso - self._ultimo_testo < INTERVALLO_TESTO:
            return
        self._ultimo_testo = adesso
        blocchi = [[round(b.inizio), b.testo] for b in segmenti.blocchi(finora, v.lingua or "")]
        da = next((i for i, (a, b) in enumerate(zip(self._mandati, blocchi)) if a != b),
                  min(len(self._mandati), len(blocchi)))
        if da == len(blocchi) == len(self._mandati):
            return
        self._mandati = blocchi
        self.ponte._manda({"tipo": "testo", "id": self._voce(v)["id"], "da": da, "blocchi": blocchi[da:]})

    def fine(self, v: Voce) -> None:
        d = self._voce(v)
        self.cambiate += 1
        self.ponte._giro_fatti.add(d["id"])
        stati = {Stato.FATTO: "fatto", Stato.ERRORE: "errore", Stato.SALTATO: "saltato", Stato.ANNULLATO: "annullato"}
        d.update(stato=stati[v.stato], messaggio=v.messaggio, uscite=[str(u) for u in v.uscite],
                 secondi=round(v.secondi, 1), motore=v.motore, codice=None)
        ponte = self.ponte
        parole = _PAROLE[ponte._lingua_app()]
        if v.stato is Stato.ANNULLATO:
            if ponte._annulla == d["id"]:
                ponte._annulla = None
            if ponte._rimetti:
                d.update(stato="attesa", messaggio="", fatti=0, pezzi=0)
            else:
                d["codice"] = "annullato"
        elif v.stato is Stato.SALTATO and v.motore is None and v.lingua:
            d["codice"] = "nessun_modello"
        elif v.stato is Stato.ERRORE:
            d["codice"] = v.tipo_errore
            ponte._da_lasciare = v.tipo_errore not in ("illeggibile", "senza_audio")  # il file rotto non c'entra col modello
        elif v.stato is Stato.FATTO:
            g = v.giudizio
            d.update(avviso=g.avviso if g else None, incerte=g.incerte if g else None,
                     tratti=[[round(a), round(b)] for a, b in g.tratti] if g else [], mancano=round(v.mancano),
                     fase=None, persone=v.persone, archivio=str(v.archivio) if v.archivio else None,
                     avviso_persone=v.avviso_persone or None, scelte_persone=None)
            if v.motore:
                misure.registra(v.motore, self.dispositivo, v.durata - v.mancano, v.secondi)  # le prossime stime usano questo PC
            ponte._avvisa("notifica_file", parole["file"].format(nome=d["nome"]),
                          Path(d["uscite"][0]).name if d["uscite"] else "")
        prova.annota("file", stato=d["stato"], modello=v.motore, dispositivo=self.dispositivo,
                     lingua=v.lingua, durata=round(v.durata or 0),
                     incerte=v.giudizio.incerte if v.giudizio else None, avviso=v.giudizio.avviso if v.giudizio else None,
                     secondi=round(v.secondi or 0, 1), tipo_errore=getattr(v, "tipo_errore", None),
                     mancano=round(v.mancano) or None,
                     messaggio=v.messaggio.replace(v.file.name, "<file>") if v.stato is Stato.ERRORE else None)
        self._manda(d)
        ponte._salva_coda()


def _prima(archivio: Path) -> Path:
    """La copia dell'archivio prima dell'ultima correzione a mano."""
    return archivio.with_name(archivio.stem + ".prima.json")


def _togli_archivio(voce: dict) -> None:
    """L'archivio delle parole serve finché il file è in coda: quando la riga se ne va, se ne va anche lui."""
    if voce.get("archivio"):
        Path(voce["archivio"]).unlink(missing_ok=True)
        _prima(Path(voce["archivio"])).unlink(missing_ok=True)


def onda(suono: np.ndarray, barre: int = BARRE_ONDA) -> list[int]:
    """L'altezza (da 8 a 100) di ogni barra della forma d'onda: il volume medio di quel tratto di audio."""
    passo = max(1, suono.size // 2_000_000)  # un campione ogni tanti: per il disegno basta, e non raddoppia la memoria
    ridotto = np.abs(suono[::passo])
    lunghezza = ridotto.size // barre
    if lunghezza == 0:
        return [8] * barre
    volumi = ridotto[:lunghezza * barre].reshape(barre, lunghezza).mean(axis=1)
    tetto = float(np.percentile(volumi, 95)) or 1.0
    return [int(round(8 + 92 * min(1.0, float(x) / tetto) ** 0.7)) for x in volumi]
