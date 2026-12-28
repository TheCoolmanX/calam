"""Il ponte: pausa, annulla, ordine, memoria della coda, avvisi, testo in diretta, impostazioni, modelli."""

import os
import tempfile
import threading
import time
import unittest
from pathlib import Path

import numpy as np

from calam import catalogo, impostazioni, pc
from calam.coda import Coda
from calam.interfaccia import ponte as modulo_ponte
from calam.interfaccia import servizi
from calam.interfaccia.ponte import Ponte
from calam.segmenti import Segmento

PC_FINTO = pc.PC((pc.SchedaVideo("NVIDIA GeForce RTX 4060 Laptop GPU", 8188, "1"),), 16000, 50000)


class Motore:
    """Tre pezzi per file; a ogni pezzo dice l'avanzamento e il testo scritto finora."""
    nome = "Finto"
    lingue = frozenset({"it", "en"})
    cancello: threading.Event | None = None   # se c'è, il motore aspetta qui prima del secondo pezzo
    partito: threading.Event | None = None
    ordine: list[str] = []

    def trascrivi(self, audio, lingua, pulita=True, orari=False, avanzamento=None, parziale=None):
        finora = []
        for i in range(1, 4):
            if i == 2 and self.partito is not None:
                self.partito.set()
            if i == 2 and self.cancello is not None:
                self.cancello.wait(5)
            # «straniero»: come Cohere con una lingua che non conosce, quasi tutto incerto
            incerte = 0.5 if "straniero" in self.__class__.__name__.lower() else 0.0
            finora.append(Segmento(float(i - 1) * 40, float(i) * 40, f"Frase {i} in {lingua}. " +
                                   " ".join(f"parola{k}" for k in range(12)), incerte=incerte))
            if parziale:
                parziale(list(finora))
            if avanzamento:
                avanzamento(i, 3)
        return finora

    def chiudi(self):
        pass


class Finestra:
    def __init__(self):
        self.eventi = []

    def evaluate_js(self, codice):
        self.eventi.append(codice)

    def destroy(self):
        self.chiusa = True


class Base(unittest.TestCase):
    def setUp(self):
        self.cartella = tempfile.TemporaryDirectory()
        self.addCleanup(self.cartella.cleanup)
        self.base = Path(self.cartella.name)
        vecchi = {k: os.environ.get(k) for k in ("CALAM_HOME", "CALAM_MODELLI")}
        os.environ["CALAM_HOME"] = str(self.base / "utente")
        os.environ["CALAM_MODELLI"] = str(self.base / "modelli")
        self.addCleanup(lambda: [os.environ.__setitem__(k, v) if v else os.environ.pop(k, None)
                                 for k, v in vecchi.items()])
        self.addCleanup(self.ferma_fili)   # prima di rimettere CALAM_HOME: chi finisce tardi scriveva nel registro vero
        self.audio = np.zeros(16000, dtype=np.float32)
        self.notifiche = []
        modulo_ponte.INTERVALLO_TESTO, self._vecchio = 0.0, modulo_ponte.INTERVALLO_TESTO
        self.addCleanup(lambda: setattr(modulo_ponte, "INTERVALLO_TESTO", self._vecchio))

    def ferma_fili(self):
        for filo in threading.enumerate():
            if filo.name in ("calam-coda", "calam-prepara"):
                filo.join(timeout=5)

    def file(self, *nomi):
        creati = []
        for nome in nomi:
            f = self.base / nome
            f.write_bytes(b"finto")
            creati.append(str(f))
        return creati

    def ponte(self, motore=Motore, **altro):
        coda = lambda d, p: Coda({"finto": motore}, lambda lingua: "finto",  # noqa: E731
                                 durata=lambda f: 60.0, carica=lambda f: self.audio)
        p = Ponte(crea_coda=coda, durata=lambda f: 60.0, riconosci=lambda: PC_FINTO,
                  notifica=lambda titolo, testo: self.notifiche.append((titolo, testo)), **altro)
        p._collega(Finestra())
        return p

    def aspetta(self, ponte, tipo="finito"):
        arrivato = threading.Event()
        originale = ponte._manda

        def manda(evento):
            originale(evento)
            if evento["tipo"] == tipo:
                arrivato.set()

        ponte._manda = manda
        return arrivato

    def stati(self, ponte):
        return [v["stato"] for v in ponte.stato_iniziale()["voci"]]


class TestCoda(Base):
    def test_testo_in_diretta_e_forma_d_onda(self):
        p = self.ponte()
        p.aggiungi(self.file("lezione.mp3"))
        finito = self.aspetta(p)
        self.assertTrue(p.trascrivi())
        self.assertTrue(finito.wait(10))
        eventi = "\n".join(p._finestra.eventi)
        self.assertIn('"tipo": "testo"', eventi)
        self.assertIn("Frase 1 in None.", eventi)
        self.assertIn('"tipo": "onda"', eventi)
        self.assertEqual(self.stati(p), ["fatto"])

    def test_pausa_e_riprendi(self):
        cancello, partito = threading.Event(), threading.Event()

        class Lento(Motore):
            pass

        Lento.cancello, Lento.partito = cancello, partito
        p = self.ponte(Lento)
        p.aggiungi(self.file("lezione.mp3"))
        self.assertFalse(p.pausa())  # non sta lavorando
        finito = self.aspetta(p)
        p.trascrivi()
        self.assertTrue(partito.wait(5))
        self.assertTrue(p.pausa())
        cancello.set()
        self.assertFalse(finito.wait(0.5))  # in pausa non va avanti
        self.assertEqual(self.stati(p), ["corso"])
        self.assertTrue(p.riprendi())
        self.assertTrue(finito.wait(10))
        self.assertEqual(self.stati(p), ["fatto"])

    def test_annulla_il_file_in_corso_e_va_avanti(self):
        cancello, partito = threading.Event(), threading.Event()

        class Lento(Motore):
            pass

        Lento.cancello, Lento.partito = cancello, partito
        p = self.ponte(Lento)
        primo, secondo = [v["id"] for v in p.aggiungi(self.file("uno.mp3", "due.mp3"))]
        finito = self.aspetta(p)
        p.trascrivi()
        self.assertTrue(partito.wait(5))
        self.assertFalse(p.annulla(secondo))  # non è in corso
        self.assertTrue(p.annulla(primo))
        cancello.set()
        self.assertTrue(finito.wait(10))
        self.assertEqual(self.stati(p), ["annullato", "fatto"])
        self.assertEqual(p.riprova(primo)["stato"], "attesa")

    def test_ferma_subito_rimette_il_file_in_attesa(self):
        cancello, partito = threading.Event(), threading.Event()

        class Lento(Motore):
            pass

        Lento.cancello, Lento.partito = cancello, partito
        p = self.ponte(Lento)
        p.aggiungi(self.file("uno.mp3", "due.mp3"))
        finito = self.aspetta(p)
        p.trascrivi()
        self.assertTrue(partito.wait(5))
        p.pausa()
        self.assertTrue(p.ferma_subito())
        cancello.set()
        self.assertTrue(finito.wait(10))
        self.assertEqual(self.stati(p), ["attesa", "attesa"])
        self.assertEqual(self.notifiche, [])  # fermata da chi usa Calam: nessun avviso di fine coda

    def test_ordine_cambiato_mentre_lavora(self):
        cancello, partito = threading.Event(), threading.Event()
        fatti = []

        class Lento(Motore):
            pass

        Lento.cancello, Lento.partito = cancello, partito
        p = self.ponte(Lento)
        ids = [v["id"] for v in p.aggiungi(self.file("a.mp3", "b.mp3", "c.mp3"))]
        originale = p._manda

        def manda(evento):
            if evento["tipo"] == "voce" and evento["voce"]["stato"] == "fatto":
                fatti.append(evento["voce"]["nome"])
            originale(evento)

        p._manda = manda
        finito = self.aspetta(p)
        p.trascrivi()
        self.assertTrue(partito.wait(5))
        self.assertTrue(p.sposta(ids[2], 1))  # c passa davanti a b
        self.assertTrue(p.togli(ids[1]))      # e b viene tolto
        cancello.set()
        self.assertTrue(finito.wait(10))
        self.assertEqual(fatti, ["a.mp3", "c.mp3"])
        self.assertEqual([v["nome"] for v in p.stato_iniziale()["voci"]], ["a.mp3", "c.mp3"])

    def test_file_aggiunto_mentre_lavora_e_messo_in_alto_passa_davanti(self):
        cancello, partito = threading.Event(), threading.Event()
        fatti = []

        class Lento(Motore):
            pass

        Lento.cancello, Lento.partito = cancello, partito
        p = self.ponte(Lento)
        p.aggiungi(self.file("a.mp3", "b.mp3", "c.mp3"))
        originale = p._manda

        def manda(evento):
            if evento["tipo"] == "voce" and evento["voce"]["stato"] == "fatto":
                fatti.append(evento["voce"]["nome"])
            originale(evento)

        p._manda = manda
        finito = self.aspetta(p)
        p.trascrivi()
        self.assertTrue(partito.wait(5))                  # a è in corso
        nuovo = p.aggiungi(self.file("d.mp3"))[0]["id"]   # d arriva in fondo, a coda avviata
        self.assertTrue(p.sposta(nuovo, 1))               # e passa subito dopo a
        cancello.set()
        self.assertTrue(finito.wait(10))
        self.assertEqual(fatti, ["a.mp3", "d.mp3", "b.mp3", "c.mp3"])
        self.assertEqual(self.stati(p), ["fatto"] * 4)

    def test_file_aggiunto_mentre_lavora_in_fondo_aspetta_il_suo_turno(self):
        cancello, partito = threading.Event(), threading.Event()
        caricati = []

        class Lento(Motore):
            def __init__(self):
                caricati.append(1)

        Lento.cancello, Lento.partito = cancello, partito
        p = self.ponte(Lento)
        p.aggiungi(self.file("a.mp3", "b.mp3"))
        finito = self.aspetta(p)
        p.trascrivi()
        self.assertTrue(partito.wait(5))
        p.aggiungi(self.file("c.mp3"))   # in fondo: il giro in corso fa b, poi ne parte uno con c
        cancello.set()
        self.assertTrue(finito.wait(10))
        self.assertEqual([v["nome"] for v in p.stato_iniziale()["voci"]], ["a.mp3", "b.mp3", "c.mp3"])
        self.assertEqual(self.stati(p), ["fatto"] * 3)
        self.assertEqual(len(caricati), 1)   # il modello resta caricato da un giro all'altro

    def test_avviso_se_la_trascrizione_sembra_sbagliata(self):
        class Straniero(Motore):
            pass

        p = self.ponte(Straniero)
        voce = p.aggiungi(self.file("russo.mp3"))[0]
        finito = self.aspetta(p)
        p.trascrivi()
        self.assertTrue(finito.wait(10))
        fatta = p.stato_iniziale()["voci"][0]
        self.assertEqual((fatta["stato"], fatta["avviso"], fatta["lingua"]), ("fatto", "lingua", None))
        self.assertIsNone(p.imposta_lingua(voce["id"], "troppolungo"))
        rifatta = p.imposta_lingua(voce["id"], "ro")   # con l'avviso si sceglie la lingua e il file torna in attesa
        self.assertEqual((rifatta["stato"], rifatta["lingua"], rifatta["avviso"], rifatta["uscite"]), ("attesa", "ro", None, []))
        q = self.ponte()
        q.aggiungi(self.file("lezione.mp3"))
        finito = self.aspetta(q)
        q.trascrivi()
        self.assertTrue(finito.wait(10))
        self.assertIsNone(q.stato_iniziale()["voci"][-1]["avviso"])   # tutto sicuro: nessun avviso

    def test_la_coda_della_0_2_si_legge_ancora(self):
        import json
        uno, due = self.file("uno.mp3", "due.mp3")
        (self.base / "utente").mkdir(parents=True, exist_ok=True)
        (self.base / "utente" / "coda.json").write_text(json.dumps([
            {"id": "v1", "nome": "uno.mp3", "percorso": uno, "stato": "chiedi", "lingua": "it", "sicurezza": 0.3,
             "candidate": ["it", "en"], "lingua_scelta": False},
            {"id": "v2", "nome": "due.mp3", "percorso": due, "stato": "attesa", "lingua": "en", "lingua_scelta": True}]),
            encoding="utf-8")
        voci = self.ponte().stato_iniziale()["voci"]
        self.assertEqual([(v["stato"], v["lingua"]) for v in voci], [("attesa", None), ("attesa", "en")])
        self.assertNotIn("candidate", voci[0])

    def test_lingua_cambiata_mentre_lavora_vale_davvero(self):
        cancello, partito = threading.Event(), threading.Event()

        class Lento(Motore):
            pass

        Lento.cancello, Lento.partito = cancello, partito
        p = self.ponte(Lento)
        primo, secondo = [v["id"] for v in p.aggiungi(self.file("uno.mp3", "due.mp3"))]
        finito = self.aspetta(p)
        p.trascrivi()
        self.assertTrue(partito.wait(5))  # "due" è già stato preparato con la lingua automatica
        self.assertEqual(p.imposta_lingua(secondo, "en")["lingua"], "en")
        cancello.set()
        self.assertTrue(finito.wait(10))
        self.assertEqual(self.stati(p), ["fatto", "fatto"])
        self.assertIn("Frase 1 in en.", p.testo(secondo))
        self.assertIn("Frase 1 in None.", p.testo(primo))

    def test_l_avviso_di_fine_coda_conta_solo_i_file_di_questa_volta(self):
        p = self.ponte()
        p.imposta("lingua_app", "it")
        p.fuoco(False)
        p.aggiungi(self.file("uno.mp3", "due.mp3"))
        finito = self.aspetta(p)
        p.trascrivi()
        self.assertTrue(finito.wait(10))
        p.aggiungi(self.file("tre.mp3"))
        ancora = self.aspetta(p)
        p.trascrivi()
        self.assertTrue(ancora.wait(10))
        time.sleep(0.05)
        self.assertEqual([testo for _, testo in self.notifiche], ["2 file trascritti.", "1 file trascritto."])

    def test_modello_scelto_per_un_file(self):
        class Altro(Motore):
            nome = "Altro"

        coda = lambda d, p: Coda({"finto": Motore, "whisper-small": Altro}, lambda lingua: "finto",  # noqa: E731
                                 durata=lambda f: 60.0, carica=lambda f: self.audio)
        p = Ponte(crea_coda=coda, durata=lambda f: 60.0, riconosci=lambda: PC_FINTO, notifica=lambda a, b: None)
        p._collega(Finestra())
        primo, secondo = [v["id"] for v in p.aggiungi(self.file("uno.mp3", "due.mp3"))]
        self.assertIsNone(p.imposta_modello(secondo, "inesistente"))
        self.assertEqual(p.imposta_modello(secondo, "whisper-small")["modello_scelto"], "whisper-small")
        p.imposta_lingua(primo, "sw")
        self.assertIsNone(p.imposta_modello(primo, "cohere"))  # Cohere non conosce lo swahili
        p.imposta_lingua(primo, "it")
        self.assertEqual(p.imposta_modello(primo, "cohere")["modello_scelto"], "cohere")
        self.assertIsNone(p.imposta_lingua(primo, "sw")["modello_scelto"])  # cambiata la lingua: la scelta decade
        finito = self.aspetta(p)
        p.trascrivi()
        self.assertTrue(finito.wait(10))
        voci = p.stato_iniziale()["voci"]
        self.assertEqual([v["motore"] for v in voci], ["finto", "whisper-small"])
        self.assertEqual([v["stato"] for v in voci], ["fatto", "fatto"])
        self.assertIsNone(p.imposta_modello(secondo, None))  # già fatto: non si cambia più

    def test_la_coda_si_ricorda_alla_riapertura(self):
        p = self.ponte()
        p.aggiungi(self.file("uno.mp3", "due.mp3", "tre.mp3"))
        p._voci["v1"]["stato"] = "corso"  # Calam chiusa a metà
        p._salva_coda()
        (self.base / "tre.mp3").unlink()
        nuovo = self.ponte()
        voci = nuovo.stato_iniziale()["voci"]
        self.assertEqual([(v["nome"], v["stato"]) for v in voci], [("uno.mp3", "attesa"), ("due.mp3", "attesa")])
        self.assertNotIn(nuovo.aggiungi(self.file("quattro.mp3"))[0]["id"], ("v1", "v2"))

    def test_notifica_solo_se_la_finestra_non_e_in_primo_piano(self):
        p = self.ponte()
        p.imposta("notifica_file", True)
        p.imposta("lingua_app", "it")
        p.aggiungi(self.file("uno.mp3"))
        finito = self.aspetta(p)
        p.trascrivi()
        self.assertTrue(finito.wait(10))
        time.sleep(0.05)
        self.assertEqual(self.notifiche, [])
        p.fuoco(False)
        p.aggiungi(self.file("due.mp3"))
        ancora = self.aspetta(p)
        p.trascrivi()
        self.assertTrue(ancora.wait(10))
        time.sleep(0.05)
        self.assertEqual([t for t, _ in self.notifiche], ["Trascritto: due.mp3", "Coda finita"])


class TestRevisione(Base):
    def fatto(self):
        p = self.ponte()
        id_ = p.aggiungi(self.file("lezione.mp3"))[0]["id"]
        finito = self.aspetta(p)
        p.trascrivi()
        self.assertTrue(finito.wait(10))
        return p, id_, p.stato_iniziale()["voci"][0]

    def test_correggere_annullare_e_riascoltare(self):
        p, id_, voce = self.fatto()
        uscita = Path(voce["uscite"][0])
        prima = uscita.read_text(encoding="utf-8")
        r = p.revisione(id_)
        self.assertEqual((r["paragrafi"][0]["inizio"], r["paragrafi"][-1]["fine"]), (0.0, 120.0))
        self.assertIsNone(r["paragrafi"][0]["chi"])
        self.assertEqual(r["incerti"], 0)

        # come «Sostituisci» nel pannello: il paragrafo intero, con la parola cambiata
        par = r["paragrafi"][0]
        nuovo = "".join(x[0] for x in par["pezzi"]).replace("Frase 2 in None.", "Frase due, corretta a mano.")
        esito = p.correggi(id_, [[par["inizio"], par["fine"], nuovo]])
        self.assertTrue(esito["ok"])
        self.assertIn("Frase due, corretta a mano.", "".join(x[0] for x in esito["revisione"]["paragrafi"][0]["pezzi"]))
        testo = uscita.read_text(encoding="utf-8")
        self.assertIn("Frase due, corretta a mano.", testo)
        self.assertNotIn("Frase 2 in", testo)
        self.assertIn("Frase 1 in", testo)
        self.assertFalse(testo.startswith("Persona"))  # senza «Chi parla» niente nomi davanti

        esito = p.annulla_correzione(id_)
        self.assertTrue(esito["ok"])
        self.assertEqual(uscita.read_text(encoding="utf-8").strip(), prima.strip())
        self.assertEqual(p.annulla_correzione(id_)["codice"], "nessuno")  # una correzione indietro, non di più
        self.assertFalse(p.correggi(id_, [[500.0, 600.0, "niente"]])["ok"])  # fuori dal file

        from unittest import mock
        with mock.patch.object(modulo_ponte.audio, "pezzo_mp3", return_value=b"ID3mp3") as pezzo:
            a = p.ascolta(id_, 42)
        pezzo.assert_called_once()
        self.assertEqual((a["ok"], a["da"], a["durata"]), (True, 42.0, 60.0))
        self.assertEqual(a["audio"], "SUQzbXAz")
        self.assertEqual(p.ascolta("nessuno", 0)["codice"], "nessuno")

        archivio = Path(voce["archivio"])
        p.correggi(id_, [[0.0, 40.0, "Una."]])
        self.assertTrue(archivio.with_name(archivio.stem + ".prima.json").exists())
        p.svuota_fatti()  # la riga se ne va, e con lei le parole e la copia per «Annulla»
        self.assertFalse(archivio.exists())
        self.assertFalse(archivio.with_name(archivio.stem + ".prima.json").exists())
        self.assertIsNone(p.revisione(id_))

    def test_un_file_aperto_altrove_non_lascia_la_correzione_a_meta(self):
        from unittest import mock
        p, id_, voce = self.fatto()
        uscita = Path(voce["uscite"][0])
        orari = uscita.with_name(uscita.stem + " - orari.txt")
        orari.write_text("[00:00] come prima", encoding="utf-8")
        p._voci[id_]["uscite"].append(str(orari))
        prima, vera = uscita.read_text(encoding="utf-8"), Path.replace

        def bloccato(self, dove):
            if Path(dove) == orari:
                raise PermissionError(13, "Permission denied")
            return vera(self, dove)
        with mock.patch.object(Path, "replace", bloccato):
            r = p.correggi(id_, [[0.0, 40.0, "Una."]])
        self.assertEqual((r["ok"], r["codice"], r["file"]), (False, "aperto", orari.name))
        self.assertEqual(uscita.read_text(encoding="utf-8"), prima)      # anche l'altro torna com'era
        self.assertEqual(orari.read_text(encoding="utf-8"), "[00:00] come prima")
        self.assertNotIn("Una.", str(p.revisione(id_)["paragrafi"][0]["pezzi"][0][0][:5]))
        self.assertEqual([f.name for f in uscita.parent.iterdir() if "parziale" in f.name], [])
        self.assertEqual(p.annulla_correzione(id_)["codice"], "nessuno")   # non c'è niente da annullare
        self.assertTrue(p.correggi(id_, [[0.0, 40.0, "Una."]])["ok"])      # chiuso il file, si riprova

    def test_un_file_vecchio_si_apre_con_gli_orari(self):
        p, id_, voce = self.fatto()
        uscita = Path(voce["uscite"][0])
        orari = uscita.with_name(uscita.stem + " - orari.txt")
        orari.write_text("[00:00] con gli orari", encoding="utf-8")
        p._voci[id_]["uscite"].append(str(orari))
        self.assertEqual(p.testo(id_, True), "[00:00] con gli orari")
        self.assertNotIn("[00:00]", p.testo(id_))


class Riconoscitore:
    """Due persone: la prima parla fino a 40 secondi, poi la seconda."""
    def chi_parla(self, audio, avanzamento=None):
        if avanzamento:
            avanzamento(1, 1)
        return [(0.0, 40.0, 0), (40.0, 120.0, 1)]

    def chiudi(self):
        pass


class TestChiParla(Base):
    def setUp(self):
        super().setUp()
        vecchio = os.environ.get("HF_HUB_CACHE")
        os.environ["HF_HUB_CACHE"] = str(self.base / "hf")  # la cache vera di Hugging Face non conta
        self.addCleanup(lambda: os.environ.__setitem__("HF_HUB_CACHE", vecchio) if vecchio
                        else os.environ.pop("HF_HUB_CACHE", None))

    def ponte_persone(self):
        coda = lambda d, p: Coda({"finto": Motore}, lambda lingua: "finto", durata=lambda f: 60.0,  # noqa: E731
                                 carica=lambda f: self.audio, riconoscitore=Riconoscitore)
        p = Ponte(crea_coda=coda, durata=lambda f: 60.0, riconosci=lambda: PC_FINTO, notifica=lambda a, b: None)
        p._collega(Finestra())
        p.imposta("chi_parla", True)
        return p

    def test_senza_il_modello_chiede_di_scaricarlo(self):
        p = self.ponte_persone()
        p.aggiungi(self.file("riunione.mp3"))
        finito = self.aspetta(p)
        p.trascrivi()
        self.assertTrue(finito.wait(10))
        voce = p.stato_iniziale()["voci"][0]
        self.assertEqual((voce["stato"], voce["codice"], voce["mancano"]), ("errore", "modello_mancante", ["sortformer"]))
        riga = next(r for r in p.modelli()["righe"] if r["nome"] == "sortformer")
        self.assertEqual((riga["tipo"], riga["consiglio"], riga["dove"]), ("persone", "serve", "manca"))

    def test_nomi_e_unioni_riscrivono_i_file(self):
        cartella = self.base / "modelli" / "models--nvidia--diar_streaming_sortformer_4spk-v2" / "snapshots" / "abc"
        cartella.mkdir(parents=True)
        (cartella / "diar_streaming_sortformer_4spk-v2.nemo").write_bytes(b"finto")
        p = self.ponte_persone()
        id_ = p.aggiungi(self.file("riunione.mp3"))[0]["id"]
        finito = self.aspetta(p)
        p.trascrivi()
        self.assertTrue(finito.wait(10))
        voce = p.stato_iniziale()["voci"][0]
        self.assertEqual((voce["stato"], voce["persone"]), ("fatto", 2))
        testo = Path(voce["uscite"][0]).read_text(encoding="utf-8")
        self.assertTrue(testo.startswith("Persona 1: Frase 1"))
        self.assertIn("\n\nPersona 2: Frase 2", testo)
        elenco = p.persone(id_)
        self.assertEqual([r["persona"] for r in elenco["righe"]], [0, 1])
        self.assertEqual(elenco["parola"], "Persona")

        esito = p.imposta_persone(id_, {"0": "Anna", "1": "Bruno"}, {})
        self.assertEqual(esito, {"ok": True, "riscritti": 1, "mancano": 0})
        testo = Path(voce["uscite"][0]).read_text(encoding="utf-8")
        self.assertTrue(testo.startswith("Anna: Frase 1"))
        self.assertIn("Bruno: Frase 2", testo)
        self.assertEqual(p.persone(id_)["nomi"], {"0": "Anna", "1": "Bruno"})

        # correzione a mano: i paragrafi di Bruno in realtà li dice Anna
        paragrafi = p.persone(id_)["paragrafi"]
        self.assertEqual([x["persona"] for x in paragrafi], [0, 1, 1])
        for di_bruno in paragrafi[1:]:
            esito = p.cambia_persona(id_, di_bruno["inizio"], di_bruno["fine"], 0)
            self.assertTrue(esito["ok"])
        self.assertEqual({x["persona"] for x in esito["persone"]["paragrafi"]}, {0})
        self.assertEqual([(r["persona"], r["secondi"] > 0) for r in esito["persone"]["righe"]], [(0, True), (1, False)])
        testo = Path(voce["uscite"][0]).read_text(encoding="utf-8")
        self.assertNotIn("Bruno", testo)
        p.imposta_persone(id_, {"0": "Anna", "1": "Bruno"}, {})  # cambiare i nomi non toglie le correzioni
        self.assertEqual(p.persone(id_)["cambi"], 2)
        self.assertNotIn("Bruno", Path(voce["uscite"][0]).read_text(encoding="utf-8"))
        p.annulla_cambio(id_)
        esito = p.annulla_cambio(id_)
        self.assertEqual(esito["persone"]["cambi"], 0)
        self.assertIn("Bruno: Frase 2", Path(voce["uscite"][0]).read_text(encoding="utf-8"))

        p.imposta_persone(id_, {"0": "Anna"}, {"1": 0})  # sono la stessa persona: un nome solo, una volta sola
        testo = Path(voce["uscite"][0]).read_text(encoding="utf-8")
        self.assertEqual(testo.count("Anna:"), 1)
        self.assertNotIn("Persona 2", testo)

        archivio = Path(voce["archivio"])
        self.assertTrue(archivio.exists())
        p.svuota_fatti()
        self.assertFalse(archivio.exists())
        self.assertIsNone(p.persone(id_))
        self.assertEqual(p.imposta_persone(id_, {}, {})["codice"], "nessuno")


class TestImpostazioni(Base):
    def test_formati_cartella_e_opzioni(self):
        p = self.ponte()
        self.assertEqual(p.stato_iniziale()["formati"], ["txt"])
        self.assertFalse(p.imposta("formati", ["pdf"]))
        # il testo si salva sempre: anche senza chiederlo
        self.assertTrue(p.imposta("formati", []))
        self.assertEqual(p.stato_iniziale()["formati"], ["txt"])
        self.assertTrue(p.imposta("formati", ["srt"]))
        self.assertEqual(p.stato_iniziale()["formati"], ["txt", "srt"])
        impostazioni.salva(formati=["orari"])   # salvate da una versione vecchia, senza il testo
        self.assertEqual(p.stato_iniziale()["formati"], ["txt", "orari"])
        self.assertTrue(p.imposta("formati", ["srt", "txt"]))
        self.assertTrue(p.imposta("pulita", False))
        self.assertFalse(p.imposta("pulita", "no"))
        self.assertTrue(p.imposta("intestazione", True))
        uscita = self.base / "testi"
        self.assertEqual(p._usa_cartella("uscita", uscita), {"ok": True, "cartella": str(uscita)})
        o = p._opzioni()
        self.assertEqual((o.formati, o.pulita, o.intestazione, o.cartella_uscita), (("txt", "srt"), False, True, uscita))
        p.aggiungi(self.file("lezione.mp3"))
        finito = self.aspetta(p)
        p.trascrivi()
        self.assertTrue(finito.wait(10))
        self.assertEqual(sorted(f.name for f in uscita.iterdir()), ["lezione.srt", "lezione.txt"])
        self.assertTrue(p.testo("v1").startswith("Trascritto con Calam"))
        self.assertTrue(p.imposta("cartella_uscita", None))
        self.assertIsNone(p.stato_iniziale()["cartella_uscita"])

    def test_aggiornamenti(self):
        p = self.ponte(ultima_versione=lambda: {"versione": "9.0.0", "url": servizi.PAGINA_RILASCI})
        self.assertEqual(p.controlla_aggiornamenti()["versione"], "9.0.0")
        self.assertIsNone(self.ponte(ultima_versione=lambda: {"versione": "0.0.1", "url": ""}).controlla_aggiornamenti())
        self.assertEqual(self.ponte(ultima_versione=lambda: None).controlla_aggiornamenti(), {"errore": True})
        self.assertTrue(servizi.piu_nuova("v1.10", "1.9.3"))
        self.assertFalse(servizi.piu_nuova("1.0", "1.0.0"))

    def test_aggiorna_ora_scarica_installa_e_chiude(self):
        nuova = {"versione": "9.0.0", "url": servizi.PAGINA_RILASCI, "installer": servizi.SCARICA_RILASCI + "v9.0.0/Calam-9.0.0-installa.exe",
                 "sha256": "ab" * 32, "byte": 10}
        fatto, installati = threading.Event(), []
        def scarica(indirizzo, sha, avanza):
            avanza(5)
            return Path("C:/tmp/Calam-9.0.0-installa.exe")
        def installa(installer, exe):
            installati.append((installer.name, exe.name))
            fatto.set()
        p = self.ponte(ultima_versione=lambda: nuova, scarica_aggiornamento=scarica, installa=installa,
                       calam_installata=lambda: Path("C:/Programmi/Calam/Calam.exe"))
        uscite = []
        p._esci = uscite.append   # altrimenti dopo 8 secondi chiuderebbe i test a metà, senza errori
        self.assertEqual(p.aggiorna_ora()["codice"], "scarico")
        self.assertTrue(fatto.wait(5))
        self.assertEqual(installati, [("Calam-9.0.0-installa.exe", "Calam.exe")])
        time.sleep(1.3)
        self.assertTrue(getattr(p._finestra, "chiusa", False))
        self.assertTrue(any('"aggiorno"' in e and '"fatti": 5' in e for e in p._finestra.eventi))

    def test_aggiorna_ora_casi(self):
        nuova = {"versione": "9.0.0", "url": servizi.PAGINA_RILASCI, "installer": servizi.SCARICA_RILASCI + "x.exe", "sha256": "0" * 64}
        aperte = []
        # copia di sviluppo (nessun Calam.exe): apre la pagina invece di installare
        p = self.ponte(ultima_versione=lambda: nuova, calam_installata=lambda: None)
        p.apri_pagina_rilasci = lambda: aperte.append(1)
        self.assertEqual(p.aggiorna_ora()["codice"], "pagina")
        self.assertEqual(aperte, [1])
        self.assertEqual(self.ponte(ultima_versione=lambda: None).aggiorna_ora()["codice"], "nessuna")
        # impronta sbagliata: errore e il pulsante torna usabile
        def rotto(*_):
            raise servizi.ImprontaSbagliata("no")
        p = self.ponte(ultima_versione=lambda: nuova, scarica_aggiornamento=rotto, installa=lambda *_: self.fail("installato"),
                       calam_installata=lambda: Path("C:/Calam.exe"))
        p.aggiorna_ora()
        for _ in range(50):
            if any('"errore": "impronta"' in e for e in p._finestra.eventi):
                break
            time.sleep(0.05)
        self.assertTrue(any('"errore": "impronta"' in e for e in p._finestra.eventi))
        self.assertFalse(p._aggiorno)

    def test_ultima_versione_legge_installer_e_impronta(self):
        dati = {"tag_name": "v0.2.0", "html_url": servizi.PAGINA_RILASCI + "/tag/v0.2.0", "assets": [
            {"name": "note.txt", "browser_download_url": servizi.SCARICA_RILASCI + "v0.2.0/note.txt", "digest": "sha256:aa"},
            {"name": "Calam-0.2.0-installa.exe", "browser_download_url": servizi.SCARICA_RILASCI + "v0.2.0/Calam-0.2.0-installa.exe",
             "digest": "sha256:ABCD", "size": 54000000}]}
        import io, json as _json
        from unittest import mock
        risposta = mock.MagicMock()
        risposta.__enter__.return_value = io.BytesIO(_json.dumps(dati).encode())
        with mock.patch("urllib.request.urlopen", return_value=risposta):
            v = servizi.ultima_versione()
        self.assertEqual((v["versione"], v["sha256"], v["byte"]), ("0.2.0", "abcd", 54000000))
        # da un altro sito, o senza impronta: niente installer, resta solo la pagina
        dati["assets"][1]["browser_download_url"] = "https://altro.example/Calam-0.2.0-installa.exe"
        risposta.__enter__.return_value = io.BytesIO(_json.dumps(dati).encode())
        with mock.patch("urllib.request.urlopen", return_value=risposta):
            self.assertNotIn("installer", servizi.ultima_versione())

    def test_versioni_di_prova(self):
        ordine = ["0.1.8", "0.1.9a1", "0.1.9b1", "v0.1.9-beta.2", "0.1.9rc1", "0.1.9", "0.1.10b1", "0.1.10"]
        for prima, dopo in zip(ordine, ordine[1:]):
            self.assertTrue(servizi.piu_nuova(dopo, prima), (dopo, prima))
            self.assertFalse(servizi.piu_nuova(prima, dopo), (prima, dopo))
        self.assertTrue(servizi.di_prova("0.1.9b1"))
        self.assertFalse(servizi.di_prova("0.1.9"))

        def rilascio(tag, prerelease=False, draft=False):
            return {"tag_name": tag, "prerelease": prerelease, "draft": draft, "html_url": servizi.PAGINA_RILASCI, "assets": []}
        elenco = [rilascio("v0.2.0b1", prerelease=True), rilascio("v0.2.0b2", draft=True), rilascio("v0.1.9")]
        import io, json as _json
        from unittest import mock
        risposta = mock.MagicMock()
        risposta.__enter__.side_effect = lambda: io.BytesIO(_json.dumps(elenco).encode())
        with mock.patch("urllib.request.urlopen", return_value=risposta):
            v = servizi.ultima_versione(anteprime=True)
        self.assertEqual((v["versione"], v["prova"]), ("0.2.0b1", True))  # la bozza non conta

        chiesto = []
        p = self.ponte(ultima_versione=lambda anteprime=False: chiesto.append(anteprime) or {"versione": "9.0.0b1", "url": ""})
        p.controlla_aggiornamenti()
        p.imposta("anteprime", True)
        self.assertEqual(p.controlla_aggiornamenti()["versione"], "9.0.0b1")
        self.assertEqual(chiesto, [False, True])

    def test_benvenuto_una_volta_sola(self):
        p = self.ponte()
        self.assertFalse(p.stato_iniziale()["benvenuto_fatto"])
        p.imposta("benvenuto_fatto", True)
        self.assertTrue(self.ponte().stato_iniziale()["benvenuto_fatto"])
        self.assertEqual(impostazioni.leggi()["benvenuto_fatto"], True)


class TestModelli(Base):
    def test_elenco_con_i_consigli_per_questo_pc(self):
        m = self.ponte().modelli()
        righe = {r["nome"]: r for r in m["righe"]}
        self.assertEqual(set(righe), set(catalogo.NOMI))
        self.assertEqual(righe["cohere"]["consiglio"], "serve")
        self.assertEqual(righe["whisper-large"]["consiglio"], "facoltativo")
        self.assertIsNone(righe["whisper-turbo"]["consiglio"])   # la lingua la riconosce Cohere
        self.assertEqual(righe["cohere"]["profili"], ["veloce", "preciso"])
        self.assertTrue(m["fissata"])
        self.assertEqual(m["scelte"]["preciso"], ["cohere", "whisper-large"])
        self.assertEqual(m["servono"]["preciso"], ["cohere"])
        self.assertIn("it", m["lingue_pronte"])   # nessun modello sul disco: le lingue di Cohere, il modello di base
        self.assertNotIn("ro", m["lingue_pronte"])
        self.assertIn("it", righe["cohere"]["codici"])
        self.assertIsNone(righe["whisper-turbo"]["codici"])

    def finche(self, condizione, secondi=5):
        fine = time.monotonic() + secondi
        while not condizione() and time.monotonic() < fine:
            time.sleep(0.02)
        self.assertTrue(condizione())

    def test_si_porta_avanti_appena_ci_sono_file(self):
        creati = []

        class Contato(Motore):
            def __init__(self):
                creati.append(self)

        p = self.ponte(motore=Contato, prepara=True)
        p.aggiungi(self.file("lezione.mp3", "seminario.mp3"))
        self.finche(lambda: p._caldi.nome == "finto" and p._prepara_filo is None)
        self.assertEqual(self.stati(p), ["attesa", "attesa"])
        finito = self.aspetta(p)
        self.assertTrue(p.trascrivi())
        self.assertTrue(finito.wait(5))
        self.assertEqual(self.stati(p)[0], "fatto")
        self.assertEqual(len(creati), 1)   # il modello caricato in anticipo è quello usato, e resta caricato
        nuovo, = p.aggiungi(self.file("seconda.mp3"))
        finito = self.aspetta(p)
        self.finche(lambda: p._prepara_filo is None and p._caldi.nome == "finto")
        pronti = len(creati)
        p.trascrivi()
        self.assertTrue(finito.wait(5))
        self.assertEqual(len(creati), pronti)   # «Trascrivi» non ricarica niente
        p._lascia_i_modelli()
        self.assertIsNone(p._caldi.nome)

    def test_senza_portarsi_avanti_non_tocca_niente(self):
        p = self.ponte(prepara=True)
        p.imposta("prepara", False)
        voce, = p.aggiungi(self.file("lezione.mp3"))
        time.sleep(0.2)
        self.assertIsNone(p.stato_iniziale()["voci"][0]["lingua"])
        self.assertIsNone(p._caldi.nome)

    def test_voti_e_consiglio_delle_due_scelte(self):
        m = self.ponte().modelli()
        self.assertEqual(m["consigliata"], "preciso")
        self.assertEqual(m["voti"]["preciso"], {"qualita": 5, "velocita": 5})
        self.assertFalse(m["oltre"])       # con la scheda video Preciso usa già il modello più preciso
        self.assertFalse(m["corretti"])
        senza = Ponte(riconosci=lambda: pc.PC((), 16000, 50000), durata=lambda f: 60.0, crea_coda=lambda d, p: None)
        m = senza.modelli()
        self.assertEqual(m["consigliata"], "veloce")
        self.assertEqual(m["voti"]["preciso"], {"qualita": 5, "velocita": 3})    # Cohere intero: 16 GB bastano
        self.assertEqual(m["voti"]["veloce"], {"qualita": 4, "velocita": 4})  # nano
        self.assertEqual(m["scelte"]["veloce"], ["cohere-nano", "parakeet", "whisper-turbo"])
        self.assertFalse(m["oltre"])
        poca = Ponte(riconosci=lambda: pc.PC((), 8000, 50000), durata=lambda f: 60.0, crea_coda=lambda d, p: None)
        m = poca.modelli()
        self.assertEqual(m["scelte"]["preciso"], ["cohere-nano", "parakeet", "whisper-turbo"])  # 8 GB: niente Cohere
        self.assertTrue(m["oltre"])        # in Esperto si può scegliere Cohere intero, a proprio rischio

    def test_i_tempi_seguono_le_trascrizioni_fatte_qui(self):
        from calam import misure
        p = self.ponte()
        prima = {r["nome"]: r for r in p.modelli()["righe"]}
        self.assertEqual((prima["cohere"]["ora_gpu"], prima["cohere"]["misurato"]), (48, False))
        misure.registra("cohere", "cuda", 3600, 96)
        m = p.modelli()
        dopo = {r["nome"]: r for r in m["righe"]}
        self.assertEqual((dopo["cohere"]["ora_gpu"], dopo["cohere"]["misurato"]), (96, True))
        self.assertEqual((dopo["whisper-turbo"]["ora_gpu"], dopo["whisper-turbo"]["misurato"]), (240, False))
        self.assertTrue(m["corretti"])

    def test_aggiunge_un_modello_da_hugging_face(self):
        from unittest import mock
        p = self.ponte()
        f, = self.file("lezione.mp3")
        voce, = p.aggiungi([f])
        self.assertEqual(p.controlla_modello("non è un indirizzo")["codice"], "forma")
        self.assertEqual(p.controlla_modello("Systran/faster-whisper-small")["codice"], "gia")
        with mock.patch.object(modulo_ponte.gestore, "esamina", lambda repo: {"ok": True, "repo": repo, "mega": 1500,
                                                                               "licenza": "mit"}):
            trovato = p.controlla_modello("https://huggingface.co/Autore/whisper-it")
        self.assertEqual(trovato["repo"], "Autore/whisper-it")
        self.assertEqual(p.aggiungi_modello(trovato["repo"], trovato["mega"], trovato["licenza"]),
                         {"ok": True, "nome": "hf:autore/whisper-it"})
        riga = next(r for r in p.modelli()["righe"] if r["nome"] == "hf:autore/whisper-it")
        self.assertEqual((riga["aggiunto"], riga["dove"], riga["mega"], riga["codici"]), (True, "manca", 1500, None))
        self.assertEqual(p.imposta_modello(voce["id"], "hf:autore/whisper-it")["modello_scelto"], "hf:autore/whisper-it")
        self.assertTrue(p.imposta("modello", "hf:autore/whisper-it"))
        self.assertEqual(p.togli_modello("cohere"), {"ok": False})
        self.assertTrue(p.togli_modello("hf:autore/whisper-it")["ok"])
        self.assertEqual(p.stato_iniziale()["modello"], "auto")
        self.assertIsNone(p.stato_iniziale()["voci"][0]["modello_scelto"])
        self.assertNotIn("hf:autore/whisper-it", [r["nome"] for r in p.modelli()["righe"]])

    def test_scarica_con_avanzamento_e_annulla(self):
        via = threading.Event()

        def scaricatore(m, cartella, avanza, annulla):
            avanza(40)
            via.wait(5)
            if not annulla.is_set():
                avanza(100)

        p = self.ponte(scaricatore=scaricatore, pesa=lambda m: (100, 100))
        fine = self.aspetta(p, "modello")
        self.assertFalse(p.scarica_modello("inesistente"))
        self.assertTrue(p.scarica_modello("parakeet"))
        self.assertFalse(p.scarica_modello("parakeet"))  # già in corso
        for _ in range(100):
            if p._lavori.get("parakeet", {}).get("fatti") == 40:
                break
            time.sleep(0.02)
        riga = next(r for r in p.modelli()["righe"] if r["nome"] == "parakeet")
        self.assertEqual(riga["lavoro"]["totale"], 100)
        self.assertTrue(p.annulla_lavoro("parakeet"))
        via.set()
        for _ in range(100):
            if "parakeet" not in p._lavori:
                break
            time.sleep(0.02)
        self.assertTrue(fine.is_set())
        self.assertIn('"codice": "annullato"', p._finestra.eventi[-1])

    def test_scarica_senza_spazio(self):
        p = self.ponte(scaricatore=lambda *a: self.fail("non deve scaricare"), pesa=lambda m: (10**15, 10**15))
        p.scarica_modello("parakeet")
        for _ in range(100):
            if "parakeet" not in p._lavori:
                break
            time.sleep(0.02)
        self.assertIn('"messaggio": "spazio"', p._finestra.eventi[-1])

    def test_riscarica_non_cancella_se_internet_non_risponde(self):
        cancellati = []
        vero = modulo_ponte.gestore.cancella
        modulo_ponte.gestore.cancella = lambda m: cancellati.append(m.nome) or 0
        self.addCleanup(lambda: setattr(modulo_ponte.gestore, "cancella", vero))

        def senza_rete(m):
            raise OSError("niente internet")

        p = self.ponte(scaricatore=lambda *a: None, pesa=senza_rete)
        self.assertTrue(p.riscarica_modello("parakeet"))
        for _ in range(100):
            if "parakeet" not in p._lavori:
                break
            time.sleep(0.02)
        self.assertEqual(cancellati, [])
        self.assertIn('"codice": "errore"', p._finestra.eventi[-1])
        p = self.ponte(scaricatore=lambda *a: None, pesa=lambda m: (100, 100))
        p.riscarica_modello("parakeet")
        for _ in range(100):
            if "parakeet" not in p._lavori:
                break
            time.sleep(0.02)
        self.assertEqual(cancellati, ["parakeet"])

    def test_non_si_cancella_mentre_trascrive(self):
        p = self.ponte()
        p._lavora.acquire()
        self.assertEqual(p.cancella_modello("parakeet"), {"ok": False, "codice": "occupato"})
        self.assertEqual(p._usa_cartella("modelli", self.base / "altra"), {"ok": False, "codice": "occupato"})
        p._lavora.release()
        self.assertEqual(p.cancella_modello("parakeet"), {"ok": True, "byte": 0})


class TestOnda(unittest.TestCase):
    def test_altezze_tra_8_e_100(self):
        suono = np.concatenate([np.zeros(8000, dtype=np.float32), np.ones(8000, dtype=np.float32) * 0.5])
        barre = modulo_ponte.onda(suono, 10)
        self.assertEqual(len(barre), 10)
        self.assertEqual((barre[0], barre[-1]), (8, 100))
        self.assertEqual(modulo_ponte.onda(np.zeros(3, dtype=np.float32), 10), [8] * 10)


if __name__ == "__main__":
    unittest.main()
