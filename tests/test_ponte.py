"""Il ponte tra la finestra e il motore, con motori finti: niente modelli, niente pywebview."""

import os
import tempfile
import threading
import unittest
from pathlib import Path

from calam import pc
from calam.coda import Coda
from calam.interfaccia.ponte import Ponte
from calam.lingua import Lingua
from calam.segmenti import Segmento


class Riconoscitore:
    def rileva(self, file, durata):
        return Lingua("en" if "english" in file.name else "it", 0.98)

    def chiudi(self):
        pass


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
    return Coda(Riconoscitore, {"finto": Motore}, lambda lingua: "finto",
                durata=lambda f: 60.0, carica=lambda f: None)


PC_FINTO = pc.PC((pc.SchedaVideo("NVIDIA GeForce RTX 4060 Laptop GPU", 8188, "1"),), 16000, 50000)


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
        from unittest import mock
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

    def test_la_lingua_con_il_whisper_gia_caricato(self):
        class Whisper:
            modello_whisper = object()
            def chiudi(self): pass
        creati = []
        crea = lambda: creati.append(1) or "suo"  # noqa: E731
        self.ponte._caldi.prendi("whisper-large", Whisper)
        r = self.ponte._riconoscitore(crea, "cuda")
        self.assertIs(r._modello, Whisper.modello_whisper)
        r.chiudi()
        self.assertEqual(self.ponte._caldi.nome, "whisper-large")  # resta caricato
        self.assertEqual(creati, [])

        class Cohere:
            def chiudi(self): pass
        self.ponte._caldi.prendi("cohere", Cohere)
        self.assertEqual(self.ponte._riconoscitore(crea, "cuda"), "suo")
        self.assertIsNone(self.ponte._caldi.nome)  # lasciato prima di caricare il riconoscitore
        self.assertEqual(creati, [1])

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
        self.ponte.aggiungi([str(f) for f in self.file])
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
        self.assertEqual([v["lingua"] for v in voci], ["it", "en"])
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

        ponte = Ponte(crea_coda=lambda d, p: Coda(Riconoscitore, {"finto": Lento}, lambda l: "finto",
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

        ponte = Ponte(crea_coda=lambda d, p: Coda(Riconoscitore, {"finto": Lento}, lambda l: "finto",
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


if __name__ == "__main__":
    unittest.main()
