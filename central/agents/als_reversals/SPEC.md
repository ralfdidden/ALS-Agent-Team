# Specification — ALS Reversals Research Agent (`central/agents/als_reversals/`)

## Purpose
Catalogs publicly documented individual **ALS reversals** (and long-term survivors / reversals in progress) starting from **HealingALS (`https://healingals.org/als-reversals/`)** and **ALS Winners (`https://www.alswinners.com/`, including Kim Cherry's protocol and `/others-success.html`)** as primary individual directories, deduplicating overlapping individuals and producing a structured table of every listed person together with their documented **approach to recovery**. Consults **Dr. Richard Bedlack's registry (`https://alsreversals.com/`)** as a supplementary cross-reference and uses live web search when a profile lacks approach details. Whenever an individual's recovery approach cannot be verified on public sources, it is explicitly marked **`Unknown — not found on public web sources`**.

## Inputs
- **Runtime configuration (`instructions.md` parsed by `config.py`):**
  - `## Primary Directory Source` (`https://healingals.org/als-reversals/` and its WordPress REST endpoint `https://healingals.org/wp-json/wp/v2/alsreversals`).
  - `## Secondary Directory Source (ALS Winners)` (`https://www.alswinners.com/` and `https://www.alswinners.com/others-success.html`).
  - `## Supplementary Registry Source` (`https://alsreversals.com/` for Dr. Richard Bedlack's confirmed reversal count & ST.A.R. cross-reference).
  - `## Preferred Sources` and `## Web Search Settings`.
- **CLI options (`main.py`):**
  - `--instructions` (default: `central/agents/als_reversals/instructions.md`)
  - `--json-output` (default: `central/output/als_reversals.json`)
  - `--md-output` (default: `central/output/als_reversals.md`)
  - `--max-web-lookups` (maximum number of supplementary web searches for profiles missing approach details; default: 20)
  - `--quiet`

## Outputs
- **Structured JSON report (`central/output/als_reversals.json`):** Validated `ALSReversalsReport` (`agent_name="als_reversals"`) containing:
  - `primary_source_url` (`https://healingals.org/als-reversals/`)
  - `bedlack_reference` (live confirmed reversal count from `alsreversals.com` and cross-reference note)
  - `individuals` (complete table of every person listed on HealingALS with `id`, `name`, `category`, `categories`, `diagnosis_info`, `recovery_approach`, `approach_known`, `approach_themes`, `bedlack_case_number`, `source_origin`, `source_url`, `additional_sources`)
  - `summary_stats` (`total_individuals`, `by_category`, `approach_known_count`, `approach_unknown_count`, `theme_counts`)
  - `all_verified_sources`, execution trace `steps`, `data_policy`, and `disclaimer`.
- **Markdown report (`central/output/als_reversals.md`):** Summary statistics, Dr. Bedlack cross-reference, and a full Markdown table of all listed individuals and their recovery approaches.
- **Terminal summary:** Rich summary tables rendered via `exporter.py`.

## Responsibilities / Tasks
1. Load directory URLs, supplementary sources, and lookup limits from `instructions.md`.
2. Fetch all `alsreversals` entries live from HealingALS (`HealingALSTool`) via its public WordPress REST API (handling pagination automatically).
3. Fetch Kim Cherry's documented protocol and all featured individuals live from `alswinners.com` (`ALSWinnerTool`) and deduplicate/merge them with the HealingALS list (`merge_alswinners_individuals`).
4. Fetch Dr. Richard Bedlack's live confirmed reversal count from `alsreversals.com` (`BedlackReferenceTool`) as a supplementary cross-reference.
5. Parse each individual's diagnosis, category, stated recovery approach, approach themes, and any explicit ST.A.R./Bedlack case number (`extractor.py`).
6. For individuals whose profile lacks approach details, perform targeted web searches (`WebSearchTool`) to look for verifiable public information; if none is found, explicitly mark `approach_known = false` and `recovery_approach = "Unknown — not found on public web sources"`.
7. Export structured JSON and Markdown (`exporter.py`).

## Interfaces / Dependencies
- **Entry point:** `central/agents/als_reversals/main.py`.
- **Key modules:** `agent.py` (`ALSReversalsAgent`), `config.py`, `tools.py`, `extractor.py`, `exporter.py`, `models.py`, `instructions.md`.
- **Downstream consumers:** `central/agents/correlation_analysis/`, `central/agents/web_presentation/`, `personal_agent/dialogue/`, `personal_agent/private_data/`.
- **External APIs / libraries:** `healingals.org` WordPress REST API, `alsreversals.com`, DDGS, `httpx`, `beautifulsoup4`, `pydantic`, `rich`.

## Guardrails / Privacy Rules
- **Anti-hallucination:** Never invent recovery approaches, supplements, or personal medical details. If no verifiable recovery approach is found on HealingALS or public web sources, explicitly label it `Unknown — not found on public web sources`.
- **Public self-published stories only:** Uses only publicly published names and stories from `healingals.org/als-reversals/` and public web/registry sources.
- **Medical verification caveat:** Clearly distinguish self-reported / community-cataloged reversal stories on HealingALS from medically verified ST.A.R. reversals tracked by Dr. Richard Bedlack, and state that personal recovery stories are not proven clinical treatments.
