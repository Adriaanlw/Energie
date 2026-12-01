#!/bin/bash
# Dubbelklik dit bestand om alles te installeren. Daarna start alles vanzelf bij het inloggen.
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
  echo "Installeer het via https://www.python.org/downloads/ en dubbelklik daarna opnieuw op dit bestand."
  read -r -p "Druk op Enter om te sluiten..."
  exit 1
fi

echo "Python gevonden: $("$PY" --version)"
"$PY" -m venv .venv
.venv/bin/python -m pip install --upgrade pip
.venv/bin/python -m pip install -e .
chmod +x *.command

# Snelkoppelingen in je Terminal: energie, energieplanner, vermoeidheidsmonitor
mkdir -p "$HOME/.local/bin"
for prog in energie energieplanner vermoeidheidsmonitor; do
  ln -sf "$PWD/.venv/bin/$prog" "$HOME/.local/bin/$prog"
done
if ! grep -q '.local/bin' "$HOME/.zshrc" 2>/dev/null; then
  echo 'export PATH="$HOME/.local/bin:$PATH"' >> "$HOME/.zshrc"
fi

# Achtergronddienst: start nu en voortaan bij het inloggen
.venv/bin/energie autostart aan

echo
echo "Klaar! Rechtsboven in je menubalk verschijnt een bolletje met je alertheid."
echo "macOS vraagt zo om toegang tot de camera (en eventueel je agenda) voor 'Energie': klik op Sta toe."
echo "Volgende stap: koppel je slaapgegevens, zie LEESMIJ (README.md), stap 3."
read -r -p "Druk op Enter om te sluiten..."
