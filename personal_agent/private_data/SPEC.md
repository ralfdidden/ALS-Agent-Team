# Specification — Private Data Investigation Component (`personal_agent/private_data/`)

## Purpose
Investigates private pALS documents and folders strictly on the user's local machine across multiple file formats—including local uploads, local directory trees, and strictly read-only Google Drive folders—extracts relevant ALS research themes, and compares them against the Central Agent Network knowledge base without exposing raw personal files.

## Inputs
- **Local browser uploads (`uploaded_files`):** Base64-encoded files or browser-picked folder trees (`webkitRelativePath`).
- **Local folder path (`folder_path`):** Directory or single file read directly on the local machine (recursive subfolders enabled by default; capped at 100 files and depth 10).
- **Google Drive folder (`drive_folder`, optional `drive_access_token`):** Folder URL or Folder ID accessed strictly read-only via `drive.readonly` with `nextPageToken` pagination and recursive subfolder support (capped at 100 files, 50 folders, depth 10, 25 pages/folder).
- **Google links & pasted notes (`google_links`, `pasted_notes`):** Cloud links recorded as metadata only (never fetched externally); pasted notes normalized locally in memory.
- **Options:** `include_subfolders` (default `True`), `save_local_report` (default `False`).
- **Central snapshots (read-only):** `central/output/als_causes.json`, `als_reversals.json`, and `correlation_analysis.json`.

## Outputs
- **`AnalysisReport` dataclass (serialized to JSON for `POST /api/analyze`):**
  - `documents_processed` — Table of included files (`name`, `file_format`, `origin`, `status`, `char_count`, `note`).
  - `skipped_files` — Structured list of `SkippedFile` items (`temporary_file`, `hidden_or_system_file`, `unsupported_format`, `file_too_large`, `read_or_parse_error`) skipped cleanly without aborting the batch.
  - `file_summary` — Counts of included, skipped, and total seen items.
  - `detected_themes` — Domain signal categories matched in extracted text (`genetic`, `environmental`, `climate_indoor`, `geographic_regional`, `oxidative`, `glutamate`, `protein`, `immune_mimicker`, `supplements_lifestyle`).
  - `timeline` — Conditional chronological timeline (`alsfrs_points`, `treatments`, `measurements`) extracted strictly from dated personal files when available.
  - `contextual_suggestions` — Context-aware practical pointers (climate/indoor, geographic, medication/supplements, nutrition/weight, sleep/breathing, labs/genetics) matched against `correlation_analysis.json`.
  - `probable_causes` — Ranked `CauseHypothesisMatch` items comparing document overlap against Central Causes.
  - `slowing_suggestions` — Care-team `SlowingSuggestion` discussion topics (including explicit warnings on refuted/N=1 protocols).
  - `sources`, `anonymized_topic_query`, `loaded_central_reports`, `caveats_and_nuance`, and optional `saved_report_path`.
- **Google Drive folder preview (`DriveFolderListing` for `POST /api/drive/list`):** Included vs. skipped file preview before analysis.

## Responsibilities / Tasks
1. **Allowlist & skip enforcement (`file_rules.py`):** Allow `.pdf`, `.xlsx`, `.xls`, `.docx`, `.doc`, `.pptx`, `.odt`, `.ods`, `.odp`, `.gdoc`, `.gsheet`, `.gslides`, and native Google Docs/Sheets/Slides MIME types (12 MB per-file cap); automatically skip temp/lock files (`~$...`, `.tmp`, `.bak`), hidden/system files (`.DS_Store`, `Thumbs.db`, `desktop.ini`, dot-folders), unsupported formats, and oversized/unreadable files per item.
2. **Strict read-only Google Drive access (`drive_client.py`):** Load `.env` config, validate scope (`drive.readonly` only), enforce `GET`-only requests to allowlisted `/drive/v3/files` endpoints, paginate/recurse folders, export Google Workspace docs read-only, and optionally cache inside gitignored `personal_agent/data/drive_cache/`.
3. **Local multi-format text extraction (`document_analyzer.py`):** Parse `.docx`/`.xlsx`/`.pptx`/`.odt`/`.ods`/`.odp` ZIP/XML, `.pdf` streams (with optional `pypdf` fast path), legacy `.doc`/`.xls` best-effort runs, and `.gdoc`/`.gsheet`/`.gslides` shortcut metadata locally using stdlib.
4. **Central comparison & report assembly (`PersonalDocumentAnalyzer.analyze`):** Match extracted signals against central JSON snapshots (or local stub baseline) and optionally persist JSON copies exclusively under `personal_agent/data/analyses/`.

## Interfaces / Dependencies
- **Modules:**
  - `personal_agent/private_data/file_rules.py` — Unified allowlist & skip classifier.
  - `personal_agent/private_data/drive_client.py` — `GoogleDriveReadOnlyClient`, `load_drive_config`, `validate_scope`, `enforce_readonly_request`.
  - `personal_agent/private_data/document_analyzer.py` — `PersonalDocumentAnalyzer`, `extract_document_bytes`.
- **Internal dependencies:** `personal_agent/dialogue/knowledge_client.py` (`DEFAULT_CENTRAL_OUTPUT_DIR`, `MEDICAL_DISCLAIMER`, `PERSONAL_ROOT`, `SourceCitation`, `sanitize_for_central`).
- **Primary caller:** `personal_agent/app/server.py` (`GET /api/drive/config`, `POST /api/drive/list`, `POST /api/analyze`).
- **Runtime dependencies:** Python stdlib only (optional `pypdf` if installed).

## Guardrails / Privacy Rules
- **Zero raw-file egress:** Personal document text, uploaded bytes, and local folder contents never leave the local machine; only theme-level anonymized query strings are logged.
- **Hard-blocked Google Drive writes:** `validate_scope()` rejects any scope other than `https://www.googleapis.com/auth/drive.readonly`, and `enforce_readonly_request()` blocks all non-`GET` HTTP verbs and non-allowlisted endpoints by raising `DriveReadOnlyViolationError` (`HTTP 403`).
- **Per-file fault isolation:** Malformed, encrypted, or unreadable files are caught individually and reported in `skipped_files` without failing the rest of the batch.
- **No secrets or personal data in Git:** `.env`, OAuth tokens, `data/drive_cache/`, and `data/analyses/` are excluded via `personal_agent/.gitignore`.
- **Hypothesis & discussion framing:** Cause overlaps are explicitly labeled as research hypotheses (not diagnoses) and slowing suggestions are framed strictly as neurologist/care-team discussion options (not prescriptions).
