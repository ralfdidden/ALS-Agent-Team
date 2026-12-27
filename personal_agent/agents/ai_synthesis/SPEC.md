# Specification — AI Synthesis Agent (`personal_agent/agents/ai_synthesis/`)

## Purpose
Stage 4 (optional) of the Personal pALS workflow. Uses the zero-dependency Gemini REST client (`gemini-3.5-flash-lite` by default) to synthesize separated personal measurements, cross-study timeline evaluations, and central ALS knowledge into a pALS-focused clinical summary and neurologist discussion checklist.

## Inputs
- Stage 1–3 structured outputs (`probable_causes`, `timeline_evaluation`, `executive_summary`, `slowing_suggestions`, and bounded document excerpts capped at ~22k chars).
- Optional `GEMINI_API_KEY` (via local `.env` or browser UI) and `GEMINI_MODEL`.

## Outputs
- Dict `{used, model, summary, usage, error}` (or `None` when disabled/unconfigured).

## Guardrails
- Focuses strictly on ALS for a pALS reader (no character counts, file counts, skipped counts, or JSON filenames).
- Strictly separates measured parameters + values from general educational background prose, checks for negations, and never fabricates data.
- Falls back gracefully on any API error without blocking the local analysis.
