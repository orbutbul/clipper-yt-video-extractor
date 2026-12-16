@echo off
net session >nul 2>&1
if %errorlevel% neq 0 (
  powershell -NoProfile -Command "Start-Process -FilePath '%~f0' -Verb RunAs"
  exit /b
)
set "DEST=C:\Program Files\Mozilla Firefox"
if not exist "%DEST%\firefox.exe" (
  echo Firefox was not found in "%DEST%".
  pause
  exit /b 1
)
copy /Y "%~dp0firefox\clipper-autoconfig.js" "%DEST%\defaults\pref\clipper-autoconfig.js" >nul
copy /Y "%~dp0firefox\clipper.cfg" "%DEST%\clipper.cfg" >nul
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0scripts\build-native-host.ps1"
echo Clipper will load the next time Firefox starts.
echo Quit Firefox completely, then open it again.
pause
