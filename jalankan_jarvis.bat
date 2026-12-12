@echo off
title J.A.R.V.I.S.
cd /d "%~dp0"
if not exist ".venv" (
    echo Menyiapkan JARVIS untuk pertama kali...
    python -m venv .venv
    call .venv\Scripts\activate.bat
    pip install -r requirements.txt
) else (
    call .venv\Scripts\activate.bat
)
python jarvis.py %*
pause
