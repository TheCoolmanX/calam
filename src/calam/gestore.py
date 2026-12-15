"""Gestore dei modelli: dove sono, quanto pesano, scarica, importa, cancella, riscarica, verifica, cambia cartella.

I modelli stanno nella cartella di Calam nel formato della cache di Hugging Face (`models--Autore--nome/snapshots/…`),
lo stesso delle altre cache. Con huggingface_hub 2.x i file veri stanno in un archivio comune (`blobs/` in cima alla
cartella) e ogni modello ha solo collegamenti: per questo si importa e si cancella seguendo i collegamenti, mai
spostando a mano la cartella di un modello.

Importare = portare in Calam un modello già scaricato da un altro programma (cache di Hugging Face, Buzz) senza
riscaricarlo: sullo stesso disco i file si collegano (hard link, istantaneo e senza spazio in più), su un altro disco
si copiano; poi si toglie il modello dalla cache di partenza.
"""

from __future__ import annotations

import fnmatch
import hashlib
import json
import os
import re
import shutil
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable

from calam import catalogo, impostazioni, modelli
from calam.catalogo import CATALOGO, Modello

CALAM = "Calam"
HUGGING_FACE = "cache di Hugging Face"
BUZZ = "Buzz"
AVVISO_BUZZ = ("Buzz non lo troverà più nella sua cartella: se lo usi ancora in Buzz, lo riscaricherà. "
               "Calam e Buzz non possono usare la stessa copia.")


# File di descrizione che i motori non leggono: altri programmi spesso non li scaricano, e non è un problema.
SOLO_DESCRIZIONE = (".gitattributes", "*.md", "*.png", "*.jpg")


class ErroreGestore(Exception):
    """Un'operazione sui modelli non si può fare; il messaggio spiega perché in parole semplici."""


def _telemetria_spenta() -> None:
    os.environ.setdefault("HF_HUB_DISABLE_TELEMETRY", "1")


def cartella_repo(repo: str) -> str:
    return "models--" + repo.replace("/", "--")


def fonti() -> list[tuple[str, Path]]:
    """Le cartelle dove possono esserci modelli, con un nome da mostrare: Calam, Hugging Face, Buzz."""
    return list(zip((CALAM, HUGGING_FACE, BUZZ), modelli.cartelle_note()))


def dimensione(cartella: Path) -> int:
    """Byte occupati dai file di un modello (seguendo i collegamenti)."""
    return sum(f.stat().st_size for f in cartella.rglob("*") if f.is_file())


@dataclass
class Copia:
    """Un modello completo trovato in una cartella."""
    fonte: str
    base: Path
    repo: str
    snapshot: Path
    byte: int


@dataclass
class StatoModello:
    modello: Modello
    in_calam: Copia | None
    altrove: list[Copia] = field(default_factory=list)


def copie(m: Modello, dove: list[tuple[str, Path]] | None = None) -> list[Copia]:
    trovate = []
    for fonte, base in fonti() if dove is None else dove:
        for repo in m.repos:
            snapshot = modelli._snapshot(base / cartella_repo(repo))
            if snapshot is not None:
                trovate.append(Copia(fonte, base, repo, snapshot, dimensione(snapshot)))
    return trovate


def stato(dove: list[tuple[str, Path]] | None = None) -> list[StatoModello]:
    dove = fonti() if dove is None else dove
    calam = dove[0][1]
    risultato = []
    for m in CATALOGO + catalogo.aggiunti():
        trovate = copie(m, dove)
        in_calam = next((c for c in trovate if c.base == calam), None)
        risultato.append(StatoModello(m, in_calam, [c for c in trovate if c.base != calam]))
    return risultato


# --- aggiungere un modello da Hugging Face ----------------------------------------------------------------------------

FORMA_REPO = re.compile(r"^[A-Za-z0-9][\w.-]*/[\w.-]+$")
SERVONO_WHISPER = ("model.bin", "config.json", "tokenizer.json")  # un Whisper in formato faster-whisper (CTranslate2)


def repo_da(testo: str) -> str | None:
    """«autore/nome» da un indirizzo di Hugging Face o da un nome già scritto così; None se non ha quella forma."""
    testo = testo.strip().split("?")[0].split("#")[0]
    testo = re.sub(r"^(https?://)?(www\.)?(huggingface\.co|hf\.co)/", "", testo, flags=re.I).strip("/")
    pezzi = testo.split("/")
    repo = "/".join(pezzi[:2])
    return repo if len(pezzi) >= 2 and pezzi[0] not in ("datasets", "spaces") and FORMA_REPO.match(repo) else None


def esamina(repo: str, informazioni: Callable | None = None) -> dict:
    """Chiede a Hugging Face cosa c'è in `repo` e dice se Calam lo sa usare. Serve internet; non scarica niente.

    Calam ha tre motori (faster-whisper, Cohere, Parakeet): un modello qualunque non basta scaricarlo, serve il
    codice che lo fa girare. Per ora si aggiungono i Whisper in formato faster-whisper, anche ritoccati per una lingua.
    """
    _telemetria_spenta()
    if informazioni is None:
        from huggingface_hub import HfApi

        informazioni = lambda r: HfApi().model_info(r, files_metadata=True)  # noqa: E731
    try:
        info = informazioni(repo)
    except Exception as e:
        codice = "non_trovato" if type(e).__name__ in ("RepositoryNotFoundError", "GatedRepoError") else "internet"
        return {"ok": False, "codice": codice, "repo": repo}
    file = {s.rfilename: s.size or 0 for s in info.siblings or ()}
    compito = getattr(info, "pipeline_tag", None)
    if not all(nome in file for nome in SERVONO_WHISPER) or compito not in (None, "automatic-speech-recognition"):
        return {"ok": False, "codice": "tipo", "repo": repo, "compito": compito}
    scheda = getattr(info, "card_data", None)
    licenza = getattr(scheda, "license", None) if scheda is not None else None
    return {"ok": True, "repo": repo, "mega": round(sum(file.values()) / 1e6),
            "licenza": licenza if isinstance(licenza, str) else None}


def aggiungi(repo: str, mega: int, licenza: str | None) -> Modello:
    """Mette `repo` tra i modelli di Calam (senza scaricarlo)."""
    if not FORMA_REPO.match(repo):
        raise ErroreGestore(f"«{repo}» non è il nome di un modello di Hugging Face.")
    noti = [r.lower() for m in catalogo.tutti() for r in m.repos]
    if repo.lower() not in noti:
        vecchi = [v for v in impostazioni.leggi().get("modelli_aggiunti") or () if isinstance(v, dict)]
        impostazioni.salva(modelli_aggiunti=vecchi + [{"repo": repo, "mega": int(mega), "licenza": licenza}])
    return next(m for m in catalogo.tutti() if repo.lower() in [r.lower() for r in m.repos])


def togli(m: Modello, cartella: Path | None = None) -> int:
    """Toglie dall'elenco un modello aggiunto dall'utente e ne cancella i file. Restituisce i byte liberati."""
    if not m.aggiunto:
        raise ErroreGestore(f"{m.titolo} fa parte di Calam: si può cancellare, non togliere dall'elenco.")
    liberati = cancella(m, cartella)
    restano = [v for v in impostazioni.leggi().get("modelli_aggiunti") or ()
               if isinstance(v, dict) and str(v.get("repo", "")).lower() != m.repo.lower()]
    impostazioni.salva(modelli_aggiunti=restano)
    return liberati


# --- importare -------------------------------------------------------------------------------------------------------

def _collega_o_copia(sorgente: Path, destinazione: Path) -> None:
    try:
        os.link(sorgente, destinazione)
    except OSError:
        shutil.copy2(sorgente, destinazione)


def importa(c: Copia, cartella: Path | None = None) -> Path:
    """Porta la copia `c` nella cartella di Calam e la toglie da dove stava. Restituisce la cartella del modello."""
    cartella = modelli.cartella_calam() if cartella is None else cartella
    if c.base.resolve() == cartella.resolve():
        return c.snapshot
    file = [f for f in sorted(c.snapshot.rglob("*")) if f.is_file()]
    necessari = sum(f.stat().st_size for f in file)
    if not _stesso_disco(c.snapshot.resolve(), cartella) and _spazio_libero(cartella) < necessari:
        raise ErroreGestore(f"Non c'è abbastanza spazio in {cartella} per copiare {c.repo}.")

    repo_dir = cartella / cartella_repo(c.repo)
    commit = c.snapshot.name
    finale = repo_dir / "snapshots" / commit
    parziale = repo_dir / "snapshots" / (commit + ".parziale")
    if parziale.exists():
        shutil.rmtree(parziale)
    for f in file:
        uscita = parziale / f.relative_to(c.snapshot)
        uscita.parent.mkdir(parents=True, exist_ok=True)
        _collega_o_copia(f.resolve(), uscita)
    if dimensione(parziale) != necessari:
        shutil.rmtree(parziale)
        raise ErroreGestore(f"La copia di {c.repo} non è venuta uguale all'originale: non ho toccato niente.")

    albero = c.snapshot.parent.parent / "trees" / f"{commit}.json"
    if albero.is_file():
        (repo_dir / "trees").mkdir(parents=True, exist_ok=True)
        shutil.copy2(albero, repo_dir / "trees" / albero.name)
    if finale.exists():
        shutil.rmtree(finale)
    os.replace(parziale, finale)
    (repo_dir / "refs").mkdir(parents=True, exist_ok=True)
    (repo_dir / "refs" / "main").write_text(commit, encoding="utf-8")
    _togli_dalla_cache(c.base, c.repo)
    return finale


def piano_importazione(stati: list[StatoModello]) -> tuple[list[Copia], list[Copia]]:
    """(copie da portare in Calam, copie doppie da togliere): alla fine resta una sola copia di ogni modello.

    Se il modello è già in Calam, le altre copie sono tutte doppie. Se no, si porta in Calam la prima trovata
    (prima la cache di Hugging Face, poi Buzz) e le altre sono doppie.
    """
    porta, doppie = [], []
    for s in stati:
        if not s.altrove:
            continue
        if s.in_calam:
            doppie += s.altrove
        else:
            porta.append(s.altrove[0])
            doppie += s.altrove[1:]
    return porta, doppie


def togli_copia(c: Copia) -> int:
    """Toglie una copia doppia da un'altra cache (mai dalla cartella di Calam). Restituisce i byte liberati."""
    if c.fonte == CALAM:
        raise ErroreGestore("Le copie nella cartella di Calam si tolgono con cancella.")
    _togli_dalla_cache(c.base, c.repo)
    return c.byte


def _stesso_disco(a: Path, b: Path) -> bool:
    return a.anchor.lower() == b.resolve().anchor.lower()


def _cartella_esistente(cartella: Path) -> Path:
    cartella = cartella.resolve()
    while not cartella.exists() and cartella != cartella.parent:
        cartella = cartella.parent
    return cartella


def _spazio_libero(cartella: Path) -> int:
    return shutil.disk_usage(_cartella_esistente(cartella)).free


def _togli_dalla_cache(base: Path, repo: str) -> None:
    """Toglie un modello da una cache con gli strumenti di huggingface_hub, che sanno quali file comuni liberare."""
    repo_dir = base / cartella_repo(repo)
    if not repo_dir.exists():
        return
    try:
        from huggingface_hub import scan_cache_dir

        info = scan_cache_dir(base)
        revisioni = [r.commit_hash for voce in info.repos if voce.repo_id == repo for r in voce.revisions]
        if revisioni:
            info.delete_revisions(*revisioni).execute()
    except Exception:
        pass  # cache non leggibile da huggingface_hub: resta solo da togliere la cartella (qui sotto)
    if repo_dir.exists():
        shutil.rmtree(repo_dir)


# --- scaricare, cancellare, riscaricare ------------------------------------------------------------------------------

def _filtri(m: Modello) -> dict:
    return {"allow_patterns": list(m.solo) if m.solo else None,
            "ignore_patterns": list(m.salta) if m.salta else None}


def da_scaricare(m: Modello, cartella: Path | None = None) -> tuple[int, int]:
    """(byte del modello, byte ancora da scaricare), chiedendolo a Hugging Face. Serve internet."""
    _telemetria_spenta()
    from huggingface_hub import snapshot_download
    from huggingface_hub.utils import are_progress_bars_disabled, disable_progress_bars, enable_progress_bars

    cartella = modelli.cartella_calam() if cartella is None else cartella
    spente = are_progress_bars_disabled()
    disable_progress_bars()
    try:
        info = snapshot_download(m.repo, cache_dir=cartella, dry_run=True, **_filtri(m))
    except Exception as e:
        raise ErroreGestore(f"Non riesco a sapere quanto pesa {m.titolo}: c'è internet? ({type(e).__name__})") from e
    finally:
        if not spente:
            enable_progress_bars()
    totale = sum(f.file_size or 0 for f in info)
    mancante = sum(f.file_size or 0 for f in info if f.will_download)
    return totale, mancante


def scarica(m: Modello, cartella: Path | None = None, scaricatore: Callable | None = None) -> Path:
    """Scarica (o completa) il modello nella cartella di Calam. Un download interrotto riparte da dove era."""
    _telemetria_spenta()
    cartella = modelli.cartella_calam() if cartella is None else cartella
    if scaricatore is None:
        from huggingface_hub import snapshot_download as scaricatore
    cartella.mkdir(parents=True, exist_ok=True)
    try:
        return Path(scaricatore(m.repo, cache_dir=cartella, **_filtri(m)))
    except Exception as e:
        raise ErroreGestore(f"Il download di {m.titolo} non è riuscito ({type(e).__name__}: {e}). "
                            "Rilancia il comando: riparte da dove si era fermato.") from e


def cancella(m: Modello, cartella: Path | None = None) -> int:
    """Toglie il modello dalla cartella di Calam (solo da lì). Restituisce i byte liberati."""
    cartella = modelli.cartella_calam() if cartella is None else cartella
    liberati = 0
    for repo in m.repos:
        repo_dir = cartella / cartella_repo(repo)
        if repo_dir.exists():
            snapshot = repo_dir / "snapshots"
            liberati += dimensione(snapshot) if snapshot.exists() else 0
            _togli_dalla_cache(cartella, repo)
    return liberati


def togli_vecchi(cartella: Path | None = None) -> int:
    """Toglie dalla cartella di Calam (solo da lì) i modelli che Calam non usa più. Restituisce i byte liberati."""
    cartella = modelli.cartella_calam() if cartella is None else cartella
    liberati = 0
    for repo in modelli.VECCHI:
        repo_dir = cartella / cartella_repo(repo)
        if repo_dir.exists():
            snapshot = repo_dir / "snapshots"
            liberati += dimensione(snapshot) if snapshot.exists() else 0
            _togli_dalla_cache(cartella, repo)
    return liberati


def riscarica(m: Modello, cartella: Path | None = None, scaricatore: Callable | None = None) -> Path:
    cancella(m, cartella)
    return scarica(m, cartella, scaricatore)


# --- verificare ------------------------------------------------------------------------------------------------------

def _albero(repo_dir: Path, repo: str, commit: str, online: bool) -> dict[str, dict]:
    """L'elenco dei file del modello con dimensione e impronta: dal file salvato da huggingface_hub, o da internet."""
    salvato = repo_dir / "trees" / f"{commit}.json"
    if salvato.is_file():
        return json.loads(salvato.read_text(encoding="utf-8"))["files"]
    if not online:
        raise ErroreGestore("Per verificare questo modello serve internet (manca l'elenco dei suoi file).")
    _telemetria_spenta()
    from huggingface_hub import HfApi

    try:
        info = HfApi().model_info(repo, revision=commit, files_metadata=True)
    except Exception as e:
        raise ErroreGestore(f"Non riesco a scaricare l'elenco dei file di {repo} ({type(e).__name__}).") from e
    return {s.rfilename: {"size": s.size, **({"lfs_sha256": s.lfs.sha256} if s.lfs else {})} for s in info.siblings}


def _sha256(file: Path, avanzamento: Callable[[int], None] | None) -> str:
    h = hashlib.sha256()
    with open(file, "rb") as f:
        while blocco := f.read(16 * 1024 * 1024):
            h.update(blocco)
            if avanzamento:
                avanzamento(len(blocco))
    return h.hexdigest()


def verifica(m: Modello, cartella: Path | None = None, online: bool = True,
             avanzamento: Callable[[int], None] | None = None) -> list[str]:
    """Controlla che ci siano tutti i file e che nessuno sia rovinato. Restituisce i problemi (vuoto se è a posto)."""
    from huggingface_hub.utils import filter_repo_objects

    cartella = modelli.cartella_calam() if cartella is None else cartella
    # Anche un modello a metà (senza config o pesi): così si vede cosa manca.
    trovati = [(repo, s) for repo in m.repos
               if (s := modelli._snapshot(cartella / cartella_repo(repo), completo=False)) is not None]
    if not trovati:
        return [f"{m.titolo} non è nella cartella di Calam."]
    repo, snapshot = trovati[0]
    albero = _albero(cartella / cartella_repo(repo), repo, snapshot.name, online)
    filtri = _filtri(m)
    servono = list(filter_repo_objects(sorted(albero), allow_patterns=filtri["allow_patterns"],
                                       ignore_patterns=filtri["ignore_patterns"]))
    problemi = []
    for nome in servono:
        info = albero[nome]
        file = snapshot / nome
        attesa = info.get("lfs_size") or info.get("size")
        if not file.is_file():
            if not any(fnmatch.fnmatch(nome, f) for f in SOLO_DESCRIZIONE):
                problemi.append(f"manca {nome}")
        elif attesa is not None and file.stat().st_size != attesa:
            problemi.append(f"{nome} ha una dimensione sbagliata")
        elif info.get("lfs_sha256") and _sha256(file, avanzamento) != info["lfs_sha256"]:
            problemi.append(f"{nome} è rovinato")
    return problemi


# --- cambiare cartella -----------------------------------------------------------------------------------------------

def sposta_cartella(nuova: Path) -> Path:
    """Sposta tutti i modelli di Calam in `nuova` e la ricorda come cartella dei modelli."""
    vecchia = modelli.cartella_calam().resolve()
    nuova = nuova.expanduser().resolve()
    if nuova == vecchia:
        return nuova
    if nuova.is_relative_to(vecchia) or vecchia.is_relative_to(nuova):
        raise ErroreGestore("La nuova cartella non può stare dentro quella vecchia, né contenerla.")
    if nuova.exists() and any(nuova.iterdir()):
        raise ErroreGestore(f"{nuova} non è vuota: scegli una cartella nuova o vuota.")
    if vecchia.exists():
        if not _stesso_disco(vecchia, nuova) and _spazio_libero(nuova) < dimensione(vecchia):
            raise ErroreGestore(f"Non c'è abbastanza spazio su {nuova.anchor} per tutti i modelli.")
        if nuova.exists():
            nuova.rmdir()
        nuova.parent.mkdir(parents=True, exist_ok=True)
        try:
            os.rename(vecchia, nuova)          # stesso disco: istantaneo
        except OSError:
            try:
                shutil.copytree(vecchia, nuova, symlinks=True)   # i collegamenti restano collegamenti
            except OSError as e:
                shutil.rmtree(nuova, ignore_errors=True)
                raise ErroreGestore(f"Non riesco a copiare i modelli in {nuova} ({e}). Non ho toccato niente.") from e
            shutil.rmtree(vecchia)
    impostazioni.salva(cartella_modelli=str(nuova))
    return nuova
