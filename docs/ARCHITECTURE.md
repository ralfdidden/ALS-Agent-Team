# Architecture Overview — ALS-Agent-Team

This document defines the top-level functional architecture of **Block 2: Central Agent Network** within the ALS-Agent-Team ecosystem. It establishes the system boundary, interacting actors, external information streams, and core use cases.

## Top-Level Use Case Diagram: Central Agent Network

```mermaid
flowchart LR
    %% Primary human and system actors (outside the system boundary)
    ActorAdmin["Administrator"]
    ActorDoctor["Experienced Medical Doctor"]
    ActorPALS["Personal pALS Environment"]

    %% System boundary: 2. Central Agent Network
    subgraph CentralAgentNetwork["2. Central Agent Network"]
        UC4(["UC4: Perform Administrator Tasks"])
        UC5(["UC5: Perform Medical Doctor Tasks"])
        UC6(["UC6: Connect Personal pALS Environment"])

        UC3(["UC3: Correlate ALS and Reversal Sources"])
        UC1(["UC1: Retrieve ALS Internet Information - Probable Causes"])
        UC2(["UC2: Retrieve ALS Reversal Internet Information"])

        UC4 -. "manages" .-> UC1
        UC4 -. "manages" .-> UC2
        UC4 -. "manages" .-> UC3
        UC5 -. "reviews" .-> UC3
        UC6 -. "queries" .-> UC3
        UC3 -. "include" .-> UC1
        UC3 -. "include" .-> UC2
    end

    %% Secondary external actors / source signals (outside the system boundary)
    subgraph ExternalSources["External Sources and Signals"]
        SrcResearch["Research and publications: PubMed, systematic reviews"]
        SrcClinical["Clinical expertise: ALS Centre Netherlands, guidelines"]
        SrcTrials["Trials and treatments: ClinicalTrials.gov, trial results"]
        SrcSupplements["Supplements and safety: Efficacy, interactions, side effects"]
        SrcReversals["ALS reversals and case reports: Claims, case reports, ALS Untangled"]
        SrcRegistries["Experiences and registries: pALS experiences, outcome data"]
    end

    %% Actor-to-Use-Case associations
    ActorAdmin --> UC4
    ActorDoctor --> UC5
    ActorPALS --> UC6

    %% Use-Case-to-External-Source associations
    UC1 --> SrcResearch
    UC1 --> SrcClinical
    UC1 --> SrcTrials
    UC1 --> SrcSupplements
    UC1 --> SrcRegistries

    UC2 --> SrcReversals
    UC2 --> SrcTrials
    UC2 --> SrcSupplements
    UC2 --> SrcRegistries

    %% Accessible styling for light and dark themes
    classDef actor fill:#e2e8f0,stroke:#334155,color:#0f172a,stroke-width:1.5px;
    classDef usecase fill:#eff6ff,stroke:#1d4ed8,color:#0f172a,stroke-width:1.5px;
    classDef source fill:#f0fdfa,stroke:#0f766e,color:#0f172a,stroke-width:1.5px;

    class ActorAdmin,ActorDoctor,ActorPALS actor;
    class UC1,UC2,UC3,UC4,UC5,UC6 usecase;
    class SrcResearch,SrcClinical,SrcTrials,SrcSupplements,SrcReversals,SrcRegistries source;
```

## Use Case Summary

| ID | Name | Primary Actor | Involved Sources / Components | Brief Description |
| --- | --- | --- | --- | --- |
| **UC1** | Retrieve ALS Internet Information (Probable Causes) | Central Agent Network (triggered via UC3 / UC4) | Research & publications, Clinical expertise, Trials & treatments, Supplements & safety, Experiences & registries (`central/agents/uc1_als_causes/`) | Retrieves live web and literature information on ALS with a specific focus on suspected / probable causes, biological mechanisms, and risk factors. |
| **UC2** | Retrieve ALS Reversal Internet Information | Central Agent Network (triggered via UC3 / UC4) | ALS reversals & case reports (general peer-reviewed case reports, ALS Untangled, and Dr. Bedlack / ST.A.R. & R.O.A.R. as primary registry), Trials & treatments, Supplements & safety, Experiences & registries (`central/agents/uc2_als_reversals/`) | Retrieves live documented ALS reversal claims, case reports, cohort studies, and clinical trials while preserving privacy boundaries and anti-hallucination rules. |
| **UC3** | Correlate ALS & Reversal Sources | Central Agent Network (consumed by UC5 / UC6) | UC1 & UC2 structured outputs (`central/agents/uc3_correlation_analysis/`), HTML presentation layer (`central/agents/web_presentation/`) | Correlates findings across both ALS cause and ALS reversal streams to surface patterns and hypotheses, with the explicit scientific caveat that **correlation does not imply causation**. |
| **UC4** | Perform Administrator Tasks | Administrator | Source registry, agent workflows, policy/guardrail rules, audit logs, system configuration | Provides an administrative interface to configure approved sources, orchestrate workflows, manage policies and logging, and maintain system operations. |
| **UC5** | Perform Medical Doctor Tasks | Experienced Medical Doctor | UC3 correlated outputs, UC1/UC2 evidence dossiers, human-in-the-loop review interface | Provides a clinical review interface for scientific and medical interpretation, evidence grading, safety/interaction assessment, and expert human oversight. |
| **UC6** | Connect Personal pALS Environment | Personal pALS Environment (Personal Agent) | Secure API / agent interface (`personal_agent/`, see [../personal_agent/ARCHITECTURE.md](../personal_agent/ARCHITECTURE.md)), UC3 correlated knowledge base, privacy boundary | Enables a person living with ALS (via their Personal Agent) to securely connect, exchange targeted privacy-minimized questions, and receive vetted, source-backed information. |

## External Sources & Signals

The Central Agent Network grounds all retrieval and synthesis strictly in six external source categories:

1. **Research & publications**: Peer-reviewed biomedical literature via PubMed, Europe PMC, and systematic reviews.
2. **Clinical expertise**: Authoritative clinical centers and consensus guidelines, including ALS Centre Netherlands and international neurology guidelines.
3. **Trials & treatments**: Registered clinical studies and published trial results via ClinicalTrials.gov (including ST.A.R. and R.O.A.R. studies).
4. **Supplements & safety**: Evidence regarding efficacy, pharmacological interactions, contraindications, and side effects of supplements and off-label compounds.
5. **ALS reversals & case reports**: Documented reversal registries (e.g., Duke ALS Clinic / `alsreversals.com`), individual case reports, claims, and independent ALSUntangled reviews.
6. **Experiences & registries**: Patient-reported pALS experiences, longitudinal outcome data, and national/international ALS registries (e.g., PRO-ACT, National ALS Registry).

## Architectural Guardrails

- **Correlation is not causation**: Patterns identified in **UC3** between probable causes, interventions, and documented ALS reversals are treated strictly as research hypotheses rather than proven causal mechanisms or treatment recommendations.
- **No fabricated data**: Every claim surfaced through **UC1–UC3** must trace back to verifiable live sources; non-public patient dossiers (HIPAA) are explicitly labeled as `Not publicly specified`.
- **Human-in-the-loop oversight**: **UC5** ensures experienced medical professionals can review, annotate, and validate evidence strength and safety considerations before findings inform **UC6**.
- **Privacy boundary**: **UC6** isolates personal pALS context inside the Personal pALS Environment so sensitive individual health data is never exposed to public registries or mixed into global source outputs.
