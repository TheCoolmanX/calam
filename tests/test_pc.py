import unittest

from calam import catalogo, pc


class NvidiaSmi(unittest.TestCase):
    def test_legge_le_schede(self):
        testo = "NVIDIA GeForce RTX 4060 Laptop GPU, 8188, 621.40\nNVIDIA T400, 2048, 621.40\n"
        schede = pc.leggi_nvidia_smi(testo)
        self.assertEqual(schede[0], pc.SchedaVideo("NVIDIA GeForce RTX 4060 Laptop GPU", 8188, "621.40"))
        self.assertEqual(len(schede), 2)

    def test_righe_strane_ignorate(self):
        self.assertEqual(pc.leggi_nvidia_smi("No devices were found\n"), ())


class Consigli(unittest.TestCase):
    def _pc(self, *memorie):
        return pc.PC(tuple(pc.SchedaVideo(f"GPU {m}", m, "1") for m in memorie), 16000, 50000)

    def test_con_scheda_video_cohere(self):
        servono, facoltativi = pc.consigliati(self._pc(2048, 8188))
        self.assertEqual(servono, (catalogo.COHERE, catalogo.WHISPER_TURBO))
        self.assertEqual(facoltativi, (catalogo.WHISPER_LARGE,))

    def test_scheda_piccola_come_senza(self):
        for p in (self._pc(4096), self._pc()):
            servono, facoltativi = pc.consigliati(p)
            self.assertEqual(servono, (catalogo.COHERE_NANO, catalogo.WHISPER_TURBO))
            self.assertEqual(facoltativi, (catalogo.COHERE, catalogo.WHISPER_SMALL))
        servono, facoltativi = pc.consigliati(pc.PC((), 8000, 50000))
        self.assertEqual(facoltativi, (catalogo.WHISPER_SMALL,))  # 8 GB: Cohere intero non si propone

    def test_ram_letta(self):
        self.assertGreater(pc.ram_mb(), 0)


class Catalogo(unittest.TestCase):
    def test_per_nome(self):
        self.assertIs(catalogo.per_nome(" Cohere "), catalogo.COHERE)
        with self.assertRaises(catalogo.ModelloSconosciuto):
            catalogo.per_nome("gpt")

    def test_nomi_unici(self):
        self.assertEqual(len(set(catalogo.NOMI)), len(catalogo.CATALOGO))


if __name__ == "__main__":
    unittest.main()
