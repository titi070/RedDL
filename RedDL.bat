@echo off
rem Lance RedDL sans fenêtre de console.
if not exist "%~dp0.venv\Scripts\pythonw.exe" (
    echo L'environnement n'est pas installe. Lancez d'abord installer.bat
    pause
    exit /b 1
)
start "" /D "%~dp0" "%~dp0.venv\Scripts\pythonw.exe" -m reddl
