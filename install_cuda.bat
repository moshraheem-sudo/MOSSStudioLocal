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
  echo Run install.bat first to create the isolated Python 3.12 environment.
  exit /b 1
)
".venv312\Scripts\python.exe" scripts\install_engine.py --backend cuda
if errorlevel 1 exit /b 1
echo CUDA build installed in engine\cuda. Select engine\cuda\sd-cli.exe in the app only on compatible NVIDIA hardware.
pause
exit /b 0
