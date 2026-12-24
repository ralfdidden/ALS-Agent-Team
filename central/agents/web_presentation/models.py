"""Standalone Pydantic models for reading all four Central Agent Network JSON outputs."""

from __future__ import annotations

from pydantic import BaseModel, Field


# --- 1. ALS Causes (als_causes.json) ---


class CauseSource(BaseModel):
    title: str
    url: str
    source_type: str = ""
    domain: str = ""
    year: int | None = None


class CauseItem(BaseModel):
    rank: int
    name: str
    category: str = "Not specified"
    evidence_strength: str = "Not specified"
    evidence_score: float = 0.0
    web_mentions: int = 0
    scientific_mentions: int = 0
    summary: str = ""
    mechanism: str = ""
    key_factors: list[str] = Field(default_factory=list)
    evidence_excerpts: list[str] = Field(default_factory=list)
    sources: list[CauseSource] = Field(default_factory=list)


class CausesReportData(BaseModel):
    generated_at: str = "Unknown"
    topic: str = "Suspected Causes and Risk Factors of ALS"
    queries_executed: list[str] = Field(default_factory=list)
    total_web_sources: int = 0
    total_scientific_sources: int = 0
    pages_fetched: int = 0
    top_causes: list[CauseItem] = Field(default_factory=list)
    disclaimer: str = ""


# --- 2. ALS Reversals (als_reversals.json — HealingALS Individual Directory) ---


class ReversalDirectorySource(BaseModel):
    title: str
    url: str
    source_type: str = ""
    domain: str = ""
    year: int | None = None


class BedlackReferenceData(BaseModel):
    registry_url: str = "https://alsreversals.com/"
    confirmed_reversals_count: int | None = None
    note: str = ""


class ReversalIndividualItem(BaseModel):
    id: str = ""
    name: str
    category: str = ""
    categories: list[str] = Field(default_factory=list)
    diagnosis_info: str = "Not specified"
    recovery_approach: str = "Unknown — not found on public web sources"
    approach_known: bool = False
    approach_themes: list[str] = Field(default_factory=list)
    bedlack_case_number: str | None = None
    source_origin: str = "Not found"
    source_url: str = ""
    additional_sources: list[ReversalDirectorySource] = Field(default_factory=list)


class ReversalsSummaryStatsData(BaseModel):
    total_individuals: int = 0
    by_category: dict[str, int] = Field(default_factory=dict)
    approach_known_count: int = 0
    approach_unknown_count: int = 0
    bedlack_cross_referenced_count: int = 0
    theme_counts: dict[str, int] = Field(default_factory=dict)


class ALSReversalsDirectoryData(BaseModel):
    schema_version: str = "2.0"
    agent_name: str = "als_reversals"
    generated_at: str = "Unknown"
    primary_source_url: str = "https://healingals.org/als-reversals/"
    data_policy: str = ""
    topic: str = "Documented Individual ALS Reversals (HealingALS.org)"
    bedlack_reference: BedlackReferenceData = Field(default_factory=BedlackReferenceData)
    summary_stats: ReversalsSummaryStatsData = Field(default_factory=ReversalsSummaryStatsData)
    individuals: list[ReversalIndividualItem] = Field(default_factory=list)
    total_sources_collected: int = 0
    all_verified_sources: list[ReversalDirectorySource] = Field(default_factory=list)
    disclaimer: str = ""


# --- 3. Promising Treatments & Medications (promising_treatments.json — Dr. Bedlack / ST.A.R. / R.O.A.R.) ---


class TreatmentSource(BaseModel):
    title: str
    url: str
    source_type: str = ""
    domain: str = ""
    year: int | None = None
    identifier: str | None = None


class ClinicalTrialItem(BaseModel):
    nct_id: str
    title: str
    status: str = "UNKNOWN"
    summary: str = ""
    url: str = ""


class ProgramOverviewData(BaseModel):
    confirmed_reversals_count: int | None = None
    confirmed_count_source_url: str | None = None
    official_definition: str = ""
    proposed_explanations: list[str] = Field(default_factory=list)
    roar_trials_listed: list[str] = Field(default_factory=list)
    collaborations: list[str] = Field(default_factory=list)


class TreatmentEntryItem(BaseModel):
    id: str = ""
    label: str
    entry_type: str = "clustered_cohort"
    documented_cases_count: int | None = None
    cohort_note: str = ""
    primary_factor_category: str = "Not publicly specified"
    suspected_or_associated_factors: list[str] = Field(default_factory=list)
    clinical_validation_status: str = ""
    summary: str = ""
    evidence_excerpts: list[str] = Field(default_factory=list)
    sources: list[TreatmentSource] = Field(default_factory=list)


class PromisingTreatmentsReportData(BaseModel):
    schema_version: str = "1.0"
    agent_name: str = "promising_treatments"
    generated_at: str = "Unknown"
    data_policy: str = ""
    topic: str = "Promising ALS Treatments, Supplements & Clinical Trials (Dr. Bedlack)"
    program_overview: ProgramOverviewData = Field(default_factory=ProgramOverviewData)
    treatments_overview: list[TreatmentEntryItem] = Field(default_factory=list)
    clinical_trials: list[ClinicalTrialItem] = Field(default_factory=list)
    total_sources_collected: int = 0
    sources_by_type: dict[str, int] = Field(default_factory=dict)
    all_verified_sources: list[TreatmentSource] = Field(default_factory=list)
    privacy_and_overlap_note: str = ""
    disclaimer: str = ""


# --- 4. Correlation Analysis (correlation_analysis.json) ---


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
    linked_cause: str = ""
    linked_reversal: str = ""
    linked_treatment: str = ""
    substantiation: str = ""
    evidence_certainty_level: str = ""
    certainty_tier: str = "hypothetical"
    plausibility_score: float = 0.0
    missing_or_hypothetical_notes: list[str] = Field(default_factory=list)
    sources: list[CorrelationSourceItem] = Field(default_factory=list)


class CorrelationReportData(BaseModel):
    schema_version: str = "2.0"
    agent_name: str = "correlation_analysis"
    generated_at: str = "Unknown"
    instructions_file: str = ""
    source_files: dict[str, str] = Field(default_factory=dict)
    data_policy: str = ""
    methodology: str = ""
    top_correlations: list[CorrelationRankEntry] = Field(default_factory=list)
    global_limitations: list[str] = Field(default_factory=list)
    disclaimer: str = ""


# --- 5. Practical Suggestions (practical_suggestions.json) ---


class SuggestionSourceData(BaseModel):
    title: str
    url: str
    origin_agent: str = ""


class RelatedPageData(BaseModel):
    label: str
    href: str


class PracticalSuggestionEntry(BaseModel):
    rank: int
    id: str = ""
    title: str
    category: str = ""
    plain_summary: str = ""
    what_to_explore: list[str] = Field(default_factory=list)
    why_it_ranks_here: str = ""
    evidence_label: str = ""
    evidence_tier: str = "mixed_signals"
    caution_note: str = ""
    healingals_mention_count: int = 0
    healingals_documented_total: int = 0
    priority_score: float = 0.0
    related_pages: list[RelatedPageData] = Field(default_factory=list)
    sources: list[SuggestionSourceData] = Field(default_factory=list)


class PracticalSuggestionsData(BaseModel):
    schema_version: str = "1.0"
    agent_name: str = "practical_suggestions"
    generated_at: str = "Unknown"
    prioritization_method: str = ""
    data_policy: str = ""
    top_suggestions: list[PracticalSuggestionEntry] = Field(default_factory=list)
    disclaimer: str = ""


class DataGapNotice(BaseModel):
    """Explicit notice about missing fields, sources, or unspecified reasons."""

    section: str
    item: str
    detail: str
