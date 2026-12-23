@echo off
cd /d "%~dp0"
where py >nul 2>&1
if %errorlevel%==0 (
  py -3 "%~dp0scripts\package_standalone.py" %*
  goto :done
)
python "%~dp0scripts\package_standalone.py" %*
:done
if errorlevel 1 pause
exit /b %errorlevel%
