"""Standalone Pydantic v2 models for the correlation analysis between Agent 1 and Agent 2."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Literal

from pydantic import BaseModel, Field


# --- Standalone input models for Agent 1 (output/als_report.json) ---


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


# --- Standalone input models for Agent 2 (output/bedlack_reversals.json) ---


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
    agent_name: str = "bedlack_reversals"
    generated_at: str = "Unknown"
    data_policy: str = ""
    topic: str = ""
    program_overview: ProgramOverviewInput = Field(default_factory=ProgramOverviewInput)
    reversals_overview: list[ReversalEntryInput] = Field(default_factory=list)
    clinical_trials: list[ClinicalTrialInput] = Field(default_factory=list)
    total_sources_collected: int = 0
    privacy_and_overlap_note: str = ""
    disclaimer: str = ""


# --- Output models for output/correlation_recovery.json ---


CertaintyTier = Literal[
    "moderate_to_strong",
    "moderate",
    "hypothetical",
    "weak",
    "unknown",
    "refuted",
]


class CorrelationSourceRef(BaseModel):
    """Verified source reference originating from either upstream research agent."""

    title: str
    url: str
    origin_agent: Literal["agent1_causes", "agent2_bedlack_reversals"]
    source_type: str = ""
    year: int | None = None
    identifier: str | None = None


class CorrelationRankItem(BaseModel):
    """A ranked correlation (rank 1 through 10) between an ALS cause and documented ALS reversals."""

    rank: int = Field(ge=1, le=10)
    id: str
    cause_or_factor: str
    category: str
    intended_effect_on_reversal: str
    linked_agent1_cause: str
    linked_agent2_reversal: str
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
        "Agent 1 (als_report.json) and Agent 2 (bedlack_reversals.json)."
    )
    methodology: str = (
        "The correlation agent cross-references the top 5 suspected causes/risk factors of ALS (Agent 1) "
        "against documented ALS reversals, ST.A.R./R.O.A.R. cohorts, ALSUntangled cases, and "
        "ClinicalTrials.gov studies by Dr. Richard Bedlack (Agent 2), ranking the top 10 links in "
        "descending order of mechanistic overlap, cohort size, and clinical validation status."
    )
    top_correlations: list[CorrelationRankItem] = Field(default_factory=list)
    global_limitations: list[str] = Field(default_factory=list)
    disclaimer: str = (
        "Medical Disclaimer: This correlation overview is an analytical cross-comparison of "
        "existing research outputs. Correlation does not imply causation, and this report does not "
        "constitute medical advice or proof of therapeutic efficacy."
    )
