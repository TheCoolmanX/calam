"""Le cose che la finestra chiede a Windows o a internet: notifiche, lingua del sistema, nuove versioni, download.

Stanno qui, fuori dal ponte, perché nei test si sostituiscono con funzioni finte.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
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
RILASCI = "https://api.github.com/repos/TheCoolmanX/calam/releases/latest"  # l'ultima stabile: mai bozze né prove
TUTTE_LE_RILASCI = "https://api.github.com/repos/TheCoolmanX/calam/releases?per_page=20"  # anche le versioni di prova
PAGINA_RILASCI = "https://github.com/TheCoolmanX/calam/releases"
SCARICA_RILASCI = PAGINA_RILASCI + "/download/"
# L'installer si apre senza domande e per il solo utente, come la prima volta; poi Calam si riapre.
INSTALLA_ZITTO = ("/VERYSILENT", "/SUPPRESSMSGBOXES", "/NORESTART", "/CURRENTUSER")
# Prima aspetta che nessun programma della cartella di Calam sia ancora aperto (fino a un minuto): l'installer, se ne
# trova uno, in modalità silenziosa rinuncia senza dire niente. Il registro dell'installer resta in
# %TEMP%\calam-aggiornamento.log, per capire cosa è andato storto.
_INSTALLA_E_RIAPRI = r"""
$cartella = $env:CALAM_CARTELLA.TrimEnd('\') + '\'
for ($i = 0; $i -lt 60; $i++) {
    $aperti = Get-Process -ErrorAction SilentlyContinue |
        Where-Object { $_.Path -and $_.Path.StartsWith($cartella, [StringComparison]::OrdinalIgnoreCase) }
    if (-not $aperti) { break }
    Start-Sleep -Seconds 1
}
$opzioni = @($env:CALAM_OPZIONI.Split(' ')) + ('/LOG="' + (Join-Path $env:TEMP 'calam-aggiornamento.log') + '"')
Start-Process -FilePath $env:CALAM_INSTALLER -ArgumentList $opzioni -Wait | Out-Null
Remove-Item -LiteralPath $env:CALAM_INSTALLER -ErrorAction SilentlyContinue
Start-Process -FilePath $env:CALAM_EXE
"""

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


_VERSIONE = re.compile(r"v?(\d+(?:\.\d+)*)(?:[-.]?(alpha|a|beta|b|rc)[-.]?(\d*))?", re.IGNORECASE)
_PROVE = {"a": 0, "alpha": 0, "b": 1, "beta": 1, "rc": 2}


def _chiave(versione: str) -> tuple:
    """Per confrontare le versioni: 0.1.9b1 (prova) < 0.1.9b2 < 0.1.9rc1 < 0.1.9 (stabile) < 0.1.10."""
    m = _VERSIONE.match(versione.strip())
    if not m:
        return ((0,), (0, 0, 0))
    numeri = tuple(int(n) for n in m.group(1).split("."))
    numeri += (0,) * (4 - len(numeri))
    prova = (0, _PROVE[m.group(2).lower()], int(m.group(3) or 0)) if m.group(2) else (1, 0, 0)
    return numeri, prova


def di_prova(versione: str) -> bool:
    return _chiave(versione)[1][0] == 0


def piu_nuova(trovata: str, attuale: str) -> bool:
    return _chiave(trovata) > _chiave(attuale)


def _leggi(indirizzo: str):
    richiesta = urllib.request.Request(indirizzo, headers={"Accept": "application/vnd.github+json", "User-Agent": "Calam"})
    try:
        with urllib.request.urlopen(richiesta, timeout=6) as risposta:  # noqa: S310 (indirizzo fisso, https)
            return json.loads(risposta.read().decode("utf-8"))
    except (OSError, ValueError):
        return None


def ultima_versione(anteprime: bool = False) -> dict | None:
    """L'ultima versione pubblicata su GitHub: {"versione", "url"}; None se non si riesce a saperlo. Con
    `anteprime` vale anche l'ultima versione di prova (pre-release), se è più nuova della stabile."""
    if not anteprime:
        dati = _leggi(RILASCI)
        return _versione_da(dati) if isinstance(dati, dict) else None
    elenco = _leggi(TUTTE_LE_RILASCI)
    if not isinstance(elenco, list):
        return None
    trovate = [v for d in elenco if isinstance(d, dict) and not d.get("draft") and (v := _versione_da(d))]
    return max(trovate, key=lambda v: _chiave(v["versione"]), default=None)


def _versione_da(dati: dict) -> dict | None:
    versione = str(dati.get("tag_name") or "")
    url = str(dati.get("html_url") or "")
    if not versione:
        return None
    trovata = {"versione": versione.lstrip("vV"), "url": url if url.startswith(PAGINA_RILASCI) else PAGINA_RILASCI,
               "prova": bool(dati.get("prerelease")) or di_prova(versione)}
    # l'installer si scarica solo dalle release di Calam e solo se GitHub ne dà l'impronta, da controllare dopo
    for a in dati.get("assets") or []:
        nome, indirizzo, impronta = str(a.get("name") or ""), str(a.get("browser_download_url") or ""), str(a.get("digest") or "")
        if nome.endswith("-installa.exe") and indirizzo.startswith(SCARICA_RILASCI) and impronta.startswith("sha256:"):
            trovata |= {"installer": indirizzo, "sha256": impronta.removeprefix("sha256:").lower(), "byte": int(a.get("size") or 0)}
            break
    return trovata


def calam_installata() -> Path | None:
    """Il Calam.exe da riaprire dopo l'aggiornamento, se questo Calam è quello installato (l'ambiente sta nella sua
    cartella); None se gira da una copia di sviluppo, che non si aggiorna con l'installer."""
    exe = Path(sys.prefix).parent / "Calam.exe"
    return exe if exe.is_file() else None


class ImprontaSbagliata(Exception):
    pass


def scarica_aggiornamento(indirizzo: str, sha256: str, avanza: Callable[[int], None]) -> Path:
    """Scarica l'installer in una cartella temporanea e controlla che l'impronta sia quella data da GitHub."""
    if not indirizzo.startswith(SCARICA_RILASCI):
        raise ValueError("indirizzo non di Calam")
    destinazione = Path(tempfile.mkdtemp(prefix="calam-")) / indirizzo.rsplit("/", 1)[-1]
    impronta = hashlib.sha256()
    fatti = 0
    richiesta = urllib.request.Request(indirizzo, headers={"User-Agent": "Calam"})
    with urllib.request.urlopen(richiesta, timeout=30) as risposta, open(destinazione, "wb") as f:  # noqa: S310
        while blocco := risposta.read(1 << 20):
            f.write(blocco)
            impronta.update(blocco)
            fatti += len(blocco)
            avanza(fatti)
    if impronta.hexdigest() != sha256.lower():
        destinazione.unlink(missing_ok=True)
        raise ImprontaSbagliata("il file scaricato non è quello pubblicato")
    return destinazione


def installa_e_riapri(installer: Path, calam_exe: Path) -> None:
    """Lancia l'installer senza domande in un processo che sopravvive a Calam, e poi riapre Calam.
    Calam intanto si chiude: l'installer non deve trovarla aperta."""
    ambiente = os.environ | {"CALAM_INSTALLER": str(installer), "CALAM_EXE": str(calam_exe),
                             "CALAM_CARTELLA": str(calam_exe.parent), "CALAM_OPZIONI": " ".join(INSTALLA_ZITTO)}
    # Niente DETACHED_PROCESS: Windows PowerShell senza console si chiude subito, senza fare niente. Basta un
    # gruppo di processi suo e nessuna finestra; se si può, esce anche dal job di Calam, per non chiudersi con lei.
    gruppo = getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0) | SENZA_FINESTRA
    fuori = getattr(subprocess, "CREATE_BREAKAWAY_FROM_JOB", 0)
    comando = ["powershell", "-NoProfile", "-NonInteractive", "-WindowStyle", "Hidden", "-Command", _INSTALLA_E_RIAPRI]
    for opzioni in (gruppo | fuori, gruppo):
        try:
            subprocess.Popen(comando, env=ambiente, creationflags=opzioni, close_fds=True,
                             stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, stdin=subprocess.DEVNULL)
            return
        except OSError:  # il job non lascia uscire: si parte dentro
            if opzioni == gruppo:
                raise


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
