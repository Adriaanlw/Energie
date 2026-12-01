#!/bin/bash
# Toont je energiecurve, fase en advies voor vandaag (dit staat ook in het menu van het bolletje).
VENV="$HOME/Library/Application Support/Energie/venv"
"$VENV/bin/energieplanner" vandaag
echo
"$VENV/bin/energieplanner" advies
read -r -p "Druk op Enter om te sluiten..."
