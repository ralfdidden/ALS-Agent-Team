#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$SCRIPT_DIR"

VENV_PYTHON=".venv/bin/python"
VENV_PIP=".venv/bin/pip"

run_step() {
    local step_name="$1"
    shift
    echo ""
    echo ">>> [$step_name] Started..."
    local rc=0
    if "$@"; then
        echo ">>> [$step_name] Completed."
    else
        rc=$?
        echo "[ERROR] Step '$step_name' failed (exit code $rc). Aborting pipeline." >&2
        exit "$rc"
    fi
}

echo "============================================================"
echo " ALS-Agent-Team - Running full 4-agent pipeline"
echo "============================================================"

if [ ! -x "$VENV_PYTHON" ]; then
    echo ""
    echo "[INFO] Virtual environment not found at $VENV_PYTHON. Creating it now..."
    if ! command -v python3 >/dev/null 2>&1; then
        echo "[ERROR] 'python3' was not found on this system. Please install Python 3 and try again." >&2
        exit 1
    fi
    if [ ! -f "requirements.txt" ]; then
        echo "[ERROR] 'requirements.txt' is missing in $SCRIPT_DIR; cannot install packages." >&2
        exit 1
    fi
    run_step "0/4 Creating virtual environment" python3 -m venv .venv
    run_step "0/4 Installing packages (requirements.txt)" "$VENV_PIP" install -r requirements.txt
fi

run_step "1/4 Agent 1 (als_causes)" "$VENV_PYTHON" agents/als_causes/main.py --output output/als_report.json
run_step "2/4 Agent 2 (bedlack_reversals)" "$VENV_PYTHON" agents/bedlack_reversals/main.py
run_step "3/4 Agent 3 (correlation_analysis)" "$VENV_PYTHON" agents/correlation_analysis/main.py
run_step "4/4 Agent 4 (web_presentation)" "$VENV_PYTHON" agents/web_presentation/main.py

echo ""
echo "============================================================"
echo " All steps completed without errors! Updated output files:"
echo "   - output/als_report.json"
echo "   - output/bedlack_reversals.json"
echo "   - output/bedlack_reversals.md"
echo "   - output/correlation_recovery.json"
echo "   - output/correlation_recovery.md"
echo "   - output/als_overview.html"
echo "============================================================"
