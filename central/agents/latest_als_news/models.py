"""Pydantic v2 data models for the daily Latest ALS News Agent."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Literal

from pydantic import BaseModel, Field


NewsCategory = Literal["Clinical Trials", "Research", "News", "Reversals & Experiments"]
CurationLabel = Literal["Curated", "Community / Uncurated"]


class NewsItem(BaseModel):
    """One recent posting about ALS, trials, treatments, or reversals."""

    title: str
    summary: str
    published_at: str  # ISO 8601 UTC timestamp for sorting
    published_display: str  # Human-readable date/time (e.g., 2026-12-22 14:30 UTC or 2026-12-22)
    url: str
    domain: str
    category: NewsCategory
    is_curated: bool
    curation_label: CurationLabel
    source_channel: str  # e.g., RSS, PubMed, ClinicalTrials.gov, News Search, Community Search


class NewsStepLog(BaseModel):
    """Execution step log for the 1-minute surf."""

    step: str
    tool: str
    detail: str
    items_found: int = 0
    duration_seconds: float = 0.0
    status: Literal["ok", "warning", "error"] = "ok"


class LatestALSNewsReport(BaseModel):
    """Complete daily news report written to central/output/latest_als_news.json."""

    schema_version: str = "1.0"
    agent_name: str = "latest_als_news"
    generated_at: str = Field(
        default_factory=lambda: datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")
    )
    instructions_file: str
    lookback_days: int = 30
    max_duration_seconds: int = 60
    actual_duration_seconds: float = 0.0
    total_items: int = 0
    curated_count: int = 0
    community_count: int = 0
    items: list[NewsItem] = Field(default_factory=list)
    steps: list[NewsStepLog] = Field(default_factory=list)
    disclaimer: str = (
        "Disclaimer: This daily feed automatically gathers recent public articles, clinical trial updates, "
        "and community postings about ALS. Items labeled 'Community / Uncurated' are not medically reviewed. "
        "Nothing on this page constitutes medical advice."
    )
