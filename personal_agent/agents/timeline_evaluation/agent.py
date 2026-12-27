"""Step 3 Agent — Timeline Evaluation & Correlation (`personal_agent/agents/timeline_evaluation/`).

Reads `step2_timeline/virtual_timeline.json`, evaluates cross-study parameter
trends and temporal co-occurrences alongside ALSFRS-R trajectory changes, and
writes `step3_evaluation/timeline_evaluation.json`.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from private_data.pipeline import DEFAULT_PIPELINE_DIR, run_step3_evaluate_timeline


class TimelineEvaluationAgent:
    """Stage 3 agent: evaluates the unified virtual timeline into `step3_evaluation/timeline_evaluation.json`."""

    name = "timeline_evaluation"

    def __init__(self, pipeline_dir: Path = DEFAULT_PIPELINE_DIR) -> None:
        self.pipeline_dir = pipeline_dir

    def run(self) -> tuple[dict[str, Any], Path]:
        """Read `virtual_timeline.json` and write `step3_evaluation/timeline_evaluation.json`."""
        return run_step3_evaluate_timeline(pipeline_dir=self.pipeline_dir)
