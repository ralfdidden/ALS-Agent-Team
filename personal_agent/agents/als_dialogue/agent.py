"""Interactive ALS Dialogue Agent (`personal_agent/agents/als_dialogue/`).

Combines PII sanitization, Central ALS Knowledge snapshots, privacy-minimized
live PubMed/ClinicalTrials.gov search, optional Local Investigation context,
and optional Gemini AI synthesis with conversation history.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from dialogue.gemini_client import GeminiClient
from dialogue.knowledge_client import CentralKnowledgeClient, DEFAULT_CENTRAL_OUTPUT_DIR, QAResponse


class ALSDialogueAgent:
    """Dedicated interactive dialogue agent for pALS questions and follow-ups."""

    name = "als_dialogue"

    def __init__(
        self,
        central_output_dir: Path = DEFAULT_CENTRAL_OUTPUT_DIR,
        central_api_url: str | None = None,
        gemini_client: GeminiClient | None = None,
    ) -> None:
        self.client = CentralKnowledgeClient(
            central_output_dir=central_output_dir,
            central_api_url=central_api_url,
            gemini_client=gemini_client,
        )

    def get_status(self) -> dict[str, Any]:
        return self.client.get_status()

    def run(
        self,
        *,
        question: str,
        include_central: bool = True,
        include_web: bool = True,
        local_context: dict[str, Any] | None = None,
        use_ai: bool = True,
        gemini_api_key: str | None = None,
        gemini_model: str | None = None,
        conversation_history: list[dict[str, str]] | None = None,
    ) -> QAResponse:
        return self.client.answer_question(
            question=question,
            include_central=include_central,
            include_web=include_web,
            local_context=local_context,
            use_ai=use_ai,
            gemini_api_key=gemini_api_key,
            gemini_model=gemini_model,
            conversation_history=conversation_history,
        )
