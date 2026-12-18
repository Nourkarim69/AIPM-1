@echo off
rem Marcus : lance Ollama (le modele Hermes 3) puis l'appli, en un double-clic.
rem Pour arreter : fermer cette fenetre (ou Ctrl+C).
chcp 65001 >nul
title Marcus
cd /d "%~dp0"

if not exist ".venv\Scripts\streamlit.exe" (
    echo [Marcus] Installation manquante. Dans PowerShell, dans ce dossier :
    echo     python -m venv .venv
    echo     .venv\Scripts\pip install -r requirements.txt
    pause
    exit /b 1
)

rem 1. Ollama : deja lance ? sinon on le demarre dans sa propre fenetre (reduite)
powershell -NoProfile -Command "try { Invoke-WebRequest -UseBasicParsing -TimeoutSec 3 http://127.0.0.1:11434/api/tags | Out-Null; exit 0 } catch { exit 1 }"
if errorlevel 1 (
    set "OLLAMA=ollama"
    where ollama >nul 2>nul || set "OLLAMA=%LOCALAPPDATA%\Programs\Ollama\ollama.exe"
    call :demarrer_ollama
) else (
    echo [Marcus] Ollama est deja lance.
)

rem 2. Index des documents : construit la premiere fois seulement
if not exist "data\index\chunks.json" (
    echo [Marcus] Premiere utilisation : construction de l'index des documents...
    ".venv\Scripts\python.exe" -m aipm.ingest
)

rem 3. L'appli s'ouvre dans le navigateur (http://localhost:8501)
echo [Marcus] Ouverture de l'appli dans le navigateur. Fermer cette fenetre pour l'arreter.
".venv\Scripts\streamlit.exe" run app_agents.py
exit /b

:demarrer_ollama
if not exist "%OLLAMA%" if /i not "%OLLAMA%"=="ollama" (
    echo [Marcus] Ollama introuvable : l'installer depuis https://ollama.com puis : ollama pull hermes3:3b
    pause
    exit /b 1
)
echo [Marcus] Demarrage d'Ollama...
start "Ollama (Marcus)" /min "%OLLAMA%" serve
rem attendre qu'Ollama reponde (20 s maximum)
powershell -NoProfile -Command "for ($i=0; $i -lt 20; $i++) { try { Invoke-WebRequest -UseBasicParsing -TimeoutSec 1 http://127.0.0.1:11434/api/tags | Out-Null; exit 0 } catch { Start-Sleep 1 } }; exit 1"
if errorlevel 1 echo [Marcus] Ollama ne repond pas encore : l'appli le signalera si besoin.
exit /b
