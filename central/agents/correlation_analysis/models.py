"""Standalone Pydantic v2 models for Correlation Analysis between ALS Causes and ALS Reversals."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Literal

from pydantic import BaseModel, Field


# --- Standalone input models for ALS Causes (output/als_causes.json) ---


class CauseSourceInput(BaseModel):
    title: str
    url: str
    source_type: str = ""
    domain: str = ""
    year: int | None = None


class CauseItemInput(BaseModel):
    rank: int
    name: str
    category: str = ""
    evidence_strength: str = ""
    evidence_score: float = 0.0
    web_mentions: int = 0
    scientific_mentions: int = 0
    summary: str = ""
    mechanism: str = ""
    key_factors: list[str] = Field(default_factory=list)
    evidence_excerpts: list[str] = Field(default_factory=list)
    sources: list[CauseSourceInput] = Field(default_factory=list)


class CausesReportInput(BaseModel):
    generated_at: str = "Unknown"
    topic: str = ""
    total_web_sources: int = 0
    total_scientific_sources: int = 0
    pages_fetched: int = 0
    top_causes: list[CauseItemInput] = Field(default_factory=list)
    disclaimer: str = ""


# --- Standalone input models for ALS Reversals (output/als_reversals.json) ---


class ReversalSourceInput(BaseModel):
    title: str
    url: str
    source_type: str = ""
    domain: str = ""
    year: int | None = None
    identifier: str | None = None


class ClinicalTrialInput(BaseModel):
    nct_id: str
    title: str
    status: str = ""
    summary: str = ""
    url: str = ""


class ProgramOverviewInput(BaseModel):
    confirmed_reversals_count: int | None = None
    confirmed_count_source_url: str | None = None
    official_definition: str = ""
    proposed_explanations: list[str] = Field(default_factory=list)
    roar_trials_listed: list[str] = Field(default_factory=list)
    collaborations: list[str] = Field(default_factory=list)


class ReversalEntryInput(BaseModel):
    id: str = ""
    label: str
    entry_type: str = ""
    documented_cases_count: int | None = None
    cohort_note: str = ""
    primary_factor_category: str = ""
    suspected_or_associated_factors: list[str] = Field(default_factory=list)
    clinical_validation_status: str = ""
    summary: str = ""
    evidence_excerpts: list[str] = Field(default_factory=list)
    sources: list[ReversalSourceInput] = Field(default_factory=list)


class ReversalsReportInput(BaseModel):
    schema_version: str = "1.0"
    agent_name: str = "als_reversals"
    generated_at: str = "Unknown"
    data_policy: str = ""
    topic: str = ""
    program_overview: ProgramOverviewInput = Field(default_factory=ProgramOverviewInput)
    reversals_overview: list[ReversalEntryInput] = Field(default_factory=list)
    clinical_trials: list[ClinicalTrialInput] = Field(default_factory=list)
    total_sources_collected: int = 0
    privacy_and_overlap_note: str = ""
    disclaimer: str = ""


# --- Output models for output/correlation_analysis.json ---


CertaintyTier = Literal[
    "moderate_to_strong",
    "moderate",
    "hypothetical",
    "weak",
    "unknown",
    "refuted",
]


class CorrelationSourceRef(BaseModel):
    """Verified source reference originating from either the ALS Causes or ALS Reversals agent."""

    title: str
    url: str
    origin_agent: Literal["als_causes", "als_reversals"]
    source_type: str = ""
    year: int | None = None
    identifier: str | None = None


class CorrelationRankItem(BaseModel):
    """A ranked correlation (rank 1 through 10) between an ALS probable cause and documented ALS reversals."""

    rank: int = Field(ge=1, le=10)
    id: str
    cause_or_factor: str
    category: str
    intended_effect_on_reversal: str
    linked_cause: str
    linked_reversal: str
    substantiation: str
    evidence_certainty_level: str
    certainty_tier: CertaintyTier
    plausibility_score: float = Field(ge=0.0, le=100.0)
    missing_or_hypothetical_notes: list[str] = Field(default_factory=list)
    sources: list[CorrelationSourceRef] = Field(default_factory=list)


class CorrelationReport(BaseModel):
    """Complete structured correlation report for downstream agents and end users."""

    schema_version: str = "1.0"
    agent_name: str = "correlation_analysis"
    generated_at: str = Field(
        default_factory=lambda: datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")
    )
    instructions_file: str
    source_files: dict[str, str] = Field(default_factory=dict)
    data_policy: str = (
        "Strictly source-driven: no fabricated facts, patient records, or extra medical claims. "
        "All links, counts, and source references are drawn directly from the outputs of "
        "als_causes (als_causes.json) and als_reversals (als_reversals.json)."
    )
    methodology: str = (
        "The Correlation Analysis agent cross-references the top 5 probable causes/risk factors of ALS "
        "(als_causes) against documented ALS reversals, ST.A.R./R.O.A.R. cohorts, ALSUntangled cases, "
        "peer-reviewed case reports, and ClinicalTrials.gov studies (als_reversals), ranking the top 10 "
        "links in descending order of mechanistic overlap, cohort size, and clinical validation status."
    )
    top_correlations: list[CorrelationRankItem] = Field(default_factory=list)
    global_limitations: list[str] = Field(default_factory=list)
    disclaimer: str = (
        "Medical Disclaimer: This correlation overview is an analytical cross-comparison of "
        "existing research outputs. Correlation does not imply causation, and this report does not "
        "constitute medical advice or proof of therapeutic efficacy."
    )
