@echo off
rem StudyMate in the browser: http://localhost:8550 (phones and iPads on the same Wi-Fi: http://<this PC's IP>:8550)
cd /d "%~dp0"
".venv\Scripts\python.exe" app\main.py --web
pause
