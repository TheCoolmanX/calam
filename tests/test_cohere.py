import unittest

import numpy as np

from calam.cohere import INCERTO, MemoriaEsaurita, _registro, a_gruppi, blocchi, gruppo_per_memoria, memoria_finita, porzioni, unisci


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


class Blocchi(unittest.TestCase):
    """L'audio lungo si prepara a blocchi: oltre le 2h35 il processore di Cohere tutto insieme si chiudeva di colpo."""

    def test_corto_resta_intero(self):
        audio = np.ones(16000 * 10, dtype=np.float32)
        self.assertEqual(len(blocchi(audio, 16000, blocco=60)), 1)

    def test_lungo_si_taglia_nella_pausa_e_non_perde_niente(self):
        audio = np.ones(16000 * 250, dtype=np.float32)
        audio[16000 * 95:16000 * 96] = 0       # una pausa nell'ultimo «minuto» del primo blocco (cerca 30 s)
        parti = blocchi(audio, 16000, blocco=100, cerca=30)
        self.assertEqual(sum(len(x) for x in parti), len(audio))
        self.assertTrue(all(len(x) <= 16000 * 100 for x in parti))
        self.assertTrue(95 <= len(parti[0]) / 16000 <= 96)   # taglio dentro la pausa
        self.assertTrue(np.array_equal(np.concatenate(parti), audio))


class Porzioni(unittest.TestCase):
    """Preparare il blocco a porzioni deve dare gli stessi pezzi che preparandolo intero."""

    def test_gli_stessi_pezzi_del_blocco_intero(self):
        import torch
        from transformers import CohereAsrFeatureExtractor

        estrattore = CohereAsrFeatureExtractor()
        caso = np.random.default_rng(7)
        for secondi in (3, 34, 36, 69, 200, 305):
            with self.subTest(secondi):
                volume = np.repeat(caso.random(secondi * 10), 1600)
                audio = (caso.standard_normal(secondi * 16000) * 0.1 * volume).astype(np.float32)
                interi = estrattore._split_audio_chunks_energy(torch.from_numpy(audio))
                parti = porzioni(torch, estrattore, audio, pezzi=2)
                self.assertTrue(np.array_equal(np.concatenate(parti), audio))
                self.assertEqual(len(parti), -(-len(interi) // 2))
                a_porzioni = [x for p in parti for x in estrattore._split_audio_chunks_energy(torch.from_numpy(p))]
                self.assertEqual([len(x) for x in a_porzioni], [len(x) for x in interi])

    def test_un_processore_diverso_prepara_tutto_insieme(self):
        audio = np.ones(100, dtype=np.float32)
        self.assertEqual(len(porzioni(None, object(), audio)), 1)


class Unisci(unittest.TestCase):
    def test_allunga_e_mette_in_fila(self):
        import torch

        a = {"input_features": torch.ones(2, 5, 3), "attention_mask": torch.ones(2, 5, dtype=torch.bool),
             "decoder_input_ids": torch.zeros(2, 6, dtype=torch.long), "audio_chunk_index": [(0, 0), (0, 1)]}
        b = {"input_features": torch.ones(1, 3, 3), "attention_mask": torch.ones(1, 3, dtype=torch.bool),
             "decoder_input_ids": torch.zeros(1, 6, dtype=torch.long), "audio_chunk_index": [(0, 0)]}
        x = unisci(torch, [a, b], vuoto=0.0)
        self.assertEqual(tuple(x["input_features"].shape), (3, 5, 3))
        self.assertEqual(x["attention_mask"].sum(-1).tolist(), [5, 5, 3])   # l'allungato resta fuori dalla maschera
        self.assertEqual(x["input_features"][2, 3:].abs().sum().item(), 0)
        self.assertEqual(tuple(x["decoder_input_ids"].shape), (3, 6))
        self.assertNotIn("audio_chunk_index", x)
        self.assertIs(unisci(torch, [a]), a)


class Registro(unittest.TestCase):
    def test_quota_di_pezzi_incerti_senza_i_simboli_speciali(self):
        import torch

        r = _registro(torch)
        sicuro, incerto = torch.tensor([[9.0, 0, 0, 0]]), torch.tensor([[1.0, 1.0, 1.0, 1.0]])   # 100% e 25%
        ids = torch.tensor([[2]])
        for punteggi, scelto in ((sicuro, 0), (incerto, 1), (incerto, 3)):
            r(ids, punteggi)
            ids = torch.cat([ids, torch.tensor([[scelto]])], 1)
        quote = r.quote(ids, speciali={3})    # il 3 (fine) non conta: restano un sicuro e un incerto
        self.assertEqual(quote, [0.5])
        self.assertLess(torch.log(torch.tensor(0.25)).item(), INCERTO)
        testi = {0: "Sì.", 1: " Forse."}
        self.assertEqual(r.frasi(0, "Sì. Forse.", lambda pezzi: [testi[x] for x in pezzi]), ((3, 0.0), (9, 1.0)))
        self.assertEqual(r.frasi(0, "Tutt'altro testo.", lambda pezzi: [testi[x] for x in pezzi]), ())
