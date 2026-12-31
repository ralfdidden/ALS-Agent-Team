# Architecture Overview — ALS-Agent-Team

This document defines the top-level system architecture of **ALS-Agent-Team**, showing the separation between the **Central Agent Network (`central/`)** and the **Personal pALS Environment (`personal_agent/`)**, their domain-named agents and components, external public information streams, and privacy boundaries.

For detailed per-layer contracts, see [../SPEC.md](../SPEC.md), [../central/SPEC.md](../central/SPEC.md), and [../personal_agent/SPEC.md](../personal_agent/SPEC.md).

## BPMN 2.0 Team Process Diagram

See [BPMN_SPEC.md](BPMN_SPEC.md) for the full BPMN 2.0 notation standard, pool/lane inventory, and the **AI Task Visual Convention** (`Deterministic` vs. `AI+` Hybrid vs. `AI` Driven).

![ALS-Agent-Team BPMN 2.0 Process Diagram](bpmn_process.png)

## System Architecture Diagram

```mermaid
flowchart LR
    %% Human roles
    Admin["Administrator"]
    Doctor["Experienced Medical Doctor"]
    PALS["pALS (Person Living with ALS)"]

    %% Zone 1: Central Agent Network
    subgraph Central["central/ — Central Agent Network"]
        Causes["agents/als_causes\nProbable ALS Causes"]
        Reversals["agents/als_reversals\nALS Reversals (HealingALS)"]
        Treatments["agents/promising_treatments\nPromising Treatments (Dr. Bedlack)"]
        Correl["agents/correlation_analysis\n3-Source Top-10 Correlation"]
        Sugg["agents/practical_suggestions\n5 Practical Pointers (Layman)"]
        WebPres["agents/web_presentation\nMulti-Page HTML Site"]
        Out[("central/output/\nals_causes.json\nals_reversals.json/.md\npromising_treatments.json/.md\ncorrelation_analysis.json/.md\npractical_suggestions.json/.md\nals_overview.html (+5 pages)")]

        Causes --> Out
        Reversals --> Out
        Treatments --> Out
        Out --> Correl --> Out
        Out --> Sugg --> Out
        Out --> WebPres --> Out
    end

    %% External public scientific & clinical sources
    subgraph Sources["External Public Sources & Signals"]
        PubMed["Research & Publications\nPubMed, Europe PMC, systematic reviews"]
        Clinical["Clinical Expertise\nALS Centre Netherlands, neurology guidelines"]
        Trials["Trials & Treatments\nClinicalTrials.gov, ST.A.R. & R.O.A.R. trials"]
        Supplements["Supplements & Safety\nEfficacy, interactions, side effects"]
        ReversalReg["ALS Reversals & Case Reports\nalsreversals.com, ALSUntangled, case reports"]
        Registries["Experiences & Registries\nPRO-ACT, National ALS Registry"]
    end

    %% Zone 2: Personal pALS Environment
    subgraph Personal["personal_agent/ — Personal pALS Environment (Local Only)"]
        AppUI["app/\nWeb GUI & Local HTTP Server"]
        Dialogue["dialogue/\nInteractive Dialogue & PII Sanitizer"]
        PrivData["private_data/\nMulti-Format Analyzer & Read-Only Drive"]
        LocalStore[("data/ (gitignored)\nPrivate Files, Cache & Saved Analyses")]

        AppUI --> Dialogue
        AppUI --> PrivData
        PrivData --> LocalStore
    end

    %% Role & cross-zone interactions
    Admin -. "orchestrates & configures" .-> Central
    Doctor -. "reviews evidence & caveats" .-> Out
    PALS --> AppUI

    Causes --> PubMed & Clinical & Trials & Supplements & Registries
    Reversals --> ReversalReg
    Treatments --> ReversalReg & Trials & Supplements & PubMed

    Dialogue -. "privacy-minimized lookup" .-> Out
    PrivData -. "local comparison" .-> Out

    %% Accessible styling for light and dark themes
    classDef role fill:#e2e8f0,stroke:#334155,color:#0f172a,stroke-width:1.5px;
    classDef centralAgent fill:#eff6ff,stroke:#1d4ed8,color:#0f172a,stroke-width:1.5px;
    classDef personalComp fill:#f5f3ff,stroke:#6d28d9,color:#0f172a,stroke-width:1.5px;
    classDef store fill:#fffbeb,stroke:#b45309,color:#0f172a,stroke-width:1.5px;
    classDef source fill:#f0fdfa,stroke:#0f766e,color:#0f172a,stroke-width:1.5px;

    class Admin,Doctor,PALS role;
    class Causes,Reversals,Treatments,Correl,Sugg,WebPres centralAgent;
    class AppUI,Dialogue,PrivData personalComp;
    class Out,LocalStore store;
    class PubMed,Clinical,Trials,Supplements,ReversalReg,Registries source;
```

## Domain Agents & Components

### Central Agent Network (`central/`)

| Folder | Agent / Module | Specification | Primary Outputs | Responsibility |
| --- | --- | --- | --- | --- |
| `central/agents/als_causes/` | `ALSCausesAgent` | [SPEC.md](../central/agents/als_causes/SPEC.md) | `central/output/als_causes.json` | Retrieves live web and PubMed/Europe PMC literature on suspected ALS causes, biological mechanisms, and risk factors. |
| `central/agents/als_reversals/` | `ALSReversalsAgent` | [SPEC.md](../central/agents/als_reversals/SPEC.md) | `central/output/als_reversals.json`, `.md` | Fetches the complete individual ALS reversals directory from `healingals.org/als-reversals/`, extracts each person's recovery approach (or explicitly flags unknown), and cross-references Dr. Bedlack. |
| `central/agents/promising_treatments/` | `PromisingTreatmentsAgent` | [SPEC.md](../central/agents/promising_treatments/SPEC.md) | `central/output/promising_treatments.json`, `.md` | Retrieves Dr. Bedlack's ST.A.R./R.O.A.R. cohorts, ALSUntangled evaluations, PubMed literature, and ClinicalTrials.gov studies on promising treatments and medications. |
| `central/agents/correlation_analysis/` | `CorrelationAnalysisAgent` | [SPEC.md](../central/agents/correlation_analysis/SPEC.md) | `central/output/correlation_analysis.json`, `.md` | Cross-references all three upstream reports (`als_causes.json`, `als_reversals.json`, `promising_treatments.json`) into a strictly source-backed Top-10 plausibility ranking. |
| `central/agents/practical_suggestions/` | `PracticalSuggestionsAgent` | [SPEC.md](../central/agents/practical_suggestions/SPEC.md) | `central/output/practical_suggestions.json`, `.md` | Synthesizes all four upstream reports into 5 plain-language, cautiously framed practical pointers ranked by HealingALS frequency first, then clinical strength. |
| `central/agents/latest_als_news/` | `LatestALSNewsAgent` | [SPEC.md](../central/agents/latest_als_news/SPEC.md) | `central/output/latest_als_news.json`, `.md`, `news.html` (and `docs/news.html`) | Independent daily 1-minute live surf for the latest 20–25 ALS postings, clinical trials, research, and community updates from the past 30 days, labeled `Curated` vs. `Community / Uncurated`. |
| `central/agents/web_presentation/` | `WebPresentationAgent` | [SPEC.md](../central/agents/web_presentation/SPEC.md) | `central/output/als_overview.html` & `docs/*.html` (6 pages) | Combines all five JSON outputs into a simple layman home page (`index.html`, with 5th static tile pointing to `news.html`) + 5 technical subpages. |

### Personal pALS Environment (`personal_agent/`)

| Folder | Agent / Component | Specification | Responsibility |
| --- | --- | --- | --- |
| `personal_agent/agents/document_extraction/` | `DocumentExtractionAgent` | [SPEC.md](../personal_agent/agents/document_extraction/SPEC.md) | Stage 1: Uses timestamp manifest cache (`file_manifest.json`) and sibling `.json` (`ignore_pages` / `ignore` / `ignore_sections`) sidecars, separates quantified measurements from generic brochure/background prose, runs hybrid AI + multilingual genetic result verification (`positive` vs. `negative`/`unreadable`/`educational`), and writes `step1_documents/*.json`. |
| `personal_agent/agents/virtual_timeline/` | `VirtualTimelineAgent` | [SPEC.md](../personal_agent/agents/virtual_timeline/SPEC.md) | Stage 2: Reads all Stage-1 JSONs, merges dated ALSFRS-R scores, measurements, treatments, and events onto one chronological virtual timeline, and groups repeated cross-study parameters into `step2_timeline/virtual_timeline.json`. |
| `personal_agent/agents/timeline_evaluation/` | `TimelineEvaluationAgent` | [SPEC.md](../personal_agent/agents/timeline_evaluation/SPEC.md) | Stage 3: Evaluates cross-study parameter trends, separates constant/ongoing background treatments from period-specific changes alongside ALSFRS-R increases and drops into `step3_evaluation/timeline_evaluation.json`, and exports `als_timeline_export.csv`. |
| `personal_agent/agents/ai_synthesis/` | `AISynthesisAgent` | [SPEC.md](../personal_agent/agents/ai_synthesis/SPEC.md) | Stage 4 (Optional): Runs bounded, pALS-focused Gemini AI synthesis (`gemini-3.5-flash-lite`) over separated findings and the unified timeline with graceful local fallback. |
| `personal_agent/agents/als_dialogue/` | `ALSDialogueAgent` | [SPEC.md](../personal_agent/agents/als_dialogue/SPEC.md) | Interactive Tab 2 Q&A agent combining PII sanitization, Central Knowledge snapshots, live PubMed/ClinicalTrials.gov search, Tab 1 local context, and optional Gemini AI chat history. |
| `personal_agent/app/` | Local HTTP Server & Web GUI (`server.py`, `static/index.html`) | [SPEC.md](../personal_agent/app/SPEC.md) | Serves the zero-dependency localhost web UI (`127.0.0.1:8080`) with live async analysis progress bar and JSON/CSV API endpoints (`/api/health`, `/api/ask`, `/api/analyze`, `/api/analyze/start`, `/api/analyze/status/<job_id>`, `/api/export/timeline.csv`, `/api/drive/config`, `/api/drive/list`). |

## External Sources & Signals

The Central Agent Network grounds all retrieval and synthesis strictly in six external public source categories:

1. **Research & publications:** Peer-reviewed biomedical literature via PubMed, Europe PMC, and systematic reviews.
2. **Clinical expertise:** Authoritative clinical centers and consensus guidelines, including ALS Centre Netherlands and international neurology guidelines.
3. **Trials & treatments:** Registered clinical studies and published trial results via ClinicalTrials.gov (including ST.A.R. and R.O.A.R. studies).
4. **Supplements & safety:** Evidence regarding efficacy, pharmacological interactions, contraindications, and side effects of supplements and off-label compounds.
5. **ALS reversals & case reports:** Documented reversal registries (e.g., Duke ALS Clinic / `alsreversals.com`), individual case reports, claims, and independent ALSUntangled reviews.
6. **Experiences & registries:** Patient-reported pALS experiences, longitudinal outcome data, and national/international ALS registries (e.g., PRO-ACT, National ALS Registry).

## Architectural Guardrails

- **Correlation is not causation:** Patterns surfaced by `correlation_analysis` and `private_data` between probable causes, interventions, and documented ALS reversals are treated strictly as research hypotheses—never proven causal mechanisms or medical prescriptions.
- **No fabricated data:** Every claim surfaced across `central/` must trace back to verifiable live sources; non-public patient dossiers (HIPAA) are explicitly labeled as `Not publicly specified`, and overlapping subcohorts are never summed.
- **Human-in-the-loop oversight:** Experienced medical professionals and treating neurologists review evidence strength, caveats, and clinical safety before findings guide patient care.
- **Strict local privacy boundary:** `personal_agent/` isolates personal pALS documents, notes, Drive tokens, and saved reports strictly inside local gitignored storage so individual health data never enters `central/` or version control.
