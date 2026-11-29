"""Pydantic data models for structured research results of UC1 (ALS Probable Causes Agent)."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Literal

from pydantic import BaseModel, Field


class SearchDocument(BaseModel):
    """A fetched web page or scientific publication."""

    title: str
    url: str
    snippet: str = ""
    full_text: str = ""
    source_type: Literal["web", "scientific"]
    domain: str = ""
    year: int | None = None
    query: str = ""

    @property
    def combined_text(self) -> str:
        """Combined text of title, snippet, and full text for analysis."""
        parts = [self.title, self.snippet, self.full_text]
        return "\n".join(part for part in parts if part)


class SourceReference(BaseModel):
    """Verified source reference from live search results."""

    title: str
    url: str
    source_type: Literal["web", "scientific"]
    domain: str
    year: int | None = None


class SuspectedCause(BaseModel):
    """Structured representation of a suspected / probable cause of ALS."""

    rank: int = Field(ge=1)
    name: str
    category: str
    evidence_strength: str
    evidence_score: float = Field(ge=0.0)
    web_mentions: int = Field(ge=0)
    scientific_mentions: int = Field(ge=0)
    summary: str
    mechanism: str
    key_factors: list[str] = Field(default_factory=list)
    evidence_excerpts: list[str] = Field(default_factory=list)
    sources: list[SourceReference] = Field(default_factory=list)


class AgentStepLog(BaseModel):
    """Log entry for an executed agent step or tool call."""

    step: str
    tool: str
    detail: str
    items_found: int = 0
    duration_seconds: float = 0.0
    status: Literal["ok", "warning", "error"] = "ok"


class ALSCausesReport(BaseModel):
    """Complete structured final report from UC1 (ALS Probable Causes Agent)."""

    schema_version: str = "1.0"
    agent_name: str = "uc1_als_causes"
    use_case_id: str = "UC1"
    generated_at: str = Field(
        default_factory=lambda: datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")
    )
    topic: str = "Top 5 Most Suspected Probable Causes of ALS (Amyotrophic Lateral Sclerosis)"
    queries_executed: list[str] = Field(default_factory=list)
    total_web_sources: int = 0
    total_scientific_sources: int = 0
    pages_fetched: int = 0
    top_causes: list[SuspectedCause] = Field(default_factory=list)
    steps: list[AgentStepLog] = Field(default_factory=list)
    disclaimer: str = (
        "Note: The exact cause of most (sporadic) cases of ALS has not yet been definitively "
        "established scientifically. This overview is automatically compiled from current public "
        "web and literature sources and does not constitute medical advice."
    )
