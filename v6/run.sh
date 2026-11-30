#!/usr/bin/env bash
# bash run.sh          desktop window
# bash run.sh --web    browser: http://localhost:8550
cd "$(dirname "$0")"
exec .venv/bin/python app/main.py "$@"
