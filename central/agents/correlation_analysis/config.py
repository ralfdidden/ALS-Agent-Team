"""Reads system instructions, data rules, and file paths from central/agents/correlation_analysis/instructions.md."""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

AGENT_DIR = Path(__file__).resolve().parent
CENTRAL_ROOT = AGENT_DIR.parent.parent
DEFAULT_INSTRUCTIONS_PATH = AGENT_DIR / "instructions.md"


@dataclass(frozen=True)
class CorrelationConfig:
    """Parsed configuration and instructions for the Correlation Analysis Agent."""

    instructions_path: Path
    raw_text: str
    causes_json_path: Path
    reversals_json_path: Path
    treatments_json_path: Path
    output_json_path: Path
    output_md_path: Path
    top_n: int
    rules: tuple[str, ...]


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


def load_correlation_config(path: Path = DEFAULT_INSTRUCTIONS_PATH) -> CorrelationConfig:
    """Read and parse instructions.md as the single source of truth for paths and rules."""
    if not path.is_file():
        raise FileNotFoundError(f"Instructions file not found: {path}")

    raw_text = path.read_text(encoding="utf-8")
    paths_kv = _extract_key_values(raw_text, "Input and Output Paths")
    rules = _extract_bullets(raw_text, "Strict Data Rules")

    raw_top_n = paths_kv.get("top_n", "10")
    top_n = int(raw_top_n) if raw_top_n.isdigit() and int(raw_top_n) > 0 else 10

    return CorrelationConfig(
        instructions_path=path,
        raw_text=raw_text,
        causes_json_path=_resolve_path(paths_kv.get("causes_json", "output/als_causes.json")),
        reversals_json_path=_resolve_path(paths_kv.get("reversals_json", "output/als_reversals.json")),
        treatments_json_path=_resolve_path(
            paths_kv.get("treatments_json", "output/promising_treatments.json")
        ),
        output_json_path=_resolve_path(paths_kv.get("output_json", "output/correlation_analysis.json")),
        output_md_path=_resolve_path(paths_kv.get("output_md", "output/correlation_analysis.md")),
        top_n=top_n,
        rules=rules,
    )
