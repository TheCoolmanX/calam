"""Riga di comando di Calam.

    calam                    (oppure calam finestra) apre la finestra
    calam trascrivi <file o cartelle> [--lingua it] [--formati txt,orari,srt] [--profilo preciso] [--modello cohere]
                    [--parola-per-parola] [--intestazione] [--uscita CARTELLA]
    calam lingua <file o cartelle>
    calam modelli [scarica|importa|cancella|riscarica|verifica] [nomi] · calam modelli cartella [NUOVA]
    calam pc
"""

from __future__ import annotations

import argparse
import os
import shutil
import sys
import time
from pathlib import Path

from calam import __version__, audio, catalogo, cohere, gestore, misure, modelli, scelta, uscite
from calam.coda import Coda, Opzioni, Stato, Voce
from calam.lingua import RiconoscitoreLingua


def _durata_leggibile(secondi: float) -> str:
    m, s = divmod(round(secondi), 60)
    h, m = divmod(m, 60)
    return f"{h}h{m:02d}" if h else f"{m} min {s:02d} s" if m else f"{s} s"


def _circa(secondi: float | None) -> str:
    """Una stima arrotondata: «circa 1 minuto», «circa 20 minuti», «circa 1h20»."""
    if secondi is None:
        return "tempo da misurare"
    minuti = max(1, round(secondi / 60))
    if minuti >= 60:
        return f"circa {minuti // 60}h{minuti % 60:02d}"
    return "circa 1 minuto" if minuti == 1 else f"circa {minuti} minuti"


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

    def __init__(self, interattivo: bool, dispositivo: str = "cuda"):
        self.interattivo = interattivo
        self.dispositivo = dispositivo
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
        stima = scelta.stima_secondi(v.durata, v.motore, self.dispositivo) if v.motore else None
        print(f"[{i}/{n}] {v.file.name} ({v.lingua.codice}, {_durata_leggibile(v.durata)}, "
              f"{_circa(stima)})", flush=True)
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
            misure.registra(v.motore, self.dispositivo, v.durata, v.secondi)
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


def _cohere(dispositivo: str, quale: str = scelta.COHERE) -> cohere.MotoreCohere:
    m = catalogo.per_nome(quale)
    cartella = modelli.trova(m.repo)
    print(f"Carico {m.titolo}…", flush=True)
    return cohere.MotoreCohere(cartella, dispositivo)


REPO_WHISPER = {scelta.WHISPER_LARGE: modelli.WHISPER_TRASCRIZIONE, scelta.WHISPER_TURBO: modelli.WHISPER_TURBO,
                scelta.WHISPER_SMALL: modelli.WHISPER_SMALL}


def _whisper(quale: str, dispositivo: str):
    from calam.whisper import MotoreWhisper

    repo, cartella = modelli.trova_primo(REPO_WHISPER[quale])
    nome = catalogo.per_nome(quale).titolo
    print(f"Carico {nome}…", flush=True)
    return MotoreWhisper(cartella, nome, dispositivo, riconosce_lingua=quale in (scelta.WHISPER_LARGE, scelta.WHISPER_TURBO))


def _aggiunto(m: catalogo.Modello, dispositivo: str):
    from calam.whisper import MotoreWhisper

    print(f"Carico {m.titolo}…", flush=True)
    return MotoreWhisper(modelli.trova(m.repo), m.titolo, dispositivo)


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


def crea_coda(dispositivo: str, profilo: str, modello: str | None = None) -> Coda:
    """La coda con i motori veri: la usano la riga di comando e la finestra."""
    motori = {scelta.COHERE: lambda: _cohere(dispositivo), scelta.COHERE_NANO: lambda: _cohere(dispositivo, "cohere-nano"),
              scelta.PARAKEET: lambda: _parakeet(dispositivo)}
    for quale in scelta.WHISPER_TUTTI:
        motori[quale] = lambda q=quale: _whisper(q, dispositivo)
    for m in catalogo.aggiunti():  # i Whisper aggiunti dall'utente: si scelgono a mano, file per file o per tutti
        motori[m.nome] = lambda m=m: _aggiunto(m, dispositivo)
    presenti = frozenset(s.modello.nome for s in gestore.stato() if s.in_calam or s.altrove)
    return Coda(lambda: _riconoscitore(dispositivo), motori,
                lambda lingua: scelta.motore_per(lingua, dispositivo, profilo, modello, presenti=presenti))


def trascrivi(arg: argparse.Namespace) -> int:
    file = _file(arg.percorsi)
    if not file:
        print("Nessun file audio o video da trascrivere.", file=sys.stderr)
        return 2
    dispositivo = _dispositivo(arg.cpu)
    profilo = arg.profilo or scelta.predefinito(dispositivo)
    coda = crea_coda(dispositivo, profilo, arg.modello)
    opzioni = Opzioni(lingua=arg.lingua, pulita=not arg.parola_per_parola, intestazione=arg.intestazione,
                      cartella_uscita=Path(arg.uscita) if arg.uscita else None, formati=arg.formati)
    print(f"{len(file)} file da trascrivere, profilo {profilo}.")
    inizio = time.monotonic()
    voci = coda.esegui(file, opzioni, Stampa(interattivo=sys.stdin.isatty(), dispositivo=dispositivo))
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


# --- modelli e PC ----------------------------------------------------------------------------------------------------

def _gb(byte: int) -> str:
    return f"{byte / 1e9:.1f}".replace(".", ",") + " GB"


def _conferma(domanda: str, si: bool) -> bool:
    if si:
        return True
    if not sys.stdin.isatty():
        print(f"{domanda} Rilancia con --si per confermare.")
        return False
    try:
        risposta = input(f"{domanda} [s/N] ")
    except EOFError:  # su Windows anche NUL sembra un terminale: senza risposta vale no
        print()
        return False
    return risposta.strip().lower() in ("s", "si", "sì", "y", "yes")


def _scelti(nomi: list[str]) -> list[catalogo.Modello]:
    return [catalogo.per_nome(n) for n in nomi] if nomi else list(catalogo.CATALOGO)


def elenco_modelli(arg: argparse.Namespace) -> int:
    cartella = modelli.cartella_calam()
    print(f"Cartella dei modelli: {cartella}\n")
    da_importare = False
    for s in gestore.stato():
        m = s.modello
        if s.in_calam:
            dove = f"in Calam, {_gb(s.in_calam.byte)}"
        elif s.altrove:
            c = s.altrove[0]
            dove = f"già sul PC ({c.fonte}, {_gb(c.byte)}): si può importare"
            da_importare = True
        else:
            dove = f"da scaricare, circa {_gb(m.mega * 1_000_000)}"
        tempi = " · ".join(f"{etichetta} {_circa(3600 / v) if v else 'da misurare'}"
                           for etichetta, v in (("scheda video", m.gpu), ("processore", m.cpu)) if v)
        print(f"  {m.nome:<14} {m.titolo} · {dove}")
        print(f"  {'':<14} {m.lingue} · qualità {m.qualita} · 1 ora di audio: {tempi or 'tempo da misurare'}")
        print(f"  {'':<14} {m.uso} · licenza {m.licenza}")
    if da_importare:
        print("\nPer spostarli in Calam senza riscaricarli: calam modelli importa")
    return 0


def scarica_modelli(arg: argparse.Namespace) -> int:
    cartella = modelli.cartella_calam()
    scelti = _scelti(arg.nomi)
    altrove = [s for s in gestore.stato() if s.modello in scelti and not s.in_calam and s.altrove]
    for s in altrove:
        print(f"{s.modello.titolo} è già sul PC ({s.altrove[0].fonte}): conviene importarlo con "
              f"«calam modelli importa {s.modello.nome}».")
    if altrove and not _conferma("Lo scarico lo stesso?", arg.si):
        return 0
    pesi = {m.nome: gestore.da_scaricare(m, cartella) for m in scelti}
    mancante = sum(p[1] for p in pesi.values())
    for m in scelti:
        totale, manca = pesi[m.nome]
        stato = "già completo" if not manca else f"da scaricare {_gb(manca)}" + (
            f" di {_gb(totale)}" if manca != totale else "")
        print(f"  {m.titolo}: {stato}")
    if not mancante:
        return 0
    libero = shutil.disk_usage(_esistente(cartella)).free
    if libero < mancante * 1.05:
        print(f"Non c'è abbastanza spazio: servono {_gb(mancante)}, liberi {_gb(libero)}.", file=sys.stderr)
        return 4
    if not _conferma(f"Scarico {_gb(mancante)} in {cartella}?", arg.si):
        return 0
    for m in scelti:
        if pesi[m.nome][1]:
            print(f"Scarico {m.titolo}…", flush=True)
            gestore.scarica(m, cartella)
    print("Fatto.")
    return 0


def _esistente(cartella: Path) -> Path:
    while not cartella.exists() and cartella != cartella.parent:
        cartella = cartella.parent
    return cartella


def importa_modelli(arg: argparse.Namespace) -> int:
    cartella = modelli.cartella_calam()
    scelti = _scelti(arg.nomi)
    porta, doppie = gestore.piano_importazione([s for s in gestore.stato() if s.modello in scelti])
    if not porta and not doppie:
        print("Niente da fare: ogni modello è già in un posto solo.")
        return 0
    for c in porta:
        print(f"  porto in Calam {c.repo} da {c.fonte} ({_gb(c.byte)})")
    for c in doppie:
        print(f"  tolgo la copia doppia di {c.repo} da {c.fonte} ({_gb(c.byte)})")
    if any(c.fonte == gestore.BUZZ for c in porta + doppie):
        print(gestore.AVVISO_BUZZ)
    if not _conferma("Procedo? Resterà una sola copia di ogni modello, in Calam.", arg.si):
        return 0
    for c in porta:
        print(f"Porto {c.repo} in Calam…", flush=True)
        gestore.importa(c, cartella)
    liberati = 0
    in_calam = {s.modello.nome for s in gestore.stato() if s.in_calam}
    for c in doppie:
        modello = next(m for m in catalogo.CATALOGO if c.repo in m.repos)
        if modello.nome in in_calam:  # la copia di Calam c'è: solo allora si toglie l'altra
            print(f"Tolgo la copia doppia di {c.repo} da {c.fonte}…", flush=True)
            liberati += gestore.togli_copia(c)
    print("Fatto." + (f" Liberati {_gb(liberati)}." if liberati else ""))
    return 0


def cancella_modelli(arg: argparse.Namespace) -> int:
    scelti = [s for s in gestore.stato() if s.modello in _scelti(arg.nomi) and s.in_calam]
    if not scelti:
        print("Nessuno di questi modelli è nella cartella di Calam.")
        return 0
    totale = sum(s.in_calam.byte for s in scelti)
    nomi = ", ".join(s.modello.titolo for s in scelti)
    if not _conferma(f"Cancello {nomi} ({_gb(totale)})? Per riaverli andranno riscaricati.", arg.si):
        return 0
    for s in scelti:
        gestore.cancella(s.modello)
    print(f"Cancellati, liberati {_gb(totale)}.")
    return 0


def riscarica_modelli(arg: argparse.Namespace) -> int:
    scelti = _scelti(arg.nomi)
    totale = sum(m.mega for m in scelti) * 1_000_000
    if not _conferma(f"Cancello e riscarico {', '.join(m.titolo for m in scelti)} (circa {_gb(totale)})?", arg.si):
        return 0
    for m in scelti:
        print(f"Riscarico {m.titolo}…", flush=True)
        gestore.riscarica(m)
    print("Fatto.")
    return 0


def verifica_modelli(arg: argparse.Namespace) -> int:
    presenti = {s.modello.nome for s in gestore.stato() if s.in_calam}
    scelti = [m for m in _scelti(arg.nomi) if m.nome in presenti or arg.nomi]
    rovinati = 0
    for m in scelti:
        print(f"{m.titolo}: ", end="", flush=True)
        problemi = gestore.verifica(m)
        if problemi:
            rovinati += 1
            print("da sistemare, " + "; ".join(problemi) + f". Rimedio: calam modelli riscarica {m.nome}")
        else:
            print("a posto.")
    return 1 if rovinati else 0


def cartella_modelli(arg: argparse.Namespace) -> int:
    vecchia = modelli.cartella_calam()
    if not arg.nuova:
        print(vecchia)
        return 0
    if os.environ.get("CALAM_MODELLI"):
        print("La cartella è fissata dalla variabile CALAM_MODELLI: toglila per sceglierla qui.", file=sys.stderr)
        return 4
    nuova = Path(arg.nuova)
    peso = gestore.dimensione(vecchia) if vecchia.exists() else 0
    if not _conferma(f"Sposto i modelli ({_gb(peso)}) da {vecchia} a {nuova}?", arg.si):
        return 0
    print(f"Modelli spostati in {gestore.sposta_cartella(nuova)}.")
    return 0


def mostra_pc(arg: argparse.Namespace) -> int:
    from calam import pc as modulo_pc

    cartella = modelli.cartella_calam()
    pc = modulo_pc.riconosci(cartella)
    if pc.scheda:
        s = pc.scheda
        print(f"Scheda video: {s.nome}, {s.memoria_mb / 1024:.0f} GB (driver {s.driver})")
    else:
        print("Scheda video: nessuna NVIDIA. Calam userà il processore: più lento e un po' meno preciso.")
    print(f"Memoria (RAM): {pc.ram_mb / 1024:.0f} GB")
    print(f"Spazio libero dove vanno i modelli ({cartella.anchor}): {pc.libero_mb / 1024:.0f} GB")
    servono, facoltativi = modulo_pc.consigliati(pc)
    presenti = {s.modello.nome: s for s in gestore.stato()}
    print("\nModelli consigliati per questo PC:")
    for m, tipo in [(m, "serve") for m in servono] + [(m, "facoltativo") for m in facoltativi]:
        s = presenti[m.nome]
        dove = "in Calam" if s.in_calam else f"già sul PC ({s.altrove[0].fonte})" if s.altrove else \
            f"da scaricare, circa {_gb(m.mega * 1_000_000)}"
        print(f"  {m.titolo} ({tipo}): {m.uso} · {dove}")
    dispositivo = "cuda" if pc.regge_cohere else "cpu"
    print("\nProfili, tempo per 1 ora di audio:")
    for profilo in scelta.PROFILI_NOMI:
        ordine = scelta.ordine(dispositivo, profilo, pc.ram_mb)
        parti = []
        for i, nome in enumerate(ordine):
            m = catalogo.per_nome(nome)
            quali = "tutte le lingue" if len(ordine) == 1 else "le altre lingue" if i else m.lingue
            parti.append(f"{m.titolo} per {quali}, {_circa(scelta.stima_secondi(3600, nome, dispositivo))}")
        nota = " (predefinito)" if profilo == scelta.predefinito(dispositivo) else ""
        print(f"  {profilo:<12}{' · '.join(parti)}{nota}")
    return 0


def finestra(arg: argparse.Namespace) -> int:
    from calam.interfaccia import avvia

    return avvia(debug=getattr(arg, "debug", False))


def main(argv: list[str] | None = None) -> int:
    for flusso in (sys.stdout, sys.stderr):
        if flusso is not None:  # senza terminale (pythonw, collegamento del menu Start) non ci sono
            flusso.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(prog="calam", description="Trascrizione locale di lezioni e riunioni.")
    parser.add_argument("--version", action="version", version=f"Calam {__version__}")
    comandi = parser.add_subparsers(dest="comando")
    parser.set_defaults(esegui=finestra)

    f = comandi.add_parser("finestra", help="apre la finestra di Calam (anche senza comando)")
    f.add_argument("--debug", action="store_true", help="apre gli strumenti per sviluppatori")
    f.set_defaults(esegui=finestra)

    t = comandi.add_parser("trascrivi", help="trascrive file audio o video, o tutti quelli di una cartella")
    t.add_argument("percorsi", nargs="+", help="file o cartelle")
    t.add_argument("--lingua", help="codice della lingua (it, en, …): salta il riconoscimento")
    t.add_argument("--formati", type=_formati, default=("txt",), metavar="txt,orari,srt",
                   help="txt = testo semplice, orari = testo con un orario per blocco, srt = sottotitoli (di base txt)")
    t.add_argument("--profilo", choices=scelta.PROFILI_NOMI,
                   help="veloce, equilibrato o preciso (di base preciso con la scheda video, equilibrato senza); "
                        "calam pc mostra cosa usa ognuno e quanto ci mette")
    t.add_argument("--modello", choices=scelta.TRASCRITTORI + (scelta.WHISPER,),
                   help="modello da usare per tutti i file al posto di quello del profilo "
                        "(whisper = il Whisper del profilo)")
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

    m = comandi.add_parser("modelli", help="mostra i modelli; li scarica, importa, cancella, riscarica, verifica")
    azioni = m.add_subparsers(dest="azione")
    m.set_defaults(esegui=elenco_modelli)
    for nome, funzione, aiuto in (
            ("scarica", scarica_modelli, "scarica i modelli (riprende un download interrotto)"),
            ("importa", importa_modelli, "sposta in Calam i modelli già scaricati da Buzz o in Hugging Face"),
            ("cancella", cancella_modelli, "toglie i modelli dalla cartella di Calam"),
            ("riscarica", riscarica_modelli, "cancella e scarica di nuovo"),
            ("verifica", verifica_modelli, "controlla che i file ci siano tutti e non siano rovinati")):
        a = azioni.add_parser(nome, help=aiuto)
        a.add_argument("nomi", nargs="*" if nome in ("importa", "verifica") else "+", metavar="nome",
                       help=f"{', '.join(catalogo.NOMI)}" + (" (di base tutti)" if nome in ("importa", "verifica")
                                                             else ""))
        a.add_argument("-s", "--si", "--sì", dest="si", action="store_true", help="non chiede conferma")
        a.set_defaults(esegui=funzione)
    c = azioni.add_parser("cartella", help="mostra la cartella dei modelli o li sposta in una nuova")
    c.add_argument("nuova", nargs="?", help="la nuova cartella (vuota o da creare)")
    c.add_argument("-s", "--si", "--sì", dest="si", action="store_true", help="non chiede conferma")
    c.set_defaults(esegui=cartella_modelli)

    p = comandi.add_parser("pc", help="riconosce scheda video, memoria e spazio, e consiglia i modelli")
    p.set_defaults(esegui=mostra_pc)

    arg = parser.parse_args(argv)
    try:
        return arg.esegui(arg)
    except modelli.ModelloMancante as e:
        nomi = [m.nome for m in catalogo.CATALOGO if set(m.repos) & set(e.repos)]
        consiglio = f"Scaricalo con: calam modelli scarica {nomi[0]}" if nomi else "Guarda: calam modelli"
        print(f"{e} {consiglio}", file=sys.stderr)
        return 3
    except (gestore.ErroreGestore, catalogo.ModelloSconosciuto) as e:
        print(e, file=sys.stderr)
        return 4
    except KeyboardInterrupt:
        print("\nInterrotto.", file=sys.stderr)
        return 130


if __name__ == "__main__":
    sys.exit(main())
