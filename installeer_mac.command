#!/bin/bash
# Installeert Energie. Daarna start alles vanzelf bij het inloggen.
#
# Zo start je dit script (macOS blokkeert dubbelklikken op gedownloade scripts):
#   1. Open Terminal (Spotlight: cmd-spatie, typ "Terminal", Enter).
#   2. Typ:  bash   (met een spatie erachter)
#   3. Sleep dit bestand in het Terminal-venster en druk op Enter.
set -euo pipefail
trap 'echo; echo "Er ging iets mis bij de installatie (zie de melding hierboven)."; echo "Stuur een schermafbeelding van dit venster, dan kijk ik mee."; read -r -p "Druk op Enter om te sluiten..." || true; exit 1' ERR

BRON="$(cd "$(dirname "$0")" && pwd)"
DOEL="$HOME/Library/Application Support/Energie"
APP="$DOEL/app"
VENV="$DOEL/venv"
UV="$HOME/.local/bin/uv"

echo "Energie installeren in: $DOEL"
echo "(Vraagt macOS of Terminal bij je Downloads-map mag? Klik op OK.)"
echo

if [ "$(uname -m)" != "arm64" ]; then
  echo "Let op: dit is een Mac met een Intel-processor. Het gezichtsmodel (MediaPipe) is mogelijk"
  echo "niet beschikbaar voor Intel-Macs; de installatie probeert het toch."
  echo
fi

# Downloadmarkering weghalen, zodat de andere scripts gewoon werken.
xattr -dr com.apple.quarantine "$BRON" 2>/dev/null || true

# 1. uv: haalt zelf de juiste Python op (3.12), los van wat er op je Mac staat.
if [ ! -x "$UV" ]; then
  echo "Hulpprogramma 'uv' installeren (eenmalig)..."
  curl -LsSf https://astral.sh/uv/install.sh | env UV_INSTALL_DIR="$HOME/.local/bin" UV_NO_MODIFY_PATH=1 sh
fi

# 2. Programmabestanden kopiëren naar een vaste plek (niet in Downloads/Documenten:
#    dan vraagt macOS steeds om toestemming en kan iCloud de bestanden wegzetten).
mkdir -p "$APP"
rsync -a --delete --exclude ".venv" --exclude ".git" --exclude "__pycache__" "$BRON/" "$APP/"

# 3. Python-omgeving met alle onderdelen.
echo "Onderdelen installeren (een paar minuten)..."
# Altijd uv's eigen Python 3.12 (niet die van Homebrew: die kan later verdwijnen bij een update).
"$UV" venv --quiet --allow-existing --python 3.12 --python-preference only-managed "$VENV"
"$UV" pip install --quiet --python "$VENV/bin/python" -e "$APP"

# 4. Opdrachten beschikbaar maken in Terminal: energie, energieplanner, vermoeidheidsmonitor.
mkdir -p "$HOME/.local/bin"
for prog in energie energieplanner vermoeidheidsmonitor; do
  ln -sf "$VENV/bin/$prog" "$HOME/.local/bin/$prog"
done
if ! grep -qs '.local/bin' "$HOME/.zshrc"; then
  echo 'export PATH="$HOME/.local/bin:$PATH"' >> "$HOME/.zshrc"
fi

# 5. Achtergronddienst: Energie.app, start nu en voortaan bij het inloggen.
"$VENV/bin/energie" autostart aan

# 6. Controleren of hij draait.
echo
echo "Even controleren of alles draait..."
for i in $(seq 1 20); do
  if "$VENV/bin/energie" status >/dev/null 2>&1; then
    echo
    echo "Klaar! Rechtsboven in je menubalk staat nu een bolletje."
    echo "macOS vraagt om toegang tot de camera voor 'Energie': klik op Sta toe."
    echo "Daarna verschijnt een korte uitleg. Je mag de gedownloade map nu weggooien."
    read -r -p "Druk op Enter om te sluiten..." || true
    exit 0
  fi
  sleep 2
done
LOG="$HOME/Library/Application Support/Vermoeidheidsmonitor/achtergrond-start.log"
echo "De dienst lijkt niet te starten. De laatste regels van het logbestand ($LOG):"
tail -20 "$LOG" 2>/dev/null || true
read -r -p "Druk op Enter om te sluiten..." || true
