@echo off
cd /d "%~dp0"
where py >nul 2>&1
if %errorlevel%==0 (
  py -3 "%~dp0scripts\find_browser.py"
) else (
  python "%~dp0scripts\find_browser.py"
)
echo.
echo Install the signed Clipper add-on in Firefox. A signed add-on stays installed after Firefox restarts.
echo Temporary loads from about:debugging still work while you are developing.
pause
