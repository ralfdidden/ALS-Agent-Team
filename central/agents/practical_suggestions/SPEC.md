# Specification — Practical Suggestions Agent (`central/agents/practical_suggestions/`)

## Purpose
Synthesizes the structured outputs of all four upstream Central Agent Network research agents — **ALS Causes**, **ALS Reversals (HealingALS)**, **Promising Treatments (Dr. Bedlack)**, and **Correlation Analysis** — into **5 plain-language, cautiously framed practical pointers** for lay readers to explore. Each suggestion is prioritized **first by real-world frequency in documented HealingALS reversal stories (Option B)** and **second by scientific/clinical plausibility and safety (Option A)**, backed by verified external source links and direct links to the deeper pages of the website.

## Inputs
- **Runtime configuration (`instructions.md` parsed by `config.py`):**
  - `## Input and Output Paths` (`causes_json`, `reversals_json`, `treatments_json`, `correlations_json`, `output_json`, `output_md`, `top_n`).
  - `## Prioritization & Tone Rules`.
- **Upstream JSON artifacts:**
  - `central/output/als_causes.json`
  - `central/output/als_reversals.json`
  - `central/output/promising_treatments.json`
  - `central/output/correlation_analysis.json`
- **CLI overrides (`main.py`):** `--instructions`, `--causes-json`, `--reversals-json`, `--treatments-json`, `--correlations-json`, `--json-output`, `--md-output`, `--quiet`.

## Outputs
- **Structured JSON report (`central/output/practical_suggestions.json`):** Validated `PracticalSuggestionsReport` (`agent_name="practical_suggestions"`) containing `top_suggestions` (ranked `#1` to `#5`), each with:
  - `rank`, `id`, `title`, `category`, `plain_summary`, `what_to_explore` (cautious practical bullet points), `why_it_ranks_here`, `evidence_label`, `caution_note`, `healingals_mention_count`, `healingals_documented_total`, `priority_score`, `related_pages` (links to `causes.html`, `reversals.html`, `treatments.html`, `correlations.html`), and `sources` (verified external URLs from the upstream reports).
- **Markdown report (`central/output/practical_suggestions.md`):** Human-readable summary of all 5 prioritized pointers with source links and cautions.
- **Terminal summary:** Compact Rich table rendered via `exporter.py`.

## Responsibilities / Tasks
1. Load paths, ranking limit (`top_n = 5`), and tone/safety rules from `instructions.md`.
2. Validate and load all four upstream JSON reports.
3. Evaluate candidate practical domains (mind-body/stress/sleep, nutrition & anti-inflammatory diet, targeted supplements, environmental exposure reduction, genetics/mimickers/clinical trials) strictly from verified upstream counts, themes, trials, and correlations.
4. Rank suggestions primarily by **HealingALS documented frequency**, with **scientific/clinical plausibility** as secondary ranker.
5. Attach verified external source URLs and internal website page links to every suggestion, then write JSON and Markdown.

## Interfaces / Dependencies
- **Entry point:** `central/agents/practical_suggestions/main.py`.
- **Key modules:** `agent.py` (`PracticalSuggestionsAgent`), `config.py`, `generator.py`, `exporter.py`, `models.py`, `instructions.md`.
- **Upstream dependencies:** `als_causes`, `als_reversals`, `promising_treatments`, `correlation_analysis`.
- **Downstream consumers:** `central/agents/web_presentation/`.
- **Offline execution:** Pure local transformation with zero network calls; relies only on `pydantic` and `rich`.

## Guardrails / Privacy Rules
- **Cautious, non-prescriptive tone:** Frame every item strictly as an informational pointer or area worth exploring—never as a guaranteed cure, treatment directive, or medical advice.
- **Zero fabrication:** Every individual count, study ID, and source URL must originate directly from the four upstream JSON reports.
- **Explicit safety caveats:** Clearly note where evidence is still anecdotal or where aggressive approaches (e.g., unguided chelation, amalgam removal, or unproven supplements) carry potential risks.
