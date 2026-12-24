"""Core logic of WebPresentationAgent: reads all 4 source JSONs, audits data gaps, and renders HTML."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from .config import DEFAULT_INSTRUCTIONS_PATH, PresentationConfig, load_presentation_config
from .models import (
    ALSReversalsDirectoryData,
    CausesReportData,
    CorrelationReportData,
    DataGapNotice,
    PracticalSuggestionsData,
    PromisingTreatmentsReportData,
)
from .renderer import render_multipage_site


@dataclass
class PresentationBuildResult:
    """Summary of a multi-page HTML generation run by WebPresentationAgent."""

    output_html_path: Path
    generated_files: list[Path]
    causes_loaded: bool
    reversals_loaded: bool
    treatments_loaded: bool
    correlations_loaded: bool
    suggestions_loaded: bool
    causes_count: int
    reversals_individuals_count: int
    treatments_entries_count: int
    clinical_trials_count: int
    correlations_count: int
    suggestions_count: int
    gaps: list[DataGapNotice]
    html_size_bytes: int


class WebPresentationAgent:
    """Standalone agent that converts all 5 Central Agent Network JSON outputs into a multi-page HTML site."""

    def __init__(
        self,
        instructions_path: Path = DEFAULT_INSTRUCTIONS_PATH,
        causes_json_override: Path | None = None,
        reversals_json_override: Path | None = None,
        treatments_json_override: Path | None = None,
        correlations_json_override: Path | None = None,
        suggestions_json_override: Path | None = None,
        output_html_override: Path | None = None,
    ) -> None:
        self.instructions_path = instructions_path
        self.causes_json_override = causes_json_override
        self.reversals_json_override = reversals_json_override
        self.treatments_json_override = treatments_json_override
        self.correlations_json_override = correlations_json_override
        self.suggestions_json_override = suggestions_json_override
        self.output_html_override = output_html_override

    def run(self) -> PresentationBuildResult:
        """Read instructions and source reports, audit data gaps, and generate the multi-page HTML site."""
        base_cfg = load_presentation_config(self.instructions_path)
        config = PresentationConfig(
            instructions_path=base_cfg.instructions_path,
            raw_text=base_cfg.raw_text,
            page_title=base_cfg.page_title,
            page_subtitle=base_cfg.page_subtitle,
            language=base_cfg.language,
            causes_json_path=self.causes_json_override or base_cfg.causes_json_path,
            reversals_json_path=self.reversals_json_override or base_cfg.reversals_json_path,
            treatments_json_path=self.treatments_json_override or base_cfg.treatments_json_path,
            correlations_json_path=self.correlations_json_override or base_cfg.correlations_json_path,
            suggestions_json_path=self.suggestions_json_override or base_cfg.suggestions_json_path,
            output_html_path=self.output_html_override or base_cfg.output_html_path,
            editorial_rules=base_cfg.editorial_rules,
        )

        causes_data = self._load_causes(config.causes_json_path)
        reversals_data = self._load_reversals(config.reversals_json_path)
        treatments_data = self._load_treatments(config.treatments_json_path)
        correlations_data = self._load_correlations(config.correlations_json_path)
        suggestions_data = self._load_suggestions(config.suggestions_json_path)

        if (
            causes_data is None
            and reversals_data is None
            and treatments_data is None
            and correlations_data is None
            and suggestions_data is None
        ):
            raise FileNotFoundError(
                "None of the JSON source files were found: "
                f"{config.causes_json_path}, {config.reversals_json_path}, "
                f"{config.treatments_json_path}, {config.correlations_json_path}, {config.suggestions_json_path}."
            )

        gaps = self._audit_data_gaps(
            config, causes_data, reversals_data, treatments_data, correlations_data
        )
        out_dir = config.output_html_path.parent
        home_filename = config.output_html_path.name
        pages = render_multipage_site(
            config,
            causes_data,
            reversals_data,
            treatments_data,
            correlations_data,
            gaps,
            home_filename=home_filename,
            suggestions_data=suggestions_data,
        )

        out_dir.mkdir(parents=True, exist_ok=True)
        generated_files: list[Path] = []
        total_bytes = 0
        for filename, html_content in pages.items():
            target_path = out_dir / filename
            target_path.write_text(html_content, encoding="utf-8")
            generated_files.append(target_path)
            total_bytes += len(html_content.encode("utf-8"))

        return PresentationBuildResult(
            output_html_path=config.output_html_path,
            generated_files=generated_files,
            causes_loaded=causes_data is not None,
            reversals_loaded=reversals_data is not None,
            treatments_loaded=treatments_data is not None,
            correlations_loaded=correlations_data is not None,
            suggestions_loaded=suggestions_data is not None,
            causes_count=len(causes_data.top_causes) if causes_data else 0,
            reversals_individuals_count=len(reversals_data.individuals) if reversals_data else 0,
            treatments_entries_count=len(treatments_data.treatments_overview) if treatments_data else 0,
            clinical_trials_count=len(treatments_data.clinical_trials) if treatments_data else 0,
            correlations_count=len(correlations_data.top_correlations) if correlations_data else 0,
            suggestions_count=len(suggestions_data.top_suggestions) if suggestions_data else 0,
            gaps=gaps,
            html_size_bytes=total_bytes,
        )

    @staticmethod
    def _load_causes(path: Path) -> CausesReportData | None:
        if not path.is_file():
            return None
        return CausesReportData.model_validate_json(path.read_text(encoding="utf-8"))

    @staticmethod
    def _load_reversals(path: Path) -> ALSReversalsDirectoryData | None:
        if not path.is_file():
            return None
        return ALSReversalsDirectoryData.model_validate_json(path.read_text(encoding="utf-8"))

    @staticmethod
    def _load_treatments(path: Path) -> PromisingTreatmentsReportData | None:
        if not path.is_file():
            return None
        return PromisingTreatmentsReportData.model_validate_json(path.read_text(encoding="utf-8"))

    @staticmethod
    def _load_correlations(path: Path) -> CorrelationReportData | None:
        if not path.is_file():
            return None
        return CorrelationReportData.model_validate_json(path.read_text(encoding="utf-8"))

    @staticmethod
    def _load_suggestions(path: Path) -> PracticalSuggestionsData | None:
        if not path.is_file():
            return None
        return PracticalSuggestionsData.model_validate_json(path.read_text(encoding="utf-8"))

    @staticmethod
    def _audit_data_gaps(
        config: PresentationConfig,
        causes_data: CausesReportData | None,
        reversals_data: ALSReversalsDirectoryData | None,
        treatments_data: PromisingTreatmentsReportData | None,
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

        if reversals_data is None:
            gaps.append(
                DataGapNotice(
                    section="ALS Reversals (HealingALS)",
                    item="Source file missing",
                    detail=f"File not found at {config.reversals_json_path}.",
                )
            )
        else:
            unknown_count = reversals_data.summary_stats.approach_unknown_count
            total_count = reversals_data.summary_stats.total_individuals
            if unknown_count > 0:
                gaps.append(
                    DataGapNotice(
                        section="ALS Reversals (HealingALS)",
                        item=f"{unknown_count} of {total_count} individuals without public recovery approach",
                        detail=(
                            "No verifiable recovery approach was found on their HealingALS profile or via "
                            "public web search; explicitly labeled 'Unknown — not found on public web sources'."
                        ),
                    )
                )

        if treatments_data is None:
            gaps.append(
                DataGapNotice(
                    section="Promising Treatments (Dr. Bedlack)",
                    item="Source file missing",
                    detail=f"File not found at {config.treatments_json_path}.",
                )
            )
        else:
            for entry in treatments_data.treatments_overview:
                if (
                    entry.entry_type == "non_public_dossier"
                    or "not publicly specified" in entry.primary_factor_category.lower()
                ):
                    gaps.append(
                        DataGapNotice(
                            section="Promising Treatments (Dr. Bedlack)",
                            item=entry.label,
                            detail=(
                                "Individual patient dossiers in Duke/ST.A.R. are not publicly specified "
                                "due to medical privacy regulations (HIPAA)."
                            ),
                        )
                    )
                elif entry.documented_cases_count is None:
                    gaps.append(
                        DataGapNotice(
                            section="Promising Treatments (Dr. Bedlack)",
                            item=entry.label,
                            detail="Exact case count within this subcohort is omitted in the public abstract.",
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

        return gaps
