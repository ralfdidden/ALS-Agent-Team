# Central Agent Network (`central/`)

This directory contains **Block 2: Central Agent Network** of the ALS-Agent-Team project (see [docs/ARCHITECTURE.md](../docs/ARCHITECTURE.md)).

## Components
- `central/agents/uc1_als_causes/` — **UC1**: Live web & PubMed retrieval for probable causes of ALS (`central/output/uc1_als_causes.json`).
- `central/agents/uc2_als_reversals/` — **UC2**: Live retrieval of documented ALS reversals, case reports, cohorts, and clinical trials (`central/output/uc2_als_reversals.json` & `.md`).
- `central/agents/uc3_correlation_analysis/` — **UC3**: Strictly source-backed Top-10 correlation analysis between UC1 and UC2 (`central/output/uc3_correlation_analysis.json` & `.md`).
- `central/agents/web_presentation/` — **Presentation layer**: Builds the self-contained HTML overview (`central/output/als_overview.html` and optionally `docs/index.html`).
- `central/output/` — Generated reports (excluded from Git via `.gitignore`).

## Running
From the repository root:

- **Windows:** `run_all.bat` (or `run_all.bat --no-pause`)
- **macOS / Linux / Chromebook:** `./run_all.sh`
