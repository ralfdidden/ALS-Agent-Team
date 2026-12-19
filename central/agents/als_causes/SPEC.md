# Specification — ALS Causes Research Agent (`central/agents/als_causes/`)

## Purpose
Investigates live public medical websites and peer-reviewed biomedical literature to identify, score, and summarize the most suspected probable causes, biological mechanisms, and risk factors of ALS (Amyotrophic Lateral Sclerosis).

## Inputs
- **Default search queries (`agent.py`):** Curated web search queries and PubMed MeSH/Title-Abstract queries targeting ALS etiology, pathogenesis, genetics, environmental risk factors, excitotoxicity, and neuroinflammation.
- **CLI options (`main.py`):**
  - `--top` (default: `5`, range `1–10`) — Number of top suspected causes to include.
  - `--max-pages` (default: `5`) — Maximum authoritative web pages to fetch in full.
  - `--output` (default: `central/output/als_causes.json`) — Target JSON report path.
  - `--json` / `--no-trace` — Terminal display options.

## Outputs
- **Structured JSON report (`central/output/als_causes.json`):** Validated `ALSCausesReport` (Pydantic v2) containing `agent_name="als_causes"`, execution timestamp, source counts, executed step trace, `top_causes` (rank, category, evidence strength/score, summary, mechanism, key factors, verbatim excerpts, verified source URLs), and medical disclaimer.
- **Terminal summary:** Rich tables and detail panels rendered via `renderer.py`.

## Responsibilities / Tasks
1. **Plan queries:** Prepare web and PubMed query sets.
2. **Search live web (`WebSearchTool`):** Retrieve deduplicated medical web documents via `ddgs` with backend fallback.
3. **Search literature (`PubMedTool` / `EuropePMCTool`):** Query NCBI PubMed E-utilities for peer-reviewed articles and abstracts, falling back to Europe PMC if PubMed yields zero results.
4. **Extract page content (`PageFetcherTool`):** Fetch clean paragraph text from top authoritative medical domains (e.g., NIH/NINDS, Mayo Clinic, ALS Association).
5. **Synthesize & rank (`synthesizer.py`):** Score candidate causal hypotheses using transparent weights across web mentions, scientific mentions, domain authority, and distinct term matches; extract verbatim supporting excerpts and diverse verified sources.

## Interfaces / Dependencies
- **Entry point:** `central/agents/als_causes/main.py` (invoked directly or via `run_all.bat` / `run_all.sh`).
- **Key modules:** `agent.py` (`ALSCausesAgent`), `tools.py`, `synthesizer.py`, `models.py`, `renderer.py`.
- **Downstream consumers:** `central/agents/correlation_analysis/`, `central/agents/web_presentation/`, `personal_agent/dialogue/`, `personal_agent/private_data/`.
- **External APIs / libraries:** DDGS web search, NCBI PubMed E-utilities, Europe PMC REST API, `httpx`, `beautifulsoup4`, `pydantic`, `rich`.

## Guardrails / Privacy Rules
- **Live verified evidence only:** All excerpts, mention counts, and URLs are derived strictly from documents fetched during the run; fails explicitly if zero live documents can be retrieved.
- **Scientific caveat:** Reports must include the disclaimer stating that the exact cause of most sporadic ALS cases (~90%) remains unestablished and that the output is not medical advice.
- **Public-only scope:** Accesses exclusively public web/literature endpoints; handles no personal or patient-identifying data.
