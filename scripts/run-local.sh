#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
python_bin="${BLANKET_PYTHON:-python3.11}"
if [[ ! -x .blanket-run/venv/bin/python ]]; then
  "$python_bin" -m venv .blanket-run/venv
fi
if ! .blanket-run/venv/bin/python -c 'import PIL' 2>/dev/null; then
  .blanket-run/venv/bin/pip install -r backend/requirements.txt
fi
if [[ ! -d frontend/node_modules ]]; then
  npm --prefix frontend ci
fi
PYTHONPATH=backend .blanket-run/venv/bin/python -m blanket_run.local &
api_pid=$!
npm --prefix frontend run dev -- --host 127.0.0.1 --strictPort &
ui_pid=$!
trap 'kill "$api_pid" "$ui_pid" 2>/dev/null || true' EXIT
wait "$ui_pid"
