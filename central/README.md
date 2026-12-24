# Central Agent Network (`central/`)

This directory contains the **Central Agent Network** of the ALS-Agent-Team project (see [central/SPEC.md](SPEC.md) and [docs/ARCHITECTURE.md](../docs/ARCHITECTURE.md)).

## Agents (5-Stage Pipeline)
1. `central/agents/als_causes/` — Live web & PubMed retrieval for probable causes of ALS (`central/output/als_causes.json`). See [SPEC.md](agents/als_causes/SPEC.md).
2. `central/agents/als_reversals/` — Individual ALS reversals directory from `healingals.org/als-reversals/` with each person's documented approach for recovery (or explicit unknown marker) and Dr. Bedlack cross-reference (`central/output/als_reversals.json` & `.md`). See [SPEC.md](agents/als_reversals/SPEC.md).
3. `central/agents/promising_treatments/` — Live retrieval of Dr. Richard Bedlack's ST.A.R./R.O.A.R./ALSUntangled programs, promising treatments, cohorts, and ClinicalTrials.gov studies (`central/output/promising_treatments.json` & `.md`). See [SPEC.md](agents/promising_treatments/SPEC.md).
4. `central/agents/correlation_analysis/` — Strictly source-backed 3-source Top-10 correlation analysis across `als_causes`, `als_reversals`, and `promising_treatments` (`central/output/correlation_analysis.json` & `.md`). See [SPEC.md](agents/correlation_analysis/SPEC.md).
5. `central/agents/web_presentation/` — Builds the self-contained HTML5 overview (`central/output/als_overview.html` and optionally `docs/index.html`). See [SPEC.md](agents/web_presentation/SPEC.md).
- `central/output/` — Generated reports (excluded from Git via `.gitignore`).

## Running
From the repository root:

- **Windows:** `run_all.bat` (or `run_all.bat --no-pause`)
- **macOS / Linux / Chromebook:** `./run_all.sh`
