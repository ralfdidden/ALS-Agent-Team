"""Step 2 Agent — Virtual Timeline Builder (`personal_agent/agents/virtual_timeline/`).

Reads all Stage-1 per-document JSON artifacts from `step1_documents/`, merges
all dated ALSFRS-R scores, measurements, treatments, and findings onto one
unified chronological virtual timeline, and groups repeated measurements of the
same parameter across separate studies into longitudinal `parameter_series`.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from private_data.pipeline import DEFAULT_PIPELINE_DIR, run_step2_build_virtual_timeline


class VirtualTimelineAgent:
    """Stage 2 agent: builds `step2_timeline/virtual_timeline.json` from Stage-1 JSON files."""

    name = "virtual_timeline"

    def __init__(self, pipeline_dir: Path = DEFAULT_PIPELINE_DIR) -> None:
        self.pipeline_dir = pipeline_dir

    def run(
        self,
        *,
        gemini_client: Any = None,
        use_ai: bool = False,
        api_key_override: str | None = None,
        model_override: str | None = None,
    ) -> tuple[dict[str, Any], Path]:
        """Read `step1_documents/*.json` and write `step2_timeline/virtual_timeline.json`."""
        return run_step2_build_virtual_timeline(
            pipeline_dir=self.pipeline_dir,
            gemini_client=gemini_client,
            use_ai=use_ai,
            api_key_override=api_key_override,
            model_override=model_override,
        )
