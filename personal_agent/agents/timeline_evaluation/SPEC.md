# Specification — Timeline Evaluation Agent (`personal_agent/agents/timeline_evaluation/`)

## Purpose
Stage 3 of the Personal pALS workflow. Evaluates the unified Stage-2 virtual timeline to surface longitudinal parameter trends across separate studies and temporal co-occurrences alongside ALSFRS-R upward steps or notable declines.

## Inputs
- `personal_agent/data/pipeline/step2_timeline/virtual_timeline.json`

## Outputs
- `personal_agent/data/pipeline/step3_evaluation/timeline_evaluation.json` (strictly local, gitignored):
  - `parameter_evolutions`, `multi_point_parameter_count`, `cross_study_parameter_count`, `temporal_correlations`, and `csv_export_path`.
- `personal_agent/data/pipeline/step3_evaluation/als_timeline_export.csv` (strictly local, gitignored — Google Sheets-compatible comma-separated UTF-8 with BOM):
  - **Column 1 (`Datum`):** Chronological ISO date (`YYYY-MM-DD`).
  - **Column 2 (`ALSFRS-R`):** Whole integer score; when another column on a row is filled without a direct ALSFRS-R measurement, computed via linear interpolation between the nearest surrounding known scores and rounded to a whole integer.
  - **Column 3 (`Tekstuele zaken`):** Non-quantifiable items or short observations for that day.
  - **Columns 4..N:** Quantified measurements (blood values, pALS metrics, environmental measurements).
  - **Columns N+1..M:** Period-based columns (treatments or multi-day/ongoing periods) populated on every active day with the value applicable on that day.
  - **Last column (`Bron`):** Source filename(s) without directory path.

## Guardrails
- Always frames temporal co-occurrences strictly as hypotheses for care-team discussion (*correlation does not imply causation*).
