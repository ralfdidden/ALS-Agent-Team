"""Pydantic v2 models for the Practical Suggestions Agent (Stage 5)."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Literal

from pydantic import BaseModel, Field


class SuggestionSourceRef(BaseModel):
    """Verified external source reference drawn directly from upstream JSON reports."""

    title: str
    url: str
    origin_agent: Literal["als_causes", "als_reversals", "promising_treatments", "correlation_analysis"]


class RelatedPageLink(BaseModel):
    """Internal link to one of the deeper technical pages of the website."""

    label: str
    href: str


class PracticalSuggestionItem(BaseModel):
    """One plain-language, cautiously framed practical pointer to explore."""

    rank: int = Field(ge=1, le=10)
    id: str
    title: str
    category: str
    plain_summary: str
    what_to_explore: list[str] = Field(default_factory=list)
    why_it_ranks_here: str
    evidence_label: str
    evidence_tier: Literal["clinical_research", "mixed_signals", "patient_reported"] = "mixed_signals"
    caution_note: str
    healingals_mention_count: int = 0
    healingals_documented_total: int = 0
    priority_score: float = 0.0
    related_pages: list[RelatedPageLink] = Field(default_factory=list)
    sources: list[SuggestionSourceRef] = Field(default_factory=list)


class PracticalSuggestionsReport(BaseModel):
    """Complete structured output written to central/output/practical_suggestions.json."""

    schema_version: str = "1.0"
    agent_name: str = "practical_suggestions"
    generated_at: str = Field(
        default_factory=lambda: datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")
    )
    instructions_file: str
    source_files: dict[str, str] = Field(default_factory=dict)
    prioritization_method: str = (
        "Ranked primarily by how frequently each area appears in documented HealingALS reversal stories, "
        "and secondarily by supporting scientific/clinical evidence from ALS Causes, Dr. Bedlack's "
        "ST.A.R./R.O.A.R. programs, and Correlation Analysis."
    )
    data_policy: str = (
        "Strictly source-driven: all counts, examples, and links originate from als_causes.json, "
        "als_reversals.json, promising_treatments.json, and correlation_analysis.json."
    )
    top_suggestions: list[PracticalSuggestionItem] = Field(default_factory=list)
    disclaimer: str = (
        "Important Note: These pointers are informational starting points for further reading and personal "
        "exploration—not medical advice, treatment recommendations, or proof that ALS can be slowed or reversed."
    )
