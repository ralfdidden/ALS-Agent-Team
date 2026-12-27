"""Step 1 Agent — Per-Document Extraction (`personal_agent/agents/document_extraction/`).

Produces one inspectable JSON artifact per analyzed document under
`personal_agent/data/pipeline/step1_documents/` (gitignored), separating
quantified measurements, treatments, qualitative findings, and general mentions.
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

from private_data.pipeline import DEFAULT_PIPELINE_DIR, run_step1_document_extraction


class DocumentExtractionAgent:
    """Stage 1 agent: extracts structured ALS findings per document into `step1_documents/*.json`."""

    name = "document_extraction"

    def __init__(self, pipeline_dir: Path = DEFAULT_PIPELINE_DIR) -> None:
        self.pipeline_dir = pipeline_dir

    def run(
        self,
        *,
        docs: list[Any],
        signal_catalog: dict[str, tuple[tuple[str, re.Pattern[str]], ...]],
        evidence_extractor: Any,
    ) -> list[Path]:
        """Write one inspectable Stage-1 JSON file per parsed document."""
        return run_step1_document_extraction(
            docs=docs,
            signal_catalog=signal_catalog,
            evidence_extractor=evidence_extractor,
            pipeline_dir=self.pipeline_dir,
        )
