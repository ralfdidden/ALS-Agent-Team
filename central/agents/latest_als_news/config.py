"""Reads time budget, curated domains, feeds, and queries from central/agents/latest_als_news/instructions.md."""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

DEFAULT_INSTRUCTIONS_PATH = Path(__file__).resolve().parent / "instructions.md"


@dataclass(frozen=True)
class NewsAgentConfig:
    path: Path
    raw_text: str
    max_duration_seconds: int
    lookback_days: int
    max_items: int
    curated_domains: tuple[str, ...]
    rss_feeds: tuple[str, ...]
    pubmed_queries: tuple[str, ...]
    clinical_trials_queries: tuple[str, ...]
    news_queries: tuple[str, ...]
    community_queries: tuple[str, ...]


def _extract_section_lines(markdown_text: str, heading_prefix: str) -> list[str]:
    in_section = False
    lines: list[str] = []
    for raw_line in markdown_text.splitlines():
        stripped = raw_line.strip()
        if stripped.startswith("## "):
            in_section = stripped[3:].strip().lower().startswith(heading_prefix.lower())
            continue
        if in_section and stripped:
            lines.append(stripped)
    return lines


def _extract_key_values(markdown_text: str, heading_prefix: str) -> dict[str, str]:
    kv: dict[str, str] = {}
    for line in _extract_section_lines(markdown_text, heading_prefix):
        match = re.match(r"^[-*]\s+([a-zA-Z0-9_]+)\s*:\s*(.+)$", line)
        if match:
            kv[match.group(1).strip().lower()] = match.group(2).strip().strip("`")
    return kv


def _extract_bullets(markdown_text: str, heading_prefix: str) -> tuple[str, ...]:
    items: list[str] = []
    for line in _extract_section_lines(markdown_text, heading_prefix):
        match = re.match(r"^[-*]\s+(.+)$", line)
        if match:
            val = match.group(1).strip().strip("`")
            if val:
                items.append(val)
    return tuple(items)


def load_news_config(path: Path = DEFAULT_INSTRUCTIONS_PATH) -> NewsAgentConfig:
    if not path.is_file():
        raise FileNotFoundError(f"Instructions file not found: {path}")

    raw_text = path.read_text(encoding="utf-8")
    settings = _extract_key_values(raw_text, "Time & Volume Settings")

    def _int_setting(key: str, default: int) -> int:
        raw = settings.get(key, str(default))
        return int(raw) if raw.isdigit() and int(raw) > 0 else default

    return NewsAgentConfig(
        path=path,
        raw_text=raw_text,
        max_duration_seconds=_int_setting("max_duration_seconds", 60),
        lookback_days=_int_setting("lookback_days", 30),
        max_items=_int_setting("max_items", 25),
        curated_domains=_extract_bullets(raw_text, "Curated Domains"),
        rss_feeds=_extract_bullets(raw_text, "Curated RSS Feeds"),
        pubmed_queries=_extract_bullets(raw_text, "PubMed Queries"),
        clinical_trials_queries=_extract_bullets(raw_text, "ClinicalTrials Queries"),
        news_queries=_extract_bullets(raw_text, "News Search Queries"),
        community_queries=_extract_bullets(raw_text, "Community & Experiments Queries"),
    )
