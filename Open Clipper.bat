@echo off
cd /d "%~dp0"
start "" /b "%LOCALAPPDATA%\Programs\Python\Python313\pythonw.exe" "%~dp0server.py" --standby
start "" /b "%LOCALAPPDATA%\Programs\Python\Python313\pythonw.exe" "%~dp0host\agent.py"
