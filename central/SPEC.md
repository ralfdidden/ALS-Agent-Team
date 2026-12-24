# Specification — Central Agent Network (`central/`)

## Purpose
The **Central Agent Network** orchestrates five standalone, domain-named biomedical research and presentation agents that gather live public evidence on **ALS causes**, **documented individual ALS reversals (HealingALS.org)**, and **promising treatments & clinical trials (Dr. Bedlack / ST.A.R. / R.O.A.R. / ALSUntangled)**, correlate all three evidence streams, and publish a self-contained HTML overview.

## Inputs
- **Live public biomedical & web sources:** PubMed E-utilities, Europe PMC, ClinicalTrials.gov API v2, `healingals.org/als-reversals/` (WordPress REST API), `alsreversals.com` (Duke ST.A.R. / R.O.A.R.), ALSUntangled, and general web search via `ddgs`.
- **Per-agent operational instructions:**
  - `central/agents/als_reversals/instructions.md`
  - `central/agents/promising_treatments/instructions.md`
  - `central/agents/correlation_analysis/instructions.md`
  - `central/agents/web_presentation/instructions.md`
- **CLI overrides:** Optional input/output path overrides supported by each agent's `main.py`.

## Outputs
All generated artifacts are written to `central/output/` (gitignored):
1. `central/output/als_causes.json` — Structured report of ranked probable ALS causes (`als_causes`).
2. `central/output/als_reversals.json` & `central/output/als_reversals.md` — Individual ALS reversals directory from `healingals.org/als-reversals/` with each person's recovery approach (or explicit unknown marker) and Dr. Bedlack cross-reference (`als_reversals`).
3. `central/output/promising_treatments.json` & `central/output/promising_treatments.md` — Promising treatments, supplements, ST.A.R./R.O.A.R. cohorts, ALSUntangled reviews, and ClinicalTrials.gov studies (`promising_treatments`).
4. `central/output/correlation_analysis.json` & `central/output/correlation_analysis.md` — 3-source Top-10 plausibility-ranked correlations across causes, reversals, and promising treatments (`correlation_analysis`).
5. `central/output/als_overview.html` — Self-contained interactive HTML5 research overview (`web_presentation`), optionally published to `docs/index.html` via `--output docs/index.html`.

## Responsibilities / Tasks
1. **Stage 1 — Probable Causes (`central/agents/als_causes/`):** Retrieve and synthesize live web and literature evidence on suspected ALS causes and mechanisms.
2. **Stage 2 — ALS Reversals (`central/agents/als_reversals/`):** Fetch the complete individual directory from `healingals.org/als-reversals/`, extract each person's documented approach to recovery (with supplementary web lookup & Dr. Bedlack cross-reference), and explicitly flag unknowns.
3. **Stage 3 — Promising Treatments (`central/agents/promising_treatments/`):** Retrieve Dr. Bedlack's ST.A.R./R.O.A.R. program details, ALSUntangled reviews, PubMed literature, and ClinicalTrials.gov studies on promising treatments and medications.
4. **Stage 4 — Correlation Analysis (`central/agents/correlation_analysis/`):** Cross-reference all three upstream reports (`als_causes.json`, `als_reversals.json`, and `promising_treatments.json`) into a strictly source-backed Top-10 ranking.
5. **Stage 5 — Web Presentation (`central/agents/web_presentation/`):** Combine all four JSON reports, audit data gaps, and render a standalone offline-capable HTML5 overview.
6. **Pipeline execution:** Expose one-click sequential execution via `run_all.bat` (Windows) and `run_all.sh` (macOS/Linux/Chromebook), plus automated weekly publishing via `.github/workflows/weekly-update.yml`.

## Interfaces / Dependencies
- **Agent specifications:**
  - [agents/als_causes/SPEC.md](agents/als_causes/SPEC.md)
  - [agents/als_reversals/SPEC.md](agents/als_reversals/SPEC.md)
  - [agents/promising_treatments/SPEC.md](agents/promising_treatments/SPEC.md)
  - [agents/correlation_analysis/SPEC.md](agents/correlation_analysis/SPEC.md)
  - [agents/web_presentation/SPEC.md](agents/web_presentation/SPEC.md)
- **Downstream consumers:**
  - `personal_agent/dialogue/knowledge_client.py` and `personal_agent/private_data/document_analyzer.py` read `central/output/*.json` in read-only mode.
  - Administrators and reviewing medical doctors inspect Markdown/HTML outputs.
- **Python packages (`requirements.txt`):** `ddgs`, `httpx`, `beautifulsoup4`, `pydantic`, `rich`.

## Guardrails / Privacy Rules
- **Public data only:** `central/` never ingests, stores, or processes private pALS medical files or personal identifiers.
- **Strict source provenance:** Downstream agents (`correlation_analysis`, `web_presentation`) must never introduce medical claims absent from upstream JSON artifacts.
- **Explicit honesty about unknowns & privacy:** HealingALS profiles lacking approach details are labeled `Unknown — not found on public web sources`; non-public Duke/ST.A.R. patient dossiers remain labeled `Not publicly specified`.
- **Scientific rigor:** All outputs preserve explicit caveats that correlation does not imply causation and that overlapping registry subcohorts or HealingALS vs. Duke ST.A.R. counts must never be summed.
