"""Core logic of PracticalSuggestionsAgent: loads all 4 upstream JSONs and writes practical_suggestions.json + .md."""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

from .config import DEFAULT_INSTRUCTIONS_PATH, SuggestionsConfig, load_suggestions_config
from .exporter import write_json_report, write_markdown_report
from .generator import build_practical_suggestions
from .models import PracticalSuggestionsReport


@dataclass
class SuggestionsBuildResult:
    report: PracticalSuggestionsReport
    output_json_path: Path
    output_md_path: Path


class PracticalSuggestionsAgent:
    """Translates 4 upstream research agents into 5 plain-language, source-backed practical pointers."""

    def __init__(
        self,
        instructions_path: Path = DEFAULT_INSTRUCTIONS_PATH,
        causes_json_override: Path | None = None,
        reversals_json_override: Path | None = None,
        treatments_json_override: Path | None = None,
        correlations_json_override: Path | None = None,
        json_output_override: Path | None = None,
        md_output_override: Path | None = None,
    ) -> None:
        self.instructions_path = instructions_path
        self.causes_json_override = causes_json_override
        self.reversals_json_override = reversals_json_override
        self.treatments_json_override = treatments_json_override
        self.correlations_json_override = correlations_json_override
        self.json_output_override = json_output_override
        self.md_output_override = md_output_override

    def run(self) -> SuggestionsBuildResult:
        base_cfg = load_suggestions_config(self.instructions_path)
        config = SuggestionsConfig(
            instructions_path=base_cfg.instructions_path,
            raw_text=base_cfg.raw_text,
            causes_json_path=self.causes_json_override or base_cfg.causes_json_path,
            reversals_json_path=self.reversals_json_override or base_cfg.reversals_json_path,
            treatments_json_path=self.treatments_json_override or base_cfg.treatments_json_path,
            correlations_json_path=self.correlations_json_override or base_cfg.correlations_json_path,
            output_json_path=self.json_output_override or base_cfg.output_json_path,
            output_md_path=self.md_output_override or base_cfg.output_md_path,
            top_n=base_cfg.top_n,
        )

        for label, path in (
            ("ALS Causes", config.causes_json_path),
            ("ALS Reversals", config.reversals_json_path),
            ("Promising Treatments", config.treatments_json_path),
            ("Correlation Analysis", config.correlations_json_path),
        ):
            if not path.is_file():
                raise FileNotFoundError(f"{label} source file not found: {path}")

        causes_raw = json.loads(config.causes_json_path.read_text(encoding="utf-8"))
        reversals_raw = json.loads(config.reversals_json_path.read_text(encoding="utf-8"))
        treatments_raw = json.loads(config.treatments_json_path.read_text(encoding="utf-8"))
        corr_raw = json.loads(config.correlations_json_path.read_text(encoding="utf-8"))

        report = build_practical_suggestions(config, causes_raw, reversals_raw, treatments_raw, corr_raw)
        json_path = write_json_report(report, config.output_json_path)
        md_path = write_markdown_report(report, config.output_md_path)

        return SuggestionsBuildResult(
            report=report,
            output_json_path=json_path,
            output_md_path=md_path,
        )
