@echo off
cd /d "%~dp0"
.venv\Scripts\energieplanner.exe vandaag
echo.
.venv\Scripts\energieplanner.exe advies
pause
