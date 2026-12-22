import re
import tempfile
import unittest
from collections import Counter
from pathlib import Path

from calam import interfaccia
from calam.interfaccia import svuota_cache_se_cambiata


class TestCachePagina(unittest.TestCase):
    def test_svuota_solo_quando_la_pagina_cambia(self):
        with tempfile.TemporaryDirectory() as t:
            cartella = Path(t)
            cache = cartella / "EBWebView" / "Default" / "Cache"
            locale = cartella / "EBWebView" / "Default" / "Local Storage"
            cache.mkdir(parents=True)
            locale.mkdir(parents=True)
            (cache / "vecchio.js").write_text("x")

            self.assertTrue(svuota_cache_se_cambiata(cartella))  # prima apertura: nessun segno
            self.assertFalse(cache.exists())
            self.assertTrue(locale.exists())

            cache.mkdir(parents=True)
            self.assertFalse(svuota_cache_se_cambiata(cartella))  # stessa pagina: la cache resta
            self.assertTrue(cache.exists())

            (cartella / "pagina.txt").write_text("0.1.7 0", encoding="utf-8")  # aggiornamento
            self.assertTrue(svuota_cache_se_cambiata(cartella))
            self.assertFalse(cache.exists())


class TestPagina(unittest.TestCase):
    def test_nessuna_funzione_con_lo_stesso_nome(self):
        """In JavaScript la seconda copre la prima senza errori: così era sparita l'onda della Coda."""
        pagina = Path(interfaccia.__file__).parent
        for nome in ("app.js", "parole.js"):
            testo = (pagina / nome).read_text(encoding="utf-8")
            quante = Counter(re.findall(r"^(?:async )?function\*? *([\w$]+)", testo, re.MULTILINE))
            self.assertEqual([f for f, n in quante.items() if n > 1], [], nome)


if __name__ == "__main__":
    unittest.main()
