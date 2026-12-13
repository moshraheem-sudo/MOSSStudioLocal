@echo off
setlocal
cd /d "%~dp0"
set "MOSS_STUDIO_DATA_DIR=D:\MOSSStudioLocal\data"
set "MOSS_STUDIO_CACHE_DIR=D:\MOSSStudioLocal\cache"
set "PIP_CACHE_DIR=%MOSS_STUDIO_CACHE_DIR%\pip"
set "TEMP=%MOSS_STUDIO_CACHE_DIR%\tmp"
set "TMP=%TEMP%"
set "PYTHONPYCACHEPREFIX=%MOSS_STUDIO_CACHE_DIR%\pycache"
if not exist ".venv312\Scripts\python.exe" (
  echo Run install.bat first.
  pause
  exit /b 1
)
".venv312\Scripts\python.exe" app.py
