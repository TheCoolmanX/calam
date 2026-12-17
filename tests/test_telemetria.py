import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from calam import impostazioni, prova, telemetria


class Risposta:
    def __init__(self, status=200):
        self.status = status

    def __enter__(self):
        return self

    def __exit__(self, *_):
        return False


class TestTelemetria(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        for patch in (mock.patch.dict(os.environ, {"CALAM_HOME": str(Path(self.tmp.name) / "utente"),
                                                   "CALAM_TELEMETRIA": "https://esempio.invalid/eventi"}),
                      mock.patch.object(prova, "ATTIVA", True),
                      mock.patch.object(telemetria, "__version__", "0.4.1"),
                      mock.patch.object(telemetria, "manda_presto", lambda: None)):  # niente fili nei test
            patch.start()
            self.addCleanup(patch.stop)
        self.mandati = []

    def apri(self, status=200):
        def apri(richiesta, timeout):
            self.mandati.append(json.loads(richiesta.data))
            return Risposta(status)
        return apri

    def test_spenta_di_base_non_tiene_niente(self):
        self.assertTrue(telemetria.disponibile())
        self.assertFalse(telemetria.accesa())
        prova.annota("file", stato="fatto", modello="cohere")
        self.assertEqual(telemetria.manda(self.apri()), 0)
        self.assertEqual(self.mandati, [])

    def test_accesa_manda_le_righe_pulite_e_il_numero(self):
        telemetria.accendi(True)
        numero = impostazioni.leggi()["installazione"]
        telemetria.pc(memoria_gb=16, schede=[{"nome": "RTX 4060", "memoria_mb": 8188, "driver": "590"}])
        prova.annota("file", stato="errore", modello="cohere", durata=3600,
                     messaggio=r"C:\Audio\riunione con Mario.mp3 non si apre")
        prova.annota("avvio")
        self.assertEqual(telemetria.manda(self.apri()), 2)
        pacco = self.mandati[0]
        self.assertEqual(pacco["installazione"], numero)
        self.assertEqual(pacco["versione"], "0.4.1")
        self.assertEqual(pacco["pc"]["memoria_gb"], 16)
        self.assertEqual([e["tipo"] for e in pacco["eventi"]], ["file", "avvio"])
        self.assertNotIn("Mario", json.dumps(pacco))
        self.assertEqual(telemetria.manda(self.apri()), 0, "partite, non ripartono")

    def test_senza_rete_restano_per_la_volta_dopo(self):
        telemetria.accendi(True)
        prova.annota("avvio")

        def giu(richiesta, timeout):
            raise OSError("niente rete")

        self.assertEqual(telemetria.manda(giu), 0)
        self.assertEqual(telemetria.manda(self.apri(500)), 0)
        prova.annota("file", stato="fatto")
        self.assertEqual(telemetria.manda(self.apri()), 2)
        self.assertEqual([e["tipo"] for e in self.mandati[-1]["eventi"]], ["avvio", "file"])

    def test_spegnere_cancella_numero_e_righe(self):
        telemetria.accendi(True)
        prova.annota("avvio")
        telemetria.accendi(False)
        self.assertIsNone(impostazioni.leggi()["installazione"])
        telemetria.accendi(True)
        self.assertEqual(telemetria.manda(self.apri()), 0)
        prova.annota("avvio")
        telemetria.manda(self.apri())
        self.assertNotEqual(self.mandati[-1]["installazione"], None)

    def test_solo_nelle_versioni_0_e_con_il_servizio(self):
        with mock.patch.object(telemetria, "__version__", "1.0.0"):
            self.assertFalse(telemetria.disponibile())
        with mock.patch.dict(os.environ, {"CALAM_TELEMETRIA": ""}), mock.patch.object(telemetria, "INDIRIZZO", ""):
            self.assertFalse(telemetria.disponibile())

    def test_a_gruppi(self):
        telemetria.accendi(True)
        for _ in range(telemetria.PER_VOLTA + 5):
            prova.annota("avvio")
        self.assertEqual(telemetria.manda(self.apri()), telemetria.PER_VOLTA + 5)
        self.assertEqual([len(p["eventi"]) for p in self.mandati], [telemetria.PER_VOLTA, 5])


if __name__ == "__main__":
    unittest.main()
