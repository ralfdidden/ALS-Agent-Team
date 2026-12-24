"""Reads system instructions, preferred domains, and search queries from instructions.md."""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

DEFAULT_INSTRUCTIONS_PATH = Path(__file__).resolve().parent / "instructions.md"


@dataclass(frozen=True)
class AgentInstructions:
    """Parsed configuration and instructions loaded from instructions.md."""

    path: Path
    raw_text: str
    preferred_domains: tuple[str, ...]
    seed_urls: tuple[str, ...]
    pubmed_queries: tuple[str, ...]
    clinical_trials_queries: tuple[str, ...]
    web_queries: tuple[str, ...]


def _extract_markdown_list(markdown_text: str, heading_prefix: str) -> tuple[str, ...]:
    """Extract bullet items (`- ...`) under a specific `##` Markdown heading."""
    lines = markdown_text.splitlines()
    in_section = False
    items: list[str] = []

    for line in lines:
        stripped = line.strip()
        if stripped.startswith("## "):
            heading = stripped[3:].strip().lower()
            in_section = heading.startswith(heading_prefix.lower())
            continue
        if in_section:
            match = re.match(r"^[-*]\s+(.+)$", stripped)
            if match:
                value = match.group(1).strip().strip("`")
                if value:
                    items.append(value)

    return tuple(items)


def load_instructions(path: Path = DEFAULT_INSTRUCTIONS_PATH) -> AgentInstructions:
    """Read and parse instructions.md as the single source of truth for the ALS Reversals agent."""
    if not path.is_file():
        raise FileNotFoundError(f"Instructions file not found: {path}")

    raw_text = path.read_text(encoding="utf-8")
    return AgentInstructions(
        path=path,
        raw_text=raw_text,
        preferred_domains=_extract_markdown_list(raw_text, "Preferred Sources"),
        seed_urls=_extract_markdown_list(raw_text, "Official Seed URLs"),
        pubmed_queries=_extract_markdown_list(raw_text, "PubMed Queries"),
        clinical_trials_queries=_extract_markdown_list(raw_text, "ClinicalTrials Queries"),
        web_queries=_extract_markdown_list(raw_text, "Web Search Queries"),
    )
