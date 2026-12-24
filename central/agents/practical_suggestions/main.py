#!/usr/bin/env python3
"""CLI entry point for the Practical Suggestions Agent (Stage 5)."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from rich.console import Console

AGENT_DIR = Path(__file__).resolve().parent
CENTRAL_ROOT = AGENT_DIR.parent.parent
if str(CENTRAL_ROOT) not in sys.path:
    sys.path.insert(0, str(CENTRAL_ROOT))

from agents.practical_suggestions.agent import PracticalSuggestionsAgent  # noqa: E402
from agents.practical_suggestions.config import DEFAULT_INSTRUCTIONS_PATH  # noqa: E402
from agents.practical_suggestions.exporter import render_terminal_summary  # noqa: E402


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description=(
            "Synthesizes ALS Causes, ALS Reversals, Promising Treatments, and Correlation Analysis "
            "into 5 plain-language practical pointers ranked by HealingALS frequency first, then clinical strength."
        )
    )
    parser.add_argument("--instructions", type=Path, default=DEFAULT_INSTRUCTIONS_PATH)
    parser.add_argument("--causes-json", type=Path, default=None)
    parser.add_argument("--reversals-json", type=Path, default=None)
    parser.add_argument("--treatments-json", type=Path, default=None)
    parser.add_argument("--correlations-json", type=Path, default=None)
    parser.add_argument("--json-output", type=Path, default=None)
    parser.add_argument("--md-output", type=Path, default=None)
    parser.add_argument("--quiet", action="store_true")
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    console = Console(quiet=args.quiet)

    agent = PracticalSuggestionsAgent(
        instructions_path=args.instructions,
        causes_json_override=args.causes_json,
        reversals_json_override=args.reversals_json,
        treatments_json_override=args.treatments_json,
        correlations_json_override=args.correlations_json,
        json_output_override=args.json_output,
        md_output_override=args.md_output,
    )
    try:
        result = agent.run()
    except Exception as exc:  # noqa: BLE001
        Console(stderr=True).print(f"[bold red]Error running Practical Suggestions agent:[/bold red] {exc}")
        return 1

    if not args.quiet:
        render_terminal_summary(
            result.report,
            json_path=result.output_json_path,
            md_path=result.output_md_path,
            console=console,
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
