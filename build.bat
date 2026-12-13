@echo off
setlocal
cd /d "%~dp0"
set "MOSS_STUDIO_DATA_DIR=D:\MOSSStudioLocal\data"
set "MOSS_STUDIO_CACHE_DIR=D:\MOSSStudioLocal\cache"
set "PIP_CACHE_DIR=%MOSS_STUDIO_CACHE_DIR%\pip"
set "TEMP=%MOSS_STUDIO_CACHE_DIR%\tmp"
set "TMP=%TEMP%"
set "PYTHONPYCACHEPREFIX=%MOSS_STUDIO_CACHE_DIR%\pycache"
if not exist "%PIP_CACHE_DIR%" mkdir "%PIP_CACHE_DIR%"
if not exist "%TEMP%" mkdir "%TEMP%"
if not exist "%PYTHONPYCACHEPREFIX%" mkdir "%PYTHONPYCACHEPREFIX%"
if not exist ".venv312\Scripts\python.exe" (
  echo Run install.bat first to create the isolated Python 3.12 environment.
  exit /b 1
)
".venv312\Scripts\python.exe" -m pip install -r requirements.txt
if errorlevel 1 exit /b 1
".venv312\Scripts\python.exe" scripts\build_all.py
if errorlevel 1 exit /b 1
echo.
echo Build and installer finished successfully!
pause
