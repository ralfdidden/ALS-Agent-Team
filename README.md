# ALS-Agent-Team

A modular **ALS (Amyotrophic Lateral Sclerosis)** research and personal assistance workspace split cleanly into two independent subprojects:

1. **`central/`** — The **Central Agent Network** (UC1–UC3 research agents + HTML overview generator).
2. **`personal_agent/`** — The **Personal pALS Environment** (local privacy-first ALS Q&A web assistant that connects to central knowledge via a privacy-minimized hook).

## Project Structure

```text
ALS-Agent-Team/
├── central/                            # Block 2: Central Agent Network
│   ├── README.md
│   ├── agents/
│   │   ├── uc1_als_causes/             # UC1: Retrieve ALS Internet Information (Probable Causes)
│   │   ├── uc2_als_reversals/          # UC2: Retrieve ALS Reversal Internet Information
│   │   ├── uc3_correlation_analysis/   # UC3: Correlate ALS & Reversal Sources (Top-10 ranking)
│   │   └── web_presentation/           # Presentation layer: self-contained HTML overview (UC1–UC3)
│   └── output/                         # Generated JSON, Markdown, and HTML reports (gitignored)
├── personal_agent/                     # Personal pALS Environment (standalone subproject)
│   ├── README.md                       # Setup & usage instructions
│   ├── ARCHITECTURE.md                 # Top-level Mermaid Use Case Diagram (UC1–UC3)
│   ├── run_personal_agent.bat          # Windows launcher for the local ALS Q&A web UI
│   ├── app/
│   │   ├── knowledge_client.py         # Privacy sanitizer + Central Knowledge hook / stub
│   │   ├── server.py                   # Zero-dependency local HTTP server (Python stdlib)
│   │   └── static/index.html           # Lightweight ALS Q&A web interface
│   └── data/                           # Local personal data directory (gitignored)
├── docs/
│   ├── ARCHITECTURE.md                 # Central Agent Network UML use-case architecture (Mermaid)
│   └── index.html                      # Published self-contained HTML overview
├── requirements.txt
├── run_all.bat                         # Windows one-click runner for central/ (UC1–UC3 + Web)
├── run_all.sh                          # Linux/macOS/Chromebook runner for central/ (UC1–UC3 + Web)
└── .venv/
```

## Installation

The shared `.venv` virtual environment holds all packages needed by `central/`. Both `run_all.bat` and `run_all.sh` automatically create `.venv` and install `requirements.txt` if missing. (`personal_agent/` uses only the Python standard library.)

**Windows (PowerShell / Command Prompt):**
```powershell
python -m venv .venv
.venv\Scripts\pip.exe install -r requirements.txt
```

**macOS / Linux / Chromebook:**
```bash
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
```

## 1. Running the Central Agent Network (`central/`)

**Windows:**
```cmd
run_all.bat
```
Pass `--no-pause` when running non-interactively from a terminal (`run_all.bat --no-pause`).

**macOS / Linux / Chromebook:**
```bash
./run_all.sh
```

### Individual Central Agents
- **UC1 — Probable Causes:** `.venv/bin/python central/agents/uc1_als_causes/main.py` → `central/output/uc1_als_causes.json`
- **UC2 — ALS Reversals:** `.venv/bin/python central/agents/uc2_als_reversals/main.py` → `central/output/uc2_als_reversals.json` & `.md`
- **UC3 — Correlation Analysis:** `.venv/bin/python central/agents/uc3_correlation_analysis/main.py` → `central/output/uc3_correlation_analysis.json` & `.md`
- **Web Presentation:** `.venv/bin/python central/agents/web_presentation/main.py` → `central/output/als_overview.html` (pass `--output docs/index.html` to update the published snapshot)

## 2. Running the Personal pALS Q&A Assistant (`personal_agent/`)

Start the lightweight local web interface (no extra packages needed):

**Windows:**
```cmd
personal_agent\run_personal_agent.bat
```
or:
```powershell
.venv\Scripts\python.exe personal_agent\app\server.py
```

**macOS / Linux / Chromebook:**
```bash
python3 personal_agent/app/server.py
```

Then open **http://127.0.0.1:8080** in your browser. See [personal_agent/README.md](personal_agent/README.md) and [personal_agent/ARCHITECTURE.md](personal_agent/ARCHITECTURE.md) for details.
