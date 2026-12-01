#!/bin/bash
# Toont je energiecurve, fase en advies voor vandaag.
cd "$(dirname "$0")"
.venv/bin/energieplanner vandaag
echo
.venv/bin/energieplanner advies
read -r -p "Druk op Enter om te sluiten..."
