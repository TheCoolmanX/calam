import unittest

from calam.segmenti import Parola, Segmento, blocchi, parole_stimate, sottotitoli


def frase(inizio, testo, passo=0.4):
    """Parole consecutive a `passo` secondi l'una dall'altra."""
    parole = tuple(Parola(round(inizio + i * passo, 2), round(inizio + (i + 1) * passo, 2), w)
                   for i, w in enumerate(testo.split()))
    return Segmento(parole[0].inizio, parole[-1].fine, testo, parole)


class Blocchi(unittest.TestCase):
    def test_un_silenzio_lungo_chiude_il_blocco(self):
        b = blocchi([frase(0, "Buongiorno a tutti."), frase(10, "Oggi parliamo di idrogeno.")])
        self.assertEqual([(x.inizio, x.testo) for x in b], [(0, "Buongiorno a tutti."), (10, "Oggi parliamo di idrogeno.")])

    def test_una_pausa_breve_non_spezza_un_blocco_corto(self):
        b = blocchi([frase(0, "Allora,"), frase(3, "scriviamo la formula.")])
        self.assertEqual([x.testo for x in b], ["Allora, scriviamo la formula."])

    def test_una_pausa_breve_chiude_un_blocco_gia_lungo(self):
        lungo = frase(0, " ".join(["parola"] * 40))  # 16 secondi
        b = blocchi([lungo, frase(18, "Nuovo argomento.")])
        self.assertEqual(len(b), 2)

    def test_parlato_continuo_si_chiude_a_fine_frase_dopo_40_s(self):
        parole = " ".join(["parola"] * 99 + ["fine."] + ["altra"] * 50)
        b = blocchi([frase(0, parole)])
        self.assertEqual(len(b), 2)
        self.assertTrue(b[0].testo.endswith("fine."))
        self.assertAlmostEqual(b[1].inizio, 40.0)  # 100 parole: la prima fine di frase dopo 30 s è a 40 s

    def test_senza_fine_frase_si_chiude_comunque(self):
        b = blocchi([frase(0, " ".join(["parola"] * 300))])
        self.assertTrue(all(x.fine - x.inizio <= 90.4 for x in b))
        self.assertEqual(sum(len(x.testo.split()) for x in b), 300)

    def test_segmenti_senza_parole(self):
        b = blocchi([Segmento(0, 10, "Primo pezzo."), Segmento(10, 20, "Secondo."), Segmento(30, 40, "Dopo.")])
        self.assertEqual([x.testo for x in b], ["Primo pezzo. Secondo.", "Dopo."])

    def test_cinese_senza_spazi(self):
        s = Segmento(0, 2, "你好", (Parola(0, 1, "你"), Parola(1, 2, "好")))
        self.assertEqual(blocchi([s], "zh")[0].testo, "你好")


class Sottotitoli(unittest.TestCase):
    def test_brevi_e_su_due_righe(self):
        testo = " ".join(["idrogeno"] * 40)
        for b in sottotitoli([frase(0, testo, passo=0.3)]):
            righe = b.testo.split("\n")
            self.assertLessEqual(len(righe), 2)
            self.assertTrue(all(len(r) <= 50 for r in righe))
            self.assertLessEqual(b.fine - b.inizio, 6.0)

    def test_fine_frase_chiude_il_sottotitolo(self):
        b = sottotitoli([frase(0, "Ciao. Come stai?")])
        self.assertEqual([x.testo for x in b], ["Ciao.", "Come stai?"])

    def test_parola_allungata_sul_silenzio(self):
        s = Segmento(0, 15, "Okay.", (Parola(0, 15, "Okay."),))
        self.assertEqual(sottotitoli([s])[0].fine, 6.0)

    def test_orari_stimati_senza_parole(self):
        p = parole_stimate(Segmento(10, 20, "uno due tre"))
        self.assertEqual([x.testo for x in p], ["uno", "due", "tre"])
        self.assertEqual(p[0].inizio, 10)
        self.assertAlmostEqual(p[-1].fine, 20, places=1)


if __name__ == "__main__":
    unittest.main()
