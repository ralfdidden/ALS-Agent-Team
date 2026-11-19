"""Leest systeeminstructies, voorkeursbronnen en zoekopdrachten uit instructies.md."""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

DEFAULT_INSTRUCTIONS_PATH = Path(__file__).resolve().parent / "instructies.md"


@dataclass(frozen=True)
class AgentInstructions:
    """Geparseerde configuratie en instructies uit instructies.md."""

    path: Path
    raw_text: str
    preferred_domains: tuple[str, ...]
    seed_urls: tuple[str, ...]
    pubmed_queries: tuple[str, ...]
    clinical_trials_queries: tuple[str, ...]
    web_queries: tuple[str, ...]


def _extract_markdown_list(markdown_text: str, heading_prefix: str) -> tuple[str, ...]:
    """Haal bullet-items (`- ...`) op onder een specifieke `##` Markdown-kop."""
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
    """Lees en parseer instructies.md als enkele bron van waarheid voor de agent."""
    if not path.is_file():
        raise FileNotFoundError(f"Instructiebestand niet gevonden: {path}")

    raw_text = path.read_text(encoding="utf-8")
    return AgentInstructions(
        path=path,
        raw_text=raw_text,
        preferred_domains=_extract_markdown_list(raw_text, "Voorkeursbronnen"),
        seed_urls=_extract_markdown_list(raw_text, "Officiële start-URL"),
        pubmed_queries=_extract_markdown_list(raw_text, "PubMed-zoekopdrachten"),
        clinical_trials_queries=_extract_markdown_list(raw_text, "ClinicalTrials-zoekopdrachten"),
        web_queries=_extract_markdown_list(raw_text, "Webzoekopdrachten"),
    )
