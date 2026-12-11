import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

from calam import audio


@unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"), "serve ffmpeg")
class LeggiAudio(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls._tmp = tempfile.TemporaryDirectory()
        cls.dir = Path(cls._tmp.name)
        cls.suono = cls.dir / "tono.m4a"
        subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "sine=frequency=440:duration=3:sample_rate=44100",
                        "-ac", "2", str(cls.suono)], check=True)

    @classmethod
    def tearDownClass(cls):
        cls._tmp.cleanup()

    def test_durata(self):
        self.assertAlmostEqual(audio.durata(self.suono), 3.0, delta=0.1)

    def test_sedici_khz_mono(self):
        a = audio.carica(self.suono)
        self.assertAlmostEqual(a.size / audio.FREQUENZA, 3.0, delta=0.1)
        self.assertLessEqual(abs(a).max(), 1.0)

    def test_solo_un_tratto(self):
        a = audio.carica(self.suono, inizio=1.0, lunghezza=1.5)
        self.assertAlmostEqual(a.size / audio.FREQUENZA, 1.5, delta=0.05)

    def test_file_rotto(self):
        rotto = self.dir / "rotto.mp4"
        rotto.write_bytes(b"non sono un video")
        with self.assertRaises(audio.AudioIllegibile):
            audio.durata(rotto)
        with self.assertRaises(audio.AudioIllegibile):
            audio.carica(rotto)

    def test_raccogli_cartelle_e_file(self):
        with tempfile.TemporaryDirectory() as d:
            cartella = Path(d)
            suono = cartella / "a.mp3"
            suono.write_bytes(b"0")
            (cartella / "note.txt").write_text("x")
            testo = cartella / "a.txt"
            testo.write_text("trascrizione")
            self.assertEqual(audio.raccogli([cartella, suono, self.suono, testo]), [suono, self.suono])


if __name__ == "__main__":
    unittest.main()
