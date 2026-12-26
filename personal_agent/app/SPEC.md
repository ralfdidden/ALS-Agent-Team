# Specification — Personal Web GUI & Local HTTP Server (`personal_agent/app/`)

## Purpose
Serves the lightweight, zero-dependency localhost web interface and JSON HTTP API for the **Personal pALS Environment**, giving pALS users an accessible browser GUI for both **Interactive ALS Dialogue** and **Private Files / Folder Investigation**.

## Inputs
- **CLI arguments (`server.py`):**
  - `--host` (default: `127.0.0.1` — localhost only for privacy).
  - `--port` (default: `8080`).
  - `--central-output` (default: `central/output/`).
  - `--central-url` (optional future Central Agent Network HTTP base URL).
- **HTTP requests:**
  - `GET /` or `/index.html` — Load the localhost dialogue & investigation web GUI.
  - `GET /personal.html` — Load the standalone client-side Personal Timeline & Practical Suggestions web app (also published empty to `docs/personal.html` for GitHub Pages).
  - `GET /api/central-data/<filename>` — Serve public read-only Central JSON snapshots (`correlation_analysis.json`, `practical_suggestions.json`, `promising_treatments.json`, `als_causes.json`) to `personal.html`.
  - `GET /api/health` — Retrieve server status, active endpoints, supported extensions, Drive scope, Central hook status, and non-secret Gemini AI status (`ai_configured`, `ai_model`, `ai_config_source` — never exposes the API key).
  - `GET /api/drive/config` — Retrieve non-secret Google Picker configuration (`api_key`, `client_id`, `app_id`, `scope`, `default_folder`).
  - `POST /api/ask` — JSON `{question, include_central, include_web?, local_context?, use_ai?, gemini_api_key?, gemini_model?, conversation_history?}` for interactive ALS dialogue.
  - `POST /api/drive/list` — JSON `{drive_folder, drive_access_token?, include_subfolders}` for read-only Drive folder preview.
  - `POST /api/analyze` — JSON `{files, folder_path, drive_folder, drive_access_token?, include_subfolders, google_links, pasted_notes, save_local_report, use_ai?, gemini_api_key?, gemini_model?}` (25 MB max request cap).

## Outputs
- **HTML UI (`app/static/index.html`):** Self-contained, responsive two-tab web application:
  - Tab 1 (`Interactive ALS Dialogue`): Prompt composer, central-forwarding toggle, example prompt chips, and live Q&A cards with source citations, caveats, and sanitized query trace.
  - Tab 2 (`Investigate Private Files / Folder`): Subfolder recursion toggle, local file/folder picker (with client-side pre-filtering), read-only Google Drive folder picker & preview, local folder path input, Google links/notes inputs, optional local JSON save toggle, and 4-section investigation output (probable causes, care-team suggestions, included/skipped file tables + sources, and caveats).
- **JSON API responses:** Always returns `application/json` with `Cache-Control: no-store` for all `/api/*` paths, including structured JSON error responses (`400`, `403`, `404`, `413`, `500`).

## Responsibilities / Tasks
1. Boot `ThreadingHTTPServer` bound to `127.0.0.1:8080` (`server.py`) with `PERSONAL_ROOT` added to `sys.path`.
2. Route dialogue requests to `dialogue.CentralKnowledgeClient` and private data / Drive requests to `private_data.PersonalDocumentAnalyzer` and `private_data.GoogleDriveReadOnlyClient`.
3. Enforce request size caps (25 MB), JSON validation, and consistent JSON error handling on all `/api/*` routes.
4. Render all API output safely in `static/index.html` using HTML escaping (`esc()`) and surface connection status and stale-server checks automatically via `/api/health`.

## Interfaces / Dependencies
- **Files:** `personal_agent/app/server.py`, `personal_agent/app/static/index.html`, `personal_agent/app/__init__.py`.
- **Internal dependencies:**
  - `personal_agent/dialogue/knowledge_client.py` (`CentralKnowledgeClient`, `DEFAULT_CENTRAL_OUTPUT_DIR`).
  - `personal_agent/private_data/document_analyzer.py` (`PersonalDocumentAnalyzer`, `SUPPORTED_EXTENSIONS`).
  - `personal_agent/private_data/drive_client.py` (`GoogleDriveReadOnlyClient`, `load_drive_config`, `READONLY_SCOPE`, exceptions).
- **Launcher:** `personal_agent/run_personal_agent.bat` (or `python personal_agent/app/server.py`).
- **Dependencies:** Python standard library only (`http.server`, `json`, `argparse`, `urllib.parse`, `pathlib`); optional browser-loaded Google Picker scripts only when the user clicks **Pick Drive Folder**.

## Guardrails / Privacy Rules
- **Localhost-first exposure:** Defaults to `127.0.0.1` so personal medical data is never exposed to a local network unless the user explicitly overrides `--host`.
- **No secret leakage:** `/api/drive/config` exposes only public Picker identifiers (`public_picker_config()`) and never returns `GOOGLE_DRIVE_ACCESS_TOKEN`.
- **Read-only Drive enforcement in UI & API:** Browser Picker requests strictly `https://www.googleapis.com/auth/drive.readonly`, keeps session tokens in memory only, and maps backend `DriveReadOnlyViolationError` directly to HTTP `403`.
- **No-store caching & XSS protection:** API responses set `Cache-Control: no-store`, and all user/API strings rendered in `index.html` pass through `esc()`.
