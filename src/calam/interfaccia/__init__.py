"""La finestra di Calam: una pagina HTML locale in pywebview, collegata al motore da `ponte.Ponte`."""

from __future__ import annotations

import sys
from pathlib import Path

CARTELLA = Path(__file__).parent
PAGINA = CARTELLA / "index.html"
ICONA = CARTELLA / "calam.ico"  # copia di installer/calam.ico (lo crea installer/crea-icona.ps1)
CARTA, LEGNO_SCURO = "#f5efe4", "#1d1612"


def _collega_trascinamento(finestra, ponte) -> None:
    """I file trascinati nella finestra: il browser non dà i percorsi veri, pywebview sì (pywebviewFullPath)."""
    from webview.dom import DOMEventHandler

    def lasciati(evento: dict) -> None:
        file = (evento.get("dataTransfer") or {}).get("files") or []
        percorsi = [f.get("pywebviewFullPath") for f in file if f.get("pywebviewFullPath")]
        if percorsi:
            ponte._manda({"tipo": "aggiunte", "voci": ponte.aggiungi(percorsi)})

    finestra.dom.document.events.drop += DOMEventHandler(lasciati, True, True)


def _nome_per_windows() -> None:
    """La finestra è di pythonw.exe: senza un nome suo Windows la raggruppa sotto Python, con l'icona di Python,
    nella barra delle applicazioni."""
    if sys.platform == "win32":
        import ctypes

        try:
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("Calam.Calam")
        except (AttributeError, OSError):
            pass


def _impronta_pagina() -> str:
    """Cambia quando cambiano i file della pagina: con un aggiornamento, o in sviluppo con una modifica."""
    from calam import __version__

    ultimo = max((f.stat().st_mtime_ns for f in CARTELLA.iterdir() if f.is_file()), default=0)
    return f"{__version__} {ultimo}"


def svuota_cache_se_cambiata(cartella: Path) -> bool:
    """WebView2 tiene in cache i file della pagina (il server locale non dice di non farlo) e dopo un aggiornamento
    mostrerebbe ancora l'interfaccia vecchia. Se la pagina è cambiata dall'ultima apertura si svuota la cache;
    impostazioni e localStorage restano."""
    import shutil

    segno = cartella / "pagina.txt"
    impronta = _impronta_pagina()
    try:
        if segno.read_text(encoding="utf-8") == impronta:
            return False
    except OSError:
        pass
    profilo = cartella / "EBWebView" / "Default"
    for nome in ("Cache", "Code Cache", "GPUCache"):
        shutil.rmtree(profilo / nome, ignore_errors=True)
    try:
        cartella.mkdir(parents=True, exist_ok=True)
        segno.write_text(impronta, encoding="utf-8")
    except OSError:
        pass
    return True


def _davanti() -> None:
    """Porta la finestra di Calam davanti a tutto (anche se era ridotta a icona)."""
    if sys.platform != "win32":
        return
    import ctypes
    import os
    from ctypes import wintypes

    u = ctypes.windll.user32
    trovate: list[int] = []

    @ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    def guarda(hwnd, _):
        pid = wintypes.DWORD()
        u.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
        titolo = ctypes.create_unicode_buffer(64)
        u.GetWindowTextW(hwnd, titolo, 64)
        if pid.value == os.getpid() and u.IsWindowVisible(hwnd) and titolo.value == "Calam":
            trovate.append(hwnd)
        return True

    try:
        u.EnumWindows(guarda, 0)
        for hwnd in trovate[:1]:
            if u.IsIconic(hwnd):
                u.ShowWindow(hwnd, 9)   # SW_RESTORE
            u.SetForegroundWindow(hwnd)
    except (AttributeError, OSError):
        pass


def file_da_aprire(argomenti: list[str]) -> list[str]:
    """I file e le cartelle passati a Calam (dal tasto destro di Esplora file): tutto quello che non è un'opzione."""
    return [a for a in argomenti if a and not a.startswith("--")]


def avvia(debug: bool = False, file: list[str] | None = None) -> int:
    from calam.interfaccia import unica

    file = list(file or [])
    if not unica.prendi() and unica.manda(file):
        return 0   # c'era già una finestra: ha preso lei i file ed è tornata davanti
    import webview

    _nome_per_windows()

    import time

    from calam import impostazioni, prova
    from calam.interfaccia.ponte import Ponte

    partito = time.monotonic()
    prova.annota("avvio")
    ponte = Ponte(prepara=True)
    ponte._partito = partito
    if file:
        ponte.aggiungi(file)   # entrano in coda prima che la pagina chieda lo stato
    scuro = impostazioni.leggi().get("tema") == "scuro"
    finestra = webview.create_window(
        "Calam", str(PAGINA), js_api=ponte, width=1320, height=860, min_size=(1040, 680),
        background_color=LEGNO_SCURO if scuro else CARTA, text_select=True)
    ponte._collega(finestra)

    def ricevuti(altri: list[str]) -> None:
        if altri:
            ponte._manda({"tipo": "aggiunte", "voci": ponte.aggiungi(altri)})
        _davanti()

    unica.ascolta(ricevuti)
    finestra.events.loaded += lambda: _collega_trascinamento(finestra, ponte)
    finestra.events.closing += ponte._chiudi
    # una cartella fissa per WebView2 (invece di una temporanea che a volte resta bloccata e non si cancella)
    cartella_finestra = impostazioni.cartella_utente() / "finestra"
    if svuota_cache_se_cambiata(cartella_finestra):
        prova.annota("cache_pagina_svuotata")
    try:
        from calam import gestore

        if liberati := gestore.togli_vecchi():
            prova.annota("modelli_vecchi_tolti", mega=round(liberati / 1e6))
    except Exception:
        pass  # non è un motivo per non aprire la finestra
    webview.start(debug=debug, http_server=True, private_mode=False,
                  storage_path=str(cartella_finestra), icon=str(ICONA))
    return 0


def main() -> None:
    sys.exit(avvia(debug="--debug" in sys.argv, file=file_da_aprire(sys.argv[1:])))
