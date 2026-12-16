@echo off
cd /d "%~dp0"
start "" /b "%LOCALAPPDATA%\Programs\Python\Python313\pythonw.exe" "%~dp0server.py" --standby
