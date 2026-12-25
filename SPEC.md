# System Specification — ALS-Agent-Team

## Purpose
ALS-Agent-Team is a modular, privacy-conscious research and personal assistance workspace for **Amyotrophic Lateral Sclerosis (ALS)**. It separates public biomedical synthesis from local personal assistance into two independent zones:

1. **`central/` (Central Agent Network):** Autonomous research and synthesis agents that collect live public ALS evidence, correlate probable causes with documented ALS reversals, and publish a self-contained HTML overview.
2. **`personal_agent/` (Personal pALS Environment):** A strictly local assistant for a person living with ALS (**pALS**) providing interactive ALS dialogue, private multi-format file/folder investigation, and a localhost web GUI.

## Inputs
- **Public external sources (for `central/`):** Live web search, PubMed, Europe PMC, ClinicalTrials.gov, ALS reversal registries (`alsreversals.com`, ALSUntangled), and clinical guidelines.
- **Private user inputs (for `personal_agent/`):** Natural-language ALS questions, local files/folders (PDF, Word, Excel, OpenDocument, Google Workspace exports), strictly read-only Google Drive folders, and pasted notes.
- **Configuration files:** Per-agent `instructions.md` files under `central/agents/`, `requirements.txt`, and local gitignored `personal_agent/.env`.

## Outputs
- **Central knowledge artifacts (`central/output/`, gitignored):**
  - `als_causes.json` — Ranked probable causes and biological mechanisms of ALS.
  - `als_reversals.json` & `als_reversals.md` — Individual ALS reversals directory from `healingals.org/als-reversals/` with each person's documented recovery approach (or explicit unknown marker) and Dr. Bedlack cross-reference.
  - `promising_treatments.json` & `promising_treatments.md` — Promising treatments, supplements, ST.A.R./R.O.A.R. cohorts, ALSUntangled reviews, and ClinicalTrials.gov studies (Dr. Bedlack).
  - `correlation_analysis.json` & `correlation_analysis.md` — 3-source Top-10 plausibility-ranked correlations across causes, individual reversals, and promising treatments.
  - `practical_suggestions.json` & `practical_suggestions.md` — 5 plain-language, cautiously framed practical pointers ranked by HealingALS frequency first, then clinical strength.
  - `latest_als_news.json`, `latest_als_news.md` & `news.html` — Independent daily 1-minute live surf of the latest 20–25 ALS postings (last 30 days), labeled `Curated` vs. `Community / Uncurated`.
  - `als_overview.html` (+ subpages `pointers.html`, `causes.html`, `reversals.html`, `treatments.html`, `correlations.html`, `transparency.html`) — Multi-page HTML5 research site.
- **Published GitHub Pages site (`docs/*.html`):** 8-page static site automatically refreshed weekly (`weekly-update.yml`) and daily for `docs/news.html` (`daily-news.yml`), with privacy-friendly cookie-free GoatCounter analytics.
- **Local personal outputs (`personal_agent/data/`, gitignored):** Interactive browser responses and optional saved JSON investigation reports (`personal_agent/data/analyses/`).

## Responsibilities / Tasks
- Maintain a strict architectural separation between global public research (`central/`) and local personal health context (`personal_agent/`).
- Keep every subsystem and agent documented with a co-located `SPEC.md` describing its contracts and guardrails.
- Provide reproducible, one-command startup paths (`run_all.bat` / `run_all.sh` for `central/`; `personal_agent/run_personal_agent.bat` or `python personal_agent/app/server.py` for `personal_agent/`).
- Preserve human-in-the-loop review by experienced medical professionals and treating neurologists.

## Interfaces / Dependencies
- **Child specifications:**
  - [central/SPEC.md](central/SPEC.md) — Central Agent Network orchestration & outputs.
  - [personal_agent/SPEC.md](personal_agent/SPEC.md) — Personal pALS Environment & data boundaries.
  - [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) — Top-level Mermaid system architecture overview.
- **Cross-zone interface:** `personal_agent/` reads `central/output/*.json` opportunistically in read-only mode (or a configured future HTTP knowledge endpoint) and falls back cleanly to a local stub when central snapshots are absent.
- **Runtime dependencies:** Python 3.10+; `central/` uses packages in `requirements.txt` (`ddgs`, `httpx`, `beautifulsoup4`, `pydantic`, `rich`); `personal_agent/` uses only the Python standard library.

## Guardrails / Privacy Rules
- **No fabricated data (anti-hallucination):** Every scientific count, case, trial, and excerpt must trace directly to a verified live source. Unknown or HIPAA-restricted records must be explicitly labeled `Not publicly specified`.
- **Correlation is not causation:** Statistical associations, N=1 case reports, and document keyword overlaps are presented strictly as research hypotheses—never as proven causal mechanisms or medical prescriptions.
- **Do not sum overlapping cohorts:** Substudies within the same reversal registry (e.g., ST.A.R.-1, ST.A.R.-2, StARLiTE) overlap and must never be added together.
- **Strict local privacy boundary:** Raw personal documents, personal identifiers, OAuth tokens, and saved personal analyses never leave the local machine to `central/` and are excluded from Git via `.gitignore` and `personal_agent/.gitignore`.
- **Medical disclaimer:** All reports and UI views must clearly state that outputs are informational only and do not constitute medical advice or diagnosis.
