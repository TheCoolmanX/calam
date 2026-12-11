import tempfile
import unittest
from pathlib import Path

import numpy as np

from calam.audio import AudioIllegibile
from calam.coda import AscoltatoreMuto, Coda, Opzioni, Stato
from calam.lingua import Lingua


class FintoRiconoscitore:
    def __init__(self, lingue):
        self.lingue, self.chiuso = lingue, False

    def rileva(self, file, durata):
        return self.lingue[file.name]

    def chiudi(self):
        self.chiuso = True


class FintoTrascrittore:
    nome = "Finto"
    lingue = frozenset({"it", "en"})

    def __init__(self, registro):
        self.registro, self.chiuso = registro, False

    def trascrivi(self, audio, lingua, pulita=True, avanzamento=None):
        if audio[0] < 0:
            raise RuntimeError("pezzo rovinato")
        self.registro.append(("trascrivi", lingua, pulita))
        if avanzamento:
            avanzamento(1, 1)
        return [f"testo in {lingua}"]

    def chiudi(self):
        self.chiuso = True


class CodaTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self._tmp.name)
        self.registro = []
        self.lingue = {"a.mp4": Lingua("it", 0.95), "b.mp4": Lingua("en", 0.9),
                       "c.mp4": Lingua("de", 0.99), "d.mp4": Lingua("it", 0.3), "rotto.mp4": None}
        self.riconoscitore = FintoRiconoscitore(self.lingue)
        self.trascrittore = FintoTrascrittore(self.registro)

    def tearDown(self):
        self._tmp.cleanup()

    def coda(self):
        def durata(f):
            if f.name == "rotto.mp4":
                raise AudioIllegibile("non si apre")
            return 60.0

        def carica(f):
            self.registro.append(("carica", f.name))
            return np.full(10, -1.0 if f.name == "e.mp4" else 0.5, dtype=np.float32)

        def crea_riconoscitore():
            self.registro.append(("riconoscitore",))
            return self.riconoscitore

        def crea_trascrittore():
            self.registro.append(("trascrittore",))
            if ("riconoscitore",) in self.registro:
                self.assertTrue(self.riconoscitore.chiuso, "un solo modello alla volta nella scheda video")
            return self.trascrittore

        return Coda(crea_riconoscitore, crea_trascrittore, frozenset({"it", "en"}), durata, carica)

    def file(self, *nomi):
        return [self.dir / n for n in nomi]

    def test_un_file_rotto_non_ferma_la_coda(self):
        self.lingue["e.mp4"] = Lingua("it", 0.9)
        voci = self.coda().esegui(self.file("rotto.mp4", "a.mp4", "e.mp4", "b.mp4"))
        self.assertEqual([v.stato for v in voci], [Stato.ERRORE, Stato.FATTO, Stato.ERRORE, Stato.FATTO])
        self.assertEqual(voci[2].messaggio, "pezzo rovinato")
        self.assertEqual((self.dir / "a.txt").read_text(encoding="utf-8"), "testo in it\n")
        self.assertEqual((self.dir / "b.txt").read_text(encoding="utf-8"), "testo in en\n")
        self.assertFalse((self.dir / "e.txt").exists())
        self.assertTrue(self.trascrittore.chiuso)

    def test_lingua_non_supportata_saltata(self):
        voci = self.coda().esegui(self.file("c.mp4"))
        self.assertEqual(voci[0].stato, Stato.SALTATO)
        self.assertNotIn(("trascrittore",), self.registro, "nessun modello caricato per niente")

    def test_lingua_incerta_chiede(self):
        class Rifiuta(AscoltatoreMuto):
            def conferma_lingua(self, voce):
                return None

        class Cambia(AscoltatoreMuto):
            def conferma_lingua(self, voce):
                return "en"

        self.assertEqual(self.coda().esegui(self.file("d.mp4"), ascoltatore=Rifiuta())[0].stato, Stato.SALTATO)
        voce = self.coda().esegui(self.file("d.mp4"), ascoltatore=Cambia())[0]
        self.assertEqual((voce.stato, voce.lingua.codice), (Stato.FATTO, "en"))

    def test_lingua_indicata_niente_riconoscimento(self):
        voci = self.coda().esegui(self.file("c.mp4"), Opzioni(lingua="en", pulita=False))
        self.assertEqual(voci[0].stato, Stato.FATTO)
        self.assertNotIn(("riconoscitore",), self.registro)
        self.assertIn(("trascrivi", "en", False), self.registro)

    def test_intestazione_e_cartella_di_uscita(self):
        uscita = self.dir / "testi"
        voce = self.coda().esegui(self.file("a.mp4"), Opzioni(intestazione=True, cartella_uscita=uscita))[0]
        self.assertEqual(voce.uscita, uscita / "a.txt")
        self.assertTrue(voce.uscita.read_text(encoding="utf-8").startswith("Trascritto con Calam · Finto · lingua it"))


if __name__ == "__main__":
    unittest.main()
