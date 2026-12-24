# Specification — Web Presentation Agent (`central/agents/web_presentation/`)

## Purpose
Combines the structured JSON outputs of **four upstream Central Agent Network research agents** — **ALS Causes**, **ALS Reversals** (HealingALS individual directory), **Promising Treatments & Medications** (Dr. Bedlack / ST.A.R. / R.O.A.R. / ALSUntangled / ClinicalTrials.gov), and **Correlation Analysis** (3-source Top-10 ranking) — into a single, self-contained, interactive HTML5 overview page for human readers, medical reviewers, and GitHub Pages publication.

## Inputs
- **Runtime configuration (`instructions.md` parsed by `config.py`):**
  - `## Page Configuration` (`title`, `subtitle`, `language`).
  - `## Input and Output Paths` (`causes_json`, `reversals_json`, `treatments_json`, `correlations_json`, `output_html`).
  - `## Strict Editorial Rules`.
- **Upstream JSON artifacts (gracefully handles partial availability; fails only if all four are missing):**
  - `central/output/als_causes.json`
  - `central/output/als_reversals.json`
  - `central/output/promising_treatments.json`
  - `central/output/correlation_analysis.json`
- **CLI overrides (`main.py`):** `--instructions`, `--causes-json`, `--reversals-json`, `--treatments-json`, `--correlations-json`, `--output`, `--quiet`.

## Outputs
- **Multi-page self-contained HTML5 static site** written into the target directory (`central/output/` by default with `als_overview.html` as entry page, or `docs/` via `--output docs/index.html` for GitHub Pages):
  1. `index.html` (or `als_overview.html`) — **Overview Dashboard** with KPI cards linking to each dedicated page, executive highlights per agent, and transparency summary.
  2. `causes.html` — **ALS Causes** filterable table & detail cards.
  3. `reversals.html` — **ALS Reversals (HealingALS Directory)** searchable, filterable table of every listed individual with category, diagnosis, documented recovery approach (or amber-highlighted `Unknown — not found on public web sources`), approach themes, source links, and Dr. Bedlack cross-reference.
  4. `treatments.html` — **Promising Treatments & Medications (Dr. Bedlack / ST.A.R. / R.O.A.R. / ALSUntangled)** cohort/case cards and ClinicalTrials.gov table.
  5. `correlations.html` — **Top-10 Correlations (3-Source Synthesis)** linking Causes, HealingALS Reversals, and Promising Treatments.
  6. `transparency.html` — **Transparency & Source Provenance** displaying audited data gaps, overarching limitations, verbatim disclaimers, and collapsible source lists.
- **Terminal summary:** Rich build summary table showing loaded counts, audited gaps, and all 6 generated page paths.

## Responsibilities / Tasks
1. Load editorial rules, page metadata, and file paths from `instructions.md`.
2. Validate and load all four upstream JSON reports using standalone Pydantic models (`models.py`).
3. Audit missing files, missing source links, unknown HealingALS approaches, non-public HIPAA dossiers, and refuted/unknown correlation tiers into explicit `DataGapNotice` items (`agent.py`).
4. Escape all dynamic strings (`html.escape`) and render the self-contained HTML document (`renderer.py`).
5. Write the HTML output to disk without external CDN dependencies.

## Interfaces / Dependencies
- **Entry point:** `central/agents/web_presentation/main.py`.
- **Key modules:** `agent.py` (`WebPresentationAgent`), `config.py`, `models.py`, `renderer.py`, `instructions.md`.
- **Upstream dependencies:** JSON outputs in `central/output/` produced by `als_causes`, `als_reversals`, `promising_treatments`, and `correlation_analysis`.
- **Offline execution:** Zero network calls; relies only on `pydantic`, `rich`, and Python stdlib.

## Guardrails / Privacy Rules
- **No added medical claims:** Renders strictly what exists in the loaded JSON reports—never fabricates counts, causes, recovery approaches, treatments, or conclusions.
- **Mandatory transparency:** Always surfaces `Unknown — not found on public web sources` and `Not publicly specified` labels, overlapping-cohort warnings, audited data gaps, and verbatim medical disclaimers from every loaded report.
- **XSS safety:** Every dynamic text value is HTML-escaped before insertion into the template.
- **Public-only data:** Consumes only public Central Agent Network artifacts; never reads personal pALS data.
