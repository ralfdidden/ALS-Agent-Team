# Central Agent Network (`central/`)

This directory contains the **Central Agent Network** of the ALS-Agent-Team project (see [central/SPEC.md](SPEC.md) and [docs/ARCHITECTURE.md](../docs/ARCHITECTURE.md)).

## Agents
- `central/agents/als_causes/` — Live web & PubMed retrieval for probable causes of ALS (`central/output/als_causes.json`). See [SPEC.md](agents/als_causes/SPEC.md).
- `central/agents/als_reversals/` — Live retrieval of documented ALS reversals, case reports, cohorts, and clinical trials (`central/output/als_reversals.json` & `.md`). See [SPEC.md](agents/als_reversals/SPEC.md).
- `central/agents/correlation_analysis/` — Strictly source-backed Top-10 correlation analysis between `als_causes` and `als_reversals` (`central/output/correlation_analysis.json` & `.md`). See [SPEC.md](agents/correlation_analysis/SPEC.md).
- `central/agents/web_presentation/` — Builds the self-contained HTML5 overview (`central/output/als_overview.html` and optionally `docs/index.html`). See [SPEC.md](agents/web_presentation/SPEC.md).
- `central/output/` — Generated reports (excluded from Git via `.gitignore`).

## Running
From the repository root:

- **Windows:** `run_all.bat` (or `run_all.bat --no-pause`)
- **macOS / Linux / Chromebook:** `./run_all.sh`
