#!/usr/bin/env bash
# ===== StudyMate v6 setup for macOS / Linux. Run once:  bash setup.sh =====
set -e
cd "$(dirname "$0")"
PYTHON=$(command -v python3.12 || command -v python3)
echo "[1/4] Python environment with $PYTHON"
$PYTHON -m venv .venv
.venv/bin/python -m pip install --upgrade pip
echo "[2/4] Packages"
.venv/bin/python -m pip install -r requirements.txt
echo "[3/4] Chromium"
.venv/bin/python -m playwright install chromium
echo "[4/4] Icon libraries (optional)"
if command -v git >/dev/null; then
  [ -d engine/assets/excalidraw-libraries ] || git clone --depth 1 https://github.com/excalidraw/excalidraw-libraries engine/assets/excalidraw-libraries
  [ -d engine/assets/bioicons ] || git clone --depth 1 https://github.com/duerrsimon/bioicons engine/assets/bioicons
fi
if command -v npm >/dev/null; then (cd engine/assets && npm install --no-audit --no-fund); fi
echo "Done. Start it with:  bash run.sh   (desktop)   or   bash run.sh --web   (browser)"
