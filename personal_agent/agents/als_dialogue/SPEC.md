# Specification — ALS Dialogue Agent (`personal_agent/agents/als_dialogue/`)

## Purpose
Dedicated interactive Q&A agent for pALS users (Tab 2). Combines PII sanitization, Central ALS Knowledge snapshots (`central/output/*.json`), anonymized live PubMed / ClinicalTrials.gov lookup, optional local investigation context from Tab 1, and optional Gemini AI synthesis with session follow-up history.

## Inputs
- Natural-language question, `include_central`, `include_web`, `local_context`, `use_ai`, optional browser `gemini_api_key`/`gemini_model`, and `conversation_history`.

## Outputs
- `QAResponse` with grounded answer, source citations, caveats, sanitized query trace, and optional Gemini token/cost metadata.

## Guardrails
- Strips PII before any Central or live web query; falls back cleanly to deterministic rule-based Q&A if Gemini is unconfigured or unavailable.
