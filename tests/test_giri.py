import unittest

from calam import giri
from calam.segmenti import Parola, Segmento


class TestGiri(unittest.TestCase):
    def test_parola_ripetuta_tante_volte(self):
        testo = "One minute, 81 degrees. " + "acidic " * 40 + "Carbon chloride, practically ambient."
        self.assertTrue(giri.ha_giro(testo))
        self.assertEqual(giri.togli(testo), "One minute, 81 degrees. acidic Carbon chloride, practically ambient.")

    def test_frase_corta_ripetuta(self):
        testo = "used by " + "the by " * 30 + "the black."
        self.assertEqual(giri.togli(testo), "used by the black.")

    def test_giri_misti_in_piu_passate(self):
        testo = "Acidic " + "acidic " * 20 + "acid " + "acidic " * 10 + "acid " * 8 + "Carbon."
        self.assertEqual(giri.togli(testo), "Acidic acid acidic acid Carbon.")

    def test_frase_lunga_tre_volte(self):
        frase = "Chloroform, its polarity is much lower, just looking at it. "
        testo = "Polar molecule. " + frase * 3 + "Okay."
        # 10 parole: oltre le 8, resta com'è; una frase di 5 ripetuta 3 volte invece è un giro
        self.assertFalse(giri.ha_giro(testo))
        self.assertEqual(giri.togli("Yes. " + "which kind of information? " * 3 + "Okay."), "Yes. which kind of information? Okay.")

    def test_ripetizioni_normali_restano(self):
        for testo in ("much, much, much, much lower", "no, no, no, no, no", "one, two, three, four, five, six",
                      "Okay. Okay, we said okay. Okay."):
            self.assertFalse(giri.ha_giro(testo), testo)
            self.assertEqual(giri.togli(testo), testo)

    def test_segmenti_con_parole(self):
        parole = tuple(Parola(i, i + 0.5, p) for i, p in enumerate(["Hello"] + ["acid"] * 10 + ["world."]))
        s = Segmento(0, 12, "Hello " + "acid " * 10 + "world.", parole)
        normale = Segmento(12, 20, "Nothing to change here.")
        fuori = giri.senza_giri([s, normale])
        self.assertEqual(fuori[0].testo, "Hello acid world.")
        self.assertEqual([p.testo for p in fuori[0].parole], ["Hello", "acid", "world."])
        self.assertEqual(fuori[0].parole[2].inizio, 11)
        self.assertIs(fuori[1], normale)


if __name__ == "__main__":
    unittest.main()
