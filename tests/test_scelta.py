import unittest

from calam.scelta import COHERE, PARAKEET, WHISPER, motore_per

WHISPER_LINGUE = frozenset({"it", "en", "fi", "sv"})


class Scelta(unittest.TestCase):
    def test_con_scheda_video(self):
        self.assertEqual(motore_per("it", "cuda", whisper=WHISPER_LINGUE), COHERE)
        self.assertEqual(motore_per("fi", "cuda", whisper=WHISPER_LINGUE), WHISPER)

    def test_senza_scheda_video(self):
        self.assertEqual(motore_per("it", "cpu", whisper=WHISPER_LINGUE), PARAKEET)
        self.assertEqual(motore_per("ja", "cpu", whisper=WHISPER_LINGUE | {"ja"}), WHISPER)
        self.assertEqual(motore_per("fi", "cpu", whisper=WHISPER_LINGUE), PARAKEET)

    def test_scelto_da_chi_usa_calam(self):
        self.assertEqual(motore_per("it", "cuda", WHISPER, whisper=WHISPER_LINGUE), WHISPER)
        self.assertIsNone(motore_per("fi", "cuda", COHERE, whisper=WHISPER_LINGUE))
        self.assertEqual(motore_per("it", "cuda", PARAKEET, whisper=WHISPER_LINGUE), PARAKEET)
        self.assertIsNone(motore_per("ja", "cuda", PARAKEET, whisper=WHISPER_LINGUE))

    def test_lingua_sconosciuta(self):
        self.assertIsNone(motore_per("xx", "cuda", whisper=WHISPER_LINGUE))


if __name__ == "__main__":
    unittest.main()
