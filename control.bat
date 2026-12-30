@echo off
chcp 65001 >nul
cd /d "%~dp0"
if not exist ".venv\Lib\site-packages\mediapipe" (
    set "FROM_START=1"
    call "%~dp0setup.bat" || (pause & exit /b 1)
)
rem pythonw has no command window. Problems are shown in a message box instead.
start "" ".venv\Scripts\pythonw.exe" preview.py --control %*
