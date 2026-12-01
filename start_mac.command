#!/bin/bash
# Opent het venster met camerabeeld en alle metingen (de achtergronddienst pauzeert zolang het open is).
VENV="$HOME/Library/Application Support/Energie/venv"
if [ ! -x "$VENV/bin/vermoeidheidsmonitor" ]; then
  echo "Nog niet geinstalleerd. Zie README: installeer_mac.command."
  read -r -p "Druk op Enter om te sluiten..."
  exit 1
fi
"$VENV/bin/vermoeidheidsmonitor" "$@"
