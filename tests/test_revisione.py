"""Rivedere una trascrizione: tratti incerti, correzioni a mano e file riscritti dall'archivio corretto."""

import tempfile
import unittest
from pathlib import Path

from calam import persone, revisione, uscite
from calam.segmenti import Parola, Segmento, blocchi


def frase(inizio, testo, incerte=None, persona=None, passo=0.5):
    parole = tuple(Parola(round(inizio + k * passo, 3), round(inizio + (k + 1) * passo - 0.05, 3), w, persona)
                   for k, w in enumerate(testo.split()))
    return Segmento(parole[0].inizio, parole[-1].fine, testo, parole, incerte)


# due paragrafi: in mezzo un silenzio lungo
SEGMENTI = [frase(0, "Buongiorno a tutti, oggi parliamo di rivelatori.", 0.01),
            frase(4, "Il professor Ferrari ha preparato gli esercizi.", 0.30),
            frase(20, "Nelle cucine si usa quello termico.", 0.02)]


class TestParagrafi(unittest.TestCase):
    def test_gli_stessi_paragrafi_dei_file_con_i_tratti_incerti(self):
        par = revisione.paragrafi(SEGMENTI, "it")
        self.assertEqual([(p["inizio"], p["fine"]) for p in par],
                         [(b.inizio, b.fine) for b in blocchi(SEGMENTI, "it")])
        self.assertEqual(par[0]["pezzi"], [["Buongiorno a tutti, oggi parliamo di rivelatori. ", False],
                                           ["Il professor Ferrari ha preparato gli esercizi.", True]])
        self.assertEqual("".join(x for x, _ in par[0]["pezzi"]), blocchi(SEGMENTI, "it")[0].testo)
        self.assertEqual(revisione.tratti_incerti(par), 1)
        self.assertIsNone(par[0]["chi"])

    def test_senza_parole_e_senza_sicurezza(self):
        segmenti = [Segmento(0, 30, "Un pezzo intero."), Segmento(40, 70, "Un altro pezzo.")]
        par = revisione.paragrafi(segmenti, "it", lambda p: "Persona 1")
        self.assertEqual([p["pezzi"] for p in par], [[["Un pezzo intero.", False]], [["Un altro pezzo.", False]]])
        self.assertEqual(par[0]["chi"], "Persona 1")
        self.assertEqual(revisione.tratti_incerti(par), 0)


class TestCorreggi(unittest.TestCase):
    def test_corregge_un_paragrafo_dentro_lo_stesso_tempo(self):
        primo = blocchi(SEGMENTI, "it")[0]
        nuovi = revisione.correggi(SEGMENTI, "it", primo.inizio, primo.fine, "Buongiorno. Il professor Ferraris ha gli esercizi.")
        dopo = blocchi(nuovi, "it")
        self.assertEqual(dopo[0].testo, "Buongiorno. Il professor Ferraris ha gli esercizi.")
        self.assertEqual((dopo[0].inizio, dopo[0].fine), (primo.inizio, primo.fine))
        self.assertEqual(dopo[1].testo, "Nelle cucine si usa quello termico.")   # il resto non cambia
        self.assertEqual(nuovi[-1], SEGMENTI[-1])
        self.assertEqual(revisione.tratti_incerti(revisione.paragrafi(nuovi, "it")), 0)   # corretto: non più incerto

    def test_tiene_chi_parla_e_svuotato_sparisce(self):
        segmenti = [frase(0, "Ciao a tutti.", persona=1), frase(10, "Buongiorno.", persona=0)]
        nuovi = revisione.correggi(segmenti, "it", 0, 1.5, "Ciao a tutte e tutti.")
        self.assertEqual({p.persona for p in nuovi[0].parole}, {1})
        self.assertEqual(blocchi(revisione.correggi(nuovi, "it", 0, 1.5, "  "), "it")[0].testo, "Buongiorno.")

    def test_segmenti_senza_parole(self):
        segmenti = [Segmento(0, 30, "Un pezzo intero."), Segmento(40, 70, "Un altro pezzo.")]
        nuovi = revisione.correggi(segmenti, "it", 40, 70, "Un altro pezzo, corretto.")
        self.assertEqual([s.testo for s in nuovi], ["Un pezzo intero.", "Un altro pezzo, corretto."])
        with self.assertRaises(ValueError):
            revisione.correggi(segmenti, "it", 31, 39, "niente qui")

    def test_i_tratti_incerti_intorno_restano(self):
        lungo = Segmento(0, 60, "", tuple(Parola(k, k + 0.9, w) for k, w in enumerate(
            "Una frase sicura. Questa invece no. Chiudo bene.".split())), 0.2, ((15, 0.0), (30, 0.4), (41, 0.0)))
        def incerti(segmenti):
            return [x for par in revisione.paragrafi(segmenti, "it") for x, dubbio in par["pezzi"] if dubbio]
        self.assertEqual(incerti([lungo]), ["Questa invece no. "])   # la frase, non i 60 secondi del segmento
        self.assertEqual(incerti(revisione.correggi([lungo], "it", 0, 1.9, "Una frase")), ["Questa invece no. "])
        self.assertEqual(incerti(revisione.correggi([lungo], "it", 6, 8, "Chiudo male.")), ["Questa invece no. "])
        self.assertEqual(incerti(revisione.correggi([lungo], "it", 3, 5.9, "Anche questa sì.")), [])
        vecchio = Segmento(0, 60, "", lungo.parole, 0.2)   # un archivio senza le frasi: vale tutto il segmento
        self.assertEqual(incerti(revisione.correggi([vecchio], "it", 6, 8, "Fine.")),
                         ["Una frase sicura. Questa invece no. "])

    def test_segmenti_con_e_senza_parole_insieme(self):
        segmenti = [frase(0, "Resta questa. Cambia questa"), Segmento(2.1, 4, "e questa.")]
        nuovi = revisione.correggi(segmenti, "it", 1, 4, "cambiata.")
        self.assertEqual(" ".join(b.testo for b in blocchi(nuovi, "it")), "Resta questa. cambiata.")

    def test_senza_parole_si_segna_la_frase(self):
        s = Segmento(0, 30, "Sicura questa. Incerta questa.", (), 0.2, ((13, 0.0), (27, 0.5)))
        self.assertEqual(revisione.paragrafi([s], "it")[0]["pezzi"], [["Sicura questa.", False], [" Incerta questa.", True]])

    def test_sostituisci_tutti(self):
        par = blocchi(SEGMENTI, "it")
        modifiche = [[b.inizio, b.fine, b.testo.replace("i", "I")] for b in par]
        nuovi = revisione.correggi_tutti(SEGMENTI, "it", modifiche)
        self.assertEqual([b.testo for b in blocchi(nuovi, "it")], [b.testo.replace("i", "I") for b in par])


class TestArchivioERiscrittura(unittest.TestCase):
    def test_archivio_con_la_sicurezza_e_file_riscritti(self):
        with tempfile.TemporaryDirectory() as d:
            archivio = persone.salva_archivio(Path(d) / "a.json", SEGMENTI, "it", None)
            letti, lingua, _ = persone.leggi_archivio(archivio)
            self.assertEqual([s.incerte for s in letti], [0.01, 0.30, 0.02])
            frasi = ((3, 0.0), (9, 0.25))
            persone.salva_archivio(Path(d) / "f.json", [Segmento(0, 1, "Sì. Forse.", (), 0.1, frasi)], "it", None)
            self.assertEqual(persone.leggi_archivio(Path(d) / "f.json")[0][0].frasi, frasi)
            testo, srt = Path(d) / "lezione.txt", Path(d) / "lezione.srt"
            for f, nome in ((testo, "txt"), (srt, "srt")):
                uscite.scrivi(f, uscite.FORMATI[nome].scrivi_testo(letti, lingua, None, None))
            primo = blocchi(letti, "it")[0]
            corretti = revisione.correggi(letti, lingua, primo.inizio, primo.fine, "Il professor Ferraris.")
            persone.salva_archivio(archivio, corretti, lingua, None)
            persone.riscrivi(archivio, [testo, srt], persone.Persone())
            self.assertIn("Il professor Ferraris.", testo.read_text(encoding="utf-8"))
            self.assertNotIn("Ferrari ", srt.read_text(encoding="utf-8"))
            self.assertNotIn("Persona", testo.read_text(encoding="utf-8"))   # senza Chi parla: niente nomi

    def test_archivio_della_versione_1_si_legge(self):
        import json
        with tempfile.TemporaryDirectory() as d:
            f = Path(d) / "vecchio.json"
            f.write_text(json.dumps({"versione": 1, "lingua": "it", "intestazione": None,
                                     "segmenti": [[0, 1, "Ciao.", [[0, 1, "Ciao.", 0]]]]}), encoding="utf-8")
            segmenti, _, _ = persone.leggi_archivio(f)
            self.assertIsNone(segmenti[0].incerte)
            self.assertEqual(segmenti[0].parole[0].persona, 0)
