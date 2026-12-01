@echo off
REM Dubbelklik dit bestand om alles te installeren. Daarna start alles vanzelf bij het inloggen.
cd /d "%~dp0"
where py >nul 2>nul
if %errorlevel%==0 (
  py -3 -m venv .venv
) else (
  python -m venv .venv
)
if not exist .venv\Scripts\python.exe (
  echo Python 3.10 of nieuwer is niet gevonden.
  echo Installeer het via https://www.python.org/downloads/ en vink "Add python.exe to PATH" aan.
  pause
  exit /b 1
)
.venv\Scripts\python.exe -m pip install --upgrade pip
.venv\Scripts\python.exe -m pip install -e .
if errorlevel 1 (
  echo Installatie mislukt. Zie de melding hierboven.
  pause
  exit /b 1
)
.venv\Scripts\energie.exe autostart aan
echo.
echo Klaar! De dienst draait nu en start voortaan vanzelf bij het inloggen.
echo Let op: op Windows kan maar een programma tegelijk de camera gebruiken.
echo Pauzeer voor een videogesprek met: energie pauze 60   (of open start_windows.bat)
pause
