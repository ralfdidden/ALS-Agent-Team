# Specification — Interactive Dialogue Component (`personal_agent/dialogue/`)

## Purpose
Handles ordinary interactive ALS Q&A prompts from a pALS user by stripping common personal identifiers, routing sanitized topic queries against verified Central Agent Network knowledge snapshots (or a future remote HTTP knowledge endpoint), and returning structured answers with clickable source citations and caveats.

## Inputs
- **User question (`question: str`):** Raw natural-language ALS prompt submitted via the Web GUI (`POST /api/ask`).
- **Central forwarding toggle (`include_central: bool`):** User-controlled switch to pause central lookup and stay in local stub mode.
- **Central knowledge artifacts (read-only):** `central/output/als_causes.json`, `central/output/als_reversals.json`, and `central/output/correlation_analysis.json` (configurable via `central_output_dir`).
- **Optional Gemini AI configuration:** `GEMINI_API_KEY` (via gitignored `personal_agent/.env`, process env, or per-request browser override), `GEMINI_MODEL` (default `gemini-2.5-flash`), `GEMINI_MAX_CONTEXT_CHARS` (default `40000`), `use_ai: bool`, and `conversation_history` for follow-up turns.
- **Optional remote endpoint (`central_api_url`):** Future Central Agent Network HTTP base URL (stubbed at `/api/v1/knowledge/query`).

## Outputs
- **`QAResponse` dataclass (serialized to JSON):**
  - `question` — Original user prompt.
  - `sanitized_central_query` — Privacy-minimized query after PII redaction.
  - `forwarded_to_central` — Boolean indicating whether central lookup was enabled.
  - `mode` — `"central_local_hook"`, `"central_http_stub"`, or `"local_stub"`.
  - `answer` — Concise, source-backed answer text.
  - `highlights` — Key structured takeaways.
  - `sources` — List of `SourceCitation(title, url, origin)` links.
  - `caveats` — Explicit limitations, overlapping-cohort notes, and `MEDICAL_DISCLAIMER`.
  - `ai_used`, `ai_model`, `ai_usage` (`prompt_tokens`, `output_tokens`, `total_tokens`, `estimated_cost_usd`), and `ai_error` — Optional Gemini AI synthesis metadata (gracefully falls back to rule-based answer on error or when no key is configured).
- **Health/status payload (`get_status()`):** Reports connection mode, availability of `als_causes`, `als_reversals`, and `correlation_analysis` snapshots, and non-secret Gemini AI status (`ai_configured`, `ai_provider`, `ai_model`, `ai_config_source`).

## Responsibilities / Tasks
1. **PII sanitization (`sanitize_for_central`):** Redact email addresses, phone-like number sequences, numeric dates, and self-introduction phrases before any central lookup or trace logging.
2. **Topic routing (`CentralKnowledgeClient.answer_question`):** Match sanitized questions to specific topics (Lunasin refutation, IGFBP7/HMB, ClinicalTrials.gov studies, Top-10 correlations, documented ALS reversals, probable causes, or general cross-report overview).
3. **Graceful offline fallback (`_build_local_stub_response`):** Return safe, clearly labeled starter guidance with authoritative reference links whenever central snapshots are absent or central forwarding is toggled off.
4. **Source provenance:** Attach verified URLs and domain-agent origin tags (`ALS Causes`, `ALS Reversals`, `ALS Reversals (ClinicalTrials.gov)`) to every central-backed response.

## Interfaces / Dependencies
- **Module:** `personal_agent/dialogue/knowledge_client.py` (re-exported via `personal_agent/dialogue/__init__.py`).
- **Primary callers:**
  - `personal_agent/app/server.py` (`GET /api/health`, `POST /api/ask`).
  - `personal_agent/private_data/document_analyzer.py` (imports `DEFAULT_CENTRAL_OUTPUT_DIR`, `MEDICAL_DISCLAIMER`, `PERSONAL_ROOT`, `SourceCitation`, `sanitize_for_central`).
- **Dependencies:** Python standard library only (`json`, `re`, `dataclasses`, `pathlib`).

## Guardrails / Privacy Rules
- **PII minimization:** Always run `sanitize_for_central()` and display the sanitized query transparently to the user so they can verify what leaves the local boundary.
- **User opt-out:** Honor `include_central=False` strictly without reading central snapshots or invoking remote hooks.
- **No fabricated claims:** Never extrapolate beyond loaded JSON snapshots or stub baselines; explicitly flag keyword-based routing limitations and include `MEDICAL_DISCLAIMER` on every response.
