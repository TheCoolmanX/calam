"""Registrare: le parti sul disco, la pausa, l'unione, il recupero dopo una chiusura di colpo, e il ponte (elenco,
coda, testo riaperto). Una fonte finta al posto del microfono: un tono che arriva a tempo, come la scheda audio."""

import json
import os
import shutil
import tempfile
import threading
import time
import unittest
from datetime import datetime
from pathlib import Path

import numpy as np

from calam import audio, registra

C_E_FFMPEG = shutil.which("ffmpeg") is not None


class Fonte:
    """Come un registratore di soundcard: `record(n)` restituisce n campioni dopo n/48000 secondi."""
    aperte: list[str] = []

    def __init__(self, nome, forte=0.3, rompi_dopo=None):
        self.nome, self.forte, self.rompi_dopo, self.letti = nome, forte, rompi_dopo, 0

    def __enter__(self):
        Fonte.aperte.append(self.nome)
        return self

    def __exit__(self, *a):
        return False

    def record(self, numframes):
        time.sleep(numframes / registra.FREQUENZA / 4)   # quattro volte più veloce del vero: le prove durano poco
        self.letti += numframes
        if self.rompi_dopo is not None and self.letti > self.rompi_dopo:
            raise RuntimeError("Il microfono è stato scollegato.")
        t = np.arange(numframes) / registra.FREQUENZA
        forte = self.forte if self.nome == "microfono" else self.forte / 3
        return (forte * np.sin(2 * np.pi * 440 * t)).astype(np.float32).reshape(-1, 1)


def registrati(reg, secondi, al_massimo=10):
    """Aspetta che ci sia abbastanza audio: con il PC occupato la fonte finta va più piano."""
    fine = time.monotonic() + al_massimo
    while reg.secondi < secondi and time.monotonic() < fine:
        time.sleep(0.02)


def apri(nome, microfono=None):
    return Fonte(nome)


class Base(unittest.TestCase):
    def setUp(self):
        self.dir = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.dir, True)


class TestNomi(Base):
    def test_nome_e_file_libero(self):
        quando = datetime(2026, 12, 19, 16, 48)
        self.assertEqual(registra.nome_per(quando), "Registrazione 19 dicembre 16.48")
        self.assertEqual(registra.nome_per(quando, "en"), "Recording 19 December 16.48")
        (self.dir / "Registrazione 19 dicembre 16.48.m4a").write_bytes(b"x")
        self.assertEqual(registra.file_libero(self.dir, registra.nome_per(quando)).name,
                         "Registrazione 19 dicembre 16.48 (2).m4a")

    def test_livello(self):
        self.assertEqual(registra.livello(np.zeros(100, np.float32)), 0.0)
        self.assertAlmostEqual(registra.livello(np.ones(100, np.float32)), 1.0)
        piano, forte = registra.livello(np.full(100, 0.01, np.float32)), registra.livello(np.full(100, 0.3, np.float32))
        self.assertTrue(0 < piano < forte < 1)


@unittest.skipUnless(C_E_FFMPEG, "serve ffmpeg")
class TestRegistrazione(Base):
    def test_microfono_e_pc_in_un_file_senza_le_pause(self):
        reg = registra.Registrazione(self.dir / "Prova.m4a", "entrambi", None, apri)
        reg.avvia()
        time.sleep(0.4)
        self.assertGreater(reg.livelli["microfono"], reg.livelli["pc"])
        reg.pausa(True)
        fermo = reg.secondi
        time.sleep(0.3)
        self.assertLess(reg.secondi - fermo, 0.25)   # in pausa non si registra
        reg.pausa(False)
        time.sleep(0.2)
        file = reg.ferma()
        self.assertEqual(file, self.dir / "Prova.m4a")
        self.assertAlmostEqual(audio.durata(file), reg.secondi, delta=0.3)
        self.assertFalse((self.dir / registra.CARTELLA_PARTI / "Prova").exists())

    def test_recupero_dopo_una_chiusura_di_colpo(self):
        reg = registra.Registrazione(self.dir / "Interrotta.m4a", "microfono", None, apri)
        reg.avvia()
        registrati(reg, 0.7)
        reg._fermo.set()   # come se Calam si chiudesse: le parti restano, il file finale no
        for p in reg.parti:
            p.aspetta()
        parti = self.dir / registra.CARTELLA_PARTI / "Interrotta"
        registra.unisci(parti, self.dir / "Interrotta.m4a")
        self.assertGreater(audio.durata(self.dir / "Interrotta.m4a"), 0.5)
        self.assertFalse(parti.exists())

    def test_le_parti_cominciano_insieme_e_un_buco_si_riempie(self):
        class Vera(Fonte):   # a velocità vera
            def __init__(self, nome, ritardo=0.0):
                super().__init__(nome)
                self.ritardo, self.perdi = ritardo, threading.Event()

            def __enter__(self):
                time.sleep(self.ritardo)   # il microfono ci mette di più ad aprirsi
                return super().__enter__()

            def record(self, numframes):
                if self.perdi.is_set():
                    self.perdi.clear()
                    time.sleep(0.4)        # quattro decimi di secondo persi per strada
                time.sleep(numframes / registra.FREQUENZA)
                self.letti += numframes
                return np.full((numframes, 1), 0.2, np.float32)
        fonti = {"microfono": Vera("microfono", ritardo=0.6), "pc": Vera("pc")}
        reg = registra.Registrazione(self.dir / "Insieme.m4a", "entrambi", None, lambda nome, m: fonti[nome])
        reg.avvia()
        time.sleep(0.4)
        fonti["pc"].perdi.set()
        time.sleep(1.1)
        reg.pausa(True)
        time.sleep(0.25)
        reg.pausa(False)
        time.sleep(0.6)
        microfono, pc = (p.campioni / registra.FREQUENZA for p in reg.parti)
        davvero = reg._orologio.secondi(time.monotonic())
        reg.ferma()
        self.assertAlmostEqual(microfono, pc, delta=0.3)   # senza rimedio sarebbe un secondo
        self.assertAlmostEqual(microfono, davvero, delta=0.3)

    def test_orologio(self):
        o = registra._Orologio()
        o._intervalli, blocco = [(10.0, 11.0), (12.0, 13.0)], np.arange(registra.FREQUENZA, dtype=np.float32)
        self.assertEqual(o.secondi(12.5), 1.5)
        self.assertEqual(o.tieni(blocco, 10.25).size, registra.FREQUENZA // 4)   # solo quello dopo l'inizio
        self.assertEqual(o.tieni(blocco, 12.0).size, 0)                          # tutto in pausa
        self.assertEqual(o.tieni(blocco, 12.5)[0], registra.FREQUENZA // 2)

    def test_fermata_subito_e_vuota(self):
        reg = registra.Registrazione(self.dir / "Niente.m4a", "microfono", None, apri)
        reg._orologio.parti = lambda: None   # si ferma prima che arrivi il primo suono
        reg.avvia()
        with self.assertRaises(registra.ErroreRegistrazione) as e:
            reg.ferma()
        self.assertEqual(e.exception.codice, "vuota")

    def test_microfono_che_non_si_apre(self):
        def rotto(nome, microfono=None):
            raise registra.ErroreRegistrazione("Non trovo nessun microfono.")
        with self.assertRaises(registra.ErroreRegistrazione):
            registra.Registrazione(self.dir / "No.m4a", "microfono", None, rotto).avvia()
        self.assertFalse((self.dir / registra.CARTELLA_PARTI / "No").exists())


@unittest.skipUnless(C_E_FFMPEG, "serve ffmpeg")
class TestPonte(Base):
    def setUp(self):
        super().setUp()
        from tests.test_ponte_coda import Motore, PC_FINTO, Finestra
        from calam.coda import Coda
        from calam.interfaccia import ponte as modulo_ponte
        vecchi = {k: os.environ.get(k) for k in ("CALAM_HOME", "CALAM_MODELLI")}
        os.environ["CALAM_HOME"] = str(self.dir / "utente")
        os.environ["CALAM_MODELLI"] = str(self.dir / "modelli")
        self.addCleanup(lambda: [os.environ.__setitem__(k, v) if v else os.environ.pop(k, None)
                                 for k, v in vecchi.items()])
        self.audio = np.zeros(16000, dtype=np.float32)
        coda = lambda d, p: Coda({"finto": Motore}, lambda lingua: "finto",  # noqa: E731
                                 durata=lambda f: 60.0, carica=lambda f: self.audio)
        self.p = modulo_ponte.Ponte(crea_coda=coda, riconosci=lambda: PC_FINTO, notifica=lambda a, b: None,
                                    apri_fonte=apri)
        self.p._collega(Finestra())
        from calam import impostazioni
        impostazioni.salva(cartella_registrazioni=str(self.dir / "Registrazioni"))

    def eventi(self, tipo):
        return [json.loads(e[e.index("calam.evento(") + 13:-1]) for e in self.p._finestra.eventi
                if f'"tipo": "{tipo}"' in e]

    def aspetta(self, condizione, secondi=15):
        fine = time.monotonic() + secondi
        while time.monotonic() < fine:
            if condizione():
                return True
            time.sleep(0.05)
        return False

    def test_registra_finisce_in_coda_e_il_testo_resta_riapribile(self):
        p = self.p
        self.assertTrue(p.avvia_registrazione("entrambi")["ok"])
        self.assertEqual(p.avvia_registrazione()["codice"], "gia")
        time.sleep(0.4)
        riga = p.registrazioni()["registrazioni"][0]
        self.assertEqual((riga["stato"], riga["fonte"]), ("registra", "entrambi"))
        self.assertTrue(riga["nome"].startswith("Registrazione "))
        self.assertTrue(self.aspetta(lambda: any(e["stato"] == "registra" and e["livelli"]["microfono"] > 0
                                                 for e in self.eventi("registra"))))
        self.assertTrue(p.ferma_registrazione()["ok"])
        # si unisce, entra in coda e si trascrive da sola
        self.assertTrue(self.aspetta(lambda: any(v["stato"] == "fatto" for v in p.stato_iniziale()["voci"])))
        riga = p.registrazioni()["registrazioni"][0]
        self.assertTrue(Path(riga["file"]).is_file())
        self.assertEqual(Path(riga["file"]).parent, self.dir / "Registrazioni")
        voce = next(v for v in p.stato_iniziale()["voci"] if v["percorso"] == riga["file"])
        self.assertIsNotNone(voce["archivio"])

        # la coda si svuota, ma la registrazione tiene il suo testo e le sue parole
        p.svuota_fatti()
        self.assertEqual(self.eventi("registrazioni")[-1]["registrazioni"][0]["stato"], "fatto")   # la pagina lo sa
        self.assertTrue(Path(voce["archivio"]).is_file())
        self.assertEqual(p.registrazioni()["registrazioni"][0]["stato"], "fatto")
        aperta = p.apri_registrazione(riga["id"])
        self.assertTrue(aperta["ok"])
        self.assertIsNotNone(p.revisione(aperta["voce"]))   # si corregge e si riascolta ancora
        self.assertEqual(p.apri_registrazione(riga["id"])["voce"], aperta["voce"])  # una volta sola in coda

        # tolta dall'elenco: i file restano
        p.togli(aperta["voce"])
        self.assertTrue(p.togli_registrazione(riga["id"]))
        self.assertEqual(p.registrazioni()["registrazioni"], [])
        self.assertTrue(Path(riga["file"]).is_file())
        self.assertFalse(Path(voce["archivio"]).is_file())

    def test_doppio_clic_una_registrazione_sola(self):
        lente = []

        def lenta(nome, microfono=None):
            lente.append(nome)
            time.sleep(0.3)
            return Fonte(nome)
        self.p._apri_fonte = lenta
        esiti = []
        fili = [threading.Thread(target=lambda: esiti.append(self.p.avvia_registrazione("microfono"))) for _ in range(2)]
        for f in fili:
            f.start()
        for f in fili:
            f.join()
        self.assertEqual(sorted(e.get("codice", "ok") for e in esiti), ["gia", "ok"])
        self.assertEqual(lente, ["microfono"])
        self.assertEqual(self.p.aggiorna_ora()["codice"], "registra")   # un aggiornamento la taglierebbe
        self.p.ferma_registrazione()
        self.assertTrue(self.aspetta(lambda: not self.p._sto_registrando()))
        self.p._aggiorno = True
        self.assertEqual(self.p.avvia_registrazione()["codice"], "aggiorno")

    def test_unione_non_riuscita_si_riprova(self):
        from unittest import mock
        p = self.p
        p.avvia_registrazione("microfono")
        time.sleep(0.3)
        pieno = registra.ErroreRegistrazione("No space left on device", "unione")
        with mock.patch.object(registra, "unisci", side_effect=pieno):
            p.ferma_registrazione()
            self.assertTrue(self.aspetta(lambda: any(e["stato"] == "fermo" for e in self.eventi("registra"))))
        fine = [e for e in self.eventi("registra") if e["stato"] == "fermo"][-1]
        self.assertEqual((fine["salvata"], fine["codice"]), (False, "unione"))
        riga = p.registrazioni()["registrazioni"][0]
        self.assertEqual(riga["stato"], "da_salvare")    # resta nell'elenco, non sparisce
        self.assertTrue(p.riprova_registrazione(riga["id"])["ok"])
        self.assertTrue(self.aspetta(lambda: p.registrazioni()["registrazioni"][0]["stato"] == "da_trascrivere"))
        self.assertTrue(Path(riga["file"]).is_file())

    def test_chiusura_con_unione_non_riuscita_si_recupera_dopo(self):
        from unittest import mock
        p = self.p
        p.avvia_registrazione("microfono")
        time.sleep(0.3)
        with mock.patch.object(registra, "unisci", side_effect=registra.ErroreRegistrazione("disco pieno", "unione")):
            p._chiudi()
        self.assertTrue(p._registrazioni[0]["in_corso"])
        p._registrazione = p._registrazione_id = None
        p._recupera_all_avvio()
        self.assertTrue(self.aspetta(lambda: p.registrazioni()["registrazioni"][0]["stato"] == "da_trascrivere"))

    def test_annullata_nella_coda_si_ritrascrive(self):
        p = self.p
        file = self.dir / "Registrazioni" / "Una.m4a"
        file.parent.mkdir(parents=True)
        file.write_bytes(b"x")
        p._registrazioni = [{"id": "r1", "nome": "Una", "file": str(file), "inizio": "2026-12-22T10:00:00",
                             "secondi": 3.0, "fonte": "microfono", "in_corso": False}]
        id_ = p.aggiungi([str(file)])[0]["id"]
        p._voci[id_].update(stato="annullato", durata=60.0)
        self.assertTrue(p.trascrivi_registrazione("r1")["ok"])
        self.assertTrue(self.aspetta(lambda: p._voci[id_]["stato"] == "fatto"))

    def test_registrazione_rimasta_a_meta_si_recupera(self):
        p = self.p
        self.assertTrue(p.avvia_registrazione("microfono")["ok"])
        reg = p._registrazione
        registrati(reg, 0.6)
        reg._fermo.set()    # Calam chiuso di colpo: niente ferma, le parti restano
        for parte in reg.parti:
            parte.aspetta()
        p._registrazione = p._registrazione_id = None
        from calam.interfaccia import ponte as modulo_ponte
        from tests.test_ponte_coda import Finestra, PC_FINTO
        nuovo = modulo_ponte.Ponte(riconosci=lambda: PC_FINTO, notifica=lambda a, b: None, apri_fonte=apri)
        self.assertEqual(nuovo.registrazioni()["registrazioni"][0]["stato"], "salvo")
        nuovo._collega(Finestra())
        self.assertTrue(self.aspetta(lambda: nuovo.registrazioni()["registrazioni"][0]["stato"] == "da_trascrivere"))
        riga = nuovo.registrazioni()["registrazioni"][0]
        self.assertTrue(riga["recuperata"])
        self.assertGreater(riga["secondi"], 0.3)


if __name__ == "__main__":
    unittest.main()
