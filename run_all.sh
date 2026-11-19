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
    echo ">>> [$step_name] Gestart..."
    local rc=0
    if "$@"; then
        echo ">>> [$step_name] Afgerond."
    else
        rc=$?
        echo "[FOUT] Stap '$step_name' is mislukt (exitcode $rc). Script wordt afgebroken." >&2
        exit "$rc"
    fi
}

echo "============================================================"
echo " ALS-Agent-Team - Volledige pijplijn wordt uitgevoerd"
echo "============================================================"

if [ ! -x "$VENV_PYTHON" ]; then
    echo ""
    echo "[INFO] Virtuele omgeving niet gevonden op $VENV_PYTHON. Wordt aangemaakt..."
    if ! command -v python3 >/dev/null 2>&1; then
        echo "[FOUT] 'python3' is niet gevonden op dit systeem. Installeer Python 3 en probeer opnieuw." >&2
        exit 1
    fi
    if [ ! -f "requirements.txt" ]; then
        echo "[FOUT] 'requirements.txt' ontbreekt in $SCRIPT_DIR; kan pakketten niet installeren." >&2
        exit 1
    fi
    run_step "0/4 Virtuele omgeving aanmaken" python3 -m venv .venv
    run_step "0/4 Pakketten installeren (requirements.txt)" "$VENV_PIP" install -r requirements.txt
fi

run_step "1/4 Agent 1 (als_causes)" "$VENV_PYTHON" agents/als_causes/main.py --output output/als_report.json
run_step "2/4 Agent 2 (bedlack_reversals)" "$VENV_PYTHON" agents/bedlack_reversals/main.py
run_step "3/4 Agent 3 (correlatie_analyse)" "$VENV_PYTHON" agents/correlatie_analyse/main.py
run_step "4/4 Agent 4 (web_presentatie)" "$VENV_PYTHON" agents/web_presentatie/main.py

echo ""
echo "============================================================"
echo " Alle stappen foutloos afgerond! Bijgewerkte bestanden:"
echo "   - output/als_report.json"
echo "   - output/bedlack_reversals.json"
echo "   - output/bedlack_reversals.md"
echo "   - output/correlatie_herstel.json"
echo "   - output/correlatie_herstel.md"
echo "   - output/als_overzicht.html"
echo "============================================================"
