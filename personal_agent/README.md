# Personal pALS Environment (`personal_agent/`)

A lightweight, standalone **Personal Agent** subproject for a person living with ALS (**pALS**). It combines interactive ALS dialogue, strictly local multi-format private file & folder investigation, and a zero-dependency localhost web GUI with a strict privacy boundary: personal files and saved analysis outputs stay local in `personal_agent/data/` (ignored by Git via `personal_agent/.gitignore`), while targeted, privacy-minimized knowledge lookups bridge to the **Central Agent Network** (`central/output/` or a future Central HTTP endpoint).

See [SPEC.md](SPEC.md) and [ARCHITECTURE.md](ARCHITECTURE.md) for detailed component specifications and boundaries.

## Subproject Structure

```text
personal_agent/
├── SPEC.md                    # Personal environment specification & privacy boundaries
├── README.md                  # Setup, usage, and local testing guide
├── ARCHITECTURE.md            # Component & privacy-boundary Mermaid diagram
├── .gitignore                 # Keeps data/*, .env, and OAuth tokens out of Git
├── .env.example               # Template for Read-Only Google Drive & optional Gemini AI config (no secrets)
├── run_personal_agent.bat     # Windows quick launcher for the local web GUI
├── dialogue/                  # Component 1: Interactive dialogue with pALS
│   ├── SPEC.md
│   ├── __init__.py
│   ├── gemini_client.py       # Zero-dependency Gemini REST client (env/UI key, bounded context, cost est.)
│   └── knowledge_client.py    # Privacy sanitizer + Central Knowledge bridge / stub + optional Gemini AI
├── private_data/              # Component 2: Private multi-format data investigation
│   ├── SPEC.md
│   ├── __init__.py
│   ├── document_analyzer.py   # Local parser & central-knowledge pattern comparator
│   ├── drive_client.py        # Strict read-only Google Drive v3 client (drive.readonly, GET-only)
│   └── file_rules.py          # Explicit allowlist & graceful skip rules
├── app/                       # Component 3: Local Web GUI & HTTP server for pALS
│   ├── SPEC.md
│   ├── __init__.py
│   ├── server.py              # Zero-dependency local HTTP server (Python stdlib)
│   └── static/
│       └── index.html         # Interactive ALS Dialogue & Private Investigation UI
└── data/                      # Local personal data, optional Drive cache & saved analyses (gitignored)
```

## Quick Start (Local Web GUI)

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

## Testing Private Document & Folder Investigation Locally

1. Start the local server and open **http://127.0.0.1:8080**.
2. Click the **"2. Investigate Private Files / Folder"** tab.
3. Provide inputs in any combination:
   - **Include subfolders toggle (on by default):** Recursively scans subfolders for browser-picked folders, local folder paths, and Google Drive folders (with `nextPageToken` pagination). Uncheck it in the UI to scan only the selected top-level folder.
   - **Explicit allowlist & graceful skipping:** Supports **PDF** (`.pdf`), **Excel** (`.xlsx`, `.xls`), **Word** (`.docx`, `.doc`), and **Google Docs/Sheets/Slides** formats/exports (`.gdoc`, `.gsheet`, `.gslides`, `.pptx`, `.odt`, `.ods`, `.odp`, plus live read-only Drive exports). Temporary files (`~$...`, `.tmp`, `.bak`), hidden/system files (`.DS_Store`, `Thumbs.db`, `desktop.ini`, dot-folders), other extensions (e.g., `.png`, `.zip`), and corrupt/unreadable files are automatically skipped per file without interrupting the rest of the investigation.
   - **Enter a local folder path** (for example, place mixed sample files in `personal_agent/data/sample_docs` and enter `personal_agent/data/sample_docs` — the folder is gitignored automatically).
   - **Paste Google Docs/Sheets/Slides links** (kept strictly local; export as `.pdf`, `.docx`, or `.xlsx` or use the read-only Google Drive folder selector for full local text extraction).
   - **Paste notes/excerpts** directly (e.g., genetic markers like `SOD1`/`C9orf72`, `EMG`, `riluzole`, `curcumin`, `IGFBP7`, `pesticides`).
4. Optionally check **"Save local JSON analysis copy in `personal_agent/data/analyses/`"** (gitignored) and click **Start Local Investigation**.
5. Inspect the 4 output sections:
   - **1. Most Probable Cause / Pattern Comparison** *(hypothesis only — not a medical diagnosis)*
   - **2. Suggestions to Potentially Slow ALS** *(discussion options for your neurologist / ALS care team — not a prescription)*
   - **3. Source Citations & Central Knowledge Comparison** *(verified central citations + anonymized query trace + separate **Included Files** and **Skipped Files** tables with per-file skip reasons)*
   - **4. Nuance, Uncertainties & Medical Disclaimer** *(explicit correlation ≠ causation and data-gap notices)*

## Testing Read-Only Google Drive Folder Selection Locally

`personal_agent/` enforces strict **read-only** Google Drive access:
- Only OAuth scope `https://www.googleapis.com/auth/drive.readonly` is permitted. Write scopes (`drive`, `drive.file`, etc.) are rejected with HTTP `403` (`DriveReadOnlyViolationError`).
- The backend (`private_data/drive_client.py`) allows **only** HTTP `GET` requests to `/drive/v3/files` (list, `?alt=media` download, and `/export` for Google Docs/Sheets/Slides). All `POST`/`PUT`/`PATCH`/`DELETE` calls and mutating endpoints are hard-blocked.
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
4. Open tab **"2. Investigate Private Files / Folder"**, confirm the green **Read-Only Enforced · `drive.readonly`** badge, keep **"Include subfolders"** checked (or uncheck for top-level only), paste a Google Drive folder URL/ID (or pick one with **Pick Drive Folder**), click **Preview Files (Read-Only)** to verify paginated folder/subfolder listing, and click **Start Local Investigation**.
   - Google Docs are exported read-only as `.docx`, Google Sheets as `.xlsx`, Google Slides as `.pptx`, and native `.pdf`/`.docx`/`.xlsx`/`.odt`/`.ods`/`.odp` files are downloaded read-only directly into the local analyzer.

### Optional CLI Arguments
- `--host 127.0.0.1` — Bind address (default: localhost only for privacy).
- `--port 8080` — Port number (default: `8080`).
- `--central-output PATH` — Override path to `central/output/` JSON reports (falls back cleanly to local stub mode if missing).
- `--central-url URL` — Optional future HTTP base URL for the Central Agent Network knowledge query interface.

## Optional Gemini AI Assistant (Dialogue & Document Synthesis)

`personal_agent/` works out of the box with zero API keys using its deterministic rule-based engine. You can optionally enable **Google Gemini** (`gemini-2.5-flash` by default) for natural multilingual Q&A (with follow-up conversation history) and a **✨ Gemini AI Document Synthesis** card that interprets clinical nuances (such as negations in lab reports) and drafts neurologist discussion questions.

### Getting & Configuring a Gemini API Key
1. Open **[aistudio.google.com/apikey](https://aistudio.google.com/apikey)** and sign in with your Google account.
2. Click **Create API key** and attach it to your Google Cloud project (e.g. `ALS-Personal-Agent`, the same project used for Google Drive read-only setup).
3. *(Recommended for real medical documents)* Enable **Pay-as-you-go** billing in Google AI Studio so Google does not use your API prompts/documents for model training.
4. Configure the key in one of two ways (never commit keys to Git):
   - **Local `.env` file (recommended for regular use):** add to the gitignored `personal_agent/.env`:
     ```env
     GEMINI_API_KEY=<your_key>
     GEMINI_MODEL=gemini-2.5-flash
     GEMINI_MAX_CONTEXT_CHARS=40000
     ```
   - **Browser UI (easiest for family members / other users):** open **http://127.0.0.1:8080**, expand **✨ Gemini AI Settings**, paste a key, and click **Save in browser** (stored locally in `localStorage` only).

### Cost Controls & Usage Tracking
- Prompts are automatically capped (`GEMINI_MAX_CONTEXT_CHARS=40000`, ~10k tokens) with a bounded excerpt budget across documents, keeping typical analyses around a fraction of a cent with `gemini-2.5-flash`.
- Every AI response and document synthesis displays a live badge with exact token count and estimated USD cost.
- Official aggregated billing is visible in **Google AI Studio → Usage & Billing** (`https://aistudio.google.com/usage`) and **Google Cloud Console → Billing → Reports** (filtered on project `ALS-Personal-Agent`; Cloud Billing reports may lag a few hours).

## Privacy & Medical Disclaimer
- All personal files and saved reports inside `personal_agent/data/` are excluded from Git via `personal_agent/.gitignore`.
- Pattern comparisons and correlations do **not** prove causation, do **not** establish a medical diagnosis, and do **not** replace advice from a treating neurologist or multidisciplinary ALS clinic.
