#!/bin/bash
# Dubbelklik dit bestand (of draai het in Terminal) om alles te installeren.
set -e
cd "$(dirname "$0")"

PY=""
for kandidaat in python3.13 python3.12 python3.11 python3.10 python3; do
  if command -v "$kandidaat" >/dev/null 2>&1 && "$kandidaat" -c 'import sys; sys.exit(0 if sys.version_info >= (3, 10) else 1)'; then
    PY="$kandidaat"; break
  fi
done
if [ -z "$PY" ]; then
  echo "Python 3.10 of nieuwer is niet gevonden."
  echo "Installeer het via https://www.python.org/downloads/ en draai dit script opnieuw."
  read -r -p "Druk op Enter om te sluiten..."
  exit 1
fi

echo "Python gevonden: $("$PY" --version)"
"$PY" -m venv .venv
.venv/bin/python -m pip install --upgrade pip
.venv/bin/python -m pip install -e .
chmod +x start_mac.command
echo
echo "Klaar! Start het programma door te dubbelklikken op start_mac.command."
echo "De eerste keer vraagt macOS om cameratoegang: klik op 'Sta toe'."
read -r -p "Druk op Enter om te sluiten..."
