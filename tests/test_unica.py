"""Una finestra sola: i file passati a Calam aperto di nuovo arrivano a quella già aperta. E il PC sveglio."""

import sys
import threading
import unittest
import uuid

from calam import sveglio
from calam.interfaccia import file_da_aprire, unica


class TestUnica(unittest.TestCase):
    def setUp(self):
        # nomi solo per il test: un Calam vero aperto su questo PC non va toccato
        prova = uuid.uuid4().hex[:8]
        vecchi = unica.nome_pipe, unica.MUTEX
        unica.nome_pipe = lambda: rf"\\.\pipe\calam-test-{prova}"
        unica.MUTEX = f"Local\\CalamTest{prova}"
        self.addCleanup(lambda: (setattr(unica, "nome_pipe", vecchi[0]), setattr(unica, "MUTEX", vecchi[1])))

    def test_file_da_aprire(self):
        self.assertEqual(file_da_aprire(["--debug", r"C:\a b\lezione.mp3", "", r"D:\cartella"]),
                         [r"C:\a b\lezione.mp3", r"D:\cartella"])

    def test_messaggi_storti(self):
        self.assertEqual(unica.leggi(b'{"file": ["a.mp3", 3, "", "b.wav"]}'), ["a.mp3", "b.wav"])
        self.assertEqual(unica.leggi(b"non json"), [])
        self.assertEqual(unica.leggi(b'{"file": "a.mp3"}'), [])
        self.assertEqual(unica.leggi(b"[1, 2]"), [])

    @unittest.skipUnless(sys.platform == "win32", "solo Windows")
    def test_la_seconda_apertura_passa_i_file_alla_prima(self):
        self.assertTrue(unica.prendi())              # la prima finestra
        self.addCleanup(self._lascia)
        self.assertFalse(unica.prendi())             # la seconda vede che c'è già
        self.assertFalse(unica.manda(["x.mp3"], attesa=0.3))   # nessuno ascolta ancora: non arriva
        arrivati, via = [], threading.Event()

        def ricevuti(file):
            arrivati.append(file)
            via.set()

        self.assertIsNotNone(unica.ascolta(ricevuti))
        percorso = r"C:\Lezioni prova\èàù «uno».mp3"
        self.assertTrue(unica.manda([percorso, r"D:\cartella"], attesa=5))
        self.assertTrue(via.wait(5))
        self.assertEqual(arrivati, [[percorso, r"D:\cartella"]])
        via.clear()
        self.assertTrue(unica.manda([], attesa=5))   # aperta di nuovo senza file: torna solo davanti
        self.assertTrue(via.wait(5))
        self.assertEqual(arrivati[-1], [])

    def _lascia(self):
        import ctypes

        if unica._tenuto:
            ctypes.windll.kernel32.CloseHandle(ctypes.c_void_p(unica._tenuto))
            unica._tenuto = None


class TestSveglio(unittest.TestCase):
    def test_sveglio(self):
        with sveglio.sveglio() as acceso:
            self.assertEqual(acceso, sys.platform == "win32")   # Windows accetta; altrove non fa niente
        self.assertFalse(sveglio._imposta(0) and sys.platform != "win32")
