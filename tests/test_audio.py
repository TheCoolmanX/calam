import io
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import numpy as np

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

    def test_uguale_a_quello_che_scrive_ffmpeg(self):
        diretto = subprocess.run(["ffmpeg", "-v", "error", "-i", str(self.suono), "-vn", "-ac", "1", "-ar", "16000",
                                  "-f", "f32le", "-"], capture_output=True, check=True).stdout
        np.testing.assert_array_equal(audio.carica(self.suono), np.frombuffer(diretto, dtype=np.float32))

    def test_durata_sconosciuta(self):
        with mock.patch.object(audio, "durata", side_effect=audio.AudioIllegibile("boh")):
            self.assertAlmostEqual(audio.carica(self.suono).size / audio.FREQUENZA, 3.0, delta=0.1)

    def test_senza_memoria_ffmpeg_si_ferma(self):
        avviati, vero = [], subprocess.Popen

        def avvia(*a, **k):
            avviati.append(vero(*a, **k))
            return avviati[-1]

        with mock.patch.object(audio, "_leggi_campioni", side_effect=MemoryError), \
                mock.patch.object(audio, "durata", return_value=3.0), mock.patch.object(subprocess, "Popen", avvia):
            with self.assertRaises(MemoryError):
                audio.carica(self.suono)
        self.assertIsNotNone(avviati[-1].poll())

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

    def test_video_con_l_audio_piu_corto(self):
        """L'audio finisce prima delle immagini: se il video è intero non manca niente, se è tagliato sì."""
        video = self._crea("riunione.mp4", "-f", "lavfi", "-i", "testsrc=d=30:s=64x48:r=5", "-f", "lavfi", "-i",
                           "sine=f=440:d=20", "-c:v", "libx264", "-g", "5", "-c:a", "aac",
                           "-movflags", "+faststart")
        letti = audio.carica(video).size / audio.FREQUENZA
        self.assertAlmostEqual(letti, 20, delta=0.2)
        self.assertEqual(audio.mancano(30, letti), 10.0)
        self.assertEqual(audio.mancano_davvero(video, 30, letti), 0.0)
        self.assertGreater(audio.mancano_davvero(video, 30, letti - 4), 0)   # audio rovinato in mezzo
        corto = self._tronca(video, "riunione-corta.mp4")
        letti = audio.carica(corto).size / audio.FREQUENZA
        self.assertGreater(audio.mancano_davvero(corto, 30, letti), 10)

    def test_copertina_non_e_un_video(self):
        suono = self._crea("copertina.mp3", "-f", "lavfi", "-i", "sine=d=20", "-f", "lavfi", "-i",
                           "testsrc=d=1:s=64x48:r=1", "-map", "0", "-map", "1", "-c:v", "mjpeg",
                           "-disposition:v", "attached_pic")
        self.assertIsNone(audio._fine_tracce(suono))
        self.assertEqual(audio.mancano_davvero(suono, 40, 20), 20.0)

    def _ffmpeg_finto(self, uscita, scritto=b""):
        """Al posto di ffmpeg, un programma che si chiude subito con quel codice."""
        class Finto:
            returncode = uscita
            stdout = io.BytesIO()
            __enter__ = lambda self: self
            __exit__ = lambda self, *a: None

        def avvia(comando, stdout, stderr, **k):
            stderr.write(scritto)
            return Finto()
        return mock.patch.object(subprocess, "Popen", avvia)

    def test_memoria_finita_non_e_un_file_rotto(self):
        casi = [(0xC0000017, b"", 8000, "memoria_pc"), (1, b"x: Cannot allocate memory", 8000, "memoria_pc"),
                (1, b"", 200, "memoria_pc"), (1, b"", 8000, "illeggibile"),
                (1, b"Invalid data found", 200, "illeggibile")]
        for uscita, scritto, libera, codice in casi:
            with self.subTest(uscita=uscita, scritto=scritto, libera=libera), self._ffmpeg_finto(uscita, scritto), \
                    mock.patch.object(audio, "durata", return_value=3.0), \
                    mock.patch.object(audio.pc, "memoria_libera_mb", return_value=libera):
                with self.assertRaises(audio.AudioIllegibile) as e:
                    audio.carica(self.suono)
                self.assertEqual(e.exception.codice, codice)

    def test_ffmpeg_non_parte_per_la_memoria(self):
        errore = OSError(22, "Il file di paging è troppo piccolo", None, 1455)
        with mock.patch.object(subprocess, "run", side_effect=errore), self.assertRaises(audio.MemoriaPcFinita):
            audio.durata(self.suono)
        with mock.patch.object(audio, "durata", return_value=3.0), \
                mock.patch.object(subprocess, "Popen", side_effect=errore), self.assertRaises(audio.MemoriaPcFinita):
            audio.carica(self.suono)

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


class Goccia(io.RawIOBase):
    """Un flusso che dà pochi byte alla volta, non a multipli di un campione, come può fare ffmpeg."""

    def __init__(self, dati, passo):
        self.dati, self.passo, self.qui = dati, passo, 0

    def readinto(self, dove):
        pezzo = self.dati[self.qui:self.qui + min(self.passo, len(dove))]
        dove[:len(pezzo)] = pezzo
        self.qui += len(pezzo)
        return len(pezzo)


class LeggiCampioni(unittest.TestCase):
    def test_a_pezzi_e_piu_lungo_del_previsto(self):
        veri = np.arange(500_000, dtype=np.float32)   # 31 secondi
        for attesi in (0, 1000, 500_000 - 160_000, 500_000, 900_000):   # il terzo riempie lo spazio esatto
            with self.subTest(attesi):
                np.testing.assert_array_equal(audio._leggi_campioni(Goccia(veri.tobytes(), 65_537), attesi), veri)

    def test_vuoto(self):
        self.assertEqual(audio._leggi_campioni(Goccia(b"", 10), 100).size, 0)

    def test_durata_assurda(self):
        vera = np.empty

        def finta(n, **k):
            if n > 10**9:
                raise MemoryError
            return vera(n, **k)

        with mock.patch.object(np, "empty", finta):
            self.assertEqual(audio._leggi_campioni(Goccia(b"\0" * 400, 64), 10**12).size, 100)


class Estensioni(unittest.TestCase):
    def test_il_menu_del_tasto_destro_ha_le_stesse(self):
        iss = (Path(__file__).parents[1] / "installer" / "calam.iss").read_text(encoding="utf-8-sig")
        elenco = iss.split("EstensioniCalam = '", 1)[1].split("'", 1)[0]
        self.assertEqual(set(elenco.split()), audio.ESTENSIONI)


if __name__ == "__main__":
    unittest.main()
