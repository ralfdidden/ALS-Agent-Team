"""Core logic of CorrelationAnalysisAgent: loads instructions & causes/reversals reports and writes JSON + Markdown."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from .analyzer import build_correlation_report
from .config import CorrelationConfig, DEFAULT_INSTRUCTIONS_PATH, load_correlation_config
from .exporter import write_json_report, write_markdown_report
from .models import CausesReportInput, CorrelationReport, ReversalsReportInput


@dataclass
class CorrelationBuildResult:
    """Summary of an executed correlation analysis run."""

    report: CorrelationReport
    output_json_path: Path
    output_md_path: Path
    causes_input_path: Path
    reversals_input_path: Path


class CorrelationAnalysisAgent:
    """Standalone agent that correlates ALS Causes and ALS Reversals outputs into a Top-10 recovery ranking."""

    def __init__(
        self,
        instructions_path: Path = DEFAULT_INSTRUCTIONS_PATH,
        causes_json_override: Path | None = None,
        reversals_json_override: Path | None = None,
        json_output_override: Path | None = None,
        md_output_override: Path | None = None,
    ) -> None:
        self.instructions_path = instructions_path
        self.causes_json_override = causes_json_override
        self.reversals_json_override = reversals_json_override
        self.json_output_override = json_output_override
        self.md_output_override = md_output_override

    def run(self) -> CorrelationBuildResult:
        """Load instructions and causes/reversals reports, compute Top-10 correlations, and write JSON + Markdown."""
        base_cfg = load_correlation_config(self.instructions_path)
        config = CorrelationConfig(
            instructions_path=base_cfg.instructions_path,
            raw_text=base_cfg.raw_text,
            causes_json_path=self.causes_json_override or base_cfg.causes_json_path,
            reversals_json_path=self.reversals_json_override or base_cfg.reversals_json_path,
            output_json_path=self.json_output_override or base_cfg.output_json_path,
            output_md_path=self.md_output_override or base_cfg.output_md_path,
            top_n=base_cfg.top_n,
            rules=base_cfg.rules,
        )

        if not config.causes_json_path.is_file():
            raise FileNotFoundError(
                f"ALS Causes source file not found: {config.causes_json_path}. "
                "Please run the ALS Causes agent (central/agents/als_causes/main.py) first."
            )
        if not config.reversals_json_path.is_file():
            raise FileNotFoundError(
                f"ALS Reversals source file not found: {config.reversals_json_path}. "
                "Please run the ALS Reversals agent (central/agents/als_reversals/main.py) first."
            )

        causes_data = CausesReportInput.model_validate_json(
            config.causes_json_path.read_text(encoding="utf-8")
        )
        reversals_data = ReversalsReportInput.model_validate_json(
            config.reversals_json_path.read_text(encoding="utf-8")
        )

        report = build_correlation_report(config, causes_data, reversals_data)
        json_path = write_json_report(report, config.output_json_path)
        md_path = write_markdown_report(report, config.output_md_path)

        return CorrelationBuildResult(
            report=report,
            output_json_path=json_path,
            output_md_path=md_path,
            causes_input_path=config.causes_json_path,
            reversals_input_path=config.reversals_json_path,
        )
