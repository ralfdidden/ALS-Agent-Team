# Specification — ALS Reversals Research Agent (`central/agents/als_reversals/`)

## Purpose
Searches live official registries, peer-reviewed literature, clinical trial databases, and web sources for documented **ALS reversals** (significant, sustained clinical recovery from ALS) and catalogs individual cases, clustered research cohorts, associated factors, and clinical studies.

## Inputs
- **Runtime configuration (`instructions.md` parsed by `config.py`):**
  - `## Preferred Sources` (authoritative domains such as `alsreversals.com`, `alsuntangled.com`, `pubmed.ncbi.nlm.nih.gov`, `clinicaltrials.gov`).
  - `## Official Seed URLs` (direct-fetch Duke ST.A.R. & R.O.A.R. registry pages).
  - `## PubMed Queries`, `## ClinicalTrials Queries`, and `## Web Search Queries`.
- **CLI options (`main.py`):**
  - `--instructions` (default: `central/agents/als_reversals/instructions.md`)
  - `--json-output` (default: `central/output/als_reversals.json`)
  - `--md-output` (default: `central/output/als_reversals.md`)
  - `--quiet`

## Outputs
- **Structured JSON report (`central/output/als_reversals.json`):** Validated `ALSReversalsReport` (`agent_name="als_reversals"`) containing `program_overview` (live confirmed count, official definition, proposed explanations, R.O.A.R. trials, collaborations), `reversals_overview` (`individual_case`, `clustered_cohort`, `non_public_dossier`), `clinical_trials`, `all_verified_sources`, execution trace, privacy/overlap note, and medical disclaimer.
- **Markdown report (`central/output/als_reversals.md`):** Human-readable summary tables, per-entry breakdowns, ClinicalTrials.gov table, and full source list.
- **Terminal summary:** Rich tables and saved-path panel rendered via `exporter.py`.

## Responsibilities / Tasks
1. Load domains, seed URLs, and queries from `instructions.md`.
2. Fetch primary registry seed pages (`OfficialSiteTool`) and parse the live confirmed reversals counter and program details.
3. Query PubMed (`PubMedTool`) for ST.A.R., R.O.A.R., ALSUntangled, and general peer-reviewed reversal case reports.
4. Query ClinicalTrials.gov REST API v2 (`ClinicalTrialsTool`) and filter strictly for ALS-relevant studies.
5. Run supplementary web searches (`WebSearchTool`) and enrich top preferred pages (`PageFetcherTool`).
6. Extract structured cohorts, individual cases, and explicit non-public dossier entries (`extractor.py`) and export JSON + Markdown (`exporter.py`).

## Interfaces / Dependencies
- **Entry point:** `central/agents/als_reversals/main.py`.
- **Key modules:** `agent.py` (`ALSReversalsAgent`), `config.py`, `tools.py`, `extractor.py`, `exporter.py`, `models.py`, `instructions.md`.
- **Downstream consumers:** `central/agents/correlation_analysis/`, `central/agents/web_presentation/`, `personal_agent/dialogue/`, `personal_agent/private_data/`.
- **External APIs / libraries:** `alsreversals.com`, NCBI PubMed E-utilities, ClinicalTrials.gov API v2, DDGS, `httpx`, `beautifulsoup4`, `pydantic`, `rich`.

## Guardrails / Privacy Rules
- **Anti-hallucination:** Never invent patient names, case counts, dosages, or trial outcomes; only verified live-fetched facts are emitted.
- **HIPAA privacy transparency:** Individual clinical dossiers in registries such as Duke/ST.A.R. are not publicly itemized and must be represented as `non_public_dossier` / `Not publicly specified`.
- **No summing overlapping cohorts:** Explicitly document that ST.A.R.-1, ST.A.R.-2, and StARLiTE analyze overlapping subsets of the same total reversal pool.
- **Association is not causation:** Clearly distinguish observational associations or N=1 reports from prospective clinical trial outcomes (e.g., Lunasin `NCT02709330`).
