"""Zelfstandige Pydantic v2 modellen voor de correlatie-analyse tussen Agent 1 en Agent 2."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Literal

from pydantic import BaseModel, Field


# --- Zelfstandige invoermodellen voor Agent 1 (output/als_report.json) ---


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
    generated_at: str = "Onbekend"
    topic: str = ""
    total_web_sources: int = 0
    total_scientific_sources: int = 0
    pages_fetched: int = 0
    top_causes: list[CauseItemInput] = Field(default_factory=list)
    disclaimer: str = ""


# --- Zelfstandige invoermodellen voor Agent 2 (output/bedlack_reversals.json) ---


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
    generated_at: str = "Onbekend"
    data_policy: str = ""
    topic: str = ""
    program_overview: ProgramOverviewInput = Field(default_factory=ProgramOverviewInput)
    reversals_overview: list[ReversalEntryInput] = Field(default_factory=list)
    clinical_trials: list[ClinicalTrialInput] = Field(default_factory=list)
    total_sources_collected: int = 0
    privacy_and_overlap_note: str = ""
    disclaimer: str = ""


# --- Uitvoermodellen voor output/correlatie_herstel.json ---


CertaintyTier = Literal[
    "matig_tot_sterk",
    "matig",
    "hypothetisch",
    "zwak",
    "onbekend",
    "weerlegd",
]


class CorrelationSourceRef(BaseModel):
    """Geverifieerde bronverwijzing afkomstig uit een van beide brongenerators."""

    title: str
    url: str
    origin_agent: Literal["agent1_oorzaken", "agent2_bedlack_reversals"]
    source_type: str = ""
    year: int | None = None
    identifier: str | None = None


class CorrelationRankItem(BaseModel):
    """Een geordende correlatie (rang 1 t/m 10) tussen ALS-oorzaak en ALS-reversal."""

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
    """Volledig gestructureerd correlatierapport voor verdere agents en eindgebruikers."""

    schema_version: str = "1.0"
    agent_name: str = "correlatie_analyse"
    generated_at: str = Field(
        default_factory=lambda: datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")
    )
    instructions_file: str
    source_files: dict[str, str] = Field(default_factory=dict)
    data_policy: str = (
        "Streng brongestuurd: geen verzonnen feiten, patiëntgegevens of extra medische claims. "
        "Alle koppelingen, aantallen en bronverwijzingen komen rechtstreeks uit de uitvoer van "
        "Agent 1 (als_report.json) en Agent 2 (bedlack_reversals.json)."
    )
    methodology: str = (
        "De correlatie-agent toetst de 5 top-oorzaken/risicofactoren van ALS (Agent 1) aan de "
        "gedocumenteerde ALS-reversals, ST.A.R./R.O.A.R.-cohorten, ALSUntangled-casussen en "
        "ClinicalTrials.gov-studies van Dr. Richard Bedlack (Agent 2), en rangschikt de top-10 "
        "verbanden aflopend op mechanistische overlap, cohortomvang en klinische validatiestatus."
    )
    top_correlations: list[CorrelationRankItem] = Field(default_factory=list)
    global_limitations: list[str] = Field(default_factory=list)
    disclaimer: str = (
        "Medische kanttekening: Dit correlatieoverzicht is een analytische kruisvergelijking van "
        "bestaande onderzoeksuitvoer en vormt geen medisch advies of bewijs voor werkzaamheid."
    )
