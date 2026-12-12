"""Le cose che la finestra chiede a Windows o a internet: notifiche, lingua del sistema, nuove versioni, download.

Stanno qui, fuori dal ponte, perché nei test si sostituiscono con funzioni finte.
"""

from __future__ import annotations

import json
import os
import subprocess
import tempfile
import sys
import threading
import time
import urllib.request
from collections.abc import Callable
from pathlib import Path

from calam.catalogo import Modello

SENZA_FINESTRA = getattr(subprocess, "CREATE_NO_WINDOW", 0)
RILASCI = "https://api.github.com/repos/TheCoolmanX/calam/releases/latest"
PAGINA_RILASCI = "https://github.com/TheCoolmanX/calam/releases"

# Calam si presenta a Windows con un nome suo, così la notifica dice «Calam» e non «PowerShell».
_NOTIFICA = r"""
$id = 'Calam.App'
$chiave = "HKCU:\Software\Classes\AppUserModelId\$id"
if (-not (Test-Path $chiave)) { New-Item -Path $chiave -Force | Out-Null }
Set-ItemProperty -Path $chiave -Name DisplayName -Value 'Calam'
[Windows.UI.Notifications.ToastNotificationManager, Windows.UI.Notifications, ContentType = WindowsRuntime] | Out-Null
$xml = [Windows.UI.Notifications.ToastNotificationManager]::GetTemplateContent([Windows.UI.Notifications.ToastTemplateType]::ToastText02)
$righe = $xml.GetElementsByTagName('text')
$righe.Item(0).AppendChild($xml.CreateTextNode($env:CALAM_TITOLO)) | Out-Null
$righe.Item(1).AppendChild($xml.CreateTextNode($env:CALAM_TESTO)) | Out-Null
$notifica = [Windows.UI.Notifications.ToastNotification]::new($xml)
[Windows.UI.Notifications.ToastNotificationManager]::CreateToastNotifier($id).Show($notifica)
"""


def notifica_windows(titolo: str, testo: str) -> None:
    """Una notifica di Windows, senza aspettarla. I testi passano come variabili d'ambiente, mai dentro il comando."""
    if sys.platform != "win32":
        return
    ambiente = os.environ | {"CALAM_TITOLO": titolo, "CALAM_TESTO": testo}
    try:
        subprocess.Popen(["powershell", "-NoProfile", "-NonInteractive", "-WindowStyle", "Hidden", "-Command", _NOTIFICA],
                         env=ambiente, creationflags=SENZA_FINESTRA,
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, stdin=subprocess.DEVNULL)
    except OSError:
        pass


def lingua_di_windows() -> str:
    """«it» se Windows è in italiano, altrimenti «en»."""
    try:
        import ctypes
        import locale

        nome = locale.windows_locale.get(ctypes.windll.kernel32.GetUserDefaultUILanguage(), "")
    except (AttributeError, OSError):
        nome = os.environ.get("LANG", "")
    return "it" if nome.lower().startswith("it") else "en"


def _numeri(versione: str) -> tuple[int, ...]:
    parti = []
    for p in versione.lstrip("vV").split("."):
        cifre = "".join(c for c in p if c.isdigit())
        parti.append(int(cifre) if cifre else 0)
    return tuple(parti)


def piu_nuova(trovata: str, attuale: str) -> bool:
    return _numeri(trovata) > _numeri(attuale)


def ultima_versione() -> dict | None:
    """L'ultima versione pubblicata su GitHub: {"versione", "url"}; None se non si riesce a saperlo."""
    richiesta = urllib.request.Request(RILASCI, headers={"Accept": "application/vnd.github+json",
                                                         "User-Agent": "Calam"})
    try:
        with urllib.request.urlopen(richiesta, timeout=6) as risposta:  # noqa: S310 (indirizzo fisso, https)
            dati = json.loads(risposta.read().decode("utf-8"))
    except (OSError, ValueError):
        return None
    versione = str(dati.get("tag_name") or "")
    url = str(dati.get("html_url") or "")
    if not versione:
        return None
    return {"versione": versione.lstrip("vV"), "url": url if url.startswith(PAGINA_RILASCI) else PAGINA_RILASCI}


def peso_cartella(cartella: Path) -> int:
    """Byte occupati davvero: ogni file contato una volta sola, anche se ha più nomi (collegamenti)."""
    visti: set[tuple[int, int]] = set()
    totale = 0
    pila = [cartella]
    while pila:
        try:
            voci = list(os.scandir(pila.pop()))
        except OSError:
            continue
        for v in voci:
            try:
                if v.is_symlink():
                    continue
                if v.is_dir(follow_symlinks=False):
                    pila.append(Path(v.path))
                    continue
                s = v.stat(follow_symlinks=False)
            except OSError:
                continue
            chiave = (s.st_dev, s.st_ino)
            if s.st_ino and chiave in visti:
                continue
            visti.add(chiave)
            totale += s.st_size
    return totale


def scarica_in_un_processo(m: Modello, cartella: Path, avanza: Callable[[int], None],
                           annulla: threading.Event) -> None:
    """Scarica il modello con `calam modelli scarica` in un processo a parte, che si può fermare a metà
    (il download riparte poi da dove era). `avanza` riceve i byte arrivati finora."""
    prima = peso_cartella(cartella)
    errori_file = tempfile.TemporaryFile()  # un file e non una pipe: se il processo scrive molto non si blocca
    processo = subprocess.Popen(
        [sys.executable, "-m", "calam", "modelli", "scarica", m.nome, "--si"],
        env=os.environ | {"PYTHONUTF8": "1", "HF_HUB_DISABLE_PROGRESS_BARS": "1"},
        stdout=subprocess.DEVNULL, stderr=errori_file, stdin=subprocess.DEVNULL, creationflags=SENZA_FINESTRA)
    try:
        while processo.poll() is None:
            if annulla.is_set():
                processo.terminate()
                processo.wait(10)
                errori_file.close()
                return
            avanza(max(0, peso_cartella(cartella) - prima))
            time.sleep(0.7)
    finally:
        if processo.poll() is None:
            processo.kill()
    errori_file.seek(0)
    errori = errori_file.read().decode("utf-8", "replace").strip()
    errori_file.close()
    if processo.returncode != 0:
        raise RuntimeError(errori.splitlines()[-1] if errori else "il download non è riuscito")
