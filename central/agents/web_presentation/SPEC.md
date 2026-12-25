# Specification — Web Presentation Agent (`central/agents/web_presentation/`)

## Purpose
Combines the structured JSON outputs of **five upstream Central Agent Network agents** — **ALS Causes**, **ALS Reversals** (HealingALS individual directory), **Promising Treatments & Medications** (Dr. Bedlack / ST.A.R. / R.O.A.R. / ALSUntangled / ClinicalTrials.gov), **Correlation Analysis** (3-source Top-10 ranking), and **Practical Suggestions** (5 plain-language pointers) — into a clean, multi-page static HTML5 website for lay readers, medical reviewers, and GitHub Pages publication.

## Inputs
- **Runtime configuration (`instructions.md` parsed by `config.py`):**
  - `## Page Configuration` (`title`, `subtitle`, `language`).
  - `## Input and Output Paths` (`causes_json`, `reversals_json`, `treatments_json`, `correlations_json`, `suggestions_json`, `output_html`).
  - `## Strict Editorial Rules`.
- **Upstream JSON artifacts (gracefully handles partial availability; fails only if all five are missing):**
  - `central/output/als_causes.json`
  - `central/output/als_reversals.json`
  - `central/output/promising_treatments.json`
  - `central/output/correlation_analysis.json`
  - `central/output/practical_suggestions.json`
- **CLI overrides (`main.py`):** `--instructions`, `--causes-json`, `--reversals-json`, `--treatments-json`, `--correlations-json`, `--suggestions-json`, `--output`, `--quiet`.

## Outputs
- **Multi-page HTML5 static site** written into the target directory (`central/output/` by default with `als_overview.html` as entry page, or `docs/` via `--output docs/index.html` for GitHub Pages), sharing a unified top navigation bar (including a link to the daily `news.html`) and cookie-free GoatCounter analytics:
  1. `index.html` (or `als_overview.html`) — **Ultra-clean Layman Overview** with 6 clickable KPI tiles (*Practical Pointers*, *Possible Causes*, *Recovery Stories*, *Researched Treatments*, *Research Connections*, *Latest ALS News*) and a compact disclaimer/transparency bar.
  2. `pointers.html` — **5 Practical Pointers Worth Exploring** in plain English with supporting external source links, caution notes, and internal links to deeper pages.
  3. `causes.html` — **ALS Causes** filterable table & detail cards.
  4. `reversals.html` — **ALS Reversals (HealingALS Directory)** searchable, filterable table of all listed individuals (each name & button linking directly to their HealingALS profile page) with category, diagnosis, documented recovery approach (or amber-highlighted `Unknown — not found on public web sources`), approach themes, and Dr. Bedlack cross-reference.
  5. `treatments.html` — **Promising Treatments & Medications (Dr. Bedlack / ST.A.R. / R.O.A.R. / ALSUntangled)** cohort/case cards and ClinicalTrials.gov table.
  6. `correlations.html` — **Top-10 Correlations (3-Source Synthesis)** linking Causes, HealingALS Reversals, and Promising Treatments.
  7. `transparency.html` — **Transparency & Source Provenance** displaying audited data gaps, overarching limitations, verbatim disclaimers, and collapsible source lists.
- **Terminal summary:** Rich build summary table showing loaded counts, audited gaps, and all 7 generated page paths.

## Responsibilities / Tasks
1. Load editorial rules, page metadata, and file paths from `instructions.md`.
2. Validate and load all five upstream JSON reports using standalone Pydantic models (`models.py`).
3. Audit missing files, missing source links, unknown HealingALS approaches, non-public HIPAA dossiers, and refuted/unknown correlation tiers into explicit `DataGapNotice` items (`agent.py`).
4. Escape all dynamic strings (`html.escape`) and render all 7 HTML pages with shared navigation and GoatCounter script (`renderer.py`).
5. Write all pages to disk cleanly without leaving `news.html` altered (owned by `latest_als_news`).

## Interfaces / Dependencies
- **Entry point:** `central/agents/web_presentation/main.py`.
- **Key modules:** `agent.py` (`WebPresentationAgent`), `config.py`, `models.py`, `renderer.py`, `instructions.md`.
- **Upstream dependencies:** JSON outputs in `central/output/` produced by `als_causes`, `als_reversals`, `promising_treatments`, `correlation_analysis`, and `practical_suggestions`.
- **Offline execution:** Zero network calls during build; relies only on `pydantic`, `rich`, and Python stdlib.

## Guardrails / Privacy Rules
- **No added medical claims:** Renders strictly what exists in the loaded JSON reports—never fabricates counts, causes, recovery approaches, treatments, or conclusions.
- **Mandatory transparency:** Always surfaces `Unknown — not found on public web sources` and `Not publicly specified` labels, overlapping-cohort warnings, audited data gaps, and verbatim medical disclaimers.
- **XSS safety:** Every dynamic text value is HTML-escaped before insertion into the templates.
- **Public-only data:** Consumes only public Central Agent Network artifacts; never reads personal pALS data.
