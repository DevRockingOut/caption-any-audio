@echo off
cd /d "%~dp0"
set "python=.venv\Scripts\pythonw.exe"
rem A copy of the app inside another one can use that one's programs
if not exist "%python%" set "python=..\..\.venv\Scripts\pythonw.exe"
start "" "%python%" -m livecaptions
if errorlevel 1 pause
