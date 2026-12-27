# Specification — Virtual Timeline Agent (`personal_agent/agents/virtual_timeline/`)

## Purpose
Stage 2 of the Personal pALS workflow. Reads all Stage-1 per-document JSON files and places every dated ALSFRS-R score, measurement, treatment, and clinical event onto **one unified chronological virtual timeline**, combining repeated measurements of the same parameter across separate studies.

## Inputs
- `personal_agent/data/pipeline/step1_documents/*.json`

## Outputs
- `personal_agent/data/pipeline/step2_timeline/virtual_timeline.json` (strictly local, gitignored):
  - `timeline_entries` (chronologically sorted), `undated_findings`, and `parameter_series` (grouped by canonical parameter name with `cross_study`, `trend`, and `delta`).

## Guardrails
- Strictly local; preserves provenance (`source_document`) on every merged timeline point.
