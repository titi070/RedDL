@echo off
rem Installe (ou met a jour) les dependances de RedDL dans .venv
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
    python -m venv .venv || (echo Python 3.10+ est requis : https://www.python.org/downloads/ & pause & exit /b 1)
)
".venv\Scripts\python.exe" -m pip install --upgrade -r requirements.txt
where ffmpeg >nul 2>nul || echo ATTENTION : ffmpeg est introuvable. Installez-le (winget install Gyan.FFmpeg) ou indiquez son dossier dans les Parametres.
echo.
echo Installation terminee. Lancez RedDL.bat
pause
