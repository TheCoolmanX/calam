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

    def test_primo_disponibile(self):
        snap = finto_modello(self.b, "X/grande")
        self.assertEqual(modelli.trova_primo(("X/piccolo", "X/grande"), [self.a, self.b]), ("X/grande", snap))


if __name__ == "__main__":
    unittest.main()
