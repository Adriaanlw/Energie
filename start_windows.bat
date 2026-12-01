@echo off
REM Dubbelklik om te starten. Extra opties mogen erachter, bijv. --bril
cd /d "%~dp0"
if not exist .venv\Scripts\vermoeidheidsmonitor.exe (
  echo Nog niet geinstalleerd. Dubbelklik eerst op installeer_windows.bat
  pause
  exit /b 1
)
.venv\Scripts\vermoeidheidsmonitor.exe %*
if errorlevel 1 pause
