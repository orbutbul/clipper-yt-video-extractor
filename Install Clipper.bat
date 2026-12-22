@echo off
cd /d "%~dp0"
where py >nul 2>&1
if %errorlevel%==0 (
  py -3 "%~dp0scripts\install.py" %*
  goto :done
)
where python >nul 2>&1
if %errorlevel%==0 (
  python "%~dp0scripts\install.py" %*
  goto :done
)
echo Python 3 was not found. Install it from python.org, then run this again.
pause
exit /b 1

:done
if not "%~1"=="--snapshot-only" pause
exit /b %errorlevel%
