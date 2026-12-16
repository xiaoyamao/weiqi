@echo off
cd /d "%~dp0"
py -3 -m pip install Pillow websocket-client
if errorlevel 1 goto end
py -3 emulator_publish.py %*
:end
pause
