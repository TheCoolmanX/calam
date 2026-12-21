"""Il rapporto di prova delle versioni 0.x: cosa è successo su un PC di prova, da mandare a chi sviluppa Calam.

Solo nelle versioni 0.x (nella 1.0 sparisce). Calam annota in `~/.calam/prova.jsonl` tempi, velocità, scaricamenti
ed errori; con «Salva il rapporto» scrive sul Desktop un file di testo che chi prova manda **a mano**. Le stesse
righe partono da sole solo se chi usa Calam ha detto di sì (vedi `telemetria`). Non ci entrano mai audio, testi
trascritti o nomi di file: i percorsi diventano «<percorso>».
"""

from __future__ import annotations

import json
import os
import platform
import re
import sys
import time
from datetime import datetime
from pathlib import Path

from calam import __version__, impostazioni

ATTIVA = __version__.startswith("0.")
MASSIMO_RIGHE = 3000        # il file delle annotazioni non cresce all'infinito: restano le ultime
RIGHE_NEL_RAPPORTO = 400
# Un percorso finisce dove c'è un carattere che i nomi di file non possono avere. L'apostrofo invece possono averlo
# («Dall'archivio.mp3»): si toglie anche quello che viene dopo, a costo di perdere un pezzo del messaggio.
_PERCORSO = re.compile(r"""(?:(?<![A-Za-z])[A-Za-z]:|%USERPROFILE%|\\\\[^\\/\s]+)[\\/]"""
                       r"""(?:(?!(?<![A-Za-z])[A-Za-z]:[\\/])[^"<>|\r\n:])*""")


def _file() -> Path:
    return impostazioni.cartella_utente() / "prova.jsonl"


def pulisci(testo: str) -> str:
    """Toglie da un messaggio i percorsi dei file (che contengono nomi di file e il nome dell'utente)."""
    testo = str(testo or "")
    casa = str(Path.home())
    if casa and len(casa) > 3:
        testo = re.sub(re.escape(casa), "%USERPROFILE%", testo, flags=re.IGNORECASE)
    return _PERCORSO.sub("<percorso>", testo)


def annota(tipo: str, **dati) -> None:
    """Aggiunge un fatto alle annotazioni. Non fa mai fallire chi la chiama."""
    if not ATTIVA:
        return
    try:
        riga = {"quando": datetime.now().isoformat(timespec="seconds"), "tipo": tipo}
        riga.update({k: (pulisci(v) if isinstance(v, str) else v) for k, v in dati.items()})
        file = _file()
        file.parent.mkdir(parents=True, exist_ok=True)
        with file.open("a", encoding="utf-8") as f:
            f.write(json.dumps(riga, ensure_ascii=False) + "\n")
        if file.stat().st_size > MASSIMO_RIGHE * 400:   # di rado: accorcia tenendo le ultime righe
            righe = file.read_text(encoding="utf-8").splitlines()[-MASSIMO_RIGHE:]
            file.write_text("\n".join(righe) + "\n", encoding="utf-8")
    except Exception:
        return
    from calam import telemetria   # qui: telemetria a sua volta usa prova

    telemetria.metti(riga)
    if tipo in ("avvio", "file", "errore_giro"):
        telemetria.manda_presto()


def annotazioni() -> list[dict]:
    try:
        righe = _file().read_text(encoding="utf-8").splitlines()
    except OSError:
        return []
    fatti = []
    for r in righe:
        try:
            fatti.append(json.loads(r))
        except ValueError:
            continue
    return fatti


# --- il PC ----------------------------------------------------------------------------------------------------------

def _processore() -> str:
    try:
        import winreg

        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r"HARDWARE\DESCRIPTION\System\CentralProcessor\0") as k:
            return str(winreg.QueryValueEx(k, "ProcessorNameString")[0]).strip()
    except Exception:
        return platform.processor() or "?"


def _windows() -> str:
    try:
        v = sys.getwindowsversion()
        nome = "Windows 11" if v.build >= 22000 else f"Windows {platform.release()}"
        return f"{nome} (build {v.build})"
    except AttributeError:
        return platform.platform()


def _torch() -> list[str]:
    try:
        import torch
    except Exception as e:
        return [f"PyTorch: non si carica ({pulisci(type(e).__name__)})"]
    righe = [f"PyTorch: {torch.__version__}, CUDA {torch.version.cuda or 'no'}"]
    try:
        if torch.cuda.is_available():
            p = torch.cuda.get_device_properties(0)
            righe.append(f"Scheda per PyTorch: {p.name}, {p.total_memory // 2**20} MB, capacità {p.major}.{p.minor}, "
                         f"bf16 {'sì' if p.major >= 8 else 'emulato'}")
        else:
            righe.append("Scheda per PyTorch: nessuna (lavora il processore)")
    except Exception as e:
        righe.append(f"Scheda per PyTorch: errore ({pulisci(str(e))[:200]})")
    return righe


def _primo_avvio() -> list[str]:
    """Le righe utili del registro del primo avvio (lo scrive Calam.exe accanto all'ambiente)."""
    registro = Path(sys.prefix).parent / "preparazione.log"
    try:
        testo = registro.read_text(encoding="utf-8-sig", errors="replace")
    except OSError:
        return ["(nessun registro del primo avvio: Calam non è stato installato con l'installer)"]
    tieni = ("==", "--", "!!", ">", "nvidia-smi", "Installed", "Resolved", "Prepared", "Downloading torch", "error")
    righe = [pulisci(r.rstrip()) for r in testo.splitlines() if r.strip().startswith(tieni)]
    return righe[-60:] + _durate_avvio(testo)


def _durate_avvio(testo: str) -> list[str]:
    """Quanto è durato ogni primo avvio riuscito: dalla riga «== <ora>» alla riga «== pronto <ora>»."""
    durate, inizio = [], None
    for r in testo.splitlines():
        m = re.match(r"== (\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d)\s", r)
        if m:
            inizio = datetime.fromisoformat(m.group(1))
            continue
        m = re.match(r"== (?:pronto|ready) (\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d)", r)
        if m and inizio:
            secondi = (datetime.fromisoformat(m.group(1)) - inizio).total_seconds()
            durate.append(f"Preparazione riuscita in {secondi / 60:.1f} minuti (iniziato {inizio:%d/%m %H:%M})")
            inizio = None
    return durate


def _peso(cartella: Path) -> str:
    try:
        totale = sum(f.stat().st_size for f in cartella.rglob("*") if f.is_file())
        return f"{totale / 2**30:.2f} GB"
    except OSError:
        return "?"


# --- il rapporto ------------------------------------------------------------------------------------------------------

def _riassunto(fatti: list[dict]) -> list[str]:
    finiti = [f for f in fatti if f.get("tipo") == "file"]
    righe = []
    per_modello: dict[tuple, list] = {}
    for f in finiti:
        if f.get("stato") == "fatto" and f.get("secondi"):
            per_modello.setdefault((f.get("modello"), f.get("dispositivo")), []).append(f)
    for (modello, dispositivo), lista in sorted(per_modello.items(), key=lambda x: str(x[0])):
        audio = sum(f.get("durata") or 0 for f in lista)
        lavoro = sum(f.get("secondi") or 0 for f in lista)
        righe.append(f"{modello} su {dispositivo}: {len(lista)} file, {audio / 60:.0f} min di audio in "
                     f"{lavoro / 60:.1f} min ({audio / lavoro:.0f} volte il tempo reale)" if lavoro else "")
    errori = [f for f in finiti if f.get("stato") == "errore"]
    righe.append(f"File: {sum(f.get('stato') == 'fatto' for f in finiti)} trascritti, {len(errori)} con errori, "
                 f"{sum(f.get('stato') == 'saltato' for f in finiti)} saltati")
    lingue = [f for f in fatti if f.get("tipo") == "lingua" and f.get("secondi") is not None]
    if lingue:
        media = sum(f["secondi"] for f in lingue) / len(lingue)
        righe.append(f"Riconoscimento della lingua: {len(lingue)} file, in media {media:.1f} s per file")
    return [r for r in righe if r]


def rapporto(computer=None, valori: dict | None = None, modelli_presenti: list[str] | None = None) -> str:
    """Il testo del rapporto. `computer` è un pc.PC, `valori` le impostazioni di Calam."""
    from calam import misure

    fatti = annotazioni()
    righe = [f"Rapporto di prova di Calam {__version__}", f"Scritto il {datetime.now():%d/%m/%Y alle %H:%M}", "",
             "Non contiene audio, testi trascritti né nomi di file: puoi leggerlo prima di mandarlo.", "",
             "== PC", _windows(), f"Processore: {_processore()}, {os.cpu_count()} processori logici"]
    if computer is not None:
        righe.append(f"Memoria: {computer.ram_mb / 1024:.0f} GB, spazio libero per i modelli: "
                     f"{computer.libero_mb / 1024:.0f} GB")
        for s in getattr(computer, "schede", ()):
            righe.append(f"Scheda NVIDIA: {s.nome}, {s.memoria_mb} MB, driver {s.driver}")
        if not getattr(computer, "schede", ()):
            righe.append("Scheda NVIDIA: nessuna trovata")
        righe.append(f"Abbastanza memoria video per Cohere: {'sì' if computer.regge_cohere else 'no'}")
    righe += _torch()
    righe += ["", "== Calam"]
    if valori:
        righe.append(", ".join(f"{k}: {valori.get(k)}" for k in ("profilo", "modello", "modalita", "pulita", "formati",
                                                                 "lingua_app", "prepara") if k in valori))
    if modelli_presenti is not None:
        righe.append("Modelli scaricati: " + (", ".join(modelli_presenti) or "nessuno"))
    righe.append(f"Ambiente: {_peso(Path(sys.prefix))}")
    righe += ["", "== Velocità vista su questo PC"]
    vel = misure.leggi()
    righe += [f"{k}: {v['audio'] / v['lavoro']:.1f} volte il tempo reale ({v.get('file', '?')} file)"
              for k, v in sorted(vel.items()) if isinstance(v, dict) and v.get("lavoro")] or ["ancora nessuna misura"]
    righe += ["", "== In breve"] + _riassunto(fatti)
    righe += ["", "== Primo avvio e aggiornamenti"] + _primo_avvio()
    righe += ["", f"== Cosa è successo (ultime {RIGHE_NEL_RAPPORTO} annotazioni)"]
    for f in fatti[-RIGHE_NEL_RAPPORTO:]:
        resto = {k: v for k, v in f.items() if k not in ("quando", "tipo")}
        righe.append(f"{f.get('quando', '?')}  {f.get('tipo', '?')}  " + json.dumps(resto, ensure_ascii=False))
    return "\n".join(r for r in righe if r is not None) + "\n"


def desktop() -> Path:
    """La cartella Desktop vera (anche quando OneDrive l'ha spostata)."""
    try:
        import ctypes
        from ctypes import wintypes

        buf = ctypes.create_unicode_buffer(wintypes.MAX_PATH)
        if ctypes.windll.shell32.SHGetFolderPathW(None, 0x0010, None, 0, buf) == 0 and buf.value:
            return Path(buf.value)
    except Exception:
        pass
    return Path.home() / "Desktop"


def salva(testo: str, cartella: Path | None = None) -> Path:
    cartella = cartella or desktop()
    cartella.mkdir(parents=True, exist_ok=True)
    file = cartella / f"Calam {__version__} - rapporto di prova {datetime.now():%Y-%m-%d %H%M}.txt"
    file.write_text(testo, encoding="utf-8")
    return file


class Cronometro:
    """Per misurare quanto dura qualcosa: `with Cronometro() as c: ...; c.secondi`."""

    def __enter__(self):
        self._t = time.perf_counter()
        self.secondi = 0.0
        return self

    def __exit__(self, *_):
        self.secondi = round(time.perf_counter() - self._t, 2)
        return False
