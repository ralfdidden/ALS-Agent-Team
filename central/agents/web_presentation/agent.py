"""Core logic of WebPresentationAgent: reads instructions and source JSONs, audits data gaps, and renders HTML."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from .config import DEFAULT_INSTRUCTIONS_PATH, PresentationConfig, load_presentation_config
from .models import (
    CausesReportData,
    CorrelationReportData,
    DataGapNotice,
    ReversalsReportData,
)
from .renderer import render_html_page


@dataclass
class PresentationBuildResult:
    """Summary of an HTML generation run by WebPresentationAgent."""

    output_html_path: Path
    causes_loaded: bool
    reversals_loaded: bool
    correlations_loaded: bool
    causes_count: int
    reversals_entries_count: int
    clinical_trials_count: int
    correlations_count: int
    gaps: list[DataGapNotice]
    html_size_bytes: int


class WebPresentationAgent:
    """Standalone agent that converts ALS Causes, ALS Reversals, and Correlation Analysis outputs into one readable HTML page."""

    def __init__(
        self,
        instructions_path: Path = DEFAULT_INSTRUCTIONS_PATH,
        causes_json_override: Path | None = None,
        reversals_json_override: Path | None = None,
        correlations_json_override: Path | None = None,
        output_html_override: Path | None = None,
    ) -> None:
        self.instructions_path = instructions_path
        self.causes_json_override = causes_json_override
        self.reversals_json_override = reversals_json_override
        self.correlations_json_override = correlations_json_override
        self.output_html_override = output_html_override

    def run(self) -> PresentationBuildResult:
        """Read instructions and source reports, audit data gaps, and generate the HTML page."""
        base_cfg = load_presentation_config(self.instructions_path)
        config = PresentationConfig(
            instructions_path=base_cfg.instructions_path,
            raw_text=base_cfg.raw_text,
            page_title=base_cfg.page_title,
            page_subtitle=base_cfg.page_subtitle,
            language=base_cfg.language,
            causes_json_path=self.causes_json_override or base_cfg.causes_json_path,
            reversals_json_path=self.reversals_json_override or base_cfg.reversals_json_path,
            correlations_json_path=self.correlations_json_override or base_cfg.correlations_json_path,
            output_html_path=self.output_html_override or base_cfg.output_html_path,
            editorial_rules=base_cfg.editorial_rules,
        )

        causes_data = self._load_causes(config.causes_json_path)
        reversals_data = self._load_reversals(config.reversals_json_path)
        correlations_data = self._load_correlations(config.correlations_json_path)

        if causes_data is None and reversals_data is None and correlations_data is None:
            raise FileNotFoundError(
                "None of the JSON source files were found: "
                f"{config.causes_json_path}, {config.reversals_json_path}, {config.correlations_json_path}."
            )

        gaps = self._audit_data_gaps(config, causes_data, reversals_data, correlations_data)
        html_content = render_html_page(config, causes_data, reversals_data, correlations_data, gaps)

        config.output_html_path.parent.mkdir(parents=True, exist_ok=True)
        config.output_html_path.write_text(html_content, encoding="utf-8")

        return PresentationBuildResult(
            output_html_path=config.output_html_path,
            causes_loaded=causes_data is not None,
            reversals_loaded=reversals_data is not None,
            correlations_loaded=correlations_data is not None,
            causes_count=len(causes_data.top_causes) if causes_data else 0,
            reversals_entries_count=len(reversals_data.reversals_overview) if reversals_data else 0,
            clinical_trials_count=len(reversals_data.clinical_trials) if reversals_data else 0,
            correlations_count=len(correlations_data.top_correlations) if correlations_data else 0,
            gaps=gaps,
            html_size_bytes=len(html_content.encode("utf-8")),
        )

    @staticmethod
    def _load_causes(path: Path) -> CausesReportData | None:
        if not path.is_file():
            return None
        return CausesReportData.model_validate_json(path.read_text(encoding="utf-8"))

    @staticmethod
    def _load_reversals(path: Path) -> ReversalsReportData | None:
        if not path.is_file():
            return None
        return ReversalsReportData.model_validate_json(path.read_text(encoding="utf-8"))

    @staticmethod
    def _load_correlations(path: Path) -> CorrelationReportData | None:
        if not path.is_file():
            return None
        return CorrelationReportData.model_validate_json(path.read_text(encoding="utf-8"))

    @staticmethod
    def _audit_data_gaps(
        config: PresentationConfig,
        causes_data: CausesReportData | None,
        reversals_data: ReversalsReportData | None,
        correlations_data: CorrelationReportData | None,
    ) -> list[DataGapNotice]:
        """Transparently record where sources, counts, or specific reasons are missing."""
        gaps: list[DataGapNotice] = []

        if causes_data is None:
            gaps.append(
                DataGapNotice(
                    section="ALS Causes",
                    item="Source file missing",
                    detail=f"File not found at {config.causes_json_path}.",
                )
            )
        else:
            for cause in causes_data.top_causes:
                if not cause.sources:
                    gaps.append(
                        DataGapNotice(
                            section="ALS Causes",
                            item=cause.name,
                            detail="No source links included in the JSON report.",
                        )
                    )
                if cause.web_mentions == 0:
                    gaps.append(
                        DataGapNotice(
                            section="ALS Causes",
                            item=cause.name,
                            detail=(
                                f"Based exclusively on {cause.scientific_mentions} scientific "
                                "publications (0 web mentions in this run)."
                            ),
                        )
                    )

        if reversals_data is None:
            gaps.append(
                DataGapNotice(
                    section="ALS Reversals",
                    item="Source file missing",
                    detail=f"File not found at {config.reversals_json_path}.",
                )
            )
        else:
            po = reversals_data.program_overview
            missing_program_fields: list[str] = []
            if not po.official_definition:
                missing_program_fields.append("official definition")
            if not po.proposed_explanations:
                missing_program_fields.append("individual program hypotheses")
            if not po.collaborations:
                missing_program_fields.append("list of collaborating partners")
            if missing_program_fields:
                gaps.append(
                    DataGapNotice(
                        section="ALS Reversals",
                        item="ST.A.R. program_overview fields",
                        detail=(
                            f"Not parsed in the source file ({', '.join(missing_program_fields)}); "
                            "intentionally not filled in manually."
                        ),
                    )
                )

            for entry in reversals_data.reversals_overview:
                if (
                    entry.entry_type == "non_public_dossier"
                    or "not publicly specified" in entry.primary_factor_category.lower()
                ):
                    gaps.append(
                        DataGapNotice(
                            section="ALS Reversals",
                            item=entry.label,
                            detail=(
                                "Individual reasons/interventions per patient are not publicly "
                                "specified due to medical privacy regulations (HIPAA)."
                            ),
                        )
                    )
                elif entry.documented_cases_count is None:
                    gaps.append(
                        DataGapNotice(
                            section="ALS Reversals",
                            item=entry.label,
                            detail="Exact case count within this subcohort is omitted in the public abstract.",
                        )
                    )
                if not entry.sources:
                    gaps.append(
                        DataGapNotice(
                            section="ALS Reversals",
                            item=entry.label,
                            detail="No source links attached in the source file.",
                        )
                    )

        if correlations_data is None:
            gaps.append(
                DataGapNotice(
                    section="Correlation Analysis",
                    item="Correlation file missing",
                    detail=f"File not found at {config.correlations_json_path}.",
                )
            )
        else:
            for item in correlations_data.top_correlations:
                if item.certainty_tier in ("unknown", "refuted"):
                    gaps.append(
                        DataGapNotice(
                            section="Correlation Analysis",
                            item=f"Rank #{item.rank}: {item.cause_or_factor}",
                            detail=item.evidence_certainty_level,
                        )
                    )
                if not item.sources:
                    gaps.append(
                        DataGapNotice(
                            section="Correlation Analysis",
                            item=f"Rank #{item.rank}: {item.cause_or_factor}",
                            detail="No source links attached in the correlation report.",
                        )
                    )

        return gaps
