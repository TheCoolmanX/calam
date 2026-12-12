import hashlib
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from calam import gestore, impostazioni, modelli
from calam.catalogo import Modello

PROVA = Modello("prova", "Modello di prova", ("X/prova", "Y/vecchio-nome"), "per le prove", 1, "MIT",
                salta=("extra/*",))


def cache_con_collegamenti(base: Path, repo: str, file: dict[str, bytes], commit: str = "c1") -> Path:
    """Una cache come la fa huggingface_hub: file veri in blobs/, collegamenti in snapshots/ (se Windows li permette)."""
    repo_dir = base / gestore.cartella_repo(repo)
    snap = repo_dir / "snapshots" / commit
    for nome, dati in file.items():
        blob = repo_dir / "blobs" / hashlib.sha256(dati).hexdigest()
        blob.parent.mkdir(parents=True, exist_ok=True)
        blob.write_bytes(dati)
        dest = snap / nome
        dest.parent.mkdir(parents=True, exist_ok=True)
        try:
            dest.symlink_to(os.path.relpath(blob, dest.parent))
        except OSError:
            dest.write_bytes(dati)  # Windows senza modalità sviluppatore: huggingface_hub copia i file
    (repo_dir / "refs").mkdir(parents=True, exist_ok=True)
    (repo_dir / "refs" / "main").write_text(commit)
    albero = {n: {"size": len(d), "lfs_sha256": hashlib.sha256(d).hexdigest(), "lfs_size": len(d)}
              for n, d in file.items()}
    (repo_dir / "trees").mkdir(exist_ok=True)
    (repo_dir / "trees" / f"{commit}.json").write_text(json.dumps({"format_version": 1, "files": albero}))
    return snap


FILE = {"config.json": b"{}", "model.bin": b"pesi" * 100, "sotto/tokenizer.json": b"[1,2]"}


class Base(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        radice = Path(self._tmp.name)
        self.calam = radice / "calam"
        self.hf = radice / "hf"
        self.buzz = radice / "buzz"
        self.dove = [(gestore.CALAM, self.calam), (gestore.HUGGING_FACE, self.hf), (gestore.BUZZ, self.buzz)]
        self.env = mock.patch.dict(os.environ, {"CALAM_HOME": str(radice / "utente"), "CALAM_MODELLI": ""})
        self.env.start()

    def tearDown(self):
        self.env.stop()
        self._tmp.cleanup()


class Stato(Base):
    def test_dove_si_trova(self):
        cache_con_collegamenti(self.buzz, "Y/vecchio-nome", FILE)
        [c] = gestore.copie(PROVA, self.dove)
        self.assertEqual((c.fonte, c.repo), (gestore.BUZZ, "Y/vecchio-nome"))
        self.assertEqual(c.byte, sum(len(d) for d in FILE.values()))

    def test_in_calam_e_altrove(self):
        with mock.patch.object(gestore, "CATALOGO", (PROVA,)):
            cache_con_collegamenti(self.calam, "X/prova", FILE)
            cache_con_collegamenti(self.hf, "X/prova", FILE)
            [s] = gestore.stato(self.dove)
        self.assertEqual(s.in_calam.fonte, gestore.CALAM)
        self.assertEqual([c.fonte for c in s.altrove], [gestore.HUGGING_FACE])


class Importa(Base):
    def test_sposta_in_calam_e_toglie_dalla_cache(self):
        cache_con_collegamenti(self.hf, "X/prova", FILE)
        [c] = gestore.copie(PROVA, self.dove)
        snap = gestore.importa(c, self.calam)
        self.assertEqual(snap, self.calam / "models--X--prova" / "snapshots" / "c1")
        self.assertEqual((snap / "sotto" / "tokenizer.json").read_bytes(), b"[1,2]")
        self.assertEqual(modelli.trova("X/prova", [self.calam]), snap)
        self.assertFalse((self.hf / "models--X--prova").exists())
        self.assertEqual(gestore.verifica(PROVA, self.calam, online=False), [])

    def test_lascia_stare_se_la_copia_non_torna(self):
        cache_con_collegamenti(self.hf, "X/prova", FILE)
        [c] = gestore.copie(PROVA, self.dove)
        with mock.patch.object(gestore, "dimensione", return_value=-1):
            with self.assertRaises(gestore.ErroreGestore):
                gestore.importa(c, self.calam)
        self.assertTrue(modelli.trova("X/prova", [self.hf]))
        self.assertIsNone(next(iter(gestore.copie(PROVA, [(gestore.CALAM, self.calam)])), None))


class UnaCopiaSola(Base):
    def _piano(self):
        with mock.patch.object(gestore, "CATALOGO", (PROVA,)):
            return gestore.piano_importazione(gestore.stato(self.dove))

    def test_porta_la_prima_e_toglie_le_altre(self):
        cache_con_collegamenti(self.hf, "X/prova", FILE)
        cache_con_collegamenti(self.buzz, "Y/vecchio-nome", FILE)
        porta, doppie = self._piano()
        self.assertEqual([c.fonte for c in porta], [gestore.HUGGING_FACE])
        self.assertEqual([c.fonte for c in doppie], [gestore.BUZZ])

    def test_gia_in_calam_le_altre_sono_doppie(self):
        cache_con_collegamenti(self.calam, "X/prova", FILE)
        cache_con_collegamenti(self.buzz, "X/prova", FILE)
        porta, doppie = self._piano()
        self.assertEqual(porta, [])
        self.assertEqual(gestore.togli_copia(doppie[0]), sum(len(d) for d in FILE.values()))
        self.assertFalse((self.buzz / "models--X--prova").exists())
        self.assertTrue(modelli.trova("X/prova", [self.calam]))

    def test_mai_togliere_da_calam(self):
        cache_con_collegamenti(self.calam, "X/prova", FILE)
        [c] = gestore.copie(PROVA, self.dove)
        with self.assertRaises(gestore.ErroreGestore):
            gestore.togli_copia(c)


class CancellaScarica(Base):
    def test_cancella_solo_da_calam(self):
        cache_con_collegamenti(self.calam, "X/prova", FILE)
        cache_con_collegamenti(self.hf, "X/prova", FILE)
        liberati = gestore.cancella(PROVA, self.calam)
        self.assertEqual(liberati, sum(len(d) for d in FILE.values()))
        self.assertFalse((self.calam / "models--X--prova").exists())
        self.assertTrue((self.hf / "models--X--prova").exists())

    def test_scarica_dalla_prima_fonte_con_i_filtri(self):
        chiamate = []

        def finto(repo, **opzioni):
            chiamate.append((repo, opzioni))
            return str(self.calam / "x")

        gestore.scarica(PROVA, self.calam, scaricatore=finto)
        self.assertEqual(chiamate, [("X/prova", {"cache_dir": self.calam, "allow_patterns": None,
                                                 "ignore_patterns": ["extra/*"]})])

    def test_riscarica_cancella_prima(self):
        cache_con_collegamenti(self.calam, "X/prova", FILE)
        visto = []
        gestore.riscarica(PROVA, self.calam,
                          scaricatore=lambda repo, **o: visto.append((self.calam / "models--X--prova").exists()) or "")
        self.assertEqual(visto, [False])

    def test_download_fallito_spiega_cosa_fare(self):
        def rotto(repo, **o):
            raise ConnectionError("niente rete")

        with self.assertRaisesRegex(gestore.ErroreGestore, "riparte"):
            gestore.scarica(PROVA, self.calam, scaricatore=rotto)


class Verifica(Base):
    def setUp(self):
        super().setUp()
        self.snap = cache_con_collegamenti(self.calam, "X/prova", FILE | {"extra/foto.png": b"png"})

    def _rovina(self, nome: str, dati: bytes):
        file = self.snap / nome
        vero = file.resolve()
        file.unlink()
        if vero != file:
            vero.unlink()
        file.write_bytes(dati)

    def test_a_posto(self):
        self.assertEqual(gestore.verifica(PROVA, self.calam, online=False), [])

    def test_file_mancante(self):
        (self.snap / "config.json").unlink()
        self.assertEqual(gestore.verifica(PROVA, self.calam, online=False), ["manca config.json"])

    def test_la_descrizione_non_serve(self):
        cache_con_collegamenti(self.calam, "X/prova", FILE | {"README.md": b"ciao"}, commit="c2")
        (self.calam / "models--X--prova" / "refs" / "main").write_text("c2")
        (self.calam / "models--X--prova" / "snapshots" / "c2" / "README.md").unlink()
        self.assertEqual(gestore.verifica(PROVA, self.calam, online=False), [])

    def test_i_file_saltati_non_servono(self):
        (self.snap / "extra" / "foto.png").unlink()
        self.assertEqual(gestore.verifica(PROVA, self.calam, online=False), [])

    def test_dimensione_sbagliata(self):
        self._rovina("model.bin", b"corto")
        self.assertEqual(gestore.verifica(PROVA, self.calam, online=False), ["model.bin ha una dimensione sbagliata"])

    def test_contenuto_rovinato(self):
        self._rovina("model.bin", b"PESI" * 100)
        self.assertEqual(gestore.verifica(PROVA, self.calam, online=False), ["model.bin è rovinato"])

    def test_senza_elenco_e_senza_internet(self):
        for f in (self.calam / "models--X--prova" / "trees").iterdir():
            f.unlink()
        with self.assertRaisesRegex(gestore.ErroreGestore, "internet"):
            gestore.verifica(PROVA, self.calam, online=False)


class Cartella(Base):
    def test_sposta_e_ricorda(self):
        os.environ.pop("CALAM_MODELLI")
        vecchia = modelli.cartella_calam()
        cache_con_collegamenti(vecchia, "X/prova", FILE)
        nuova = Path(self._tmp.name) / "altro disco" / "modelli"
        self.assertEqual(gestore.sposta_cartella(nuova), nuova.resolve())
        self.assertEqual(modelli.cartella_calam(), nuova.resolve())
        self.assertEqual(impostazioni.leggi()["cartella_modelli"], str(nuova.resolve()))
        self.assertFalse(vecchia.exists())
        self.assertEqual(gestore.verifica(PROVA, nuova, online=False), [])

    def test_non_in_una_cartella_piena(self):
        os.environ.pop("CALAM_MODELLI")
        piena = Path(self._tmp.name) / "piena"
        piena.mkdir()
        (piena / "qualcosa.txt").write_text("x")
        with self.assertRaisesRegex(gestore.ErroreGestore, "non è vuota"):
            gestore.sposta_cartella(piena)


if __name__ == "__main__":
    unittest.main()
