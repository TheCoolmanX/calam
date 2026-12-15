import tempfile
import unittest
from pathlib import Path

from calam import modelli


def finto_modello(base: Path, repo: str, commit: str = "abc", pesi: str = "model.safetensors") -> Path:
    cartella = base / ("models--" + repo.replace("/", "--"))
    snap = cartella / "snapshots" / commit
    snap.mkdir(parents=True)
    (snap / "config.json").write_text("{}")
    if pesi:
        (snap / pesi).write_bytes(b"0")
    (cartella / "refs").mkdir()
    (cartella / "refs" / "main").write_text(commit)
    return snap


class Trova(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.a = Path(self._tmp.name) / "calam"
        self.b = Path(self._tmp.name) / "buzz"

    def tearDown(self):
        self._tmp.cleanup()

    def test_prima_la_cartella_di_calam(self):
        snap_a = finto_modello(self.a, "X/m")
        finto_modello(self.b, "X/m")
        self.assertEqual(modelli.trova("X/m", [self.a, self.b]), snap_a)

    def test_poi_le_altre_cache(self):
        snap_b = finto_modello(self.b, "X/m", pesi="model.bin")
        self.assertEqual(modelli.trova("X/m", [self.a, self.b]), snap_b)

    def test_scaricamento_a_meta_non_vale(self):
        finto_modello(self.a, "X/m", pesi="")
        with self.assertRaises(modelli.ModelloMancante):
            modelli.trova("X/m", [self.a, self.b])

    def test_solo_un_file_piccolo_di_pesi_non_vale(self):
        # Cohere: fp8_scales.safetensors (18 KB) arriva prima di model.safetensors (900 MB). Download interrotto.
        finto_modello(self.a, "X/m", pesi="fp8_scales.safetensors")
        with self.assertRaises(modelli.ModelloMancante):
            modelli.trova("X/m", [self.a, self.b])

    def test_pesi_a_pezzi_servono_tutti(self):
        snap = finto_modello(self.a, "X/m", pesi="model-00001-of-00002.safetensors")
        (snap / "model.safetensors.index.json").write_text(
            '{"weight_map": {"a": "model-00001-of-00002.safetensors", "b": "model-00002-of-00002.safetensors"}}')
        with self.assertRaises(modelli.ModelloMancante):
            modelli.trova("X/m", [self.a, self.b])
        (snap / "model-00002-of-00002.safetensors").write_bytes(b"0")
        self.assertEqual(modelli.trova("X/m", [self.a, self.b]), snap)

    def test_vecchio_parakeet_compresso_non_basta(self):
        # i file ONNX della versione compressa non sono un modello che Calam sa usare
        finto_modello(self.a, "X/m", pesi="encoder-model.int8.onnx")
        with self.assertRaises(modelli.ModelloMancante):
            modelli.trova("X/m", [self.a, self.b])

    def test_togli_i_modelli_vecchi(self):
        from calam import gestore

        vecchio = finto_modello(self.a, modelli.VECCHI[0], pesi="encoder-model.int8.onnx")
        nuovo = finto_modello(self.a, modelli.PARAKEET, commit="def")  # impronte diverse, come nella realtà
        self.assertEqual(gestore.togli_vecchi(self.a), 3)  # config.json (2 byte) e il file finto (1 byte)
        self.assertFalse(vecchio.exists())
        self.assertTrue(nuovo.exists())
        self.assertEqual(gestore.togli_vecchi(self.a), 0)

    def test_primo_disponibile(self):
        snap = finto_modello(self.b, "X/grande")
        self.assertEqual(modelli.trova_primo(("X/piccolo", "X/grande"), [self.a, self.b]), ("X/grande", snap))


if __name__ == "__main__":
    unittest.main()
