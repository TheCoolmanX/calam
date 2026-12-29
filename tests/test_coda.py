import tempfile
import unittest
from pathlib import Path

import numpy as np

from calam.audio import FREQUENZA, AudioIllegibile, SenzaAudio
from calam.coda import Coda, Opzioni, Stato
from calam.segmenti import Segmento


class FintoTrascrittore:
    def __init__(self, nome, registro, incerte=None):
        self.nome, self.registro, self.chiuso, self.incerte = nome, registro, False, incerte

    def trascrivi(self, audio, lingua, pulita=True, orari=False, avanzamento=None):
        if audio[0] < 0:
            raise RuntimeError("pezzo rovinato")
        self.registro.append(("trascrivi", self.nome, lingua, pulita, orari))
        if avanzamento:
            avanzamento(1, 1)
        if self.incerte is not None:  # 40 parole per pezzo, come Cohere che dice quanto era sicuro
            return [Segmento(i * 35, i * 35 + 35, " ".join(f"parola{k}" for k in range(40)), incerte=q) for i, q in enumerate(self.incerte)]
        return [Segmento(0, 2, f"testo in {lingua or 'automatica'}")]

    def chiudi(self):
        self.registro.append(("chiudi", self.nome))
        self.chiuso = True


class CodaTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self._tmp.name)
        self.registro = []
        self.durate = {}
        self.trascrittore = FintoTrascrittore("Finto", self.registro)
        self.whisper = FintoTrascrittore("FintoWhisper", self.registro)

    def tearDown(self):
        self._tmp.cleanup()

    def coda(self):
        def durata(f):
            if f.name == "rotto.mp4":
                raise AudioIllegibile("non si apre")
            return self.durate.get(f.name, 60.0)

        def carica(f):
            self.registro.append(("carica", f.name))
            return np.full(10, -1.0 if f.name == "e.mp4" else 0.5, dtype=np.float32)

        def crea_trascrittore():
            self.registro.append(("trascrittore",))
            return self.trascrittore

        def crea_whisper():
            self.registro.append(("whisper",))
            return self.whisper

        def scegli(lingua):  # None: la lingua automatica, che va al modello principale
            return {None: "finto", "it": "finto", "en": "finto", "de": "whisper"}.get(lingua)

        return Coda({"finto": crea_trascrittore, "whisper": crea_whisper}, scegli, durata, carica)

    def file(self, *nomi):
        return [self.dir / n for n in nomi]

    def test_un_file_rotto_non_ferma_la_coda(self):
        voci = self.coda().esegui(self.file("rotto.mp4", "a.mp4", "e.mp4", "b.mp4"), lingue={self.dir / "b.mp4": "en"})
        self.assertEqual([v.stato for v in voci], [Stato.ERRORE, Stato.FATTO, Stato.ERRORE, Stato.FATTO])
        self.assertEqual(voci[2].messaggio, "pezzo rovinato")
        self.assertEqual((self.dir / "a.txt").read_text(encoding="utf-8"), "testo in automatica\n")
        self.assertEqual((self.dir / "b.txt").read_text(encoding="utf-8"), "testo in en\n")
        self.assertFalse((self.dir / "e.txt").exists())
        self.assertTrue(self.trascrittore.chiuso)

    def test_file_incompleto_e_video_senza_audio(self):
        coda = self.coda()
        letti = {"intero.mp3": 60.0, "troncato.mp3": 40.0}

        def durata(f):
            if f.name == "muto.mp4":
                raise SenzaAudio("muto.mp4 è un video senza audio.")
            return 60.0

        coda.durata = durata
        coda.carica = lambda f: np.full(int(letti[f.name] * FREQUENZA), 0.5, dtype=np.float32)
        voci = coda.esegui(self.file("intero.mp3", "troncato.mp3", "muto.mp4"))
        self.assertEqual([v.stato for v in voci], [Stato.FATTO, Stato.FATTO, Stato.ERRORE])
        self.assertEqual([v.mancano for v in voci[:2]], [0.0, 20.0])  # il testo c'è, con l'avviso
        self.assertEqual(voci[2].tipo_errore, "senza_audio")

    def test_memoria_del_pc_o_della_scheda(self):
        from calam.cohere import MemoriaEsaurita

        for errore, codice in ((MemoryError(), "memoria_pc"), (MemoriaEsaurita("piena"), "memoria"),
                               (OSError(22, "file di paging troppo piccolo", None, 1455), "memoria_pc"),
                               (RuntimeError("[enforce fail] DefaultCPUAllocator: not enough memory"), "memoria_pc"),
                               (RuntimeError("CUDA out of memory"), "memoria"), (RuntimeError("altro"), None)):
            with self.subTest(repr(errore)):
                coda = self.coda()

                def carica(f, errore=errore):
                    raise errore

                coda.carica = carica
                voce = coda.esegui(self.file("a.mp4"))[0]
                self.assertEqual((voce.stato, voce.tipo_errore), (Stato.ERRORE, codice))

    def test_il_glossario_va_solo_a_chi_lo_accetta(self):
        ricevuti = []

        class ConGlossario(FintoTrascrittore):
            def trascrivi(self, audio, lingua, pulita=True, orari=False, avanzamento=None, glossario=""):
                ricevuti.append(glossario)
                return super().trascrivi(audio, lingua, pulita, orari, avanzamento)

        self.whisper = ConGlossario("FintoWhisper", self.registro)
        voci = self.coda().esegui(self.file("a.mp4", "g.mp4"), Opzioni(glossario="  Fourier, Baeyer-Villiger "),
                                  lingue={self.dir / "g.mp4": "de"})
        self.assertTrue(all(v.stato is Stato.FATTO for v in voci))  # il finto senza glossario lavora lo stesso
        self.assertEqual(ricevuti, ["Fourier, Baeyer-Villiger"])

    def test_automatica_al_modello_principale_e_lingua_scelta_a_whisper(self):
        voci = self.coda().esegui(self.file("a.mp4", "g.mp4", "b.mp4"), lingue={self.dir / "g.mp4": "de"})
        self.assertEqual([v.motore for v in voci], ["finto", "whisper", "finto"])
        self.assertEqual([v.lingua for v in voci], [None, "de", None])
        self.assertTrue(all(v.stato is Stato.FATTO for v in voci))
        # un motore alla volta: Finto per a e b, poi Whisper per g
        ordine = [r for r in self.registro if r[0] in ("trascrittore", "whisper", "chiudi")]
        self.assertEqual(ordine, [("trascrittore",), ("chiudi", "Finto"), ("whisper",), ("chiudi", "FintoWhisper")])

    def test_tutti_i_formati(self):
        voce = self.coda().esegui(self.file("a.mp4"), Opzioni(formati=("txt", "orari", "srt")))[0]
        self.assertEqual([u.name for u in voce.uscite], ["a.txt", "a - orari.txt", "a.srt"])
        self.assertIn(("trascrivi", "Finto", None, True, True), self.registro)

    def test_solo_testo_niente_orari(self):
        self.coda().esegui(self.file("a.mp4"))
        self.assertIn(("trascrivi", "Finto", None, True, False), self.registro)

    def test_lingua_non_supportata_saltata(self):
        voci = self.coda().esegui(self.file("c.mp4"), lingue={self.dir / "c.mp4": "xx"})
        self.assertEqual(voci[0].stato, Stato.SALTATO)
        self.assertNotIn(("trascrittore",), self.registro, "nessun modello caricato per niente")

    def test_lingua_indicata_per_tutti(self):
        voci = self.coda().esegui(self.file("c.mp4"), Opzioni(lingua="en", pulita=False))
        self.assertEqual(voci[0].stato, Stato.FATTO)
        self.assertIn(("trascrivi", "Finto", "en", False, False), self.registro)

    def test_file_cortissimo_usa_la_lingua_di_riserva(self):
        self.durate = {"vocale.m4a": 2.5, "altro.m4a": 2.5}
        self.coda().esegui(self.file("vocale.m4a"), Opzioni(lingua_breve="it"))
        self.coda().esegui(self.file("altro.m4a"))   # senza lingua di riserva resta automatica
        self.coda().esegui(self.file("a.mp4"), Opzioni(lingua_breve="it"))   # un file normale resta automatico
        lingue = [r[2] for r in self.registro if r[0] == "trascrivi"]
        self.assertEqual(lingue, ["it", None, None])

    def test_giudizio_sulle_parole_incerte(self):
        self.trascrittore = FintoTrascrittore("Finto", self.registro, incerte=[0.5, 0.6, 0.55])
        voce = self.coda().esegui(self.file("a.mp4"))[0]
        self.assertEqual(voce.stato, Stato.FATTO)
        self.assertEqual(voce.giudizio.avviso, "lingua")
        self.trascrittore = FintoTrascrittore("Finto", self.registro)   # chi non dice quanto era sicuro: niente
        self.assertIsNone(self.coda().esegui(self.file("b.mp4"))[0].giudizio)

    def test_segna_i_tratti_incerti_solo_se_chiesto(self):
        from calam import persone

        self.trascrittore = FintoTrascrittore("Finto", self.registro, [0.0] * 40 + [0.3, 0.3] + [0.0] * 40)
        voce = self.coda().esegui(self.file("a.mp4"), Opzioni())[0]
        self.assertEqual((voce.giudizio.avviso, voce.giudizio.sul_file), ("difficile", False))
        self.assertNotIn("[", voce.uscite[0].read_text(encoding="utf-8"))
        voce = self.coda().esegui(self.file("b.mp4"), Opzioni(segna_incerti="it", archivio=self.dir / "archivio"))[0]
        testo = voce.uscite[0].read_text(encoding="utf-8")
        self.assertEqual((testo.count("[Da 00:23:20 a 00:24:30 "), testo.count("[Fine del tratto")), (1, 1))
        # quando si rinomina chi parla i file si riscrivono dall'archivio: i segni restano
        persone.riscrivi(voce.archivio, voce.uscite, persone.Persone())
        self.assertEqual(voce.uscite[0].read_text(encoding="utf-8"), testo)

    def test_intestazione_e_cartella_di_uscita(self):
        uscita = self.dir / "testi"
        voce = self.coda().esegui(self.file("a.mp4"), Opzioni(intestazione=True, cartella_uscita=uscita))[0]
        self.assertEqual(voce.uscite, [uscita / "a.txt"])
        testo = voce.uscite[0].read_text(encoding="utf-8")
        self.assertTrue(testo.startswith("Trascritto con Calam · Finto · lingua automatica"))


if __name__ == "__main__":
    unittest.main()
