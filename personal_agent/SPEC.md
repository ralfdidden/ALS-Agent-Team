# Specification — Personal pALS Environment (`personal_agent/`)

## Purpose
Provides a standalone, strictly local, privacy-first personal assistant for a person living with ALS (**pALS**). It combines ordinary interactive ALS dialogue, private multi-format file/folder investigation (including strictly read-only Google Drive folders), and a lightweight localhost web GUI—while isolating all personal data from the Central Agent Network and version control.

## Inputs
- **User dialogue prompts:** Natural-language ALS questions entered in the local web GUI (`POST /api/ask`).
- **Private user files & notes:** Uploaded files/folders, local folder paths, strictly read-only Google Drive folder IDs/URLs, individual Google links (metadata only), and pasted personal excerpts (`POST /api/analyze`).
- **Local configuration (gitignored):** `personal_agent/.env` (optional read-only Google Drive token/Picker client IDs and optional `GEMINI_API_KEY` / `GEMINI_MODEL` / `GEMINI_MAX_CONTEXT_CHARS`; secret-free template at `personal_agent/.env.example`). Users may alternatively supply a Gemini API key in-browser via the **✨ Gemini AI Settings** panel (`localStorage`, never committed to Git).
- **Central knowledge snapshots (read-only):** `central/output/als_causes.json`, `als_reversals.json`, and `correlation_analysis.json` (or an optional `--central-url` HTTP endpoint).

## Outputs
- **Interactive web GUI (`http://127.0.0.1:8080` and client-side `personal_agent/app/static/personal.html` mirrored to `docs/personal.html`):**
  - On-demand personal analysis generated strictly in browser/local memory (personal reports are **never** committed to Git).
  - **Conditional Timeline** (rendered when dated records are present): ALSFRS-R disease course chart & events, Treatments/Medications, and Measurements (FVC, weight, climate/indoor sensors, sleep/HRV, labs).
  - **Context-Aware Practical Suggestions** (cross-referenced with `correlation_analysis.json`): Climate & Indoor Environment, Geographic/Regional Factors, Medication & Supplements, Nutrition & Weight, Sleep/Breathing/Stress, and Labs/Genetics.
  - File audit table (analyzed vs. skipped/unreadable), live Q&A cards, **Copy results to clipboard** AI-ready Markdown export on Tab 1, Google Sheets CSV download, and local Print/Save PDF option.
- **Optional saved local reports (`personal_agent/data/analyses/analysis_<timestamp>.json`, gitignored):** Written only when the user opts in via UI toggle.
- **Optional Drive cache (`personal_agent/data/drive_cache/`, gitignored):** Written only when `GOOGLE_DRIVE_LOCAL_CACHE=true`.

## Responsibilities / Tasks
Organizes personal assistance cleanly into three documented components:
1. **Interactive Dialogue (`personal_agent/dialogue/`):** Answers pALS questions, redacts personal identifiers before central lookups, bridges to `central/output/` snapshots, and falls back gracefully to a local stub.
2. **Private Data Investigation (`personal_agent/private_data/`):** Applies unified file allowlist/skip rules, parses PDF/Office/OpenDocument/Google export formats locally, enforces strictly read-only Google Drive access, and compares detected themes against Central Knowledge.
3. **Personal Web GUI & Local Server (`personal_agent/app/`):** Serves the localhost HTTP API and browser interface using only the Python standard library.

## Interfaces / Dependencies
- **Component specifications:**
  - [dialogue/SPEC.md](dialogue/SPEC.md) — Interactive dialogue & Central Knowledge client.
  - [private_data/SPEC.md](private_data/SPEC.md) — Private multi-format document & read-only Drive investigation.
  - [app/SPEC.md](app/SPEC.md) — Local web GUI & HTTP server.
  - [ARCHITECTURE.md](ARCHITECTURE.md) — Component & privacy-boundary Mermaid overview.
- **Launch entry points:** `personal_agent/run_personal_agent.bat` (Windows), `personal_agent/run_personal_agent.sh` (Linux/macOS), or `python personal_agent/app/server.py` (cross-platform).
- **Dependencies:** Zero required third-party packages (Python 3.10+ standard library only; optional `pypdf` acceleration if installed).

## Guardrails / Privacy Rules
- **Strict local boundary:** Personal files, Drive caches, saved analysis JSONs, and `.env` credentials remain strictly inside `personal_agent/data/` and `personal_agent/.env`, excluded from Git by `personal_agent/.gitignore` and root `.gitignore`.
- **Localhost binding by default:** Server binds exclusively to `127.0.0.1` unless explicitly overridden via `--host`.
- **Privacy-minimized central queries:** Raw personal records, names, emails, phone numbers, dates, and Drive tokens are never forwarded to the Central Agent Network.
- **Strict read-only Google Drive enforcement:** Only OAuth scope `https://www.googleapis.com/auth/drive.readonly` and allowlisted `GET /drive/v3/files...` requests are permitted; all write scopes and mutating methods are hard-blocked (`HTTP 403`).
- **Clinical safety:** Outputs are informational hypotheses and care-team discussion prompts—never medical diagnoses, prescriptions, or proof of causation.
