import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from calam import prova


class TestProva(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        env = mock.patch.dict(os.environ, {"CALAM_HOME": str(Path(self.tmp.name) / "utente")})
        env.start()
        self.addCleanup(env.stop)

    def test_pulisci_toglie_percorsi_e_nome_utente(self):
        casa = str(Path.home())
        messaggio = prova.pulisci(f'Non riesco ad aprire "{casa}\\Registrazioni\\lezione segreta.mp4": file rovinato')
        self.assertNotIn("lezione segreta", messaggio)
        self.assertNotIn(Path.home().name, messaggio)
        self.assertIn("file rovinato", messaggio)
        self.assertNotIn("Cliente", prova.pulisci(r"errore in D:\Lavoro\Cliente Rossi\riunione.m4a"))

    def test_pulisci_toglie_tutto_il_nome_anche_con_un_apostrofo(self):
        for messaggio in (r"Non si apre: D:\Riunioni\Dall'Asl Bianchi.m4a",
                          r"[Errno 13] Permission denied: 'D:\\Riunioni\\Dall\'Asl Bianchi.m4a'",
                          r"D:\Riunioni\L'Asl Bianchi\<file>: file rovinato",
                          r"da 'D:\a\uno.mp3' a 'E:\b\Bianchi.mp3'", "D:/Riunioni/L'Asl Bianchi.mp3 non si apre",
                          r"\\server\Riunioni\L'Asl Bianchi.mp3"):
            pulito = prova.pulisci(messaggio)
            self.assertNotIn("Bianchi", pulito)
            self.assertIn("<percorso>", pulito)
        self.assertEqual(prova.pulisci("https://huggingface.co non risponde"), "https://huggingface.co non risponde")
        self.assertIn("file rovinato", prova.pulisci(r"D:\Riunioni\L'Asl\<file>: file rovinato"))

    def test_annota_e_rapporto_senza_nomi_di_file(self):
        with mock.patch.object(prova, "ATTIVA", True):
            prova.annota("file", stato="errore", modello="cohere", dispositivo="cuda", durata=3600, secondi=50,
                         messaggio=r"C:\Audio\riunione con Mario.mp3 non si apre")
            prova.annota("file", stato="fatto", modello="cohere", dispositivo="cuda", durata=3600, secondi=45)
            prova.annota("lingua", dispositivo="cuda", secondi=2.5, durata=3600, lingua="it")
            testo = prova.rapporto()
        self.assertNotIn("Mario", testo)
        self.assertIn("cohere su cuda: 1 file", testo)
        self.assertIn("1 trascritti, 1 con errori", testo)
        self.assertIn("Riconoscimento della lingua: 1 file", testo)

    def test_spenta_nelle_versioni_1(self):
        with mock.patch.object(prova, "ATTIVA", False):
            prova.annota("avvio")
        self.assertEqual(prova.annotazioni(), [])

    def test_durata_del_primo_avvio(self):
        registro = ("== 2026-12-14T10:00:00  calam-0.1.1-py3-none-any.whl  cu128\n> uv venv\n"
                    "== pronto 2026-12-14T10:01:30\n== pronto\n")
        self.assertEqual(prova._durate_avvio(registro), ["Preparazione riuscita in 1.5 minuti (iniziato 14/12 10:00)"])

    def test_salva(self):
        file = prova.salva("ciao", Path(self.tmp.name) / "scrivania")
        self.assertTrue(file.name.startswith("Calam "))
        self.assertEqual(file.read_text(encoding="utf-8"), "ciao")


if __name__ == "__main__":
    unittest.main()
