@echo off
setlocal EnableExtensions
cd /d "%~dp0"

if exist "%~dp0Clipper.exe" (
  "%~dp0Clipper.exe"
  if errorlevel 1 (
    echo.
    echo Clipper failed to start. The error is above.
    pause
    exit /b 1
  )
  exit /b 0
)

set "PYEXE="
where py >nul 2>&1
if %errorlevel%==0 (
  py -3 -c "import sys; raise SystemExit(0 if sys.version_info >= (3, 11) else 1)" >nul 2>&1
  if not errorlevel 1 set "PYEXE=py -3"
)
if not defined PYEXE (
  where python >nul 2>&1
  if not errorlevel 1 (
    python -c "import sys; raise SystemExit(0 if sys.version_info >= (3, 11) else 1)" >nul 2>&1
    if not errorlevel 1 set "PYEXE=python"
  )
)
if not defined PYEXE (
  echo Python 3.11 or newer was not found. Install it from python.org, then run this again.
  pause
  exit /b 1
)

%PYEXE% -c "from urllib.request import urlopen; urlopen('http://127.0.0.1:8734/health', timeout=0.5)" >nul 2>&1
if not errorlevel 1 (
  echo Clipper is already running.
  pause
  exit /b 0
)

echo Starting Clipper...
%PYEXE% "%~dp0clipper.py"
if errorlevel 1 (
  echo.
  echo Clipper failed to start. The error is above.
  pause
  exit /b 1
)
exit /b 0
