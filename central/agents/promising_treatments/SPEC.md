# Specification — Promising Treatments & Medications Agent (`central/agents/promising_treatments/`)

## Purpose
Searches Dr. Richard Bedlack's Duke ALS Clinic programs (**`alsreversals.com`**, **ST.A.R.**, **R.O.A.R.**, **ALSUntangled**), peer-reviewed literature (PubMed), and **ClinicalTrials.gov** for the most promising candidate treatments, supplements, off-label therapies, genetic targets, and clinical trials investigated in connection with ALS stabilization or reversal.

## Inputs
- **Runtime configuration (`instructions.md` parsed by `config.py`):**
  - `## Preferred Sources` (`alsreversals.com`, `alsuntangled.com`, `dukealsclinic.com`, `pubmed.ncbi.nlm.nih.gov`, `clinicaltrials.gov`, etc.).
  - `## Official Seed URLs` (direct-fetch Dr. Bedlack / Duke ST.A.R. & R.O.A.R. program pages).
  - `## PubMed Queries`, `## ClinicalTrials Queries`, and `## Web Search Queries`.
- **CLI options (`main.py`):**
  - `--instructions` (default: `central/agents/promising_treatments/instructions.md`)
  - `--json-output` (default: `central/output/promising_treatments.json`)
  - `--md-output` (default: `central/output/promising_treatments.md`)
  - `--quiet`

## Outputs
- **Structured JSON report (`central/output/promising_treatments.json`):** Validated `PromisingTreatmentsReport` (`agent_name="promising_treatments"`) containing `program_overview` (live ST.A.R. confirmed count, official definition, proposed explanations, R.O.A.R. trials, collaborations), `treatments_overview` (clustered cohorts, ALSUntangled/R.O.A.R. candidate evaluations, and non-public registry dossiers), `clinical_trials`, `all_verified_sources`, execution trace, privacy/overlap note, and medical disclaimer.
- **Markdown report (`central/output/promising_treatments.md`):** Human-readable summary tables, per-entry breakdowns, ClinicalTrials.gov table, and full source list.
- **Terminal summary:** Rich tables and saved-path panel rendered via `exporter.py`.

## Responsibilities / Tasks
1. Load domains, seed URLs, and queries from `instructions.md`.
2. Fetch Dr. Bedlack's primary ST.A.R. & R.O.A.R. seed pages (`OfficialSiteTool`) and parse live program details and R.O.A.R. trial links.
3. Query PubMed (`PubMedTool`) for ST.A.R., R.O.A.R., ALSUntangled reviews, and peer-reviewed candidate therapy literature.
4. Query ClinicalTrials.gov REST API v2 (`ClinicalTrialsTool`) and filter strictly for ALS-relevant studies.
5. Run supplementary web searches (`WebSearchTool`) and enrich top preferred pages (`PageFetcherTool`).
6. Extract structured treatment/cohort/trial entries (`extractor.py`) and export JSON + Markdown (`exporter.py`).

## Interfaces / Dependencies
- **Entry point:** `central/agents/promising_treatments/main.py`.
- **Key modules:** `agent.py` (`PromisingTreatmentsAgent`), `config.py`, `tools.py`, `extractor.py`, `exporter.py`, `models.py`, `instructions.md`.
- **Downstream consumers:** `central/agents/correlation_analysis/`, `central/agents/web_presentation/`, `personal_agent/dialogue/`, `personal_agent/private_data/`.
- **External APIs / libraries:** `alsreversals.com`, NCBI PubMed E-utilities, ClinicalTrials.gov API v2, DDGS, `httpx`, `beautifulsoup4`, `pydantic`, `rich`.

## Guardrails / Privacy Rules
- **Anti-hallucination:** Never invent trial outcomes, dosages, case counts, or efficacy claims; only verified live-fetched facts are emitted.
- **HIPAA privacy transparency:** Individual clinical dossiers in registries such as Duke/ST.A.R. are not publicly itemized and remain represented as `non_public_dossier` / `Not publicly specified`.
- **No summing overlapping cohorts:** Explicitly document that ST.A.R.-1, ST.A.R.-2, and StARLiTE analyze overlapping subsets of the same total reversal pool.
- **Association is not causation:** Clearly distinguish observational associations or N=1 reports from prospective clinical trial outcomes (e.g., Lunasin `NCT02709330`).
