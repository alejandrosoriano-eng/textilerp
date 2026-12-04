@echo off
rem Abre TextilERP en este equipo. La primera vez instala lo necesario.
cd /d "%~dp0"
if not exist .venv python -m venv .venv
.venv\Scripts\python -m pip install -q --disable-pip-version-check -r requirements.txt
.venv\Scripts\python app.py
pause
