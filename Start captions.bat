@echo off
cd /d "%~dp0"
start "" ".venv\Scripts\pythonw.exe" -m livecaptions
if errorlevel 1 pause
