"""Pydantic-datamodellen voor gestructureerde onderzoeksresultaten van de ALS-agent."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Literal

from pydantic import BaseModel, Field


class SearchDocument(BaseModel):
    """Een opgehaalde webpagina of wetenschappelijke publicatie."""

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
        """Gecombineerde tekst van titel, snippet en volledige tekst voor analyse."""
        parts = [self.title, self.snippet, self.full_text]
        return "\n".join(part for part in parts if part)


class SourceReference(BaseModel):
    """Geverifieerde bronverwijzing uit de live zoekresultaten."""

    title: str
    url: str
    source_type: Literal["web", "scientific"]
    domain: str
    year: int | None = None


class SuspectedCause(BaseModel):
    """Gestructureerde weergave van een mogelijke oorzaak van ALS."""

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
    """Logregel van een uitgevoerde agentstap of tool-aanroep."""

    step: str
    tool: str
    detail: str
    items_found: int = 0
    duration_seconds: float = 0.0
    status: Literal["ok", "warning", "error"] = "ok"


class ALSResearchReport(BaseModel):
    """Volledig gestructureerd eindrapport van de ALS-onderzoeksagent."""

    generated_at: str = Field(
        default_factory=lambda: datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")
    )
    topic: str = "De 5 meest verdachte mogelijke oorzaken van ALS (Amyotrofische Laterale Sclerose)"
    queries_executed: list[str] = Field(default_factory=list)
    total_web_sources: int = 0
    total_scientific_sources: int = 0
    pages_fetched: int = 0
    top_causes: list[SuspectedCause] = Field(default_factory=list)
    steps: list[AgentStepLog] = Field(default_factory=list)
    disclaimer: str = (
        "Let op: De exacte oorzaak van de meeste (sporadische) gevallen van ALS is "
        "wetenschappelijk nog niet definitief vastgesteld. Dit overzicht is automatisch "
        "samengesteld uit actuele openbare web- en literatuurbronnen en vormt geen medisch advies."
    )
