#!/bin/sh
# Rifà le immagini del README con Chrome, a sfondo trasparente (angoli giusti anche nel tema scuro di GitHub).
# Uso, da Git Bash: sh docs/immagini/sorgenti/scatta.sh [cartella]   (di base docs/immagini)
QUI="$(cd "$(dirname "$0")" && pwd -W)"; OUT="${1:-$QUI/..}"; SRC="file:///$QUI"
CH="${CHROME:-/c/Program Files/Google/Chrome/Application/chrome.exe}"
PROFILO="$(mktemp -d)"
foto() { # nome larghezza altezza pagina
  "$CH" --headless=new --disable-gpu --hide-scrollbars --default-background-color=00000000 --force-device-scale-factor=1 \
    --window-size=$2,$3 --virtual-time-budget=6000 --user-data-dir="$PROFILO" --screenshot="$OUT/$1.png" "$SRC/$4" 2>/dev/null >/dev/null
  echo "$1"
}
foto intestazione 2000 640 "intestazione.html"
foto en-intestazione 2000 640 "intestazione.html?lingua=en"
foto scarica 700 152 "pulsante.html"
foto en-scarica 700 152 "pulsante.html?lingua=en"
foto come-funziona 2000 860 "come-funziona.html"
foto en-come-funziona 2000 860 "come-funziona.html?lingua=en"
foto promesse 2000 960 "promesse.html"
foto en-promesse 2000 960 "promesse.html?lingua=en"
foto coda 2112 1440 "finestra.html?prova=1"
foto en-coda 2112 1440 "finestra.html?prova=1&lingua=en"
foto benvenuto 2112 1440 "finestra.html?prova=benvenuto-vuoto&lingue=it,en"
foto modelli 2112 1168 "finestra.html?prova=1&schermo=modelli&alto=730&pc=processore"
foto en-modelli 2112 1168 "finestra.html?prova=1&schermo=modelli&alto=730&pc=processore&lingua=en"
foto impostazioni 2112 1424 "finestra.html?prova=1&schermo=impostazioni&alto=890&stabile=1"
foto scuro 2112 1616 "finestra.html?prova=avvisi&tema=scuro&modalita=esperto&alto=1010"
foto en-scuro 2112 1616 "finestra.html?prova=avvisi&tema=scuro&modalita=esperto&alto=1010&lingua=en"
foto persone 2112 1616 "finestra.html?prova=persone&pannello=persone&stabile=1&alto=1010"
foto en-persone 2112 1616 "finestra.html?prova=persone&pannello=persone&stabile=1&alto=1010&lingua=en"
rm -rf "$PROFILO"
