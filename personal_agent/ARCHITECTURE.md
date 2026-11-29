# Architecture Overview — Personal pALS Environment (`personal_agent/`)

This document defines the top-level functional architecture of the **Personal pALS Environment (Personal Agent)**, starting with a concrete, lightweight ALS Q&A assistant that respects strict personal data privacy and connects to the **Central Agent Network** (`central/`) through a clean query boundary.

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

        UC1 -. "include" .-> UC2
        UC1 -. "uses" .-> UC3
    end

    %% External service / source (outside the system boundary)
    CentralNetwork["Central Agent Network"]

    %% Actor and external service associations
    ActorPALS --> UC1
    ActorPALS --> UC2
    UC3 -. "privacy-minimized query" .-> CentralNetwork

    %% Accessible styling for light and dark themes
    classDef actor fill:#e2e8f0,stroke:#334155,color:#0f172a,stroke-width:1.5px;
    classDef usecase fill:#eff6ff,stroke:#1d4ed8,color:#0f172a,stroke-width:1.5px;
    classDef external fill:#f0fdfa,stroke:#0f766e,color:#0f172a,stroke-width:1.5px;

    class ActorPALS actor;
    class UC1,UC2,UC3 usecase;
    class CentralNetwork external;
```

## Use Case Summary

| ID | Name | Primary Actor | Involved Components / Interfaces | Brief Description |
| --- | --- | --- | --- | --- |
| **UC1** | Ask ALS Question and Receive Answer | pALS (Person Living with ALS) | Local Web UI (`app/static/index.html`), Local HTTP API (`POST /api/ask`) | Enables a pALS user to type an ALS-related question and receive a clear, structured answer covering general ALS information, suspected causes, documented reversals, or recovery correlations. |
| **UC2** | Inspect Source Citations and Nuance | pALS (Person Living with ALS) | Source & Caveat panels in Web UI, verified reference metadata from `knowledge_client.py` | Displays where each claim originates (clickable links to PubMed, ClinicalTrials.gov, registries) alongside explicit nuance, missing data, and the caveat that correlation does not imply causation. |
| **UC3** | Connect to Central Knowledge Query | Personal Agent (triggered by UC1) | `CentralKnowledgeClient` (`app/knowledge_client.py`), Privacy Sanitizer, Central Interface Hook (`central/output/` or future Central UC6 HTTP endpoint) | Strips unnecessary personal data from the user's prompt and forwards a focused, anonymized knowledge query to the Central Agent Network (falling back cleanly to a local stub when central data is unavailable). |

## Privacy & Separation of Concerns

- **Local-only personal boundary**: Any future personal notes, symptom logs, or preferences belong exclusively in `personal_agent/data/`, which is gitignored and never transmitted to `central/`.
- **Minimal query forwarding (UC3)**: The Central Knowledge hook only receives a sanitized, topic-level question—no patient name, contact details, or personal health record.
- **Decoupled integration**: `personal_agent/` runs completely independently on `http://127.0.0.1:8080`. It reads `central/output/` snapshots opportunistically when present, falls back cleanly to a local stub otherwise, and exposes a single `central_api_url` hook ready to connect to the Central Agent Network's **UC6** interface (see [../docs/ARCHITECTURE.md](../docs/ARCHITECTURE.md)).
