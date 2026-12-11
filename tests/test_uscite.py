import tempfile
import unittest
from datetime import datetime
from pathlib import Path

from calam import uscite


class PercorsoLibero(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self._tmp.name)
        self.audio = self.dir / "Lezione 18-11.mp4"

    def tearDown(self):
        self._tmp.cleanup()

    def test_stesso_nome_accanto_all_audio(self):
        self.assertEqual(uscite.percorso_libero(self.audio), self.dir / "Lezione 18-11.txt")

    def test_non_sovrascrive(self):
        (self.dir / "Lezione 18-11.txt").write_text("x")
        (self.dir / "Lezione 18-11 (2).txt").write_text("x")
        self.assertEqual(uscite.percorso_libero(self.audio), self.dir / "Lezione 18-11 (3).txt")

    def test_nomi_con_piu_punti(self):
        audio = self.dir / "Pizzeria San Carlo.m4a.mp4"
        self.assertEqual(uscite.percorso_libero(audio), self.dir / "Pizzeria San Carlo.m4a.txt")

    def test_altra_cartella(self):
        altra = self.dir / "testi"
        self.assertEqual(uscite.percorso_libero(self.audio, ".srt", altra), altra / "Lezione 18-11.srt")


class Testo(unittest.TestCase):
    def test_un_paragrafo_per_pezzo_senza_vuoti(self):
        self.assertEqual(uscite.testo_semplice([" Ciao. ", "", "  ", "Come va?"]), "Ciao.\n\nCome va?\n")

    def test_intestazione_solo_se_chiesta(self):
        i = uscite.Intestazione("Cohere Transcribe 2.0", "it", datetime(2026, 12, 11, 23, 5), "a.mp4")
        testo = uscite.testo_semplice(["Ciao."], i)
        self.assertTrue(testo.startswith("Trascritto con Calam · Cohere Transcribe 2.0 · lingua it · 11/12/2026 23:05"))
        self.assertTrue(testo.endswith("\n\nCiao.\n"))

    def test_scrivi_senza_lasciare_file_parziali(self):
        with tempfile.TemporaryDirectory() as d:
            p = uscite.scrivi(Path(d) / "sotto" / "a.txt", "testo è\n")
            self.assertEqual(p.read_text(encoding="utf-8"), "testo è\n")
            self.assertEqual([f.name for f in p.parent.iterdir()], ["a.txt"])


if __name__ == "__main__":
    unittest.main()
