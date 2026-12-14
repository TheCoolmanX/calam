"""Le misure di velocità di questo PC, e i modelli aggiunti da Hugging Face."""

import os
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from calam import catalogo, gestore, misure, scelta


class Base(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        radice = Path(self._tmp.name)
        env = mock.patch.dict(os.environ, {"CALAM_HOME": str(radice / "utente"), "CALAM_MODELLI": str(radice / "m")})
        env.start()
        self.addCleanup(env.stop)


class Misure(Base):
    def test_senza_misure_vale_il_catalogo(self):
        self.assertEqual(misure.velocita("cohere", "cuda"), (75, False))
        self.assertEqual(misure.velocita("whisper-large", "cpu"), (None, False))
        self.assertIsNone(misure.fattore("cuda"))

    def test_la_stima_segue_questo_pc(self):
        misure.registra("cohere", "cuda", 3600, 120)  # 30 volte il tempo reale: un PC più lento di quello del catalogo
        self.assertEqual(misure.velocita("cohere", "cuda"), (30, True))
        self.assertAlmostEqual(scelta.stima_secondi(3600, "cohere", "cuda"), 120)

    def test_un_modello_mai_usato_qui_si_corregge_con_gli_altri(self):
        misure.registra("cohere", "cuda", 3600, 96)  # 37,5 volte: la metà del catalogo
        velocita, misurata = misure.velocita("whisper-turbo", "cuda")
        self.assertFalse(misurata)
        self.assertAlmostEqual(velocita, 15)
        self.assertEqual(misure.velocita("whisper-turbo", "cpu"), (4, False))  # il processore non c'entra

    def test_i_file_corti_non_contano(self):
        misure.registra("cohere", "cuda", 20, 10)
        self.assertEqual(misure.leggi(), {})

    def test_le_misure_nuove_contano_di_piu(self):
        misure.registra("cohere", "cuda", 1000, 100)
        misure.registra("cohere", "cuda", 1000, 10)
        self.assertGreater(misure.velocita("cohere", "cuda")[0], 15)

    def test_voto_di_velocita(self):
        self.assertEqual([scelta.voto_velocita(s) for s in (48, 300, 500, 1200, 4000, None)], [5, 4, 3, 2, 1, None])


def informazioni(file, compito="automatic-speech-recognition", licenza="mit"):
    return lambda repo: SimpleNamespace(
        siblings=[SimpleNamespace(rfilename=nome, size=peso) for nome, peso in file.items()],
        pipeline_tag=compito, card_data=SimpleNamespace(license=licenza))


WHISPER = {"model.bin": 1_500_000_000, "config.json": 2000, "tokenizer.json": 2_000_000, "README.md": 500}


class Aggiunti(Base):
    def test_il_nome_da_un_indirizzo(self):
        for testo in ("https://huggingface.co/Autore/whisper-it", "huggingface.co/Autore/whisper-it/tree/main",
                      " Autore/whisper-it ", "https://hf.co/Autore/whisper-it?library=ctranslate2"):
            self.assertEqual(gestore.repo_da(testo), "Autore/whisper-it", testo)
        for testo in ("", "whisper", "https://example.com", "datasets/Autore/voci", "a b/c"):
            self.assertIsNone(gestore.repo_da(testo), testo)

    def test_un_whisper_in_formato_faster_whisper_va_bene(self):
        esito = gestore.esamina("Autore/whisper-it", informazioni(WHISPER))
        self.assertEqual(esito, {"ok": True, "repo": "Autore/whisper-it", "mega": 1502, "licenza": "mit"})

    def test_un_altro_tipo_di_modello_no(self):
        qwen = {"model.safetensors": 9_000_000_000, "config.json": 2000, "tokenizer.json": 5000}
        self.assertEqual(gestore.esamina("Qwen/Qwen2-Audio", informazioni(qwen, "audio-text-to-text"))["codice"], "tipo")
        self.assertEqual(gestore.esamina("X/traduttore", informazioni(WHISPER, "translation"))["codice"], "tipo")

    def test_senza_internet_lo_dice(self):
        def rotto(repo):
            raise OSError("niente rete")

        self.assertEqual(gestore.esamina("Autore/whisper-it", rotto)["codice"], "internet")

    def test_aggiunge_e_toglie(self):
        m = gestore.aggiungi("Autore/whisper-it", 1502, "mit")
        self.assertEqual((m.nome, m.titolo, m.aggiunto, m.mega), ("hf:autore/whisper-it", "whisper-it", True, 1502))
        self.assertEqual(catalogo.per_nome("hf:autore/whisper-it"), m)
        self.assertIn(m, [s.modello for s in gestore.stato()])
        gestore.aggiungi("autore/WHISPER-it", 1, None)  # lo stesso, scritto diverso: non si raddoppia
        self.assertEqual(len(catalogo.aggiunti()), 1)
        self.assertEqual(gestore.aggiungi("Systran/faster-whisper-small", 1, None).nome, "whisper-small")
        gestore.togli(m)
        self.assertEqual(catalogo.aggiunti(), ())
        with self.assertRaises(gestore.ErroreGestore):
            gestore.togli(catalogo.COHERE)


if __name__ == "__main__":
    unittest.main()
