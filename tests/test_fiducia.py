import unittest

from calam.fiducia import giudica
from calam.segmenti import Segmento


def pezzi(*quote, parole=60, durata=35.0):
    """Pezzi d'audio contigui come quelli di Cohere, ognuno con la sua quota di parole incerte."""
    testo = " ".join(f"parola{k}" for k in range(parole))
    return [Segmento(i * durata, (i + 1) * durata, testo, incerte=q) for i, q in enumerate(quote)]


class Giudica(unittest.TestCase):
    """Soglie dalla taratura del 15/12: vedi fiducia.py."""

    def test_audio_buono_nessun_avviso(self):
        g = giudica(pezzi(0.0, 0.01, 0.02, 0.14, 0.01, *[0.0] * 5))   # 1,8% sul file, un pezzo al 14%: come la lezione più incerta
        self.assertEqual((g.avviso, g.tratti), (None, ()))

    def test_lingua_che_cohere_non_conosce(self):
        self.assertEqual(giudica(pezzi(0.05, 0.09, 0.07, 0.08)).avviso, "lingua")   # come il turco: 7,4%

    def test_audio_difficile_sul_file(self):
        g = giudica(pezzi(0.03, 0.05, 0.02, 0.04))
        self.assertEqual((g.avviso, g.tratti), ("difficile", ()))

    def test_tratto_incerto_di_almeno_un_minuto(self):
        g = giudica(pezzi(*[0.0] * 20, 0.2, 0.3, *[0.0] * 20))
        self.assertEqual(g.avviso, "difficile")
        self.assertEqual(g.tratti, ((700.0, 770.0),))

    def test_un_pezzo_incerto_da_solo_non_basta(self):
        self.assertIsNone(giudica(pezzi(*[0.0] * 20, 0.3, *[0.0] * 20)).avviso)   # un applauso, un rumore

    def test_senza_misura_o_con_poco_testo_non_giudica(self):
        self.assertIsNone(giudica([Segmento(0, 35, "una frase qualsiasi")]))   # Whisper, Parakeet
        self.assertIsNone(giudica(pezzi(0.9, parole=10)))


if __name__ == "__main__":
    unittest.main()
