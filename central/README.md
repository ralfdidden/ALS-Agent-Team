# Central Agent Network (`central/`)

This directory contains the **Central Agent Network** of the ALS-Agent-Team project (see [central/SPEC.md](SPEC.md) and [docs/ARCHITECTURE.md](../docs/ARCHITECTURE.md)).

## Weekly Pipeline Agents (6 Stages)
1. `central/agents/als_causes/` — Live web & PubMed retrieval for probable causes of ALS (`central/output/als_causes.json`). See [SPEC.md](agents/als_causes/SPEC.md).
2. `central/agents/als_reversals/` — Individual ALS reversals directory from `healingals.org/als-reversals/` with each person's documented recovery approach (or explicit unknown marker) and Dr. Bedlack cross-reference (`central/output/als_reversals.json` & `.md`). See [SPEC.md](agents/als_reversals/SPEC.md).
3. `central/agents/promising_treatments/` — Live retrieval of Dr. Richard Bedlack's ST.A.R./R.O.A.R./ALSUntangled programs, promising treatments, cohorts, and ClinicalTrials.gov studies (`central/output/promising_treatments.json` & `.md`). See [SPEC.md](agents/promising_treatments/SPEC.md).
4. `central/agents/correlation_analysis/` — Strictly source-backed 3-source Top-10 correlation analysis across `als_causes`, `als_reversals`, and `promising_treatments` (`central/output/correlation_analysis.json` & `.md`). See [SPEC.md](agents/correlation_analysis/SPEC.md).
5. `central/agents/practical_suggestions/` — Translates all four upstream reports into 5 cautious, plain-language practical pointers ranked by HealingALS frequency first, then clinical strength (`central/output/practical_suggestions.json` & `.md`). See [SPEC.md](agents/practical_suggestions/SPEC.md).
6. `central/agents/web_presentation/` — Builds the multi-page HTML5 site (`central/output/als_overview.html` + 6 subpages, or `docs/index.html` + 6 subpages). See [SPEC.md](agents/web_presentation/SPEC.md).

## Independent Daily Agent
- `central/agents/latest_als_news/` — Daily 1-minute live surf of the latest 20–25 ALS postings, trials, research, and community updates from the past 30 days (`central/output/latest_als_news.json`, `.md`, and `news.html` / `docs/news.html`). See [SPEC.md](agents/latest_als_news/SPEC.md).

## Running
From the repository root:

- **Windows:** `run_all.bat` (or `run_all.bat --no-pause`)
- **macOS / Linux / Chromebook:** `./run_all.sh`
- **Daily News only:** `.venv/bin/python central/agents/latest_als_news/main.py`
