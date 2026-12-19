# Architecture Overview — Personal pALS Environment (`personal_agent/`)

This document defines the top-level functional architecture of the **Personal pALS Environment (Personal Agent)**. It covers both the lightweight ALS Q&A dialogue assistant (**UC1–UC3**) and local analysis of personal documents or folders against the **Central Agent Network** knowledge base (**UC4**), while preserving a strict local privacy boundary.

## Top-Level Use Case Diagram: Personal pALS Environment

```mermaid
flowchart LR
    %% Primary human actor (outside the system boundary)
    ActorPALS["pALS - Person Living with ALS"]

    %% System boundary: Personal pALS Environment
    subgraph PersonalAgent["Personal pALS Environment - Personal Agent"]
        UC1(["UC1: Ask ALS Question and Receive Answer"])
        UC2(["UC2: Inspect Source Citations and Nuance"])
        UC3(["UC3: Connect to Central Knowledge Query"])
        UC4(["UC4: Provide and Analyze Personal Files or Folder"])

        UC1 -. "include" .-> UC2
        UC1 -. "uses" .-> UC3
        UC4 -. "include" .-> UC2
        UC4 -. "uses" .-> UC3
    end

    %% Local storage boundary and external services (outside the system boundary)
    LocalData["Local Personal Data - PDF, Excel, Word, Google exports, Folder"]
    GoogleDrive["Google Drive Folder - Strict Read-Only drive.readonly"]
    CentralNetwork["Central Agent Network"]

    %% Actor and external associations
    ActorPALS --> UC1
    ActorPALS --> UC2
    ActorPALS --> UC4
    UC4 --> LocalData
    UC4 -. "read-only GET only" .-> GoogleDrive
    UC3 -. "privacy-minimized query" .-> CentralNetwork

    %% Accessible styling for light and dark themes
    classDef actor fill:#e2e8f0,stroke:#334155,color:#0f172a,stroke-width:1.5px;
    classDef usecase fill:#eff6ff,stroke:#1d4ed8,color:#0f172a,stroke-width:1.5px;
    classDef external fill:#f0fdfa,stroke:#0f766e,color:#0f172a,stroke-width:1.5px;
    classDef local fill:#fffbeb,stroke:#b45309,color:#0f172a,stroke-width:1.5px;
    classDef readonly fill:#ecfdf5,stroke:#047857,color:#0f172a,stroke-width:1.5px;

    class ActorPALS actor;
    class UC1,UC2,UC3,UC4 usecase;
    class CentralNetwork external;
    class LocalData local;
    class GoogleDrive readonly;
```

## Use Case Summary

| ID | Name | Primary Actor | Involved Components / Interfaces | Brief Description |
| --- | --- | --- | --- | --- |
| **UC1** | Ask ALS Question and Receive Answer | pALS (Person Living with ALS) | Local Web UI (`app/static/index.html`), Local HTTP API (`POST /api/ask`) | Enables a pALS user to type an ALS-related question and receive a clear, structured answer covering general ALS information, suspected causes, documented reversals, or recovery correlations. |
| **UC2** | Inspect Source Citations and Nuance | pALS (Person Living with ALS) | Source & Caveat panels in Web UI, verified reference metadata from `knowledge_client.py` and `document_analyzer.py` | Displays where each claim originates (clickable links to PubMed, ClinicalTrials.gov, registries) alongside explicit nuance, missing data, and the caveat that correlation does not imply causation. |
| **UC3** | Connect to Central Knowledge Query | Personal Agent (triggered by UC1 / UC4) | `CentralKnowledgeClient` (`app/knowledge_client.py`), Privacy Sanitizer, Central Interface Hook (`central/output/` or future Central UC6 HTTP endpoint) | Strips unnecessary personal data from queries and retrieves verified knowledge from the Central Agent Network (falling back cleanly to a local stub when central data is not yet available). |
| **UC4** | Provide and Analyze Personal Files or Folder (Local or Read-Only Google Drive) | pALS (Person Living with ALS) | Document upload, local folder & Read-Only Google Drive folder picker UI (`app/static/index.html`), Local Analysis API (`POST /api/analyze`, `POST /api/drive/list`, `GET /api/drive/config`), `file_rules.py`, `GoogleDriveReadOnlyClient` (`app/drive_client.py`), `PersonalDocumentAnalyzer` (`app/document_analyzer.py`), `personal_agent/data/` | Lets the user provide personal files (PDF, Excel `.xlsx`/`.xls`, Word `.docx`/`.doc`, Google Docs/Sheets/Slides formats/exports), a local folder path, or a strictly **read-only** Google Drive folder (`drive.readonly`) for local ingestion, automatic skipping of temporary/hidden/unsupported/unreadable files without failing the batch, and comparison against the Central Knowledge Base. |

## Follow-Up Analysis Flow for UC4 (Personal Documents vs. Central Knowledge)

When a pALS user provides personal files, a local folder, or a read-only Google Drive folder in **UC4**, all document parsing and normalization happen **strictly locally** inside `personal_agent/app/document_analyzer.py` (raw files never leave the user's machine to the Central Agent Network and are excluded from Git via `personal_agent/.gitignore`). Both local folders and Google Drive folders iterate **recursively through subfolders by default** (with an optional UI toggle to restrict scanning to the top-level folder only). For Google Drive folders, `personal_agent/app/drive_client.py` follows `nextPageToken` pagination and fetches files strictly via read-only `GET` requests (exporting Google Docs → `.docx`, Google Sheets → `.xlsx`, Google Slides → `.pptx`, and reading native files with `?alt=media`) before passing the bytes directly into the local parser. The normalized signals are then compared against the Central Knowledge Base (**UC1–UC3** outputs via **UC3**, or a local stub fallback) to produce two clearly caveated outputs:

1. **Most Probable Cause / Pattern Comparison *(Hypothesis Only — Not Proof of Causation)***
   - Maps keywords, biomarkers, genetic findings, environmental exposures, or clinical notes found in the personal documents against the ranked probable causes in the Central Knowledge Base.
   - Presents the top pattern overlap(s) transparently as **research hypotheses / pattern comparisons**—explicitly noting that pattern overlap does **not** prove causation, does **not** establish a medical diagnosis, and that ~90% of ALS cases are sporadic with no single proven cause.
2. **Suggestions to Potentially Slow ALS Progression *(Discussion Options — Not a Medical Prescription)***
   - Surfaces research-backed topics, clinical trial leads (e.g., ST.A.R. / R.O.A.R. studies), standard-of-care care-team checkpoints, and explicitly flagged caveats/refuted interventions (such as Lunasin `NCT02709330`) tailored to the themes found in the documents.
   - Explicitly framed as **options and questions to discuss with a neurologist or multidisciplinary ALS care team**, never as autonomous medical advice or treatment prescriptions.

## Read-Only Google Drive Boundary & Safeguards

To ensure personal Google Drive data can **never** be modified, deleted, or accidentally committed to version control, the following boundary controls are enforced in code inside `personal_agent/`:

- **Exclusive OAuth scope (`drive.readonly`)**: `personal_agent/app/drive_client.py` (`validate_scope`) and the browser Picker integration in `personal_agent/app/static/index.html` exclusively permit `https://www.googleapis.com/auth/drive.readonly`. Any broader or write-capable scope (such as `drive` or `drive.file`) raises `DriveReadOnlyViolationError` and returns HTTP `403`.
- **Backend write-action blocklist & allowlist**: `GoogleDriveReadOnlyClient.enforce_readonly_request()` only permits HTTP `GET` requests to `https://www.googleapis.com` matching `^/drive/v3/files(?:/[A-Za-z0-9_-]+(?:/export)?)?$`. All non-`GET` methods (`POST`, `PUT`, `PATCH`, `DELETE`) and mutating paths (`/upload/`, `/permissions`, `/copy`, `/comments`, `/revisions`) are hard-blocked before any network call is attempted.
- **No secrets or fetched data in Git**: Credentials/tokens live only in `personal_agent/.env` (or in-memory browser Picker session tokens) and optional local cache files live strictly inside `personal_agent/data/drive_cache/`. Both are excluded from version control by `personal_agent/.gitignore`; only the secret-free template `personal_agent/.env.example` is tracked.

## Privacy & Separation of Concerns

- **Local-only personal boundary**: Personal files, uploaded copies, optional Drive cache (`personal_agent/data/drive_cache/`), and optional saved analysis reports (`personal_agent/data/analyses/`) stay exclusively inside `personal_agent/data/`, excluded from Git via `personal_agent/.gitignore`.
- **Minimal query forwarding (UC3)**: Only anonymized, topic-level knowledge lookups interact with the Central Agent Network—never raw medical records, Drive tokens, patient names, or personal identifiers.
- **Decoupled integration**: `personal_agent/` runs completely independently on `http://127.0.0.1:8080`, bridging opportunistically to `central/output/` when present and falling back gracefully to a local stub otherwise.
