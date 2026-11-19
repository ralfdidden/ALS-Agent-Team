"""Leest presentatie-, opmaak- en padconfiguratie uit agents/web_presentatie/instructies.md."""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

AGENT_DIR = Path(__file__).resolve().parent
REPO_ROOT = AGENT_DIR.parent.parent
DEFAULT_INSTRUCTIONS_PATH = AGENT_DIR / "instructies.md"


@dataclass(frozen=True)
class PresentationConfig:
    """Geparseerde instructies en configuratie uit instructies.md."""

    instructions_path: Path
    raw_text: str
    page_title: str
    page_subtitle: str
    language: str
    causes_json_path: Path
    reversals_json_path: Path
    correlations_json_path: Path
    output_html_path: Path
    editorial_rules: tuple[str, ...]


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
    bullets: list[str] = []
    for line in _extract_section_lines(markdown_text, heading_prefix):
        match = re.match(r"^[-*]\s+(.+)$", line)
        if match:
            cleaned = re.sub(r"\*\*(.+?)\*\*", r"\1", match.group(1).strip())
            bullets.append(cleaned)
    return tuple(bullets)


def _resolve_path(raw_path: str) -> Path:
    candidate = Path(raw_path)
    return candidate if candidate.is_absolute() else (REPO_ROOT / candidate)


def load_presentation_config(path: Path = DEFAULT_INSTRUCTIONS_PATH) -> PresentationConfig:
    """Lees en parseer instructies.md als enkele bron van waarheid voor opmaak en paden."""
    if not path.is_file():
        raise FileNotFoundError(f"Instructiebestand niet gevonden: {path}")

    raw_text = path.read_text(encoding="utf-8")
    page_kv = _extract_key_values(raw_text, "Paginaconfiguratie")
    paths_kv = _extract_key_values(raw_text, "Invoer- en uitvoerpaden")
    rules = _extract_bullets(raw_text, "Strikte redactionele regels")

    return PresentationConfig(
        instructions_path=path,
        raw_text=raw_text,
        page_title=page_kv.get(
            "titel",
            "ALS Onderzoeksoverzicht — Mogelijke Oorzaken & Gedocumenteerde Reversals",
        ),
        page_subtitle=page_kv.get(
            "subtitel",
            "Gecombineerde weergave van de uitvoer van Agent 1 en Agent 2 zonder toegevoegde claims.",
        ),
        language=page_kv.get("taal", "nl"),
        causes_json_path=_resolve_path(paths_kv.get("oorzaken_json", "output/als_report.json")),
        reversals_json_path=_resolve_path(paths_kv.get("reversals_json", "output/bedlack_reversals.json")),
        correlations_json_path=_resolve_path(paths_kv.get("correlatie_json", "output/correlatie_herstel.json")),
        output_html_path=_resolve_path(paths_kv.get("uitvoer_html", "output/als_overzicht.html")),
        editorial_rules=rules,
    )
