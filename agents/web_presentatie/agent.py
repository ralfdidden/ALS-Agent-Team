"""Kernlogica van de WebPresentationAgent: leest instructies en bron-JSON's, auditeert lacunes en bouwt HTML."""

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
    """Samenvatting van een uitgevoerde HTML-generatie door de WebPresentationAgent."""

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
    """Zelfstandige agent die uitvoer van Agent 1, Agent 2 en Agent 3 omzet naar één HTML-pagina."""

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
        """Lees instructies en bronrapporten in, controleer op lacunes en genereer de HTML-pagina."""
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
                "Geen van de JSON-bronbestanden gevonden: "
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
        """Inventariseer eerlijk waar bronnen, aantallen of specifieke redenen ontbreken."""
        gaps: list[DataGapNotice] = []

        if causes_data is None:
            gaps.append(
                DataGapNotice(
                    section="Agent 1",
                    item="Bronbestand ontbreekt",
                    detail=f"Bestand niet aangetroffen op {config.causes_json_path}.",
                )
            )
        else:
            for cause in causes_data.top_causes:
                if not cause.sources:
                    gaps.append(
                        DataGapNotice(
                            section="Agent 1",
                            item=cause.name,
                            detail="Geen bronlinks vermeld in het JSON-rapport.",
                        )
                    )
                if cause.web_mentions == 0:
                    gaps.append(
                        DataGapNotice(
                            section="Agent 1",
                            item=cause.name,
                            detail=(
                                f"Uitsluitend gebaseerd op {cause.scientific_mentions} wetenschappelijke "
                                "publicaties (0 webvermeldingen in deze run)."
                            ),
                        )
                    )

        if reversals_data is None:
            gaps.append(
                DataGapNotice(
                    section="Agent 2",
                    item="Bronbestand ontbreekt",
                    detail=f"Bestand niet aangetroffen op {config.reversals_json_path}.",
                )
            )
        else:
            po = reversals_data.program_overview
            missing_program_fields: list[str] = []
            if not po.official_definition:
                missing_program_fields.append("officiële definitie")
            if not po.proposed_explanations:
                missing_program_fields.append("losse programmahypothesen")
            if not po.collaborations:
                missing_program_fields.append("lijst met samenwerkingspartners")
            if missing_program_fields:
                gaps.append(
                    DataGapNotice(
                        section="Agent 2",
                        item="ST.A.R. program_overview velden",
                        detail=(
                            f"Niet uitgelezen in het bronbestand ({', '.join(missing_program_fields)}); "
                            "daarom niet handmatig aangevuld."
                        ),
                    )
                )

            for entry in reversals_data.reversals_overview:
                if entry.entry_type == "niet_publiek_dossier" or "niet publiek gespecificeerd" in entry.primary_factor_category.lower():
                    gaps.append(
                        DataGapNotice(
                            section="Agent 2",
                            item=entry.label,
                            detail=(
                                "Individuele redenen/interventies per patiënt zijn om medische privacyredenen "
                                "(HIPAA) niet publiek gespecificeerd."
                            ),
                        )
                    )
                elif entry.documented_cases_count is None:
                    gaps.append(
                        DataGapNotice(
                            section="Agent 2",
                            item=entry.label,
                            detail="Exact aantal gevallen binnen dit subcohort ontbreekt in het openbare bronabstract.",
                        )
                    )
                if not entry.sources:
                    gaps.append(
                        DataGapNotice(
                            section="Agent 2",
                            item=entry.label,
                            detail="Geen bronlinks gekoppeld in het bronbestand.",
                        )
                    )

        if correlations_data is None:
            gaps.append(
                DataGapNotice(
                    section="Agent 3",
                    item="Correlatiebestand ontbreekt",
                    detail=f"Bestand niet aangetroffen op {config.correlations_json_path}.",
                )
            )
        else:
            for item in correlations_data.top_correlations:
                if item.certainty_tier in ("onbekend", "weerlegd"):
                    gaps.append(
                        DataGapNotice(
                            section="Agent 3",
                            item=f"Rang #{item.rank}: {item.cause_or_factor}",
                            detail=item.evidence_certainty_level,
                        )
                    )
                if not item.sources:
                    gaps.append(
                        DataGapNotice(
                            section="Agent 3",
                            item=f"Rang #{item.rank}: {item.cause_or_factor}",
                            detail="Geen bronlinks gekoppeld in het correlatierapport.",
                        )
                    )

        return gaps
