@echo off
rem Installs everything into the .venv folder next to this file. Safe to run again.
cd /d "%~dp0"
where uv >nul 2>nul
if not errorlevel 1 (
    uv venv --clear --python 3.14 .venv && uv pip install -r requirements.txt
    goto check
)
set "PY="
where py >nul 2>nul && set "PY=py -3"
if not defined PY python -c "import sys" >nul 2>nul && set "PY=python"
if not defined PY (
    echo Python was not found. Install Python 3.12 or newer from https://www.python.org/downloads/
    echo and tick "Add python.exe to PATH", then run setup.bat again.
    if not defined FROM_START pause
    exit /b 1
)
%PY% -m venv --clear .venv && ".venv\Scripts\python.exe" -m pip install -r requirements.txt
:check
if errorlevel 1 (
    echo.
    echo Setup failed. The messages above say why.
    if not defined FROM_START pause
    exit /b 1
)
echo.
echo Setup finished. Double-click control.bat to start.
if not defined FROM_START pause
exit /b 0
