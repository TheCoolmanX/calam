import unittest

from calam.segmenti import Parola
from calam.segmenti import unisci_pezzi


class UnisciPezzi(unittest.TestCase):
    def test_apostrofo(self):
        parole = unisci_pezzi([(0.0, 0.2, " non"), (0.2, 0.3, " è"), (0.3, 0.4, " l"), (0.4, 0.9, "'esperto.")])
        self.assertEqual([p.testo for p in parole], ["non", "è", "l'esperto."])
        self.assertEqual(parole[-1], Parola(0.3, 0.9, "l'esperto."))

    def test_prima_parola_senza_spazio(self):
        self.assertEqual([p.testo for p in unisci_pezzi([(0, 1, "Ciao"), (1, 2, " a"), (2, 3, " ")])], ["Ciao", "a"])

    def test_scarto(self):
        self.assertEqual(unisci_pezzi([(1.0, 2.0, " Ciao")], scarto=60), (Parola(61.0, 62.0, "Ciao"),))


if __name__ == "__main__":
    unittest.main()
