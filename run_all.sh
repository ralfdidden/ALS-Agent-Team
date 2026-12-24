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
echo " ALS-Agent-Team (Central) - Running 5-Agent Pipeline"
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
    run_step "0/5 Creating virtual environment" python3 -m venv .venv
    run_step "0/5 Installing packages (requirements.txt)" "$VENV_PIP" install -r requirements.txt
fi

run_step "1/6 ALS Causes (als_causes)" "$VENV_PYTHON" central/agents/als_causes/main.py --output central/output/als_causes.json
run_step "2/6 ALS Reversals — HealingALS (als_reversals)" "$VENV_PYTHON" central/agents/als_reversals/main.py
run_step "3/6 Promising Treatments — Dr. Bedlack (promising_treatments)" "$VENV_PYTHON" central/agents/promising_treatments/main.py
run_step "4/6 Correlation Analysis — 3-Source (correlation_analysis)" "$VENV_PYTHON" central/agents/correlation_analysis/main.py
run_step "5/6 Practical Suggestions (practical_suggestions)" "$VENV_PYTHON" central/agents/practical_suggestions/main.py
run_step "6/6 Web Presentation (web_presentation)" "$VENV_PYTHON" central/agents/web_presentation/main.py

echo ""
echo "============================================================"
echo " All 6 steps completed without errors! Updated central outputs:"
echo "   - central/output/als_causes.json"
echo "   - central/output/als_reversals.json & .md"
echo "   - central/output/promising_treatments.json & .md"
echo "   - central/output/correlation_analysis.json & .md"
echo "   - central/output/practical_suggestions.json & .md"
echo "   - central/output/als_overview.html (+ 5 subpages)"
echo "============================================================"
