#!/usr/bin/env bash
set -euo pipefail

export PYTHONUTF8=1
export PYTHONIOENCODING=utf-8

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$SCRIPT_DIR"

VENV_PYTHON="../.venv/bin/python"
if [ -x "$VENV_PYTHON" ]; then
    exec "$VENV_PYTHON" app/server.py "$@"
elif command -v python3 >/dev/null 2>&1; then
    exec python3 app/server.py "$@"
else
    echo "[ERROR] Neither '../.venv/bin/python' nor 'python3' was found. Please install Python 3." >&2
    exit 1
fi
