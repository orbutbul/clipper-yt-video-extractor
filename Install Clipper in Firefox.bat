@echo off
net session >nul 2>&1
if %errorlevel% neq 0 (
  powershell -NoProfile -Command "Start-Process -FilePath '%~f0' -Verb RunAs"
  exit /b
)
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0scripts\setup-windows.ps1" -InstallDir "%~dp0." -Firefox
if errorlevel 1 (
  echo Firefox was not updated.
  pause
  exit /b 1
)
echo Quit Firefox completely, then open it again. Clipper loads on startup.
pause
