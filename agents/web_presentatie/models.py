"""Zelfstandige Pydantic-modellen voor het inlezen van de uitvoerbestanden van Agent 1, Agent 2 en Agent 3."""

from __future__ import annotations

from pydantic import BaseModel, Field


class CauseSource(BaseModel):
    title: str
    url: str
    source_type: str = ""
    domain: str = ""
    year: int | None = None


class CauseItem(BaseModel):
    rank: int
    name: str
    category: str = "Niet gespecificeerd"
    evidence_strength: str = "Niet gespecificeerd"
    evidence_score: float = 0.0
    web_mentions: int = 0
    scientific_mentions: int = 0
    summary: str = ""
    mechanism: str = ""
    key_factors: list[str] = Field(default_factory=list)
    evidence_excerpts: list[str] = Field(default_factory=list)
    sources: list[CauseSource] = Field(default_factory=list)


class CausesReportData(BaseModel):
    generated_at: str = "Onbekend"
    topic: str = "Mogelijke oorzaken en risicofactoren van ALS"
    queries_executed: list[str] = Field(default_factory=list)
    total_web_sources: int = 0
    total_scientific_sources: int = 0
    pages_fetched: int = 0
    top_causes: list[CauseItem] = Field(default_factory=list)
    disclaimer: str = ""


class ReversalSource(BaseModel):
    title: str
    url: str
    source_type: str = ""
    domain: str = ""
    year: int | None = None
    identifier: str | None = None


class ClinicalTrialItem(BaseModel):
    nct_id: str
    title: str
    status: str = "ONBEKEND"
    summary: str = ""
    url: str = ""


class ProgramOverviewData(BaseModel):
    confirmed_reversals_count: int | None = None
    confirmed_count_source_url: str | None = None
    official_definition: str = ""
    proposed_explanations: list[str] = Field(default_factory=list)
    roar_trials_listed: list[str] = Field(default_factory=list)
    collaborations: list[str] = Field(default_factory=list)


class ReversalEntryItem(BaseModel):
    id: str = ""
    label: str
    entry_type: str = "geclusterd_cohort"
    documented_cases_count: int | None = None
    cohort_note: str = ""
    primary_factor_category: str = "Niet publiek gespecificeerd"
    suspected_or_associated_factors: list[str] = Field(default_factory=list)
    clinical_validation_status: str = ""
    summary: str = ""
    evidence_excerpts: list[str] = Field(default_factory=list)
    sources: list[ReversalSource] = Field(default_factory=list)


class ReversalsReportData(BaseModel):
    schema_version: str = "1.0"
    agent_name: str = "bedlack_reversals"
    generated_at: str = "Onbekend"
    data_policy: str = ""
    topic: str = "Gedocumenteerde ALS-reversals van Dr. Richard Bedlack"
    program_overview: ProgramOverviewData = Field(default_factory=ProgramOverviewData)
    reversals_overview: list[ReversalEntryItem] = Field(default_factory=list)
    clinical_trials: list[ClinicalTrialItem] = Field(default_factory=list)
    total_sources_collected: int = 0
    sources_by_type: dict[str, int] = Field(default_factory=dict)
    all_verified_sources: list[ReversalSource] = Field(default_factory=list)
    privacy_and_overlap_note: str = ""
    disclaimer: str = ""


class CorrelationSourceItem(BaseModel):
    title: str
    url: str
    origin_agent: str = ""
    source_type: str = ""
    year: int | None = None
    identifier: str | None = None


class CorrelationRankEntry(BaseModel):
    rank: int
    id: str = ""
    cause_or_factor: str
    category: str = ""
    intended_effect_on_reversal: str = ""
    linked_agent1_cause: str = ""
    linked_agent2_reversal: str = ""
    substantiation: str = ""
    evidence_certainty_level: str = ""
    certainty_tier: str = "hypothetisch"
    plausibility_score: float = 0.0
    missing_or_hypothetical_notes: list[str] = Field(default_factory=list)
    sources: list[CorrelationSourceItem] = Field(default_factory=list)


class CorrelationReportData(BaseModel):
    schema_version: str = "1.0"
    agent_name: str = "correlatie_analyse"
    generated_at: str = "Onbekend"
    instructions_file: str = ""
    source_files: dict[str, str] = Field(default_factory=dict)
    data_policy: str = ""
    methodology: str = ""
    top_correlations: list[CorrelationRankEntry] = Field(default_factory=list)
    global_limitations: list[str] = Field(default_factory=list)
    disclaimer: str = ""


class DataGapNotice(BaseModel):
    """Expliciete melding over ontbrekende gegevens, bronnen of niet-gespecificeerde redenen."""

    section: str
    item: str
    detail: str
