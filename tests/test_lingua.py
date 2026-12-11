import unittest

import numpy as np

from calam.lingua import Lingua, combina, muto, tratti


class Tratti(unittest.TestCase):
    def test_file_corto_ascoltato_tutto(self):
        self.assertEqual(tratti(150.0), [[(0.0, 150.0)]])

    def test_inizio_meta_fine(self):
        t = tratti(3600.0)
        self.assertEqual([round(prove[0][0]) for prove in t], [330, 1770, 3210])
        self.assertTrue(all(l == 60.0 for prove in t for _, l in prove))

    def test_se_muto_prova_piu_in_la(self):
        fine = tratti(3600.0)[2]
        self.assertEqual([round(i) for i, _ in fine], [3210, 3030, 3390, 2850, 3540])

    def test_mai_oltre_la_fine(self):
        for durata in (181.0, 200.0, 1000.0):
            for prove in tratti(durata):
                for inizio, lunghezza in prove:
                    self.assertGreaterEqual(inizio, 0)
                    self.assertLessEqual(inizio + lunghezza, durata + 1e-9)

    def test_muto(self):
        self.assertTrue(muto(np.zeros(16000, dtype=np.float32)))
        self.assertTrue(muto(np.full(16000, 0.0002, dtype=np.float32)))
        self.assertFalse(muto(np.full(16000, 0.05, dtype=np.float32)))


class Combina(unittest.TestCase):
    def test_lingua_prevalente(self):
        l = combina([[("it", 0.9), ("en", 0.1)], [("en", 0.6), ("it", 0.4)], [("it", 0.95), ("en", 0.05)]])
        self.assertEqual(l.codice, "it")
        self.assertAlmostEqual(l.sicurezza, 0.75)
        self.assertEqual(l.tratti, ("it", "en", "it"))
        self.assertTrue(l.mista)
        self.assertFalse(l.incerta)

    def test_incerta_se_probabilita_bassa(self):
        self.assertTrue(combina([[("it", 0.35), ("es", 0.33)]]).incerta)

    def test_incerta_se_nessuna_lingua_prevale(self):
        l = combina([[("it", 0.9)], [("en", 0.9)], [("it", 0.5)], [("en", 0.6)]])
        self.assertTrue(l.incerta)

    def test_misto_con_lingua_prevalente_non_incerto(self):
        # lezione in inglese con due finestre in italiano (pausa, domande): vince l'inglese senza chiedere
        l = combina([[("en", 0.8), ("it", 0.2)]] * 4 + [[("it", 0.7), ("en", 0.3)]] * 2)
        self.assertEqual(l.codice, "en")
        self.assertTrue(l.mista)
        self.assertFalse(l.incerta)

    def test_niente_tratti(self):
        with self.assertRaises(ValueError):
            combina([])

    def test_sicura(self):
        self.assertFalse(Lingua("en", 0.99).incerta)


if __name__ == "__main__":
    unittest.main()
