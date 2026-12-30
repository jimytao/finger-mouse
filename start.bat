@echo off
chcp 65001 >nul
cd /d "%~dp0"
if not exist ".venv\Lib\site-packages\mediapipe" (
    set "FROM_START=1"
    call "%~dp0setup.bat" || (pause & exit /b 1)
)
".venv\Scripts\python.exe" preview.py %*
if errorlevel 1 pause
