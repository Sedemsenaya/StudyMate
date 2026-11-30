@echo off
rem ===== StudyMate v6 setup for Windows. Double-click once. =====
rem Needs: Python 3.12 (python.org, tick "Add to PATH").  Optional: Git and Node.js (more icons).
cd /d "%~dp0"

echo [1/5] Making the Python environment (.venv)...
py -3.12 -m venv .venv 2>nul || python -m venv .venv
if not exist .venv\Scripts\python.exe (echo Python not found. Install Python 3.12 from python.org & pause & exit /b 1)
set PY=.venv\Scripts\python.exe

echo [2/5] Installing the packages (a few minutes)...
%PY% -m pip install --upgrade pip
%PY% -m pip install -r requirements.txt || (echo Package install failed. & pause & exit /b 1)

echo [3/5] Installing Chromium (draws the scenes)...
%PY% -m playwright install chromium

echo [4/5] Downloading icon libraries (optional)...
where git >nul 2>nul
if %errorlevel%==0 (
  if not exist engine\assets\excalidraw-libraries git clone --depth 1 https://github.com/excalidraw/excalidraw-libraries engine\assets\excalidraw-libraries
  if not exist engine\assets\bioicons git clone --depth 1 https://github.com/duerrsimon/bioicons engine\assets\bioicons
) else ( echo    Git not installed: skipped. )
where npm >nul 2>nul
if %errorlevel%==0 ( pushd engine\assets && call npm install --no-audit --no-fund & popd ) else ( echo    Node.js not installed: skipped. )

echo [5/5] Adding a StudyMate shortcut to your Desktop...
powershell -NoProfile -Command "$s=(New-Object -ComObject WScript.Shell).CreateShortcut([Environment]::GetFolderPath('Desktop')+'\StudyMate.lnk'); $s.TargetPath='%~dp0run_desktop.bat'; $s.WorkingDirectory='%~dp0'; $s.WindowStyle=7; $s.Save()"

echo.
echo Done. Open StudyMate from the Desktop shortcut (or run_desktop.bat).
echo For the AI on this PC: install Ollama from ollama.com, then run:
echo     ollama pull qwen3:8b
echo     ollama pull qwen2.5vl:7b
pause
