# Specification — Correlation Analysis Agent (`central/agents/correlation_analysis/`)

## Purpose
Cross-references the structured outputs of **three upstream research agents** — **ALS Causes** (`als_causes`), **ALS Reversals** (`als_reversals`, HealingALS individual directory), and **Promising Treatments & Medications** (`promising_treatments`, Dr. Bedlack / ST.A.R. / R.O.A.R. / ALSUntangled / ClinicalTrials.gov) — to produce a strictly source-backed **Top-10 ranking** of mechanisms, treatments, and recovery approaches that may relate ALS causes to documented ALS reversals.

## Inputs
- **Runtime configuration (`instructions.md` parsed by `config.py`):**
  - `## Input and Output Paths` (`causes_json`, `reversals_json`, `treatments_json`, `output_json`, `output_md`, `top_n`).
  - `## Strict Data Rules`.
- **Upstream JSON artifacts (all 3 required):**
  - `central/output/als_causes.json` (validated via `CausesReportInput`).
  - `central/output/als_reversals.json` (validated via `ALSReversalsDirectoryInput`).
  - `central/output/promising_treatments.json` (validated via `PromisingTreatmentsReportInput`).
- **CLI overrides (`main.py`):** `--instructions`, `--causes-json`, `--reversals-json`, `--treatments-json`, `--json-output`, `--md-output`, `--quiet`.

## Outputs
- **Structured JSON report (`central/output/correlation_analysis.json`):** Validated `CorrelationReport` (`agent_name="correlation_analysis"`) containing `source_files` metadata for all 3 upstream reports, `data_policy`, `methodology`, ranked `top_correlations` (ranks 1–10 with `linked_cause`, `linked_reversal`, `linked_treatment`, `substantiation`, `certainty_tier`, `plausibility_score`, `missing_or_hypothetical_notes`, and verified `sources` tagged by `origin_agent` in `{"als_causes", "als_reversals", "promising_treatments"}`), `global_limitations`, and `disclaimer`.
- **Markdown report (`central/output/correlation_analysis.md`):** Summary table, detailed rank-by-rank 3-source substantiation, and overarching limitations.
- **Terminal summary:** Compact Rich table rendered via `exporter.py`.

## Responsibilities / Tasks
1. Load paths, ranking limit (`top_n`), and anti-hallucination rules from `instructions.md`.
2. Validate presence and Pydantic structure of all three upstream JSON reports (`als_causes.json`, `als_reversals.json`, `promising_treatments.json`).
3. Cross-reference probable cause pillars (`als_causes`) against HealingALS individual reversal approaches & themes (`als_reversals`) AND Dr. Bedlack ST.A.R./R.O.A.R./ALSUntangled cohorts & ClinicalTrials.gov studies (`promising_treatments`).
4. Compute transparent plausibility scores (`0–100`) and classify each correlation into an explicit certainty tier (`moderate_to_strong`, `moderate`, `hypothetical`, `weak`, `unknown`, `refuted`).
5. Record per-item missing/hypothetical data notes and global limitations, then export JSON and Markdown (`exporter.py`).

## Interfaces / Dependencies
- **Entry point:** `central/agents/correlation_analysis/main.py`.
- **Key modules:** `agent.py` (`CorrelationAnalysisAgent`), `config.py`, `analyzer.py`, `exporter.py`, `models.py`, `instructions.md`.
- **Upstream dependencies:** `central/agents/als_causes/`, `central/agents/als_reversals/`, `central/agents/promising_treatments/`.
- **Downstream consumers:** `central/agents/web_presentation/`, `personal_agent/dialogue/`, `personal_agent/private_data/`.
- **Offline execution:** Pure local transformation with zero network calls; relies only on `pydantic` and `rich`.

## Guardrails / Privacy Rules
- **Zero external invention:** Every count, trial ID, individual name, cohort size, and source URL must originate strictly from `als_causes.json`, `als_reversals.json`, or `promising_treatments.json`.
- **Correlation is not causation:** Explicitly state that mechanistic overlaps, self-reported reversal approaches, and single N=1 cases do not prove clinical efficacy.
- **Explicit refutation & gap reporting:** Clearly flag clinically refuted interventions (e.g., Lunasin `NCT02709330`), HealingALS individuals whose recovery approach is unknown, and HIPAA-restricted Duke/ST.A.R. dossiers.
- **No summing overlapping cohorts:** Preserve the overlapping-cohort warning across ST.A.R.-1, ST.A.R.-2, and StARLiTE, and never sum HealingALS community counts with Duke ST.A.R. registry counts.
