#!/bin/bash
# Opent het venster met camerabeeld en score (de achtergronddienst pauzeert zolang het open is).
cd "$(dirname "$0")"
if [ ! -x .venv/bin/vermoeidheidsmonitor ]; then
  echo "Nog niet geinstalleerd. Dubbelklik eerst op installeer_mac.command."
  read -r -p "Druk op Enter om te sluiten..."
  exit 1
fi
.venv/bin/vermoeidheidsmonitor "$@"
