# BPMN 2.0 Process Diagram Specification — ALS-Agent-Team

This specification defines the normative structure, notation, layout, and **AI Task Visual Convention** for the system-wide BPMN 2.0 diagram rendered at [bpmn_process.png](bpmn_process.png) (generated reproducibly by [generate_bpmn.py](generate_bpmn.py)).

---

## 1. Purpose & Scope

The BPMN 2.0 diagram provides a single, transparent view of all **12 autonomous agents** across **3 execution pools**, showing:
- Triggers (scheduled timers vs. interactive pALS user actions)
- Decision gateways and validation checks
- Local and central data artifacts (JSON & CSV)
- Strict privacy boundaries (read-only central knowledge lookup; zero private data egress)
- **Explicit AI transparency**: at a glance, any reader can see which tasks are 100% deterministic, which are hybrid AI-assisted with local fallback, and which are primary AI-driven tasks.

---

## 2. AI Task Visual Convention (Normative)

Standard BPMN 2.0 does not distinguish deterministic service tasks from LLM/AI-assisted tasks. In **ALS-Agent-Team**, every Agent Task box **MUST** follow one of three visual tiers, explicitly documented in the diagram's bottom legend:

| Tier | Badge (Top-Right) | Box Styling | Meaning | Fallback / Privacy Guarantee |
| --- | --- | --- | --- | --- |
| **1. Deterministic Task** | *(none)* | White fill (`#FFFFFF`), solid lane-accent border | 100% deterministic Python/JS logic: web/API fetching, regex/table parsing, SI unit conversion, Spearman ρ math, CSV/HTML rendering. | Zero LLM calls. |
| **2. Hybrid AI-Assisted Task** | **`AI+`** *(light violet pill `#EDE9FE`, violet border `#7C3AED`, dark violet text `#5B21B6`)* | Soft violet tint (`#FAF5FF`), violet border (`#7C3AED`) | Uses a single bounded Gemini call when AI is enabled to handle multilingual semantics, OCR/table ambiguity, or cross-language synonym harmonization. | **Automatic deterministic local fallback** when AI is disabled or unavailable; never sends raw PII when only biomarker names are harmonized. |
| **3. AI-Driven Task** | **`AI`** *(solid violet pill `#6D28D9`, white bold text)* | Light violet fill (`#F3E8FF`), bold violet border (`#6D28D9`, `2.5px`) | Primary LLM synthesis or multilingual conversational Q&A powered by Gemini (`gemini-3.5-flash-lite` by default). | Optional / gated by user's `Gemini API Key?` & AI toggle; graceful local rule-based fallback when off. |

---

## 3. Standard BPMN 2.0 Notation

| Element | Visual Symbol | Usage |
| --- | --- | --- |
| **Timer Start Event** | Circle with clock icon | Automated GitHub Actions schedules (`Mon 04:43 UTC`, `Daily 05:17 UTC`). |
| **User Trigger (pALS)** | Violet circle with play triangle | Interactive local browser actions (`Tab 1` document investigation, `Tab 2` Q&A). |
| **Exclusive Gateway (XOR)** | Amber diamond with `X` | Conditional branching (`All 5 JSONs valid?`, `HTML changed?`, `Items > 0?`, `Cached & !Force?`, `Gemini API Key?`). |
| **Data Artifact** | Folded-corner document icon | Central JSON snapshots (`central/output/*.json`) and gitignored local pipeline artifacts (`step1_documents/*.json`, `file_manifest.json`, `virtual_timeline.json`, `timeline_evaluation.json`, `als_timeline_export.csv`). |
| **Sequence Flow** | Solid arrow | Execution order between tasks and gateways. |
| **Data Flow** | Dashed arrow | Read/write artifact connections and the cross-pool Read-Only Central Knowledge Lookup. |
| **End Event** | Bold-ring circle | Completed publication (`Weekly Site Live`, `Daily News Live`) or local UI delivery (`Local Report Ready`, `pALS Answer`). |

---

## 4. Pool, Lane & AI Classification Inventory

### Pool 1 — Central Weekly Research (`central/agents/`, 6 Agents)
All Pool 1 agents are **100% Deterministic** (no AI badges):

| Lane | Agent | Tasks | AI Tier | Artifacts |
| --- | --- | --- | --- | --- |
| 1 | `ALSCausesAgent` | `1/6 Research Probable ALS Causes` | Deterministic | `als_causes.json` |
| 2 | `ALSReversalsAgent` | `2/6 Fetch HealingALS Directory` → `Extract Recovery Approaches` | Deterministic | `als_reversals.json` |
| 3 | `PromisingTreatmentsAgent` | `3/6 Research Promising Treatments` | Deterministic | `promising_treatments.json` |
| 4 | `CorrelationAnalysisAgent` | `4/6 Correlate All 3 Sources` | Deterministic | `correlation_analysis.json` |
| 5 | `PracticalSuggestionsAgent` | `5/6 Generate 5 Practical Pointers` | Deterministic | `practical_suggestions.json` |
| 6 | `WebPresentationAgent` | `6/6 Render 7-Page HTML5 Site` → `Rebase & Push to GitHub Pages` | Deterministic | `docs/*.html` |

### Pool 2 — Daily News Monitor (`central/agents/latest_als_news/`, 1 Agent)
Pool 2 is **100% Deterministic** (no AI badges):

| Lane | Agent | Tasks | AI Tier | Artifacts |
| --- | --- | --- | --- | --- |
| 7 | `LatestALSNewsAgent` | `1-Minute Live Web Surf` → `Filter 30d & Label Sources` → `Render & Push docs/news.html` | Deterministic | `docs/news.html` |

### Pool 3 — Local Personal pALS Environment (`personal_agent/`, 5 Agents)
Strictly local (`127.0.0.1:8080`, async background job + live progress bar). AI usage is isolated exclusively to this pool and is always optional with deterministic fallback:

| Lane | Agent | Task | AI Tier | Specific AI Role (when enabled) | Artifacts |
| --- | --- | --- | --- | --- | --- |
| 1 | `DocumentExtractionAgent` | `Parse + Apply .json Ignore Sidecars` | **Hybrid (`AI+`)** | Optional Gemini section removal for `ignore_sections` sidecars (deterministic heading fallback). | `file_manifest.json` |
| 1 | `DocumentExtractionAgent` | `Extract Parameters, Lab Tables & Verify Genetics` | **Hybrid (`AI+`)** | Deterministic EU/US lab table parsing & brochure filtering + 1-call multilingual Gemini verification of genetic results (`positive` / `negative` / `unreadable_result` / `educational`). | `step1_documents/*.json` |
| 2 | `VirtualTimelineAgent` | `Merge All Stage-1 JSONs Chronologically` | Deterministic | — | — |
| 2 | `VirtualTimelineAgent` | `Harmonize Biomarkers & Convert Units` | **Hybrid (`AI+`)** | Deterministic multilingual aliases & SI unit conversion + 1-call Gemini biomarker synonym canonicalization (names only, zero PII). | `virtual_timeline.json` |
| 3 | `TimelineEvaluationAgent` | `Evaluate Trends & Spearman Correlations` | Deterministic | Pure Python Spearman ρ vs. interpolated ALSFRS-R + reference range normalization. | — |
| 3 | `TimelineEvaluationAgent` | `Detect Co-Occurrences & Export CSV` | Deterministic | Separates constant background treatments from period changes; exports Google Sheets CSV. | `timeline_evaluation.json`, `als_timeline_export.csv` |
| 4 | `AISynthesisAgent` | `Bounded Gemini AI Synthesis` | **AI-Driven (`AI`)** | Bounded multilingual clinical narrative synthesis (`gemini-3.5-flash-lite`), gated by `Gemini API Key?`. | — |
| 4 | `AISynthesisAgent` / UI | `Render Local Tab 1 pALS Report` | Deterministic | Interactive multi-parameter chart (Reference range vs. min–max), sticky folder tabs, source tooltips. | Local UI (`127.0.0.1:8080`) |
| 5 | `ALSDialogueAgent` | `PII Sanitizer + Context Assembly` | Deterministic | Strips PII before central/web lookup; attaches local Tab 1 context. | — |
| 5 | `ALSDialogueAgent` | `Optional Gemini AI + Chat History` | **AI-Driven (`AI`)** | Multilingual grounded ALS Q&A with conversation memory and graceful stub fallback. | — |
| 5 | `ALSDialogueAgent` / UI | `Display Grounded Q&A Card` | Deterministic | Renders citations, token/cost badge, and privacy trace. | Local UI (`127.0.0.1:8080`) |

---

## 5. Regeneration & Maintenance Rules

1. **Source of truth**: Any change to agent roles, gateways, artifacts, or AI usage MUST update this specification (`docs/BPMN_SPEC.md`) and regenerate `docs/bpmn_process.png` via:
   ```bash
   .venv/bin/python docs/generate_bpmn.py
   ```
2. **Resolution & legibility**: Target canvas is `2960 × 2160 px` (crisp high-DPI PNG) with readable sans-serif typography, clear pool/lane separation, and an explicit legend at the bottom that includes all three AI task tiers (`Deterministic`, `AI+ Hybrid`, `AI Driven`).
