@echo off
cd /d "%~dp0"
where py >nul 2>&1
if %errorlevel%==0 (
  py -3 "%~dp0scripts\find_browser.py"
) else (
  python "%~dp0scripts\find_browser.py"
)
echo.
echo Install the unsigned Clipper add-on from clipper.xpi. Clipper does not write files into the Firefox install folder.
echo Firefox Release and Beta refuse unsigned add-ons. Use Firefox ESR, Developer Edition, or Nightly, or load the add-on while developing.
pause
