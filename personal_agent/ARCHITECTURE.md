# Architecture Overview — Personal pALS Environment (`personal_agent/`)

This document defines the component architecture and privacy boundaries of the **Personal pALS Environment**. It separates interactive ALS dialogue, private multi-format file/folder investigation, and the local web GUI into three clean, documented components while keeping all personal data strictly local.

For detailed specifications, see [SPEC.md](SPEC.md), [agents/document_extraction/SPEC.md](agents/document_extraction/SPEC.md), [agents/virtual_timeline/SPEC.md](agents/virtual_timeline/SPEC.md), [agents/timeline_evaluation/SPEC.md](agents/timeline_evaluation/SPEC.md), [agents/ai_synthesis/SPEC.md](agents/ai_synthesis/SPEC.md), [agents/als_dialogue/SPEC.md](agents/als_dialogue/SPEC.md), and the central [BPMN 2.0 System Process Diagram](../docs/bpmn_process.png).

## Dedicated Workflow Agents (`personal_agent/agents/`)

Mirroring `central/agents/`, the personal workflow is organized into 5 dedicated agents:
1. **`agents/document_extraction/` (`DocumentExtractionAgent`):** Per-document extraction with timestamp caching (`file_manifest.json`) and sibling `.json` `ignore` sidecars → `data/pipeline/step1_documents/*.json`.
2. **`agents/virtual_timeline/` (`VirtualTimelineAgent`):** Merges all Stage-1 JSONs onto one chronological virtual timeline with cross-study `parameter_series` → `data/pipeline/step2_timeline/virtual_timeline.json`.
3. **`agents/timeline_evaluation/` (`TimelineEvaluationAgent`):** Evaluates parameter trends and temporal co-occurrences → `data/pipeline/step3_evaluation/timeline_evaluation.json`.
4. **`agents/ai_synthesis/` (`AISynthesisAgent`):** Optional bounded Gemini AI synthesis (`gemini-3.5-flash-lite`) strictly focused on ALS for pALS users.
5. **`agents/als_dialogue/` (`ALSDialogueAgent`):** Interactive Tab 2 dialogue with PII sanitization, Central Knowledge, live web lookup, Tab 1 local context, and optional Gemini AI chat history.

## Component & Privacy-Boundary Diagram

```mermaid
flowchart LR
    %% Primary human user
    PALS["pALS — Person Living with ALS"]

    %% System boundary: Personal pALS Environment (Local Only)
    subgraph PersonalEnv["personal_agent/ — Personal pALS Environment (Local Machine)"]
        WebGUI["app/static/index.html\nWeb GUI (Dialogue & Private Investigation)"]
        Server["app/server.py\nLocalhost HTTP Server (127.0.0.1:8080)"]
        Dialogue["dialogue/knowledge_client.py\nInteractive Dialogue & PII Sanitizer"]
        Analyzer["private_data/document_analyzer.py\nMulti-Format Parser & Theme Comparator"]
        Rules["private_data/file_rules.py\nAllowlist & Graceful Skip Rules"]
        DriveClient["private_data/drive_client.py\nStrict Read-Only Drive Client (GET-only)"]
        LocalStore[("data/ (gitignored)\nPrivate Files, Optional Cache & Saved Reports")]

        WebGUI <--> Server
        Server --> Dialogue
        Server --> Analyzer
        Server --> DriveClient
        Analyzer --> Rules
        Analyzer --> DriveClient
        DriveClient --> Rules
        Analyzer --> LocalStore
        DriveClient -. "optional local cache" .-> LocalStore
    end

    %% External systems
    GoogleDrive["Google Drive Folder\nStrict Read-Only (drive.readonly)"]
    CentralNetwork[("central/output/\nCentral Agent Network Knowledge")]

    %% Interactions
    PALS <--> WebGUI
    DriveClient -. "read-only GET only" .-> GoogleDrive
    Dialogue -. "privacy-minimized lookup" .-> CentralNetwork
    Analyzer -. "local read-only comparison" .-> CentralNetwork

    %% Accessible styling for light and dark themes
    classDef actor fill:#e2e8f0,stroke:#334155,color:#0f172a,stroke-width:1.5px;
    classDef comp fill:#eff6ff,stroke:#1d4ed8,color:#0f172a,stroke-width:1.5px;
    classDef external fill:#f0fdfa,stroke:#0f766e,color:#0f172a,stroke-width:1.5px;
    classDef local fill:#fffbeb,stroke:#b45309,color:#0f172a,stroke-width:1.5px;
    classDef readonly fill:#ecfdf5,stroke:#047857,color:#0f172a,stroke-width:1.5px;

    class PALS actor;
    class WebGUI,Server,Dialogue,Analyzer,Rules,DriveClient comp;
    class CentralNetwork external;
    class LocalStore local;
    class GoogleDrive readonly;
```

## Functional Component Summary

| Component | Path | Primary Modules | Brief Description |
| --- | --- | --- | --- |
| **1. Interactive Dialogue** | `personal_agent/dialogue/` | `knowledge_client.py`, `gemini_client.py` | Handles interactive ALS questions, strips common PII (`sanitize_for_central`), queries Central Knowledge snapshots (`als_causes.json`, `als_reversals.json`, `correlation_analysis.json`), optionally synthesizes natural multilingual answers & follow-ups via the zero-dependency Gemini REST client (with bounded context and token/cost estimates), and falls back gracefully to the rule-based engine when no key is set. |
| **2. Private Data Investigation** | `personal_agent/private_data/` | `document_analyzer.py`, `drive_client.py`, `file_rules.py`, `timeline_extractor.py` | Locally ingests PDF, Excel (`.xlsx`/`.xls`), Word (`.docx`/`.doc`), and Google Docs/Sheets/Slides formats/exports from uploads, local folders, or strictly read-only Google Drive folders; gracefully skips temporary/hidden/unsupported/unreadable files; extracts timelines; compares detected themes against Central Knowledge; and optionally runs a bounded Gemini AI document synthesis. |
| **3. Personal Web GUI & Server** | `personal_agent/app/` | `server.py`, `static/index.html` | Zero-dependency localhost HTTP server (`127.0.0.1:8080`) exposing `/api/health`, `/api/ask`, `/api/analyze`, `/api/drive/config`, and `/api/drive/list` alongside a two-tab browser interface. |

## Private Document Investigation Flow

When a pALS user provides personal files, a local folder, or a read-only Google Drive folder, all document parsing and normalization happen **strictly locally** inside `personal_agent/private_data/document_analyzer.py` (raw files never leave the user's machine to the Central Agent Network and are excluded from Git via `personal_agent/.gitignore`). Both local folders and Google Drive folders iterate **recursively through subfolders by default** (with an optional UI toggle to restrict scanning to the top-level folder only). For Google Drive folders, `personal_agent/private_data/drive_client.py` follows `nextPageToken` pagination and fetches files strictly via read-only `GET` requests (exporting Google Docs → `.docx`, Google Sheets → `.xlsx`, Google Slides → `.pptx`, and reading native files with `?alt=media`) before passing bytes directly into the local parser. Normalized signals are compared against Central Knowledge to produce two clearly caveated outputs:

1. **Most Probable Cause / Pattern Comparison *(Hypothesis Only — Not Proof of Causation)***
   - Maps keywords, biomarkers, genetic findings, environmental exposures, or clinical notes found in personal documents against the ranked probable causes in the Central Knowledge Base.
   - Presents the top pattern overlap(s) transparently as **research hypotheses / pattern comparisons**—explicitly noting that pattern overlap does **not** prove causation, does **not** establish a medical diagnosis, and that ~90% of ALS cases are sporadic with no single proven cause.
2. **Suggestions to Potentially Slow ALS Progression *(Discussion Options — Not a Medical Prescription)***
   - Surfaces research-backed topics, clinical trial leads (e.g., ST.A.R. / R.O.A.R. studies), standard-of-care checkpoints, and explicitly flagged caveats/refuted interventions (such as Lunasin `NCT02709330`) tailored to themes found in the documents.
   - Explicitly framed as **options and questions to discuss with a neurologist or multidisciplinary ALS care team**, never as autonomous medical advice or treatment prescriptions.

## Read-Only Google Drive Boundary & Safeguards

To ensure personal Google Drive data can **never** be modified, deleted, or accidentally committed to version control, the following boundary controls are enforced in code inside `personal_agent/`:

- **Exclusive OAuth scope (`drive.readonly`):** `personal_agent/private_data/drive_client.py` (`validate_scope`) and the browser Picker integration in `personal_agent/app/static/index.html` exclusively permit `https://www.googleapis.com/auth/drive.readonly`. Any broader or write-capable scope (such as `drive` or `drive.file`) raises `DriveReadOnlyViolationError` and returns HTTP `403`.
- **Backend write-action blocklist & allowlist:** `enforce_readonly_request()` only permits HTTP `GET` requests to `https://www.googleapis.com` matching `^/drive/v3/files(?:/[A-Za-z0-9_-]+(?:/export)?)?$`. All non-`GET` methods (`POST`, `PUT`, `PATCH`, `DELETE`) and mutating paths (`/upload/`, `/permissions`, `/copy`, `/comments`, `/revisions`) are hard-blocked before any network call is attempted.
- **No secrets or fetched data in Git:** Credentials/tokens live only in `personal_agent/.env` (or in-memory browser Picker session tokens) and optional local cache files live strictly inside `personal_agent/data/drive_cache/`. Both are excluded from version control by `personal_agent/.gitignore`; only the secret-free template `personal_agent/.env.example` is tracked.

## Privacy & Separation of Concerns

- **Local-only personal boundary:** Personal files, uploaded copies, optional Drive cache (`personal_agent/data/drive_cache/`), and optional saved analysis reports (`personal_agent/data/analyses/`) stay exclusively inside `personal_agent/data/`, excluded from Git via `personal_agent/.gitignore`.
- **Privacy-minimized central queries:** Only anonymized, topic-level knowledge lookups interact with the Central Agent Network—never raw medical records, Drive tokens, patient names, or personal identifiers.
- **Decoupled integration:** `personal_agent/` runs completely independently on `http://127.0.0.1:8080`, bridging opportunistically to `central/output/` when present and falling back gracefully to a local stub otherwise.
