#!/bin/sh
# Rifà le immagini del README con Chrome, a sfondo trasparente (angoli giusti anche nel tema scuro di GitHub).
# Uso, da Git Bash: sh docs/immagini/sorgenti/scatta.sh [cartella]   (di base docs/immagini)
QUI="$(cd "$(dirname "$0")" && pwd -W)"; OUT="${1:-$QUI/..}"; SRC="file:///$QUI"
CH="${CHROME:-/c/Program Files/Google/Chrome/Application/chrome.exe}"
PROFILI="$(mktemp -d)"
foto() { # nome larghezza altezza pagina; tre foto alla volta, ognuna con il suo profilo di Chrome, senza animazioni
  "$CH" --headless=new --disable-gpu --hide-scrollbars --default-background-color=00000000 --force-device-scale-factor=1 \
    --force-prefers-reduced-motion --autoplay-policy=no-user-gesture-required \
    --window-size=$2,$3 --virtual-time-budget=6000 --user-data-dir="$PROFILI/$1" --screenshot="$OUT/$1.png" "$SRC/$4" 2>/dev/null >/dev/null && echo "$1" &
  N=$((${N:-0} + 1)); [ $((N % 3)) -eq 0 ] && wait
}
foto intestazione 2000 640 "intestazione.html"
foto en-intestazione 2000 640 "intestazione.html?lingua=en"
foto scarica 700 152 "pulsante.html"
foto en-scarica 700 152 "pulsante.html?lingua=en"
foto come-funziona 2000 860 "come-funziona.html"
foto en-come-funziona 2000 860 "come-funziona.html?lingua=en"
foto promesse 2000 960 "promesse.html"
foto en-promesse 2000 960 "promesse.html?lingua=en"
foto coda 2112 1536 "finestra.html?prova=1&stabile=1&alto=960"
foto en-coda 2112 1536 "finestra.html?prova=1&stabile=1&alto=960&lingua=en"
foto registrazioni 2112 1216 "finestra.html?prova=registra&schermo=registrazioni&secondi=2712&stabile=1&alto=760"
foto en-registrazioni 2112 1216 "finestra.html?prova=registra&schermo=registrazioni&secondi=2712&stabile=1&alto=760&lingua=en"
foto testo 2112 1600 "finestra.html?prova=avvisi&scelta=1&pannello=testo&allargato=1&stabile=1&alto=1000"
foto en-testo 2112 1600 "finestra.html?prova=avvisi&scelta=1&pannello=testo&allargato=1&stabile=1&alto=1000&lingua=en"
foto benvenuto 2112 1472 "finestra.html?prova=benvenuto-vuoto&alto=920&lingue=it,en"
foto modelli 2112 1472 "finestra.html?prova=1&schermo=modelli&alto=920&pc=processore"
foto en-modelli 2112 1472 "finestra.html?prova=1&schermo=modelli&alto=920&pc=processore&lingua=en"
foto impostazioni 2112 1472 "finestra.html?prova=1&schermo=impostazioni&alto=920&stabile=1"
foto scuro 2112 1472 "finestra.html?prova=avvisi&tema=scuro&modalita=esperto&alto=920"
foto en-scuro 2112 1472 "finestra.html?prova=avvisi&tema=scuro&modalita=esperto&alto=920&lingua=en"
foto persone 2112 1616 "finestra.html?prova=persone&pannello=persone&stabile=1&alto=1010"
foto en-persone 2112 1616 "finestra.html?prova=persone&pannello=persone&stabile=1&alto=1010&lingua=en"
wait
rm -rf "$PROFILI"
