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

    def _crea(self, nome, *argomenti):
        file = self.dir / nome
        subprocess.run(["ffmpeg", "-v", "error", "-y", *argomenti, str(file)], check=True)
        return file

    def _tronca(self, file, nome):
        corto = self.dir / nome
        dati = file.read_bytes()
        corto.write_bytes(dati[: len(dati) // 2])
        return corto

    def test_video_senza_audio(self):
        video = self._crea("muto.mp4", "-f", "lavfi", "-i", "testsrc=d=2:s=64x48", "-c:v", "libx264")
        with self.assertRaises(audio.SenzaAudio) as e:
            audio.durata(video)
        self.assertEqual(e.exception.codice, "senza_audio")
        with self.assertRaises(audio.SenzaAudio):
            audio.carica(video)

    def test_file_troncati(self):
        """mp3, m4a e wav tagliati a metà: la durata dichiarata resta quella intera, l'audio letto è la metà."""
        sine = ["-f", "lavfi", "-i", "sine=f=440:d=30", "-ar", "16000"]
        interi = [self._crea("lungo.wav", *sine), self._crea("lungo.mp3", *sine, "-b:a", "64k"),
                  self._crea("lungo.m4a", *sine, "-c:a", "aac", "-movflags", "+faststart")]
        for intero in interi:
            with self.subTest(intero.suffix):
                letti = audio.carica(intero).size / audio.FREQUENZA
                self.assertEqual(audio.mancano(audio.durata(intero), letti), 0.0)
                corto = self._tronca(intero, "corto" + intero.suffix)
                letti = audio.carica(corto).size / audio.FREQUENZA
                self.assertAlmostEqual(audio.mancano(audio.durata(corto), letti), 15, delta=1.5)

    def test_mancano_soglia(self):
        self.assertEqual(audio.mancano(3600, 3600 - 60), 0.0)   # meno del 2%: arrotondamenti
        self.assertEqual(audio.mancano(60, 56), 0.0)             # meno di 5 secondi
        self.assertEqual(audio.mancano(3600, 2400), 1200.0)

    def test_raccogli_cartelle_e_file(self):
        with tempfile.TemporaryDirectory() as d:
            cartella = Path(d)
            suono = cartella / "a.mp3"
            suono.write_bytes(b"0")
            (cartella / "note.txt").write_text("x")
            testo = cartella / "a.txt"
            testo.write_text("trascrizione")
            self.assertEqual(audio.raccogli([cartella, suono, self.suono, testo]), [suono, self.suono])


class Estensioni(unittest.TestCase):
    def test_il_menu_del_tasto_destro_ha_le_stesse(self):
        iss = (Path(__file__).parents[1] / "installer" / "calam.iss").read_text(encoding="utf-8-sig")
        elenco = iss.split("EstensioniCalam = '", 1)[1].split("'", 1)[0]
        self.assertEqual(set(elenco.split()), audio.ESTENSIONI)


if __name__ == "__main__":
    unittest.main()
