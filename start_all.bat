@echo off
setlocal
set "ROOT=%~dp0"
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%ROOT%start_all.ps1"
if errorlevel 1 (
  echo.
  echo One or more services did not start. See logs in the logs folder.
  pause
  exit /b 1
)
endlocal
