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


def avvia(debug: bool = False) -> int:
    import webview

    _nome_per_windows()

    import time

    from calam import impostazioni, prova
    from calam.interfaccia.ponte import Ponte

    partito = time.monotonic()
    prova.annota("avvio")
    ponte = Ponte(prepara=True)
    ponte._partito = partito
    scuro = impostazioni.leggi().get("tema") == "scuro"
    finestra = webview.create_window(
        "Calam", str(PAGINA), js_api=ponte, width=1320, height=860, min_size=(1040, 680),
        background_color=LEGNO_SCURO if scuro else CARTA, text_select=True)
    ponte._collega(finestra)
    finestra.events.loaded += lambda: _collega_trascinamento(finestra, ponte)
    finestra.events.closing += ponte._chiudi
    # una cartella fissa per WebView2 (invece di una temporanea che a volte resta bloccata e non si cancella)
    webview.start(debug=debug, http_server=True, private_mode=False,
                  storage_path=str(impostazioni.cartella_utente() / "finestra"), icon=str(ICONA))
    return 0


def main() -> None:
    sys.exit(avvia(debug="--debug" in sys.argv))
