@echo off
REM Opent het venster met camerabeeld en score (de achtergronddienst pauzeert zolang het open is).
cd /d "%~dp0"
if not exist .venv\Scripts\vermoeidheidsmonitor.exe (
  echo Nog niet geinstalleerd. Dubbelklik eerst op installeer_windows.bat
  pause
  exit /b 1
)
.venv\Scripts\vermoeidheidsmonitor.exe %*
if errorlevel 1 pause
