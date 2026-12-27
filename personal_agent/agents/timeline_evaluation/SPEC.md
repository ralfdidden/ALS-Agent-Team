# Specification — Timeline Evaluation Agent (`personal_agent/agents/timeline_evaluation/`)

## Purpose
Stage 3 of the Personal pALS workflow. Evaluates the unified Stage-2 virtual timeline to surface longitudinal parameter trends across separate studies and temporal co-occurrences alongside ALSFRS-R upward steps or notable declines.

## Inputs
- `personal_agent/data/pipeline/step2_timeline/virtual_timeline.json`

## Outputs
- `personal_agent/data/pipeline/step3_evaluation/timeline_evaluation.json` (strictly local, gitignored):
  - `parameter_evolutions`, `multi_point_parameter_count`, `cross_study_parameter_count`, and `temporal_correlations`.

## Guardrails
- Always frames temporal co-occurrences strictly as hypotheses for care-team discussion (*correlation does not imply causation*).
