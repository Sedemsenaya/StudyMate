#!/usr/bin/env bash
# ===== StudyMate v7 on your own PC, for testing (no Google, no Docker) =====
#     bash deploy/run_local.sh          then open http://localhost:8550
# Test mode: a "Continue (test mode)" button instead of Google. Each browser is its own account.
# Test accounts see the Stats page because ADMIN_EMAILS=dev.
cd "$(dirname "$0")/.."
export AUTH_MODE=dev ADMIN_EMAILS=dev STUDYMATE_HOME="${STUDYMATE_HOME:-$HOME/StudyMate-web}"
PY=python3; [ -x .venv/bin/python ] && PY=.venv/bin/python
exec $PY app/main.py
