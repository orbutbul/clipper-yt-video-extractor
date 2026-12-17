@echo off
cd /d "%~dp0"
where pyw >nul 2>&1
if %errorlevel%==0 (
  start "" /b pyw -3 "%~dp0server.py" --standby
  start "" /b pyw -3 "%~dp0host\agent.py"
  exit /b 0
)
set "PYW=%LOCALAPPDATA%\Programs\Python\Python313\pythonw.exe"
if exist "%PYW%" (
  start "" /b "%PYW%" "%~dp0server.py" --standby
  start "" /b "%PYW%" "%~dp0host\agent.py"
  exit /b 0
)
echo Python 3 was not found. Install it from python.org, then run this again.
pause
exit /b 1
