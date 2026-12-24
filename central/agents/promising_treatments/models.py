"""Pydantic v2 data models for structured JSON and Markdown output of the ALS Reversals Agent."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Literal

from pydantic import BaseModel, Field


class SourceDocument(BaseModel):
    """Internally fetched source document from the web, PubMed, or ClinicalTrials.gov."""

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
    """Verified source reference for end users and downstream agents."""

    title: str
    url: str
    source_type: Literal["official_site", "pubmed", "clinical_trial", "web"]
    domain: str
    year: int | None = None
    identifier: str | None = None


class ClinicalTrialInfo(BaseModel):
    """Registered ALS reversal clinical study on ClinicalTrials.gov."""

    nct_id: str
    title: str
    status: str
    summary: str
    url: str


class ProgramOverview(BaseModel):
    """Live-fetched core details from the primary ALS reversals registry (Duke ST.A.R. / R.O.A.R.)."""

    confirmed_reversals_count: int | None = None
    confirmed_count_source_url: str | None = None
    official_definition: str = ""
    proposed_explanations: list[str] = Field(default_factory=list)
    roar_trials_listed: list[str] = Field(default_factory=list)
    collaborations: list[str] = Field(default_factory=list)


class ReversalEntry(BaseModel):
    """A publicly documented individual ALS reversal or clustered research cohort."""

    id: str
    label: str
    entry_type: Literal["individual_case", "clustered_cohort", "non_public_dossier"]
    documented_cases_count: int | None = None
    cohort_note: str = ""
    primary_factor_category: str
    suspected_or_associated_factors: list[str] = Field(default_factory=list)
    clinical_validation_status: str
    summary: str
    evidence_excerpts: list[str] = Field(default_factory=list)
    sources: list[SourceReference] = Field(default_factory=list)


class AgentStepLog(BaseModel):
    """Log entry for an executed step in the ALS Reversals Agent."""

    step: str
    tool: str
    detail: str
    items_found: int = 0
    duration_seconds: float = 0.0
    status: Literal["ok", "warning", "error"] = "ok"


class PromisingTreatmentsReport(BaseModel):
    """Complete machine- and human-readable promising treatments & clinical trials report."""

    schema_version: str = "1.0"
    agent_name: str = "promising_treatments"
    generated_at: str = Field(
        default_factory=lambda: datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")
    )
    instructions_file: str
    data_policy: str = (
        "No fabricated data. All candidate treatments, cohorts, clinical trials, and "
        "associated factors are strictly based on live-fetched and verified public sources."
    )
    topic: str = (
        "Promising ALS Treatments, Supplements & Clinical Trials "
        "(Primary Source: Dr. Richard Bedlack / ST.A.R. / R.O.A.R. / ALSUntangled)"
    )
    program_overview: ProgramOverview = Field(default_factory=ProgramOverview)
    treatments_overview: list[ReversalEntry] = Field(default_factory=list)
    clinical_trials: list[ClinicalTrialInfo] = Field(default_factory=list)
    total_sources_collected: int = 0
    sources_by_type: dict[str, int] = Field(default_factory=dict)
    all_verified_sources: list[SourceReference] = Field(default_factory=list)
    steps: list[AgentStepLog] = Field(default_factory=list)
    privacy_and_overlap_note: str = (
        "Individual patient records in clinical registries (such as the Duke/ST.A.R. database) "
        "are largely not published individually due to medical privacy regulations (HIPAA). Counts in "
        "ST.A.R. substudies (such as ST.A.R.-1, ST.A.R.-2, and StARLiTE) represent overlapping subgroups "
        "within the same total pool of confirmed reversals and must not be added together."
    )
    disclaimer: str = (
        "Medical Disclaimer: A statistical or case-level association between a supplement, "
        "medication, or intervention and ALS stabilization/reversal does not prove causality or "
        "clinical efficacy. This report is for informational purposes only and does not constitute medical advice."
    )
