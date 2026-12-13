@echo off
setlocal
cd /d "%~dp0"
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0Restore-Environment.ps1" %*
if errorlevel 1 (
  echo.
  echo Restore-Environment failed. See RECOVERY-GUIDE.md.
  pause
  exit /b 1
)
echo.
echo Done. See RECOVERY-GUIDE.md for next steps.
pause
