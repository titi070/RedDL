@echo off
rem Installe (ou met a jour) l'environnement de developpement de RedDL dans .venv
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
    python -m venv .venv || (echo Python 3.10+ est requis : https://www.python.org/downloads/ & pause & exit /b 1)
)
".venv\Scripts\python.exe" -m pip install --upgrade -r requirements-dev.txt
where ffmpeg >nul 2>nul || echo ATTENTION : ffmpeg introuvable (winget install Gyan.FFmpeg) - necessaire pour tester et construire.
where node >nul 2>nul || echo ATTENTION : Node.js introuvable (winget install OpenJS.NodeJS.LTS) - necessaire pour YouTube et la construction.
if not exist "%LOCALAPPDATA%\Programs\Inno Setup 6\ISCC.exe" if not exist "%ProgramFiles(x86)%\Inno Setup 6\ISCC.exe" echo INFO : Inno Setup absent (winget install JRSoftware.InnoSetup) - necessaire seulement pour creer le setup.
echo.
echo Environnement pret. Lancez RedDL.bat (ou F5 dans VS Code).
pause
