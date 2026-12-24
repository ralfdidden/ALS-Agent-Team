"""Reads paths and rules from central/agents/practical_suggestions/instructions.md."""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

AGENT_DIR = Path(__file__).resolve().parent
CENTRAL_ROOT = AGENT_DIR.parent.parent
DEFAULT_INSTRUCTIONS_PATH = AGENT_DIR / "instructions.md"


@dataclass(frozen=True)
class SuggestionsConfig:
    instructions_path: Path
    raw_text: str
    causes_json_path: Path
    reversals_json_path: Path
    treatments_json_path: Path
    correlations_json_path: Path
    output_json_path: Path
    output_md_path: Path
    top_n: int


def _extract_key_values(markdown_text: str, heading_prefix: str) -> dict[str, str]:
    in_section = False
    kv: dict[str, str] = {}
    for raw_line in markdown_text.splitlines():
        stripped = raw_line.strip()
        if stripped.startswith("## "):
            in_section = stripped[3:].strip().lower().startswith(heading_prefix.lower())
            continue
        if in_section and stripped:
            match = re.match(r"^[-*]\s+([a-zA-Z0-9_]+)\s*:\s*(.+)$", stripped)
            if match:
                kv[match.group(1).strip().lower()] = match.group(2).strip().strip("`")
    return kv


def _resolve_path(raw_path: str) -> Path:
    candidate = Path(raw_path)
    return candidate if candidate.is_absolute() else (CENTRAL_ROOT / candidate)


def load_suggestions_config(path: Path = DEFAULT_INSTRUCTIONS_PATH) -> SuggestionsConfig:
    if not path.is_file():
        raise FileNotFoundError(f"Instructions file not found: {path}")

    raw_text = path.read_text(encoding="utf-8")
    kv = _extract_key_values(raw_text, "Input and Output Paths")
    raw_top_n = kv.get("top_n", "5")
    top_n = int(raw_top_n) if raw_top_n.isdigit() and int(raw_top_n) > 0 else 5

    return SuggestionsConfig(
        instructions_path=path,
        raw_text=raw_text,
        causes_json_path=_resolve_path(kv.get("causes_json", "output/als_causes.json")),
        reversals_json_path=_resolve_path(kv.get("reversals_json", "output/als_reversals.json")),
        treatments_json_path=_resolve_path(kv.get("treatments_json", "output/promising_treatments.json")),
        correlations_json_path=_resolve_path(kv.get("correlations_json", "output/correlation_analysis.json")),
        output_json_path=_resolve_path(kv.get("output_json", "output/practical_suggestions.json")),
        output_md_path=_resolve_path(kv.get("output_md", "output/practical_suggestions.md")),
        top_n=top_n,
    )
