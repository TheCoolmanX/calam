import json
import tempfile
import unittest
from pathlib import Path

import numpy as np

from calam import persone, uscite
from calam.coda import Coda, Opzioni, Stato
from calam.persone import Persone, assegna, riassunto
from calam.segmenti import Parola, Segmento


def parole(*voci):
    """(inizio, testo) → parole di mezzo secondo."""
    return tuple(Parola(t, t + 0.5, testo) for t, testo in voci)


class AssegnaTest(unittest.TestCase):
    def test_ogni_parola_prende_chi_parla_e_le_persone_si_numerano_in_ordine(self):
        s = [Segmento(0, 10, "ciao come stai bene grazie", parole(
            (0, "ciao"), (1, "come"), (2, "stai"), (6, "bene"), (7, "grazie")))]
        # il modello chiama 3 chi parla per primo: diventa la persona 0
        nuovi, n = assegna(s, [(0, 3, 3), (5.5, 8, 1)])
        self.assertEqual(n, 2)
        self.assertEqual([p.persona for p in nuovi[0].parole], [0, 0, 0, 1, 1])

    def test_un_pezzetto_di_una_parola_in_mezzo_torna_a_chi_parlava(self):
        s = [Segmento(0, 6, "", parole((0, "a"), (1, "b"), (2, "c"), (3, "d"), (4, "e")))]
        nuovi, _ = assegna(s, [(0, 2, 0), (2, 2.6, 1), (2.6, 6, 0)])
        self.assertEqual([p.persona for p in nuovi[0].parole], [0, 0, 0, 0, 0])

    def test_un_turno_vero_di_tre_parole_resta(self):
        s = [Segmento(0, 9, "", parole((0, "a"), (1, "b"), (3, "sì"), (3.6, "va"), (4.2, "bene"), (7, "c")))]
        nuovi, _ = assegna(s, [(0, 2, 0), (2.9, 5, 1), (6.5, 9, 0)])
        self.assertEqual([p.persona for p in nuovi[0].parole], [0, 0, 1, 1, 1, 0])

    def test_le_parole_nel_silenzio_prendono_chi_parlava_prima(self):
        s = [Segmento(0, 30, "", parole((0, "a"), (20, "b")))]
        nuovi, _ = assegna(s, [(0, 1, 0)])
        self.assertEqual([p.persona for p in nuovi[0].parole], [0, 0])

    def test_i_segmenti_senza_orari_ricevono_parole_stimate(self):
        nuovi, n = assegna([Segmento(0, 4, "uno due tre quattro")], [(0, 1.9, 0), (1.9, 4, 1)])
        self.assertEqual(n, 2)
        self.assertEqual([p.persona for p in nuovi[0].parole], [0, 0, 1, 1])

    def test_senza_tratti_non_cambia_niente(self):
        s = [Segmento(0, 1, "a")]
        self.assertEqual(assegna(s, []), (s, 0))


class PersoneTest(unittest.TestCase):
    def test_nomi_e_unioni(self):
        p = Persone(nomi={0: "Anna", 2: " "}, uniti={3: 1})
        self.assertEqual(p.etichetta(0), "Anna")
        self.assertEqual(p.etichetta(2), "Persona 3")   # un nome vuoto non vale
        self.assertEqual(p.etichetta(3, "Speaker"), "Speaker 2")   # unita alla 1
        self.assertIsNone(p.etichetta(None))

    def test_le_unioni_a_catena_e_in_cerchio_non_si_bloccano(self):
        self.assertEqual(Persone(uniti={2: 1, 1: 0}).vera(2), 0)
        self.assertIn(Persone(uniti={0: 1, 1: 0}).vera(0), (0, 1))

    def test_da_dict_scarta_i_valori_strani(self):
        p = Persone.da_dict({"nomi": {"0": "Anna", "x": "no"}, "uniti": {"1": "1", "2": "0", "3": "y"}})
        self.assertEqual((p.nomi, p.uniti), ({0: "Anna"}, {2: 0}))
        self.assertEqual(Persone.da_dict(p.a_dict()), p)

    def test_riassunto_dice_quanto_parla_e_una_frase(self):
        s = [Segmento(0, 9, "", tuple(Parola(i, i + 1, f"p{i}", 0 if i < 7 else 1) for i in range(9)))]
        r = riassunto(s)
        self.assertEqual([x["persona"] for x in r], [0, 1])
        self.assertEqual(r[0]["secondi"], 7.0)
        self.assertTrue(r[0]["esempio"].startswith("p0 p1"))
        self.assertEqual(r[1]["esempio"], "")   # due parole sole: troppo poco per riconoscerla


class UsciteTest(unittest.TestCase):
    def setUp(self):
        self.s = [Segmento(0, 8, "", (Parola(0, 1, "Ciao.", 0), Parola(1, 2, "Come", 0), Parola(2, 3, "va?", 0),
                                        Parola(4, 5, "Bene.", 1), Parola(30, 31, "Allora", 1)))]
        self.etichette = Persone(nomi={1: "Bruno"}).etichetta

    def test_il_nome_si_scrive_quando_cambia_chi_parla(self):
        testo = uscite.testo_semplice(self.s, "it", None, self.etichette)
        self.assertEqual(testo, "Persona 1: Ciao. Come va?\n\nBruno: Bene.\n\nAllora\n")

    def test_orari_e_sottotitoli(self):
        self.assertIn("[00:00:04] Bruno: Bene.", uscite.testo_orari(self.s, "it", None, self.etichette))
        srt = uscite.testo_srt(self.s, "it", None, self.etichette)
        self.assertIn("Persona 1: Ciao.", srt)
        self.assertIn("Bruno: Bene.", srt)

    def test_senza_etichette_resta_come_prima(self):
        self.assertEqual(uscite.testo_semplice(self.s, "it"), "Ciao. Come va?\n\nBene.\n\nAllora\n")


class FintoRiconoscitore:
    def __init__(self, registro, rompi=False):
        self.registro, self.rompi = registro, rompi

    def chi_parla(self, audio, avanzamento=None):
        self.registro.append("chi_parla")
        if self.rompi:
            raise RuntimeError("CUDA out of memory")
        return [(0, 1, 5), (1, 2, 2)]

    def chiudi(self):
        self.registro.append("chiudi_persone")


class Trascrittore:
    nome, lingue = "Finto", frozenset({"it"})

    def __init__(self, registro):
        self.registro = registro

    def trascrivi(self, audio, lingua, pulita=True, orari=False, avanzamento=None):
        self.registro.append(("orari", orari))
        return [Segmento(0, 2, "Ciao. Ciao.", (Parola(0, 0.5, "Ciao."), Parola(1.2, 1.7, "Ciao.")))]

    def chiudi(self):
        pass


class CodaPersoneTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self._tmp.name)
        self.registro = []

    def tearDown(self):
        self._tmp.cleanup()

    def coda(self, rompi=False):
        def riconoscitore():
            self.registro.append("carica_persone")
            return FintoRiconoscitore(self.registro, rompi)

        return Coda({"finto": lambda: Trascrittore(self.registro)}, lambda lingua: "finto", lambda f: 60.0,
                    lambda f: np.zeros(10, dtype=np.float32), riconoscitore)

    def test_scrive_i_nomi_salva_l_archivio_e_carica_il_modello_una_volta(self):
        opzioni = Opzioni(chi_parla=True, archivio=self.dir / "archivio")
        voci = self.coda().esegui([self.dir / "a.mp4", self.dir / "b.mp4"], opzioni)
        self.assertEqual([v.persone for v in voci], [2, 2])
        self.assertEqual(self.registro.count("carica_persone"), 1)
        self.assertEqual(self.registro[-1], "chiudi_persone")
        self.assertIn(("orari", True), self.registro)   # servono le parole con l'orario
        self.assertEqual(voci[0].uscite[0].read_text(encoding="utf-8"), "Persona 1: Ciao.\n\nPersona 2: Ciao.\n")
        self.assertTrue(voci[0].archivio.is_file())

    def test_rinominare_e_unire_riscrive_i_file(self):
        opzioni = Opzioni(chi_parla=True, archivio=self.dir / "archivio", formati=("txt", "srt"))
        v = self.coda().esegui([self.dir / "a.mp4"], opzioni)[0]
        persone.riscrivi(v.archivio, v.uscite, Persone(nomi={0: "Anna"}, uniti={1: 0}))
        self.assertEqual(v.uscite[0].read_text(encoding="utf-8"), "Anna: Ciao. Ciao.\n")
        self.assertIn("Anna: Ciao.", v.uscite[1].read_text(encoding="utf-8"))
        dati = json.loads(v.archivio.read_text(encoding="utf-8"))
        self.assertEqual(dati["versione"], 2)
        # un archivio della 0.4 (versione 1, senza le parole incerte) si legge ancora
        dati["versione"] = 1
        dati["segmenti"] = [x[:4] for x in dati["segmenti"]]
        vecchio = self.dir / "vecchio.json"
        vecchio.write_text(json.dumps(dati), encoding="utf-8")
        segmenti_, _, _ = persone.leggi_archivio(vecchio)
        self.assertEqual([s.incerte for s in segmenti_], [None] * len(segmenti_))

    def test_se_il_modello_non_riesce_il_testo_c_e_lo_stesso(self):
        v = self.coda(rompi=True).esegui([self.dir / "a.mp4"], Opzioni(chi_parla=True))[0]
        self.assertIs(v.stato, Stato.FATTO)
        self.assertEqual(v.persone, 0)
        self.assertIn("out of memory", v.avviso_persone)
        self.assertEqual(v.uscite[0].read_text(encoding="utf-8"), "Ciao. Ciao.\n")

    def test_senza_la_scelta_il_modello_non_si_carica(self):
        self.coda().esegui([self.dir / "a.mp4"], Opzioni())
        self.assertNotIn("carica_persone", self.registro)
        self.assertIn(("orari", False), self.registro)


if __name__ == "__main__":
    unittest.main()
