"""Reads system instructions and source configuration from central/agents/als_reversals/instructions.md."""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

DEFAULT_INSTRUCTIONS_PATH = Path(__file__).resolve().parent / "instructions.md"


@dataclass(frozen=True)
class ReversalsAgentConfig:
    """Parsed configuration loaded from instructions.md."""

    path: Path
    raw_text: str
    primary_page_url: str
    primary_api_url: str
    alswinners_url: str
    alswinners_others_url: str
    bedlack_url: str
    preferred_domains: tuple[str, ...]
    max_web_lookups: int
    results_per_lookup: int


def _extract_section_lines(markdown_text: str, heading_prefix: str) -> list[str]:
    in_section = False
    lines: list[str] = []
    for raw_line in markdown_text.splitlines():
        stripped = raw_line.strip()
        if stripped.startswith("## "):
            heading = stripped[3:].strip().lower()
            in_section = heading.startswith(heading_prefix.lower())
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


def load_instructions(path: Path = DEFAULT_INSTRUCTIONS_PATH) -> ReversalsAgentConfig:
    """Read and parse instructions.md as the single source of truth for the ALS Reversals agent."""
    if not path.is_file():
        raise FileNotFoundError(f"Instructions file not found: {path}")

    raw_text = path.read_text(encoding="utf-8")
    primary_kv = _extract_key_values(raw_text, "Primary Directory Source")
    secondary_kv = _extract_key_values(raw_text, "Secondary Directory Source")
    supp_kv = _extract_key_values(raw_text, "Supplementary Registry Source")
    web_kv = _extract_key_values(raw_text, "Web Search Settings")

    max_lookups_raw = web_kv.get("max_web_lookups", "20")
    res_per_raw = web_kv.get("results_per_lookup", "4")

    return ReversalsAgentConfig(
        path=path,
        raw_text=raw_text,
        primary_page_url=primary_kv.get("page_url", "https://healingals.org/als-reversals/"),
        primary_api_url=primary_kv.get(
            "api_url", "https://healingals.org/wp-json/wp/v2/alsreversals"
        ),
        alswinners_url=secondary_kv.get("alswinners_url", "https://www.alswinners.com/"),
        alswinners_others_url=secondary_kv.get(
            "alswinners_others_url", "https://www.alswinners.com/others-success.html"
        ),
        bedlack_url=supp_kv.get("bedlack_url", "https://alsreversals.com/"),
        preferred_domains=_extract_bullets(raw_text, "Preferred Sources"),
        max_web_lookups=int(max_lookups_raw) if max_lookups_raw.isdigit() else 20,
        results_per_lookup=int(res_per_raw) if res_per_raw.isdigit() else 4,
    )
