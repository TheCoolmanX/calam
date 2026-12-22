import os
import subprocess
import tempfile
import unittest
from unittest import mock

from calam import catalogo, pc


class NvidiaSmi(unittest.TestCase):
    def test_legge_le_schede(self):
        testo = "NVIDIA GeForce RTX 4060 Laptop GPU, 8188, 621.40\nNVIDIA T400, 2048, 621.40\n"
        schede = pc.leggi_nvidia_smi(testo)
        self.assertEqual(schede[0], pc.SchedaVideo("NVIDIA GeForce RTX 4060 Laptop GPU", 8188, "621.40"))
        self.assertEqual(len(schede), 2)

    def test_righe_strane_ignorate(self):
        self.assertEqual(pc.leggi_nvidia_smi("No devices were found\n"), ())


    def test_se_non_risponde_non_vuol_dire_che_non_c_e(self):
        def esito(codice, testo=""):
            return mock.patch.object(pc.subprocess, "run",
                                     return_value=subprocess.CompletedProcess([], codice, testo, ""))

        with esito(9):
            self.assertIsNone(pc.chiedi_schede())
            self.assertEqual(pc.schede_nvidia(), ())
        with esito(0, "RTX, 8188, 1\n"):
            self.assertEqual(pc.chiedi_schede(), (pc.SchedaVideo("RTX", 8188, "1"),))
        with mock.patch.object(pc.subprocess, "run", side_effect=FileNotFoundError):
            self.assertEqual(pc.chiedi_schede(), ())
        with mock.patch.object(pc.subprocess, "run", side_effect=subprocess.TimeoutExpired("nvidia-smi", 15)):
            self.assertIsNone(pc.chiedi_schede())

    def test_si_ricordano(self):
        with tempfile.TemporaryDirectory() as d, mock.patch.dict(os.environ, {"CALAM_HOME": d}):
            self.assertEqual(pc.schede_ricordate(), ())
            schede = (pc.SchedaVideo("RTX", 8188, "1"),)
            pc.ricorda_schede(schede)
            self.assertEqual(pc.schede_ricordate(), schede)
            for rovinato in ("{", '[{"nome": "x"}]', "3"):
                pc._file_schede().write_text(rovinato, encoding="utf-8")
                self.assertEqual(pc.schede_ricordate(), ())


class Consigli(unittest.TestCase):
    def _pc(self, *memorie):
        return pc.PC(tuple(pc.SchedaVideo(f"GPU {m}", m, "1") for m in memorie), 16000, 50000)

    def test_con_scheda_video_cohere(self):
        servono, facoltativi = pc.consigliati(self._pc(2048, 8188))
        self.assertEqual(servono, (catalogo.COHERE,))   # la lingua la riconosce Cohere: nient'altro
        self.assertEqual(facoltativi, (catalogo.WHISPER_LARGE,))

    def test_scheda_piccola_come_senza(self):
        for p in (self._pc(4096), self._pc()):
            servono, facoltativi = pc.consigliati(p)
            self.assertEqual(servono, (catalogo.COHERE_NANO,))
            self.assertEqual(facoltativi, (catalogo.COHERE, catalogo.PARAKEET, catalogo.WHISPER_TURBO))
        servono, facoltativi = pc.consigliati(pc.PC((), 8000, 50000))
        self.assertEqual(facoltativi, (catalogo.PARAKEET, catalogo.WHISPER_TURBO))  # 8 GB: niente Cohere intero

    def test_le_lingue_segnate_aggiungono_i_modelli(self):
        servono, _ = pc.consigliati(self._pc(), ["it", "ro", "sw"])
        self.assertEqual(servono, (catalogo.COHERE_NANO, catalogo.PARAKEET, catalogo.WHISPER_TURBO))
        servono, facoltativi = pc.consigliati(self._pc(8188), ["en", "ro"])
        self.assertEqual(servono, (catalogo.COHERE, catalogo.WHISPER_LARGE))
        self.assertEqual(facoltativi, ())
        servono, _ = pc.consigliati(self._pc(), ["it"], "preciso")   # 16 GB: Cohere intero
        self.assertEqual(servono, (catalogo.COHERE,))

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
