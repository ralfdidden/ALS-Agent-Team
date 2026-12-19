# Personal pALS Environment (`personal_agent/`)

A lightweight, standalone **Personal Agent** subproject for a person living with ALS (**pALS**). It provides a local web-based ALS Q&A assistant (**UC1–UC3**) and a strictly local personal document & folder analyzer (**UC4**) with a clear privacy boundary: personal files and saved analysis outputs stay local in `personal_agent/data/` (ignored by Git via `personal_agent/.gitignore`), while targeted, anonymized knowledge lookups bridge to the **Central Agent Network** (`central/output/` or a future UC6 HTTP endpoint).

## Subproject Structure

```text
personal_agent/
├── .gitignore                 # Keeps data/*, .env, and OAuth tokens out of Git
├── .env.example               # Template for Read-Only Google Drive config (no secrets)
├── README.md                  # Setup, usage, and local testing guide
├── ARCHITECTURE.md            # Top-level Mermaid Use Case Diagram (UC1–UC4 + Read-Only Drive)
├── run_personal_agent.bat     # Windows quick launcher for the local web UI
├── app/
│   ├── __init__.py
│   ├── file_rules.py          # Explicit UC4 allowlist & skip rules (temp/hidden/system/unsupported)
│   ├── knowledge_client.py    # Privacy sanitizer + Central Network hook (local bridge + stub)
│   ├── drive_client.py        # Strict read-only Google Drive v3 client (drive.readonly, GET-only)
│   ├── document_analyzer.py   # UC4 local parser & central-knowledge pattern analyzer
│   ├── server.py              # Zero-dependency local HTTP server (Python stdlib)
│   └── static/
│       └── index.html         # Lightweight ALS Q&A (UC1–UC3) & Document/Drive Analysis (UC4) UI
└── data/                      # Local personal data, optional Drive cache & saved analyses (gitignored)
```

## Quick Start (Local Web UI)

No extra Python packages beyond the standard library are required.

**Windows (Command Prompt / PowerShell):**
```cmd
personal_agent\run_personal_agent.bat
```
or:
```powershell
.venv\Scripts\python.exe personal_agent\app\server.py
```

**macOS / Linux / Chromebook:**
```bash
python3 personal_agent/app/server.py
```

Open **http://127.0.0.1:8080** in your browser.

## Testing UC4 (Personal Document & Folder Analysis) Locally

1. Start the local server and open **http://127.0.0.1:8080**.
2. Click the **"2. Analyze Personal Files / Folder (UC4)"** tab.
3. Provide inputs in any combination:
   - **Include subfolders toggle (on by default):** Recursively scans subfolders for browser-picked folders, local folder paths, and Google Drive folders (with `nextPageToken` pagination). Uncheck it in the UI to scan only the selected top-level folder.
   - **Explicit allowlist & graceful skipping:** Supports **PDF** (`.pdf`), **Excel** (`.xlsx`, `.xls`), **Word** (`.docx`, `.doc`), and **Google Docs/Sheets/Slides** formats/exports (`.gdoc`, `.gsheet`, `.gslides`, `.pptx`, `.odt`, `.ods`, `.odp`, plus live read-only Drive exports). Temporary files (`~$...`, `.tmp`, `.bak`), hidden/system files (`.DS_Store`, `Thumbs.db`, `desktop.ini`, dot-folders), other extensions (e.g., `.png`, `.zip`), and corrupt/unreadable files are automatically skipped per file without interrupting the rest of the analysis.
   - **Enter a local folder path** (for example, place mixed sample files in `personal_agent/data/sample_docs` and enter `personal_agent/data/sample_docs` — the folder is gitignored automatically).
   - **Paste Google Docs/Sheets/Slides links** (kept strictly local; export as `.pdf`, `.docx`, or `.xlsx` or use the read-only Google Drive folder selector for full local text extraction).
   - **Paste notes/excerpts** directly (e.g., genetic markers like `SOD1`/`C9orf72`, `EMG`, `riluzole`, `curcumin`, `IGFBP7`, `pesticides`).
4. Optionally check **"Save local JSON analysis copy in `personal_agent/data/analyses/`"** (gitignored) and click **Start Local Analysis (UC4)**.
5. Inspect the 4 output sections:
   - **1. Most Probable Cause / Pattern Comparison** *(hypothesis only — not a medical diagnosis)*
   - **2. Suggestions to Potentially Slow ALS** *(discussion options for your neurologist / ALS care team — not a prescription)*
   - **3. Source Citations & Central Knowledge Comparison** *(UC2 citations + UC3 anonymized query trace + separate **Included Files** and **Skipped Files** tables with per-file skip reasons)*
   - **4. Nuance, Uncertainties & Medical Disclaimer** *(explicit correlation ≠ causation and data-gap notices)*

## Testing Read-Only Google Drive Folder Selection Locally

`personal_agent/` enforces strict **read-only** Google Drive access:
- Only OAuth scope `https://www.googleapis.com/auth/drive.readonly` is permitted. Write scopes (`drive`, `drive.file`, etc.) are rejected with HTTP `403` (`DriveReadOnlyViolationError`).
- The backend (`app/drive_client.py`) allows **only** HTTP `GET` requests to `/drive/v3/files` (list, `?alt=media` download, and `/export` for Google Docs/Sheets/Slides). All `POST`/`PUT`/`PATCH`/`DELETE` calls and mutating endpoints are hard-blocked.
- Credentials (`personal_agent/.env`, `token.json`, `credentials.json`) and optional cached files (`personal_agent/data/drive_cache/`) are excluded from Git via `personal_agent/.gitignore`.

### Setup Steps
1. Copy the secret-free template:
   ```powershell
   copy personal_agent\.env.example personal_agent\.env
   ```
2. Choose one of the two read-only authentication modes in `personal_agent/.env`:
   - **Option A — Read-Only Access Token (fastest for local testing):**
     - Mint a short-lived OAuth 2.0 access token (e.g., via Google OAuth 2.0 Playground) using **only** `https://www.googleapis.com/auth/drive.readonly`.
     - Set `GOOGLE_DRIVE_ACCESS_TOKEN=<your_readonly_token>` (and optionally `GOOGLE_DRIVE_DEFAULT_FOLDER=<folder_url_or_id>`).
   - **Option B — Interactive Google Drive Folder Picker in the browser:**
     - Create an OAuth Web Client ID (authorized JavaScript origin `http://127.0.0.1:8080`) and an API Key with the Google Picker API & Google Drive API enabled.
     - Set `GOOGLE_DRIVE_API_KEY`, `GOOGLE_DRIVE_CLIENT_ID`, and optionally `GOOGLE_DRIVE_APP_ID` in `personal_agent/.env`.
     - In the UI, click **Pick Drive Folder** — the browser requests strictly `https://www.googleapis.com/auth/drive.readonly` and keeps the session token in memory only.
3. Start the server (`personal_agent\run_personal_agent.bat` or `.venv\Scripts\python.exe personal_agent\app\server.py`) and open **http://127.0.0.1:8080**.
4. Open tab **"2. Analyze Personal Files / Folder (UC4)"**, confirm the green **Read-Only Enforced · `drive.readonly`** badge, keep **"Include subfolders"** checked (or uncheck for top-level only), paste a Google Drive folder URL/ID (or pick one with **Pick Drive Folder**), click **Preview Files (Read-Only)** to verify paginated folder/subfolder listing, and click **Start Local Analysis (UC4)**.
   - Google Docs are exported read-only as `.docx`, Google Sheets as `.xlsx`, Google Slides as `.pptx`, and native `.pdf`/`.docx`/`.xlsx`/`.txt`/`.csv` files are downloaded read-only directly into the local UC4 analyzer.

### Optional CLI Arguments
- `--host 127.0.0.1` — Bind address (default: localhost only for privacy).
- `--port 8080` — Port number (default: `8080`).
- `--central-output PATH` — Override path to `central/output/` JSON reports (falls back cleanly to local stub mode if missing).
- `--central-url URL` — Optional future HTTP base URL for the Central Agent Network UC6 interface.

## Privacy & Medical Disclaimer
- All personal files and saved reports inside `personal_agent/data/` are excluded from Git via `personal_agent/.gitignore`.
- Pattern comparisons and correlations do **not** prove causation, do **not** establish a medical diagnosis, and do **not** replace advice from a treating neurologist or multidisciplinary ALS clinic.
