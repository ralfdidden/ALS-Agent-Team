"""Pydantic v2 datamodellen voor gestructureerde JSON- en Markdown-uitvoer van de Bedlack-agent."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Literal

from pydantic import BaseModel, Field


class SourceDocument(BaseModel):
    """Intern opgehaald brondocument uit het web, PubMed of ClinicalTrials.gov."""

    title: str
    url: str
    source_type: Literal["official_site", "pubmed", "clinical_trial", "web"]
    domain: str
    year: int | None = None
    pmid: str | None = None
    nct_id: str | None = None
    snippet: str = ""
    full_text: str = ""
    query: str = ""

    @property
    def combined_text(self) -> str:
        parts = [self.title, self.snippet, self.full_text]
        return "\n".join(part for part in parts if part)


class SourceReference(BaseModel):
    """Geverifieerde bronverwijzing voor eindgebruikers en andere agents."""

    title: str
    url: str
    source_type: Literal["official_site", "pubmed", "clinical_trial", "web"]
    domain: str
    year: int | None = None
    identifier: str | None = None


class ClinicalTrialInfo(BaseModel):
    """Geregistreerde ST.A.R.- of R.O.A.R.-studie op ClinicalTrials.gov."""

    nct_id: str
    title: str
    status: str
    summary: str
    url: str


class ProgramOverview(BaseModel):
    """Live opgehaalde kerngegevens van het ST.A.R.- en R.O.A.R.-programma van Dr. Bedlack."""

    confirmed_reversals_count: int | None = None
    confirmed_count_source_url: str | None = None
    official_definition: str = ""
    proposed_explanations: list[str] = Field(default_factory=list)
    roar_trials_listed: list[str] = Field(default_factory=list)
    collaborations: list[str] = Field(default_factory=list)


class ReversalEntry(BaseModel):
    """Een publiek gedocumenteerde individuele ALS-reversal of geclusterde onderzoeksgroep."""

    id: str
    label: str
    entry_type: Literal["individuele_casus", "geclusterd_cohort", "niet_publiek_dossier"]
    documented_cases_count: int | None = None
    cohort_note: str = ""
    primary_factor_category: str
    suspected_or_associated_factors: list[str] = Field(default_factory=list)
    clinical_validation_status: str
    summary: str
    evidence_excerpts: list[str] = Field(default_factory=list)
    sources: list[SourceReference] = Field(default_factory=list)


class AgentStepLog(BaseModel):
    """Logregel van een uitgevoerde stap in de Bedlack-agent."""

    step: str
    tool: str
    detail: str
    items_found: int = 0
    duration_seconds: float = 0.0
    status: Literal["ok", "warning", "error"] = "ok"


class BedlackReversalsReport(BaseModel):
    """Volledig machine- en mensleesbaar onderzoeksrapport voor andere agents en eindgebruikers."""

    schema_version: str = "1.0"
    agent_name: str = "bedlack_reversals"
    generated_at: str = Field(
        default_factory=lambda: datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")
    )
    instructions_file: str
    data_policy: str = (
        "Geen verzonnen data. Alle aantallen, casussen, cohortgroepen, klinische trials en "
        "factoren zijn uitsluitend gebaseerd op live opgehaalde en geverifieerde openbare bronnen."
    )
    topic: str = "Gedocumenteerde ALS-reversals van Dr. Richard Bedlack (Duke ALS Clinic / ST.A.R. / R.O.A.R.)"
    program_overview: ProgramOverview = Field(default_factory=ProgramOverview)
    reversals_overview: list[ReversalEntry] = Field(default_factory=list)
    clinical_trials: list[ClinicalTrialInfo] = Field(default_factory=list)
    total_sources_collected: int = 0
    sources_by_type: dict[str, int] = Field(default_factory=dict)
    all_verified_sources: list[SourceReference] = Field(default_factory=list)
    steps: list[AgentStepLog] = Field(default_factory=list)
    privacy_and_overlap_note: str = (
        "Individuele patiëntdossiers uit de Duke/ST.A.R.-database zijn om medische privacyredenen "
        "(HIPAA) grotendeels niet afzonderlijk openbaar gepubliceerd. De aantallen in ST.A.R.-deelstudies "
        "(zoals ST.A.R.-1, ST.A.R.-2 en StARLiTE) betreffen overlappende subgroepen binnen hetzelfde "
        "totaal aantal bevestigde reversals en mogen niet bij elkaar worden opgeteld."
    )
    disclaimer: str = (
        "Medische kanttekening: Een statistische of casuïstische associatie tussen een supplement of "
        "behandeling en een ALS-reversal bewijst geen oorzakelijk verband of werkzaamheid. Dit rapport "
        "is uitsluitend informatief en vormt geen medisch advies."
    )
