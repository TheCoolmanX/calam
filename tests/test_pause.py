import unittest

from calam.pause import unisci


class Unisci(unittest.TestCase):
    def test_tratti_vicini_insieme_fino_al_massimo(self):
        parlato = [(0, 10), (12, 20), (22, 35), (40, 45)]
        self.assertEqual(unisci(parlato, 30), [(0, 20), (22, 45)])

    def test_tratto_singolo_lungo_resta_intero(self):
        self.assertEqual(unisci([(0, 50), (55, 60)], 30), [(0, 50), (55, 60)])

    def test_niente_parlato(self):
        self.assertEqual(unisci([], 30), [])


if __name__ == "__main__":
    unittest.main()
