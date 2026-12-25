# Specification — Central Agent Network (`central/`)

## Purpose
The **Central Agent Network** orchestrates a **6-stage weekly research & publishing pipeline** plus **1 independent daily news monitoring agent** that gather live public evidence on **ALS causes**, **documented individual ALS reversals (HealingALS.org)**, **promising treatments & clinical trials (Dr. Bedlack / ST.A.R. / R.O.A.R. / ALSUntangled)**, and **daily ALS news/trials/community postings**, synthesize them into 3-source correlations and 5 plain-language practical pointers, and publish an 8-page static GitHub Pages website.

## Inputs
- **Live public biomedical & web sources:** PubMed E-utilities, Europe PMC, ClinicalTrials.gov API v2, `healingals.org/als-reversals/` (WordPress REST API), `alsreversals.com` (Duke ST.A.R. / R.O.A.R.), ALSUntangled, ALS RSS feeds, and web/news search via `ddgs`.
- **Per-agent operational instructions:**
  - `central/agents/als_reversals/instructions.md`
  - `central/agents/promising_treatments/instructions.md`
  - `central/agents/correlation_analysis/instructions.md`
  - `central/agents/practical_suggestions/instructions.md`
  - `central/agents/web_presentation/instructions.md`
  - `central/agents/latest_als_news/instructions.md`
- **CLI overrides:** Optional input/output path overrides supported by each agent's `main.py`.

## Outputs
All generated artifacts are written to `central/output/` (gitignored), with published web pages written to `docs/`:
1. `central/output/als_causes.json` — Ranked probable ALS causes (`als_causes`).
2. `central/output/als_reversals.json` & `.md` — Individual ALS reversals directory from `healingals.org/als-reversals/` with each person's recovery approach (or explicit unknown marker) and Dr. Bedlack cross-reference (`als_reversals`).
3. `central/output/promising_treatments.json` & `.md` — Promising treatments, supplements, ST.A.R./R.O.A.R. cohorts, ALSUntangled reviews, and ClinicalTrials.gov studies (`promising_treatments`).
4. `central/output/correlation_analysis.json` & `.md` — 3-source Top-10 plausibility-ranked correlations across causes, reversals, and promising treatments (`correlation_analysis`).
5. `central/output/practical_suggestions.json` & `.md` — 5 plain-language, cautiously framed practical pointers ranked by HealingALS frequency first, then clinical strength (`practical_suggestions`).
6. `central/output/als_overview.html` (+ `pointers.html`, `causes.html`, `reversals.html`, `treatments.html`, `correlations.html`, `transparency.html`, or published to `docs/` via `--output docs/index.html`) — Multi-page static HTML5 site (`web_presentation`).
7. `central/output/latest_als_news.json`, `.md` & `news.html` (or `docs/news.html` via `--html-output docs/news.html`) — Independent daily 1-minute live surf of the latest 20–25 ALS postings from the past 30 days (`latest_als_news`).

## Responsibilities / Tasks
1. **Stage 1 — Probable Causes (`central/agents/als_causes/`):** Retrieve and synthesize live web and literature evidence on suspected ALS causes and mechanisms.
2. **Stage 2 — ALS Reversals (`central/agents/als_reversals/`):** Fetch the complete individual directory from `healingals.org/als-reversals/`, extract each person's documented recovery approach (with supplementary web lookup & Dr. Bedlack cross-reference), and explicitly flag unknowns.
3. **Stage 3 — Promising Treatments (`central/agents/promising_treatments/`):** Retrieve Dr. Bedlack's ST.A.R./R.O.A.R. program details, ALSUntangled reviews, PubMed literature, and ClinicalTrials.gov studies.
4. **Stage 4 — Correlation Analysis (`central/agents/correlation_analysis/`):** Cross-reference all three upstream reports (`als_causes.json`, `als_reversals.json`, `promising_treatments.json`) into a strictly source-backed Top-10 ranking.
5. **Stage 5 — Practical Suggestions (`central/agents/practical_suggestions/`):** Translate all four upstream reports into 5 cautious, plain-language practical pointers ranked by HealingALS frequency first, then clinical strength.
6. **Stage 6 — Web Presentation (`central/agents/web_presentation/`):** Combine all five JSON reports into an ultra-clean 6-tile layman home page (`index.html`) + 6 dedicated subpages (`pointers.html`, `causes.html`, `reversals.html`, `treatments.html`, `correlations.html`, `transparency.html`).
7. **Independent Daily Monitor (`central/agents/latest_als_news/`):** Run daily (up to 60s live surf) to refresh `docs/news.html` with 20–25 recent postings from the past 30 days, explicitly labeled `Curated` vs. `Community / Uncurated`, without touching `docs/index.html`.
8. **Automation:** One-click local execution via `run_all.bat` / `run_all.sh`, weekly GitHub Pages publishing via `.github/workflows/weekly-update.yml`, and daily news publishing via `.github/workflows/daily-news.yml`.

## Interfaces / Dependencies
- **Agent specifications:**
  - [agents/als_causes/SPEC.md](agents/als_causes/SPEC.md)
  - [agents/als_reversals/SPEC.md](agents/als_reversals/SPEC.md)
  - [agents/promising_treatments/SPEC.md](agents/promising_treatments/SPEC.md)
  - [agents/correlation_analysis/SPEC.md](agents/correlation_analysis/SPEC.md)
  - [agents/practical_suggestions/SPEC.md](agents/practical_suggestions/SPEC.md)
  - [agents/web_presentation/SPEC.md](agents/web_presentation/SPEC.md)
  - [agents/latest_als_news/SPEC.md](agents/latest_als_news/SPEC.md)
- **Downstream consumers:**
  - `personal_agent/dialogue/knowledge_client.py` and `personal_agent/private_data/document_analyzer.py` read `central/output/*.json` in read-only mode.
  - Public readers, administrators, and medical reviewers browse the multi-page GitHub Pages site (`docs/*.html`).
- **Python packages (`requirements.txt`):** `ddgs`, `httpx`, `beautifulsoup4`, `pydantic`, `rich`.

## Guardrails / Privacy Rules
- **Public data only:** `central/` never ingests, stores, or processes private pALS medical files or personal identifiers.
- **Strict source provenance:** Downstream agents (`correlation_analysis`, `practical_suggestions`, `web_presentation`) never introduce medical claims absent from upstream JSON artifacts.
- **Explicit honesty about unknowns, curation & privacy:** HealingALS profiles lacking approach details are labeled `Unknown — not found on public web sources`; non-public Duke/ST.A.R. dossiers remain `Not publicly specified`; daily news items are explicitly labeled `Curated` vs. `Community / Uncurated`.
- **Cookie-free analytics:** Published pages include privacy-friendly GoatCounter analytics (`als-agent-team.goatcounter.com`) without cookies.
- **Scientific rigor:** All outputs preserve explicit caveats that correlation does not imply causation and that overlapping registry subcohorts or HealingALS vs. Duke ST.A.R. counts must never be summed.
