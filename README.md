# ALS-Agent-Team

A collection of standalone Python research agents for **ALS (Amyotrophic Lateral Sclerosis)** research, organized side by side in the `agents/` directory.

## Project Structure

```text
ALS-Agent-Team/
├── agents/
│   ├── als_causes/           # Agent 1: Top 5 most suspected potential causes of ALS
│   │   ├── main.py
│   │   ├── agent.py
│   │   ├── tools.py
│   │   ├── synthesizer.py
│   │   ├── models.py
│   │   └── renderer.py
│   ├── bedlack_reversals/    # Agent 2: Documented ALS reversals (Dr. Richard Bedlack)
│   │   ├── instructions.md   # System instructions and preferred sources
│   │   ├── main.py
│   │   ├── config.py
│   │   ├── agent.py
│   │   ├── tools.py
│   │   ├── extractor.py
│   │   ├── models.py
│   │   └── exporter.py
│   └── web_presentation/     # Agent 3: Self-contained HTML overview generator
│       ├── instructions.md   # Presentation rules and input/output paths
│       ├── main.py
│       ├── config.py
│       ├── agent.py
│       ├── models.py
│       └── renderer.py
├── output/                   # Generated JSON, Markdown, and HTML reports
├── requirements.txt
├── run_all.bat               # Windows one-click runner for all three agents
└── .venv/
```

## Installation

The shared `.venv` virtual environment holds all required packages. To set it up from scratch:

**Windows (PowerShell / Command Prompt):**
```powershell
python -m venv .venv
.venv\Scripts\pip.exe install -r requirements.txt
```

**macOS / Linux:**
```bash
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
```

## Running the Agents

### Quick Run on Windows
Double-click `run_all.bat` or run it from the terminal to automatically verify `.venv` and run all three agents in sequence:

```cmd
run_all.bat
```

Pass `--no-pause` when running non-interactively from a terminal:

```cmd
run_all.bat --no-pause
```

### 1. ALS Causes Agent (`agents/als_causes/`)
Searches the live web and PubMed for the **5 most suspected potential causes of ALS** and displays a structured report in the terminal (and optionally exports JSON).

```bash
# Structured terminal view
.venv/bin/python agents/als_causes/main.py

# Full report as JSON or saved to file
.venv/bin/python agents/als_causes/main.py --json
.venv/bin/python agents/als_causes/main.py --output output/als_report.json
```

### 2. Bedlack ALS Reversals Agent (`agents/bedlack_reversals/`)
Reads its system instructions and preferred sources from `agents/bedlack_reversals/instructions.md`, searches live for documented **ALS reversals investigated by Dr. Richard Bedlack** (Duke ALS Clinic, ST.A.R., R.O.A.R., ALSUntangled, PubMed, ClinicalTrials.gov) without fabricating data, and writes both JSON and Markdown outputs.

```bash
.venv/bin/python agents/bedlack_reversals/main.py
```

Output files:
- `output/bedlack_reversals.json` (for downstream agents)
- `output/bedlack_reversals.md` (for human reading)

### 3. Web Presentation Agent (`agents/web_presentation/`)
Reads `output/als_report.json` and `output/bedlack_reversals.json` according to `agents/web_presentation/instructions.md` and builds a self-contained, interactive HTML overview page with source provenance and explicit data-gap notices.

```bash
.venv/bin/python agents/web_presentation/main.py
```

Output file:
- `output/als_overview.html`
