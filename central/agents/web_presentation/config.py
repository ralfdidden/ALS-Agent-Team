"""Reads presentation, formatting, and path configuration from central/agents/web_presentation/instructions.md."""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

AGENT_DIR = Path(__file__).resolve().parent
CENTRAL_ROOT = AGENT_DIR.parent.parent
DEFAULT_INSTRUCTIONS_PATH = AGENT_DIR / "instructions.md"


@dataclass(frozen=True)
class PresentationConfig:
    """Parsed instructions and configuration loaded from instructions.md."""

    instructions_path: Path
    raw_text: str
    page_title: str
    page_subtitle: str
    language: str
    causes_json_path: Path
    reversals_json_path: Path
    treatments_json_path: Path
    correlations_json_path: Path
    suggestions_json_path: Path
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
    return candidate if candidate.is_absolute() else (CENTRAL_ROOT / candidate)


def load_presentation_config(path: Path = DEFAULT_INSTRUCTIONS_PATH) -> PresentationConfig:
    """Read and parse instructions.md as the single source of truth for layout and paths."""
    if not path.is_file():
        raise FileNotFoundError(f"Instructions file not found: {path}")

    raw_text = path.read_text(encoding="utf-8")
    page_kv = _extract_key_values(raw_text, "Page Configuration")
    paths_kv = _extract_key_values(raw_text, "Input and Output Paths")
    rules = _extract_bullets(raw_text, "Strict Editorial Rules")

    return PresentationConfig(
        instructions_path=path,
        raw_text=raw_text,
        page_title=page_kv.get(
            "title",
            "ALS Research Overview — Causes, ALS Reversals, Promising Treatments & Top-10 Correlations",
        ),
        page_subtitle=page_kv.get(
            "subtitle",
            "Combined view of ALS Causes, HealingALS Reversals, Dr. Bedlack Promising Treatments, and Correlation Analysis outputs.",
        ),
        language=page_kv.get("language", "en"),
        causes_json_path=_resolve_path(paths_kv.get("causes_json", "output/als_causes.json")),
        reversals_json_path=_resolve_path(paths_kv.get("reversals_json", "output/als_reversals.json")),
        treatments_json_path=_resolve_path(
            paths_kv.get("treatments_json", "output/promising_treatments.json")
        ),
        correlations_json_path=_resolve_path(
            paths_kv.get("correlations_json", "output/correlation_analysis.json")
        ),
        suggestions_json_path=_resolve_path(
            paths_kv.get("suggestions_json", "output/practical_suggestions.json")
        ),
        output_html_path=_resolve_path(paths_kv.get("output_html", "output/als_overview.html")),
        editorial_rules=rules,
    )
