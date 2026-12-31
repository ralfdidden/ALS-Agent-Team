# Specification — Document Extraction Agent (`personal_agent/agents/document_extraction/`)

## Purpose
Stage 1 of the Personal pALS workflow. Takes locally parsed documents (after timestamp cache lookup and optional sibling `.json` sidecar filtering supporting `"ignore_pages"` single pages/ranges, `"ignore"` quotes, and `"ignore_sections"` headings via hybrid Gemini AI + local fallback) and writes **one inspectable JSON file per document** so the user can verify that all relevant ALS measurements, dates, treatments, and qualitative findings were extracted accurately.

## Inputs
- Locally parsed `ParsedDocument` objects (with sibling `.json` `ignore_pages`, `ignore_sections`, and `ignore` rules already applied).
- `SIGNAL_CATALOG` domain patterns and parameter-value evidence extractor.

## Outputs
- `personal_agent/data/pipeline/step1_documents/<nn>_<document>.json` (strictly local, gitignored):
  - `dates_found`, `alsfrs_scores`, `measurements` (parameter + value/unit + status/ref), `treatments`, `events`, `qualitative_findings`, `general_mentions`, `detected_themes`, `from_cache`, `ignored_quotes_applied`, `ignored_sections_applied`, `ignored_pages_applied`.

## Guardrails
- Strictly separates quantified measurements and qualitative findings from general educational/background prose.
- Never commits personal outputs to Git (`personal_agent/data/*` is gitignored).
