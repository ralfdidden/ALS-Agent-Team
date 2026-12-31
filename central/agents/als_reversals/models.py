"""Pydantic v2 data models for the HealingALS + Bedlack ALS Reversals Research Agent."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Literal

from pydantic import BaseModel, Field


UNKNOWN_APPROACH_LABEL = "Unknown — not found on public web sources"


class SourceReference(BaseModel):
    """Verified public source reference."""

    title: str
    url: str
    source_type: Literal["healingals_directory", "alswinners_directory", "bedlack_registry", "web"]
    domain: str
    year: int | None = None


class BedlackReference(BaseModel):
    """Supplementary cross-reference from Dr. Richard Bedlack's Duke ST.A.R. registry (alsreversals.com)."""

    registry_url: str = "https://alsreversals.com/"
    confirmed_reversals_count: int | None = None
    note: str = (
        "Dr. Richard Bedlack's Duke ALS Clinic (ST.A.R. program, alsreversals.com) tracks medically "
        "verified ALS reversals under HIPAA privacy protections (individual patient identities are "
        "generally not published by Duke). The individual table below originates from HealingALS "
        "(healingals.org/als-reversals/), where some individuals also reference their ST.A.R. case number."
    )


class ReversalIndividual(BaseModel):
    """One individual listed on HealingALS (healingals.org/als-reversals/) and their documented recovery approach."""

    id: str
    name: str
    category: str
    categories: list[str] = Field(default_factory=list)
    diagnosis_info: str = "Not specified"
    recovery_approach: str = UNKNOWN_APPROACH_LABEL
    approach_known: bool = False
    approach_themes: list[str] = Field(default_factory=list)
    bedlack_case_number: str | None = None
    source_origin: Literal[
        "HealingALS profile",
        "ALS Winners",
        "HealingALS + ALS Winners",
        "Public web search",
        "Not found",
    ] = "Not found"
    source_url: str
    additional_sources: list[SourceReference] = Field(default_factory=list)


class ReversalsSummaryStats(BaseModel):
    """Aggregate counts across the HealingALS individual directory."""

    total_individuals: int = 0
    by_category: dict[str, int] = Field(default_factory=dict)
    approach_known_count: int = 0
    approach_unknown_count: int = 0
    bedlack_cross_referenced_count: int = 0
    theme_counts: dict[str, int] = Field(default_factory=dict)


class AgentStepLog(BaseModel):
    """Log entry for an executed step in the ALS Reversals Agent."""

    step: str
    tool: str
    detail: str
    items_found: int = 0
    duration_seconds: float = 0.0
    status: Literal["ok", "warning", "error"] = "ok"


class ALSReversalsReport(BaseModel):
    """Complete structured report of documented individual ALS reversals from HealingALS + Dr. Bedlack cross-reference."""

    schema_version: str = "2.0"
    agent_name: str = "als_reversals"
    generated_at: str = Field(
        default_factory=lambda: datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")
    )
    instructions_file: str
    primary_source_url: str = "https://healingals.org/als-reversals/"
    secondary_source_urls: list[str] = Field(default_factory=lambda: ["https://www.alswinners.com/"])
    data_policy: str = (
        "No fabricated data. The individual list comes directly from healingals.org/als-reversals/ "
        "and alswinners.com (deduplicated by name). Recovery approaches are extracted strictly from "
        "each person's public HealingALS profile, ALS Winners profile/protocol, or verified public "
        "web search results; when unavailable, they are explicitly labeled "
        "'Unknown — not found on public web sources'."
    )
    topic: str = (
        "Documented Individual ALS Reversals "
        "(Primary Directories: HealingALS.org & ALSWinner/alswinners.com; Supplementary: Dr. Richard Bedlack)"
    )
    bedlack_reference: BedlackReference = Field(default_factory=BedlackReference)
    summary_stats: ReversalsSummaryStats = Field(default_factory=ReversalsSummaryStats)
    individuals: list[ReversalIndividual] = Field(default_factory=list)
    total_sources_collected: int = 0
    all_verified_sources: list[SourceReference] = Field(default_factory=list)
    steps: list[AgentStepLog] = Field(default_factory=list)
    disclaimer: str = (
        "Medical Disclaimer: Personal ALS reversal stories listed on HealingALS and ALS Winners are "
        "self-reported or community-documented accounts and do not constitute clinical proof or "
        "medical advice. Always consult a treating neurologist before making treatment changes."
    )
