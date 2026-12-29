import tempfile
import unittest
from datetime import datetime
from pathlib import Path

from calam import uscite
from calam.segmenti import Parola, Segmento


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
    SEGMENTI = [Segmento(0, 3, " Ciao. "), Segmento(3, 5, ""), Segmento(65, 68, "Come va?")]

    def test_un_paragrafo_per_blocco_senza_vuoti(self):
        self.assertEqual(uscite.testo_semplice(self.SEGMENTI), "Ciao.\n\nCome va?\n")

    def test_orari(self):
        self.assertEqual(uscite.testo_orari(self.SEGMENTI), "[00:00:00] Ciao.\n\n[00:01:05] Come va?\n")

    def test_srt(self):
        s = Segmento(3661.5, 3663, "Ciao a tutti.", (Parola(3661.5, 3662, "Ciao"), Parola(3662, 3662.4, "a"),
                                                   Parola(3662.4, 3663, "tutti.")))
        self.assertEqual(uscite.testo_srt([s]), "1\n01:01:01,500 --> 01:01:03,000\nCiao a tutti.\n")

    def test_nome_del_file_con_orari(self):
        with tempfile.TemporaryDirectory() as d:
            f = uscite.FORMATI["orari"]
            p = uscite.percorso_libero(Path(d) / "a.mp4", f.estensione, None, f.suffisso)
            self.assertEqual(p.name, "a - orari.txt")

    def test_intestazione_solo_se_chiesta(self):
        i = uscite.Intestazione("Cohere Transcribe 2.0", "it", datetime(2026, 12, 11, 23, 5), "a.mp4")
        testo = uscite.testo_semplice([Segmento(0, 1, "Ciao.")], "it", i)
        self.assertTrue(testo.startswith("Trascritto con Calam · Cohere Transcribe 2.0 · lingua it · 11/12/2026 23:05"))
        self.assertTrue(testo.endswith("\n\nCiao.\n"))

    def test_segni_sui_tratti_incerti(self):
        segmenti = [Segmento(0, 20, "Prima.", incerte=0.0), Segmento(30, 100, "Forse.", incerte=0.4),
                    Segmento(110, 130, "Dopo.", incerte=0.0)]
        segni = uscite.Segni(((30, 100),))
        riga = "[Da 00:00:30 a 00:01:40 audio poco chiaro: testo da ricontrollare]"
        self.assertEqual(uscite.testo_semplice(segmenti, segni=segni),
                         f"Prima.\n\n{riga}\n\nForse.\n\n[Fine del tratto poco chiaro]\n\nDopo.\n")
        self.assertIn(f"{riga}\n\n[00:00:30] Forse.\n\n[Fine", uscite.testo_orari(segmenti, segni=segni))
        self.assertIn("[From 00:00:30 to 00:01:40", uscite.testo_semplice(segmenti, segni=uscite.Segni(((30, 100),), "en")))
        self.assertEqual(uscite.testo_srt(segmenti, segni=segni), uscite.testo_srt(segmenti))
        # corretto a mano: non è più incerto, e le righe spariscono
        segmenti[1] = Segmento(30, 100, "Certo.")
        self.assertEqual(uscite.testo_semplice(segmenti, segni=segni), "Prima.\n\nCerto.\n\nDopo.\n")

    def test_scrivi_senza_lasciare_file_parziali(self):
        with tempfile.TemporaryDirectory() as d:
            p = uscite.scrivi(Path(d) / "sotto" / "a.txt", "testo è\n")
            self.assertEqual(p.read_text(encoding="utf-8"), "testo è\n")
            self.assertEqual([f.name for f in p.parent.iterdir()], ["a.txt"])


if __name__ == "__main__":
    unittest.main()
