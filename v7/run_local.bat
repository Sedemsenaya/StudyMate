@echo off
rem StudyMate v7 on this PC, for testing: http://localhost:8550
rem Test mode: a "Continue (test mode)" button instead of Google; test accounts see the Stats page.
rem First time only:  python -m venv .venv  &&  .venv\Scripts\python -m pip install -r requirements.txt
rem                   .venv\Scripts\python -m playwright install chromium
cd /d "%~dp0"
set AUTH_MODE=dev
set ADMIN_EMAILS=dev
if "%STUDYMATE_HOME%"=="" set STUDYMATE_HOME=%USERPROFILE%\StudyMate-web
".venv\Scripts\python.exe" app\main.py
pause
