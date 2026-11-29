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
echo " ALS-Agent-Team (Central) - Running UC1, UC2, UC3 + Web"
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

run_step "1/4 UC1 (uc1_als_causes)" "$VENV_PYTHON" central/agents/uc1_als_causes/main.py --output central/output/uc1_als_causes.json
run_step "2/4 UC2 (uc2_als_reversals)" "$VENV_PYTHON" central/agents/uc2_als_reversals/main.py
run_step "3/4 UC3 (uc3_correlation_analysis)" "$VENV_PYTHON" central/agents/uc3_correlation_analysis/main.py
run_step "4/4 Presentation (web_presentation)" "$VENV_PYTHON" central/agents/web_presentation/main.py

echo ""
echo "============================================================"
echo " All steps completed without errors! Updated central outputs:"
echo "   - central/output/uc1_als_causes.json"
echo "   - central/output/uc2_als_reversals.json"
echo "   - central/output/uc2_als_reversals.md"
echo "   - central/output/uc3_correlation_analysis.json"
echo "   - central/output/uc3_correlation_analysis.md"
echo "   - central/output/als_overview.html"
echo "============================================================"
