# Specification — Latest ALS News Agent (`central/agents/latest_als_news/`)

## Purpose
Runs independently (daily via `.github/workflows/daily-news.yml` or on demand locally) to surf the live internet for up to **60 seconds** for the **latest 20–25 postings from the past 30 days** related to slowing or reversing ALS, clinical trials, new research, and community/experimental reports. Clearly labels every item as either **Curated** (peer-reviewed literature, ClinicalTrials.gov, major medical/ALS news organizations) or **Community / Uncurated** (blogs, forums, YouTube, advocacy/community postings).

## Inputs
- **Runtime configuration (`instructions.md` parsed by `config.py`):**
  - `## Time & Volume Settings` (`max_duration_seconds: 60`, `lookback_days: 30`, `max_items: 25`).
  - `## Curated Domains` (authoritative medical, journal, trial, and ALS news domains).
  - `## Curated RSS Feeds`, `## PubMed Queries`, `## ClinicalTrials Queries`, `## News Search Queries`, and `## Community & Experiments Queries`.
- **CLI options (`main.py`):**
  - `--instructions` (default: `central/agents/latest_als_news/instructions.md`)
  - `--json-output` (default: `central/output/latest_als_news.json`)
  - `--md-output` (default: `central/output/latest_als_news.md`)
  - `--html-output` (default: `central/output/news.html`; pass `--html-output docs/news.html` for GitHub Pages)
  - `--max-duration` (default: `60` seconds)
  - `--max-items` (default: `25`)
  - `--lookback-days` (default: `30`)
  - `--quiet`

## Outputs
- **Structured JSON (`central/output/latest_als_news.json`):** Validated `LatestALSNewsReport` (`agent_name="latest_als_news"`) containing `items` (each with `title`, `summary`, `published_at`, `published_display`, `url`, `domain`, `category`, `is_curated`, `curation_label`, `source_channel`), execution trace `steps`, summary counts, and disclaimer.
- **Markdown report (`central/output/latest_als_news.md`):** Table and list of the latest postings with timestamps, curated status, summaries, and links.
- **Standalone HTML page (`central/output/news.html` or `docs/news.html`):** Matches the multi-page site's shared top navigation bar and visual styling, with filter buttons (*All*, *Curated*, *Community / Uncurated*, *Clinical Trials*, *Research*, *News*, *Reversals & Experiments*) and live search, displaying **Title, Short Summary, Timestamp, Curated Status, and Link**.

## Responsibilities / Tasks
1. Load time budget (`60s`), lookback window (`30d`), curated domain allowlist, feeds, and queries from `instructions.md`.
2. Within the 60-second surf budget, collect recent items from:
   - Curated RSS feeds (e.g., ALS News Today, ALS Association)
   - PubMed recent publications (last 30 days)
   - ClinicalTrials.gov recently updated ALS studies
   - DuckDuckGo News (`ddgs.news()`) for recent ALS trials/treatments/reversals news
   - DuckDuckGo Web/News broad community queries for ALS reversals, experiments, and patient postings
3. Filter items to the past 30 days, deduplicate by URL/title, classify each item's category and `Curated` vs `Community / Uncurated` status, and sort newest-first (keeping up to 25 items).
4. Export JSON, Markdown, and the standalone `news.html` page without modifying `index.html` or any weekly research reports.

## Interfaces / Dependencies
- **Entry point:** `central/agents/latest_als_news/main.py`.
- **Independent from weekly correlation:** Does NOT feed `correlation_analysis` or `practical_suggestions`; runs on its own daily schedule.
- **External libraries:** `ddgs`, `httpx`, `beautifulsoup4`, `pydantic`, `rich`, plus Python stdlib `xml.etree.ElementTree` / `email.utils`.

## Guardrails / Privacy Rules
- **No fabricated news or dates:** Every title, summary, timestamp, and URL comes strictly from live-fetched public sources.
- **Explicit curated vs. uncurated labeling:** Community postings, blogs, and experimental claims are always visibly marked `Community / Uncurated`.
- **Time-bounded execution:** Respects the configured `--max-duration` (default 60s) cleanly so daily runs stay predictable and fast.
