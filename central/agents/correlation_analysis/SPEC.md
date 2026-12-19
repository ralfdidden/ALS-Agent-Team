# Specification — Correlation Analysis Agent (`central/agents/correlation_analysis/`)

## Purpose
Cross-references the structured outputs of the **ALS Causes** agent and the **ALS Reversals** agent to produce a strictly source-backed **Top-10 ranking** of mechanisms, factors, and hypotheses that may relate ALS causes to documented ALS recovery or stabilization.

## Inputs
- **Runtime configuration (`instructions.md` parsed by `config.py`):**
  - `## Input and Output Paths` (`causes_json`, `reversals_json`, `output_json`, `output_md`, `top_n`).
  - `## Strict Data Rules`.
- **Upstream JSON artifacts:**
  - `central/output/als_causes.json` (validated via `CausesReportInput`).
  - `central/output/als_reversals.json` (validated via `ReversalsReportInput`).
- **CLI overrides (`main.py`):** `--instructions`, `--causes-json`, `--reversals-json`, `--json-output`, `--md-output`, `--quiet`.

## Outputs
- **Structured JSON report (`central/output/correlation_analysis.json`):** Validated `CorrelationReport` (`agent_name="correlation_analysis"`) containing `source_files` metadata, `data_policy`, `methodology`, ranked `top_correlations` (ranks 1–10 with `linked_cause`, `linked_reversal`, `substantiation`, `certainty_tier`, `plausibility_score`, `missing_or_hypothetical_notes`, and verified `sources` tagged by `origin_agent`), `global_limitations`, and `disclaimer`.
- **Markdown report (`central/output/correlation_analysis.md`):** Summary table, detailed rank-by-rank substantiation, and overarching limitations.
- **Terminal summary:** Compact Rich table rendered via `exporter.py`.

## Responsibilities / Tasks
1. Load paths, ranking limit (`top_n`), and anti-hallucination rules from `instructions.md`.
2. Validate presence and Pydantic structure of both `als_causes.json` and `als_reversals.json` (failing clearly if either is missing).
3. Match probable cause pillars against ST.A.R./R.O.A.R. cohorts, ALSUntangled individual cases, non-public registry dossiers, and ClinicalTrials.gov records (`analyzer.py`).
4. Compute transparent plausibility scores (`0–100`) and classify each correlation into an explicit certainty tier (`moderate_to_strong`, `moderate`, `hypothetical`, `weak`, `unknown`, `refuted`).
5. Record per-item missing/hypothetical data notes and global limitations, then export JSON and Markdown (`exporter.py`).

## Interfaces / Dependencies
- **Entry point:** `central/agents/correlation_analysis/main.py`.
- **Key modules:** `agent.py` (`CorrelationAnalysisAgent`), `config.py`, `analyzer.py`, `exporter.py`, `models.py`, `instructions.md`.
- **Upstream dependencies:** `central/agents/als_causes/` (`als_causes.json`), `central/agents/als_reversals/` (`als_reversals.json`).
- **Downstream consumers:** `central/agents/web_presentation/`, `personal_agent/dialogue/`, `personal_agent/private_data/`.
- **Offline execution:** Pure local transformation with zero network calls; relies only on `pydantic` and `rich`.

## Guardrails / Privacy Rules
- **Zero external invention:** Every count, trial ID, cohort size, and source URL must originate strictly from `als_causes.json` or `als_reversals.json`.
- **Correlation is not causation:** Explicitly state that mechanistic overlaps, observational associations, and single N=1 cases do not prove clinical efficacy.
- **Explicit refutation & gap reporting:** Clearly flag clinically refuted interventions (e.g., Lunasin `NCT02709330`) and HIPAA-restricted or missing biomarker/outcome data.
- **No summing overlapping cohorts:** Preserve the overlapping-cohort warning across ST.A.R.-1, ST.A.R.-2, and StARLiTE.
