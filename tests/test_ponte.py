"""Il ponte tra la finestra e il motore, con motori finti: niente modelli, niente pywebview."""

import json
import os
import tempfile
import threading
import unittest
from pathlib import Path
from unittest import mock

from calam import pc
from calam.coda import Coda
from calam.interfaccia.ponte import Ponte
from calam.segmenti import Segmento


class Motore:
    nome = "Finto"
    lingue = frozenset({"it", "en"})

    def trascrivi(self, audio, lingua, pulita=True, orari=False, avanzamento=None):
        for i in range(1, 4):
            if avanzamento:
                avanzamento(i, 3)
        return [Segmento(0.0, 2.0, f"Testo in {lingua}.")]

    def chiudi(self):
        pass


class Finestra:
    def __init__(self):
        self.eventi = []

    def evaluate_js(self, codice):
        self.eventi.append(codice)


def crea_coda(dispositivo, profilo):
    return Coda({"finto": Motore}, lambda lingua: "finto",
                durata=lambda f: 60.0, carica=lambda f: None)


PC_FINTO = pc.PC((pc.SchedaVideo("NVIDIA GeForce RTX 4060 Laptop GPU", 8188, "1"),), 16000, 50000)


class SchedeRicordate(unittest.TestCase):
    """All'apertura valgono le schede dell'ultima volta; quelle vere si guardano in sottofondo."""

    RTX = pc.SchedaVideo("NVIDIA GeForce RTX 4060", 8188, "1")

    def setUp(self):
        cartella = tempfile.TemporaryDirectory()
        self.addCleanup(cartella.cleanup)
        for modifica in (mock.patch.dict(os.environ, {"CALAM_HOME": cartella.name}),
                         mock.patch("calam.interfaccia.ponte.ATTESE_SCHEDE", (0.0, 0.0))):
            modifica.start()
            self.addCleanup(modifica.stop)

    def _apri(self, *risposte):
        """Una finestra con `nvidia-smi` che dà queste risposte, trattenute finché lo stato iniziale non è uscito."""
        via, resto = threading.Event(), list(risposte)

        def chiedi():
            via.wait(5)
            return resto.pop(0)

        finto = mock.patch.object(pc, "chiedi_schede", chiedi)
        finto.start()
        self.addCleanup(finto.stop)
        p = Ponte(crea_coda=crea_coda, durata=lambda f: 60.0)
        finestra = Finestra()
        p._collega(finestra)
        subito = p.stato_iniziale()["dispositivo"]
        controllo = [t for t in threading.enumerate() if t.name == "calam-schede"]
        via.set()
        for t in controllo:
            t.join(5)
        self.assertEqual(resto, [])
        return subito, p.stato_iniziale()["dispositivo"], [e for e in finestra.eventi if '"pc"' in e]

    def test_la_prima_volta_le_chiede_e_le_ricorda(self):
        with mock.patch.object(pc, "chiedi_schede", return_value=(self.RTX,)) as chiedi:
            self.assertEqual(Ponte(crea_coda=crea_coda).stato_iniziale()["dispositivo"], "cuda")
        self.assertEqual(chiedi.call_count, 1)
        self.assertEqual(pc.schede_ricordate(), (self.RTX,))

    def test_uguale_non_cambia_niente(self):
        pc.ricorda_schede((self.RTX,))
        self.assertEqual(self._apri((self.RTX,)), ("cuda", "cuda", []))

    def test_una_risposta_mancata_non_spegne_la_scheda(self):
        pc.ricorda_schede((self.RTX,))
        self.assertEqual(self._apri(None, (self.RTX,)), ("cuda", "cuda", []))

    def test_se_non_risponde_mai_usa_il_processore_ma_la_ricorda(self):
        pc.ricorda_schede((self.RTX,))
        subito, dopo, eventi = self._apri(None, None, None)
        self.assertEqual((subito, dopo), ("cuda", "cpu"))
        self.assertTrue(eventi)
        self.assertEqual(pc.schede_ricordate(), (self.RTX,))

    def test_scheda_tolta(self):
        pc.ricorda_schede((self.RTX,))
        subito, dopo, eventi = self._apri(())
        self.assertEqual((subito, dopo), ("cuda", "cpu"))
        self.assertTrue(eventi)
        self.assertEqual(pc.schede_ricordate(), ())


class TestPonte(unittest.TestCase):
    def setUp(self):
        self.cartella = tempfile.TemporaryDirectory()
        self.addCleanup(self.cartella.cleanup)
        base = Path(self.cartella.name)
        vecchio = os.environ.get("CALAM_HOME")
        os.environ["CALAM_HOME"] = str(base / "utente")
        self.addCleanup(lambda: os.environ.__setitem__("CALAM_HOME", vecchio) if vecchio
                        else os.environ.pop("CALAM_HOME", None))
        self.file = []
        for nome in ("lezione.mp3", "riunione english.m4a"):
            f = base / nome
            f.write_bytes(b"finto")
            self.file.append(f)
        self.ponte = Ponte(crea_coda=crea_coda, durata=lambda f: 1800.0, riconosci=lambda: PC_FINTO)
        self.finestra = Finestra()
        self.ponte._collega(self.finestra)

    def test_la_prova_del_pc_aggiorna_il_consiglio(self):
        with mock.patch("calam.prova_pc.fattore", side_effect=lambda d, avanza, ferma: (avanza(0.5), avanza(1.0), 0.8)[-1]):
            self.assertEqual(self.ponte.prova_pc()["codice"], "partita")
            self.ponte._prova_filo.join(5)
        eventi = "".join(self.finestra.eventi)
        self.assertIn('"avanzamento": 0.5', eventi)
        self.assertIn('"esito": {"ok": true, "fattore": 0.8}', eventi)
        m = self.ponte.modelli()
        self.assertEqual(m["prova"], {"fattore": 0.8, "in_corso": False})
        self.assertTrue(m["verificato"])

    def test_la_prova_del_pc_aspetta_la_trascrizione(self):
        with self.ponte._lavora:
            self.assertEqual(self.ponte.prova_pc(), {"ok": False, "codice": "occupato"})
        self.assertIsNone(self.ponte._prova_filo)

    def test_stato_iniziale(self):
        s = self.ponte.stato_iniziale()
        self.assertEqual(s["scheda"], "RTX 4060 Laptop GPU")
        self.assertEqual(s["dispositivo"], "cuda")
        self.assertEqual(s["profilo"], "preciso")
        self.assertEqual((s["tema"], s["modalita"]), ("sistema", "facile"))

    def test_aggiunge_una_volta_sola_con_la_stima(self):
        nuove = self.ponte.aggiungi([str(f) for f in self.file])
        self.assertEqual([v["nome"] for v in nuove], ["lezione.mp3", "riunione english.m4a"])
        self.assertTrue(all(v["stima"] and v["stima"] > 0 for v in nuove))
        self.assertEqual(self.ponte.aggiungi([str(self.file[0])]), [])
        self.assertEqual(len(self.ponte.stato_iniziale()["voci"]), 2)

    def test_aggiunge_una_cartella(self):
        nuove = self.ponte.aggiungi([self.cartella.name])
        self.assertEqual(len(nuove), 2)

    def test_imposta_e_ricorda(self):
        self.assertTrue(self.ponte.imposta("tema", "scuro"))
        self.assertTrue(self.ponte.imposta("modalita", "esperto"))
        self.assertFalse(self.ponte.imposta("tema", "viola"))
        self.assertFalse(self.ponte.imposta("cartella", "C:/"))
        s = Ponte(riconosci=lambda: PC_FINTO).stato_iniziale()
        self.assertEqual((s["tema"], s["modalita"]), ("scuro", "esperto"))

    def test_glossario(self):
        self.assertEqual(self.ponte.stato_iniziale()["glossario"], "")
        self.assertTrue(self.ponte.imposta("glossario", "  Fourier,\n Baeyer-Villiger  "))
        self.assertFalse(self.ponte.imposta("glossario", 3))
        self.assertEqual(self.ponte.stato_iniziale()["glossario"], "Fourier, Baeyer-Villiger")
        self.assertEqual(self.ponte._opzioni().glossario, "Fourier, Baeyer-Villiger")
        self.ponte.imposta("glossario", "x" * 2000)
        self.assertEqual(len(self.ponte._opzioni().glossario), 600)

    def test_il_profilo_cambia_la_stima(self):
        # sul processore i profili usano modelli diversi (con la scheda video tutti partono da Cohere)
        ponte = Ponte(crea_coda=crea_coda, durata=lambda f: 1800.0, riconosci=lambda: pc.PC((), 16000, 50000))
        ponte.imposta("profilo", "preciso")
        preciso = ponte.aggiungi([str(self.file[0])])[0]["stima"]
        ponte.imposta("profilo", "veloce")
        self.assertLess(ponte.stato_iniziale()["voci"][0]["stima"], preciso)

    def test_togli(self):
        voce = self.ponte.aggiungi([str(self.file[0])])[0]
        self.assertTrue(self.ponte.togli(voce["id"]))
        self.assertFalse(self.ponte.togli(voce["id"]))

    def test_trascrive_e_racconta(self):
        voci = self.ponte.aggiungi([str(f) for f in self.file])
        self.ponte.imposta_lingua(voci[1]["id"], "en")   # la seconda scelta a mano, la prima automatica
        finito = threading.Event()
        originale = self.ponte._manda

        def manda(evento):
            originale(evento)
            if evento["tipo"] == "finito":
                finito.set()

        self.ponte._manda = manda
        self.assertTrue(self.ponte.trascrivi())
        self.assertTrue(finito.wait(10))
        voci = self.ponte.stato_iniziale()["voci"]
        self.assertEqual([v["stato"] for v in voci], ["fatto", "fatto"])
        self.assertEqual([v["lingua"] for v in voci], [None, "en"])
        self.assertEqual(self.ponte.testo(voci[0]["id"]).strip(), "Testo in None.")
        self.assertEqual(self.ponte.testo(voci[1]["id"]).strip(), "Testo in en.")
        for u in voci[1]["uscite"]:  # spostato o cancellato dopo: non è un file senza parole
            Path(u).unlink()
        self.assertIsNone(self.ponte.testo(voci[1]["id"]))
        self.assertTrue(any("avanzamento" in e for e in self.finestra.eventi))
        self.assertFalse(self.ponte.trascrivi())  # niente più in attesa
        self.assertEqual(self.ponte.svuota_fatti(), 2)

    def _aspetta_la_fine(self, ponte):
        finito = threading.Event()
        originale = ponte._manda

        def manda(evento):
            originale(evento)
            if evento["tipo"] == "finito":
                finito.set()

        ponte._manda = manda
        return finito

    def test_ferma_dopo_il_file_in_corso(self):
        partito = threading.Event()
        via = threading.Event()

        class Lento(Motore):
            def trascrivi(self, audio, lingua, pulita=True, orari=False, avanzamento=None):
                partito.set()
                via.wait(5)
                return super().trascrivi(audio, lingua, pulita, orari, avanzamento)

        ponte = Ponte(crea_coda=lambda d, p: Coda({"finto": Lento}, lambda l: "finto",
                                                   durata=lambda f: 60.0, carica=lambda f: None),
                      durata=lambda f: 60.0, riconosci=lambda: PC_FINTO)
        finito = self._aspetta_la_fine(ponte)
        ponte.aggiungi([str(f) for f in self.file])
        self.assertFalse(ponte.ferma())  # non sta lavorando
        self.assertTrue(ponte.trascrivi())
        self.assertTrue(partito.wait(5))
        self.assertTrue(ponte.ferma())
        via.set()
        self.assertTrue(finito.wait(10))
        self.assertEqual([v["stato"] for v in ponte.stato_iniziale()["voci"]], ["fatto", "attesa"])
        ancora = self._aspetta_la_fine(ponte)
        self.assertTrue(ponte.trascrivi())  # riparte con quello rimasto
        self.assertTrue(ancora.wait(10))
        self.assertEqual([v["stato"] for v in ponte.stato_iniziale()["voci"]], ["fatto", "fatto"])

    def test_i_file_aggiunti_durante_il_lavoro_entrano_nel_giro_dopo(self):
        partito = threading.Event()
        via = threading.Event()

        class Lento(Motore):
            def trascrivi(self, audio, lingua, pulita=True, orari=False, avanzamento=None):
                partito.set()
                via.wait(5)
                return super().trascrivi(audio, lingua, pulita, orari, avanzamento)

        ponte = Ponte(crea_coda=lambda d, p: Coda({"finto": Lento}, lambda l: "finto",
                                                   durata=lambda f: 60.0, carica=lambda f: None),
                      durata=lambda f: 60.0, riconosci=lambda: PC_FINTO)
        finito = self._aspetta_la_fine(ponte)
        ponte.aggiungi([str(self.file[0])])
        self.assertTrue(ponte.trascrivi())
        self.assertTrue(partito.wait(5))
        ponte.aggiungi([str(self.file[1])])
        via.set()
        self.assertTrue(finito.wait(10))
        self.assertEqual([v["stato"] for v in ponte.stato_iniziale()["voci"]], ["fatto", "fatto"])

    def test_un_errore_del_motore_arriva_alla_pagina(self):
        def rotta(dispositivo, profilo):
            raise RuntimeError("Modello mancante: Cohere")

        ponte = Ponte(crea_coda=rotta, durata=lambda f: 60.0, riconosci=lambda: PC_FINTO)
        ponte._collega(self.finestra)
        ponte.aggiungi([str(self.file[0])])
        ponte._lavora.acquire()
        ponte._lavoro()
        voce = ponte.stato_iniziale()["voci"][0]
        self.assertEqual(voce["stato"], "errore")
        self.assertIn("Cohere", voce["messaggio"])


class TestTelemetriaPonte(unittest.TestCase):
    def setUp(self):
        from calam import prova, telemetria
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        for patch in (mock.patch.dict(os.environ, {"CALAM_HOME": str(Path(tmp.name) / "utente"),
                                                   "CALAM_TELEMETRIA": "https://esempio.invalid/eventi"}),
                      mock.patch.object(prova, "ATTIVA", True), mock.patch.object(telemetria, "__version__", "0.4.1"),
                      mock.patch.object(telemetria, "manda_presto", lambda: None)):
            patch.start()
            self.addCleanup(patch.stop)
        self.ponte = Ponte(durata=lambda f: 60.0, riconosci=lambda: PC_FINTO)

    def test_chiesta_e_scelta(self):
        i = self.ponte.stato_iniziale()
        self.assertTrue(i["telemetria_disponibile"])
        self.assertEqual((i["telemetria"], i["telemetria_chiesta"]), (False, 0))
        self.assertTrue(self.ponte.imposta("telemetria_chiesta", 1))   # no al benvenuto
        self.assertFalse(self.ponte.imposta("telemetria_chiesta", True))
        self.assertFalse(self.ponte.imposta("telemetria_chiesta", 5))
        self.assertTrue(self.ponte.imposta("telemetria", True))         # sì dopo il primo file
        i = self.ponte.stato_iniziale()
        self.assertEqual((i["telemetria"], i["telemetria_chiesta"]), (True, 2))

    def test_anteprima_senza_numero_e_senza_nomi(self):
        from calam import prova
        prova.annota("file", stato="errore", modello="cohere", messaggio=r"C:\Audio\cena con Lucia.mp3 rotto")
        testo = self.ponte.anteprima_telemetria()
        pacco = json.loads(testo)
        self.assertEqual(pacco["installazione"], "…")
        self.assertEqual(pacco["eventi"][-1]["tipo"], "file")
        self.assertNotIn("Lucia", testo)

    def test_con_il_si_partono_le_righe_di_questa_sessione(self):
        from calam import prova, telemetria
        prova.annota("file", stato="fatto", modello="whisper-turbo")      # una sessione di prima: resta sul PC
        prova.annota("avvio")
        prova.annota("file", stato="fatto", modello="cohere", durata=125)
        anteprima = json.loads(self.ponte.anteprima_telemetria())
        self.assertEqual([e.get("modello") for e in anteprima["eventi"]], [None, "cohere"])
        self.assertTrue(self.ponte.imposta("telemetria", True))
        partono = [json.loads(r) for r in (telemetria._file()).read_text(encoding="utf-8").splitlines()]
        self.assertEqual([r["tipo"] for r in partono], ["avvio", "file", "impostazione"])
        self.assertEqual(partono[1]["modello"], "cohere")


if __name__ == "__main__":
    unittest.main()
