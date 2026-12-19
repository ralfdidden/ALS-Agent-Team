# Specification — Central Agent Network (`central/`)

## Purpose
The **Central Agent Network** orchestrates four standalone, domain-named biomedical research and presentation agents that gather live public evidence on ALS causes and documented ALS reversals, correlate both evidence streams, and publish a self-contained HTML overview.

## Inputs
- **Live public biomedical & web sources:** PubMed E-utilities, Europe PMC, ClinicalTrials.gov API v2, `alsreversals.com` (Duke ST.A.R. / R.O.A.R.), ALSUntangled, and general web search via `ddgs`.
- **Per-agent operational instructions:**
  - `central/agents/als_reversals/instructions.md`
  - `central/agents/correlation_analysis/instructions.md`
  - `central/agents/web_presentation/instructions.md`
- **CLI overrides:** Optional input/output path overrides supported by each agent's `main.py`.

## Outputs
All generated artifacts are written to `central/output/` (gitignored):
1. `central/output/als_causes.json` — Structured report of ranked probable ALS causes (`als_causes`).
2. `central/output/als_reversals.json` & `central/output/als_reversals.md` — Structured & human-readable ALS reversals and clinical trials report (`als_reversals`).
3. `central/output/correlation_analysis.json` & `central/output/correlation_analysis.md` — Top-10 plausibility-ranked correlations (`correlation_analysis`).
4. `central/output/als_overview.html` — Self-contained interactive HTML5 research overview (`web_presentation`), optionally published to `docs/index.html` via `--output docs/index.html`.

## Responsibilities / Tasks
1. **Stage 1 — Probable Causes (`central/agents/als_causes/`):** Retrieve and synthesize live web and literature evidence on suspected ALS causes and mechanisms.
2. **Stage 2 — ALS Reversals (`central/agents/als_reversals/`):** Retrieve live registry counts, clustered cohorts, individual case reports, and registered clinical trials for ALS reversals.
3. **Stage 3 — Correlation Analysis (`central/agents/correlation_analysis/`):** Cross-reference `als_causes.json` and `als_reversals.json` into a strictly source-backed Top-10 ranking.
4. **Stage 4 — Web Presentation (`central/agents/web_presentation/`):** Combine all three JSON reports, audit data gaps, and render a standalone offline-capable HTML5 overview.
5. **Pipeline execution:** Expose one-click sequential execution via `run_all.bat` (Windows) and `run_all.sh` (macOS/Linux/Chromebook).

## Interfaces / Dependencies
- **Agent specifications:**
  - [agents/als_causes/SPEC.md](agents/als_causes/SPEC.md)
  - [agents/als_reversals/SPEC.md](agents/als_reversals/SPEC.md)
  - [agents/correlation_analysis/SPEC.md](agents/correlation_analysis/SPEC.md)
  - [agents/web_presentation/SPEC.md](agents/web_presentation/SPEC.md)
- **Downstream consumers:**
  - `personal_agent/dialogue/knowledge_client.py` and `personal_agent/private_data/document_analyzer.py` read `central/output/*.json` in read-only mode.
  - Administrators and reviewing medical doctors inspect Markdown/HTML outputs.
- **Python packages (`requirements.txt`):** `ddgs`, `httpx`, `beautifulsoup4`, `pydantic`, `rich`.

## Guardrails / Privacy Rules
- **Public data only:** `central/` never ingests, stores, or processes private pALS medical files or personal identifiers.
- **Strict source provenance:** Downstream agents (`correlation_analysis`, `web_presentation`) must never introduce medical claims absent from upstream JSON artifacts.
- **HIPAA transparency:** Non-public individual patient dossiers in external reversal registries remain explicitly labeled `Not publicly specified`.
- **Scientific rigor:** All outputs preserve explicit caveats that correlation does not imply causation and that overlapping registry subcohorts must not be summed.
