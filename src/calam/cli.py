"""Riga di comando di Calam.

    calam trascrivi <file o cartelle> [--lingua it] [--formati txt,orari,srt] [--modello cohere|whisper]
                    [--parola-per-parola] [--intestazione] [--uscita CARTELLA]
    calam lingua <file o cartelle>
"""

from __future__ import annotations

import argparse
import sys
import time
from pathlib import Path

from calam import __version__, audio, cohere, modelli, scelta, uscite
from calam.coda import Coda, Opzioni, Stato, Voce
from calam.lingua import RiconoscitoreLingua


def _durata_leggibile(secondi: float) -> str:
    m, s = divmod(round(secondi), 60)
    h, m = divmod(m, 60)
    return f"{h}h{m:02d}" if h else f"{m} min {s:02d} s" if m else f"{s} s"


def _dispositivo(forza_cpu: bool) -> str:
    if forza_cpu:
        return "cpu"
    import torch

    if torch.cuda.is_available():
        return "cuda"
    print("Nessuna scheda video NVIDIA: uso il processore. Sarà più lento e un po' meno preciso.", file=sys.stderr)
    return "cpu"


class Stampa:
    """Racconta il lavoro della coda nel terminale."""

    def __init__(self, interattivo: bool):
        self.interattivo = interattivo
        self._ultimo = 0.0

    def lingua_trovata(self, v: Voce) -> None:
        l = v.lingua
        nota = " (audio misto: uso la lingua prevalente)" if l.mista else ""
        print(f"  {v.file.name}: {l.codice} (probabilità {l.sicurezza:.0%}, "
              f"{l.quota:.0%} delle finestre), {_durata_leggibile(v.durata)}{nota}")

    def conferma_lingua(self, v: Voce) -> str | None:
        if not self.interattivo:
            print(f"  Lingua incerta per {v.file.name}: lo salto. Rilancia con --lingua per sceglierla.")
            return None
        risposta = input(f"  Lingua incerta per {v.file.name}. Invio per confermare «{v.lingua.codice}», "
                         "un altro codice (per esempio en) per cambiarla, «-» per saltarlo: ").strip().lower()
        if risposta == "-":
            return None
        return risposta or v.lingua.codice

    def inizio(self, v: Voce, i: int, n: int) -> None:
        print(f"[{i}/{n}] {v.file.name} ({v.lingua.codice}, {_durata_leggibile(v.durata)})", flush=True)
        self._ultimo = 0.0

    def avanzamento(self, v: Voce, fatti: int, pezzi: int) -> None:
        adesso = time.monotonic()
        if fatti == pezzi or adesso - self._ultimo > 2:
            self._ultimo = adesso
            print(f"\r      {fatti}/{pezzi} pezzi", end="", flush=True)
            if fatti == pezzi:
                print()

    def fine(self, v: Voce) -> None:
        if v.stato is Stato.FATTO:
            velocita = v.durata / v.secondi if v.secondi else 0
            print(f"      fatto con {v.motore} in {_durata_leggibile(v.secondi)} ({velocita:.0f} volte il tempo reale):")
            for u in v.uscite:
                print(f"        {u}")
        elif v.stato is Stato.ERRORE:
            print(f"      ERRORE · {v.file.name}: {v.messaggio}", file=sys.stderr)
        else:
            print(f"      saltato · {v.file.name}: {v.messaggio}")


def _riconoscitore(dispositivo: str) -> RiconoscitoreLingua:
    repo, cartella = modelli.trova_primo(modelli.WHISPER_LINGUA)
    print(f"Riconosco la lingua con {repo.split('/')[-1]}…", flush=True)
    return RiconoscitoreLingua(cartella, dispositivo)


def _cohere(dispositivo: str) -> cohere.MotoreCohere:
    cartella = modelli.trova(modelli.COHERE)
    print(f"Carico {cohere.NOME}…", flush=True)
    return cohere.MotoreCohere(cartella, dispositivo)


def _whisper(dispositivo: str):
    from calam.whisper import MotoreWhisper

    repo, cartella = modelli.trova_primo(modelli.WHISPER_TRASCRIZIONE)
    nome = repo.split("/")[-1].replace("faster-whisper-", "Whisper ")
    print(f"Carico {nome}…", flush=True)
    return MotoreWhisper(cartella, nome, dispositivo)


def _parakeet(dispositivo: str):
    from calam.parakeet import NOME, MotoreParakeet

    cartella = modelli.trova(modelli.PARAKEET)
    print(f"Carico {NOME} (compresso)…", flush=True)
    return MotoreParakeet(cartella, dispositivo)


def _formati(testo: str) -> tuple[str, ...]:
    formati = tuple(dict.fromkeys(f.strip().lower() for f in testo.split(",") if f.strip()))
    sconosciuti = [f for f in formati if f not in uscite.FORMATI]
    if sconosciuti or not formati:
        raise argparse.ArgumentTypeError(f"formati possibili: {', '.join(uscite.FORMATI)}")
    return formati


def _file(percorsi: list[str]) -> list[Path]:
    file = audio.raccogli([Path(p) for p in percorsi])
    mancanti = [f for f in file if not f.is_file()]
    for f in mancanti:
        print(f"Non trovo {f}", file=sys.stderr)
    return [f for f in file if f.is_file()]


def trascrivi(arg: argparse.Namespace) -> int:
    file = _file(arg.percorsi)
    if not file:
        print("Nessun file audio o video da trascrivere.", file=sys.stderr)
        return 2
    dispositivo = _dispositivo(arg.cpu)
    motori = {scelta.COHERE: lambda: _cohere(dispositivo), scelta.WHISPER: lambda: _whisper(dispositivo),
              scelta.PARAKEET: lambda: _parakeet(dispositivo)}
    coda = Coda(lambda: _riconoscitore(dispositivo), motori,
                lambda lingua: scelta.motore_per(lingua, dispositivo, arg.modello))
    opzioni = Opzioni(lingua=arg.lingua, pulita=not arg.parola_per_parola, intestazione=arg.intestazione,
                      cartella_uscita=Path(arg.uscita) if arg.uscita else None, formati=arg.formati)
    print(f"{len(file)} file da trascrivere.")
    inizio = time.monotonic()
    voci = coda.esegui(file, opzioni, Stampa(interattivo=sys.stdin.isatty()))
    fatti = sum(v.stato is Stato.FATTO for v in voci)
    errori = [v for v in voci if v.stato is Stato.ERRORE]
    saltati = [v for v in voci if v.stato is Stato.SALTATO]
    print(f"\nFine: {fatti} trascritti, {len(saltati)} saltati, {len(errori)} con errori, "
          f"in {_durata_leggibile(time.monotonic() - inizio)}.")
    for v in errori + saltati:
        print(f"  {v.stato.value}: {v.file.name} · {v.messaggio}")
    return 1 if errori else 0


def lingua(arg: argparse.Namespace) -> int:
    file = _file(arg.percorsi)
    riconoscitore = _riconoscitore(_dispositivo(arg.cpu))
    try:
        for f in file:
            try:
                l = riconoscitore.rileva(f, audio.durata(f))
            except audio.AudioIllegibile as e:
                print(f"{f.name}: {e}")
                continue
            dubbio = " · INCERTA" if l.incerta else ""
            print(f"{f.name}: {l.codice}, probabilità {l.sicurezza:.0%}, {l.quota:.0%} delle finestre "
                  f"({', '.join(l.tratti)}){dubbio}")
    finally:
        riconoscitore.chiudi()
    return 0


def main(argv: list[str] | None = None) -> int:
    for flusso in (sys.stdout, sys.stderr):
        flusso.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(prog="calam", description="Trascrizione locale di lezioni e riunioni.")
    parser.add_argument("--version", action="version", version=f"Calam {__version__}")
    comandi = parser.add_subparsers(dest="comando", required=True)

    t = comandi.add_parser("trascrivi", help="trascrive file audio o video, o tutti quelli di una cartella")
    t.add_argument("percorsi", nargs="+", help="file o cartelle")
    t.add_argument("--lingua", help="codice della lingua (it, en, …): salta il riconoscimento")
    t.add_argument("--formati", type=_formati, default=("txt",), metavar="txt,orari,srt",
                   help="txt = testo semplice, orari = testo con un orario per blocco, srt = sottotitoli (di base txt)")
    t.add_argument("--modello", choices=scelta.MOTORI,
                   help="motore da usare per tutti i file (di base con la scheda video Cohere, poi Whisper; "
                        "senza, Parakeet, poi Whisper)")
    t.add_argument("--parola-per-parola", action="store_true",
                   help="tiene esitazioni e ripetizioni (di base la trascrizione è pulita)")
    t.add_argument("--intestazione", action="store_true", help="aggiunge modello, lingua, data e ora in cima")
    t.add_argument("--uscita", help="cartella dove salvare i testi (di base accanto all'audio)")
    t.add_argument("--cpu", action="store_true", help="usa il processore anche se c'è una scheda video")
    t.set_defaults(esegui=trascrivi)

    l = comandi.add_parser("lingua", help="dice solo in che lingua è ogni file")
    l.add_argument("percorsi", nargs="+", help="file o cartelle")
    l.add_argument("--cpu", action="store_true", help="usa il processore anche se c'è una scheda video")
    l.set_defaults(esegui=lingua)

    arg = parser.parse_args(argv)
    try:
        return arg.esegui(arg)
    except modelli.ModelloMancante as e:
        print(f"{e} Per ora Calam non scarica i modelli da sola (arriva con il gestore dei modelli).",
              file=sys.stderr)
        return 3
    except KeyboardInterrupt:
        print("\nInterrotto.", file=sys.stderr)
        return 130


if __name__ == "__main__":
    sys.exit(main())
