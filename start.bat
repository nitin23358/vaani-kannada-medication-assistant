@echo off
rem Double-click to start the app at http://127.0.0.1:8000
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0start.ps1" %*
pause
