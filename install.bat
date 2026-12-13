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
echo Installing Python dependencies...
if not exist ".venv312\Scripts\python.exe" (
  set "PYTHON312="
  for /f "delims=" %%P in ('py -3.12 -c "import sys; print(sys.executable)" 2^>nul') do set "PYTHON312=%%P"
  if not defined PYTHON312 (
    for /f "tokens=1,*" %%A in ('py -0p 2^>nul') do (
      echo %%A| findstr /I "3.12" >nul
      if not errorlevel 1 set "PYTHON312=%%B"
    )
  )
  if not defined PYTHON312 (
    echo Python 3.12 was not found. Install Python 3.12 or register it with the Python Launcher.
    goto :error
  )
  "%PYTHON312%" -m venv .venv312
  if errorlevel 1 goto :error
)
".venv312\Scripts\python.exe" -m pip install --upgrade pip
if errorlevel 1 goto :error
".venv312\Scripts\python.exe" -m pip install -r requirements.txt
if errorlevel 1 goto :error
".venv312\Scripts\python.exe" -m pip install --no-deps "argostranslate>=1.9,<2"
if errorlevel 1 goto :error
if not exist "engine\sd-cli.exe" (
  echo Installing SHA-256-verified official stable-diffusion.cpp Windows CPU build...
  ".venv312\Scripts\python.exe" scripts\install_engine.py --backend cpu
  if errorlevel 1 goto :error
)
echo.
echo Installation complete. Engine help check:
"engine\sd-cli.exe" --help
if errorlevel 1 goto :error
pause
exit /b 0
:error
echo Installation failed. Review the error above.
pause
exit /b 1
