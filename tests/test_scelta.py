import unittest

from calam import scelta
from calam.scelta import (COHERE, COHERE_NANO, PARAKEET, PRECISO, VELOCE, WHISPER, WHISPER_LARGE, WHISPER_SMALL,
                          WHISPER_TURBO, motore_per)

WHISPER_LINGUE = frozenset({"it", "en", "fi", "sv", "sw", "ro"})


def scegli(lingua, dispositivo, profilo=None, forzato=None, presenti=None):
    return motore_per(lingua, dispositivo, profilo, forzato, whisper=WHISPER_LINGUE, presenti=presenti)


class Profili(unittest.TestCase):
    def test_predefiniti(self):
        self.assertEqual(scelta.predefinito("cuda"), PRECISO)
        self.assertEqual(scelta.predefinito("cpu"), VELOCE)
        self.assertEqual(scelta.PROFILI_NOMI, (VELOCE, PRECISO))

    def test_con_scheda_video_nessuna_scelta(self):
        for profilo in scelta.PROFILI_NOMI:
            self.assertEqual(scegli("it", "cuda", profilo), COHERE)
            self.assertEqual(scegli(None, "cuda", profilo), COHERE)   # automatica
            self.assertEqual(scegli("sw", "cuda", profilo), WHISPER_LARGE)
            self.assertEqual(scegli("ro", "cuda", profilo), WHISPER_LARGE)

    def test_senza_scheda_video(self):
        self.assertEqual(scegli("it", "cpu"), COHERE_NANO)
        self.assertEqual(scegli(None, "cpu"), COHERE_NANO)
        self.assertEqual(scegli("ro", "cpu"), PARAKEET)   # europea che Cohere non conosce
        self.assertEqual(scegli("sw", "cpu"), WHISPER_TURBO)
        # il più preciso: Cohere intero solo con almeno 16 GB di memoria
        self.assertEqual(motore_per("it", "cpu", PRECISO, whisper=WHISPER_LINGUE, ram_mb=16000), COHERE)
        self.assertEqual(motore_per(None, "cpu", PRECISO, whisper=WHISPER_LINGUE, ram_mb=16000), COHERE)
        self.assertEqual(motore_per("it", "cpu", PRECISO, whisper=WHISPER_LINGUE, ram_mb=8000), COHERE_NANO)
        self.assertEqual(scelta.ordine("cpu", PRECISO, 8000), (COHERE_NANO, PARAKEET, WHISPER_TURBO))
        self.assertEqual(scelta.ordine("cuda", PRECISO, 8000), (COHERE, WHISPER_LARGE))
        tutti = sum((scelta.PROFILI[(d, p)] for d in ("cuda", "cpu") for p in scelta.PROFILI_NOMI), ())
        self.assertNotIn(WHISPER_SMALL, tutti)   # sul processore va come Turbo e scrive molto peggio

    def test_ogni_profilo_ha_tutto(self):
        for dispositivo in ("cuda", "cpu"):
            for profilo in scelta.PROFILI_NOMI:
                for m in scelta.PROFILI[(dispositivo, profilo)]:
                    self.assertIn(m, scelta.TRASCRITTORI)
                    self.assertIn((m, dispositivo), scelta.VELOCITA)

    def test_preferisce_i_modelli_sul_disco(self):
        self.assertEqual(scegli("sw", "cuda", presenti=frozenset({WHISPER_TURBO})), WHISPER_TURBO)
        self.assertEqual(scegli("it", "cuda", presenti=frozenset({WHISPER_SMALL})), WHISPER_SMALL)
        self.assertEqual(scegli("it", "cuda", presenti=frozenset()), COHERE)  # niente sul disco: quello del profilo

    def test_lingua_sconosciuta(self):
        self.assertIsNone(scegli("xx", "cuda"))

    def test_automatica_la_conoscono_tutti(self):
        for m in scelta.TRASCRITTORI:
            self.assertTrue(scelta.conosce(m, None, WHISPER_LINGUE))
        self.assertEqual(scegli(None, "cuda", forzato=PARAKEET), PARAKEET)


class Forzato(unittest.TestCase):
    def test_scelto_da_chi_usa_calam(self):
        self.assertEqual(scegli("it", "cuda", forzato=WHISPER), WHISPER_LARGE)
        self.assertEqual(scegli("it", "cpu", VELOCE, forzato=WHISPER), WHISPER_TURBO)
        self.assertIsNone(scegli("fi", "cuda", forzato=COHERE))
        self.assertEqual(scegli("it", "cuda", forzato=PARAKEET), PARAKEET)
        self.assertIsNone(scegli("ja", "cuda", forzato=PARAKEET))


class Stima(unittest.TestCase):
    def test_un_ora_con_cohere(self):
        import os, tempfile
        from unittest import mock
        vuota = tempfile.TemporaryDirectory()
        self.addCleanup(vuota.cleanup)
        casa = mock.patch.dict(os.environ, {"CALAM_HOME": vuota.name})  # senza le misure di questo PC
        casa.start()
        self.addCleanup(casa.stop)
        self.assertLess(scelta.stima_secondi(3600, COHERE, "cuda"), 60)
        self.assertGreater(scelta.stima_secondi(3600, WHISPER_TURBO, "cpu"), 600)


if __name__ == "__main__":
    unittest.main()
