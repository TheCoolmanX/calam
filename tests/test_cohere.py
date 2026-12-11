import unittest

from calam.cohere import MemoriaEsaurita, a_gruppi, gruppo_per_memoria, memoria_finita


class Finita(Exception):
    pass


def e_finita(e):
    return isinstance(e, Finita)


class AGruppi(unittest.TestCase):
    def test_tutti_i_pezzi_in_ordine(self):
        chiamate = []

        def esegui(i, f):
            chiamate.append((i, f))
            return [str(k) for k in range(i, f)]

        self.assertEqual(a_gruppi(5, 2, esegui, e_finita), ["0", "1", "2", "3", "4"])
        self.assertEqual(chiamate, [(0, 2), (2, 4), (4, 5)])

    def test_memoria_finita_dimezza_e_riprova(self):
        chiamate, liberate = [], []

        def esegui(i, f):
            chiamate.append((i, f))
            if f - i > 2:
                raise Finita()
            return [str(k) for k in range(i, f)]

        testi = a_gruppi(6, 8, esegui, e_finita, lambda: liberate.append(1))
        self.assertEqual(testi, [str(k) for k in range(6)])
        self.assertEqual(chiamate, [(0, 6), (0, 4), (0, 2), (2, 4), (4, 6)])
        self.assertEqual(len(liberate), 2)

    def test_neanche_un_pezzo(self):
        def esegui(i, f):
            raise Finita()

        with self.assertRaises(MemoriaEsaurita):
            a_gruppi(3, 4, esegui, e_finita)

    def test_avanzamento(self):
        visti = []
        a_gruppi(5, 2, lambda i, f: [""] * (f - i), e_finita, avanzamento=lambda a, n: visti.append((a, n)))
        self.assertEqual(visti, [(2, 5), (4, 5), (5, 5)])

    def test_altri_errori_non_si_riprovano(self):
        def esegui(i, f):
            raise ValueError("file rovinato")

        with self.assertRaises(ValueError):
            a_gruppi(3, 4, esegui, e_finita)


class Memoria(unittest.TestCase):
    GB = 2**30

    def test_gruppo_dalla_memoria_libera(self):
        self.assertEqual(gruppo_per_memoria(4.0 * self.GB), 16)  # PC libero: il massimo
        self.assertEqual(gruppo_per_memoria(2.6 * self.GB), 12)  # Chrome e altre app aperte
        self.assertEqual(gruppo_per_memoria(0.5 * self.GB), 1)  # quasi piena: un pezzo alla volta

    def test_riconosce_la_memoria_finita(self):
        class OutOfMemoryError(RuntimeError):
            pass

        self.assertTrue(memoria_finita(OutOfMemoryError("CUDA out of memory. Tried to allocate")))
        self.assertTrue(memoria_finita(RuntimeError("CUDA error: out of memory")))
        self.assertTrue(memoria_finita(RuntimeError("CUBLAS_STATUS_ALLOC_FAILED when calling cublasCreate")))
        self.assertFalse(memoria_finita(RuntimeError("CUDA error: device-side assert triggered")))


if __name__ == "__main__":
    unittest.main()
