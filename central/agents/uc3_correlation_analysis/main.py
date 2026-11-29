#!/usr/bin/env python3
"""CLI entry point for UC3 — ALS Correlation Analysis Agent."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from rich.console import Console

# Ensure execution from any working directory on Windows, macOS, and Linux resolves package imports
AGENT_DIR = Path(__file__).resolve().parent
CENTRAL_ROOT = AGENT_DIR.parent.parent
if str(CENTRAL_ROOT) not in sys.path:
    sys.path.insert(0, str(CENTRAL_ROOT))

from agents.uc3_correlation_analysis.agent import CorrelationAnalysisAgent  # noqa: E402
from agents.uc3_correlation_analysis.config import DEFAULT_INSTRUCTIONS_PATH  # noqa: E402
from agents.uc3_correlation_analysis.exporter import render_terminal_summary  # noqa: E402


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description=(
            "UC3: Correlates the outputs of UC1 (probable causes of ALS) and UC2 (documented ALS reversals) "
            "and writes a Top-10 ranking to central/output/uc3_correlation_analysis.json and "
            "central/output/uc3_correlation_analysis.md."
        )
    )
    parser.add_argument(
        "--instructions",
        type=Path,
        default=DEFAULT_INSTRUCTIONS_PATH,
        help="Path to instructions.md (default: central/agents/uc3_correlation_analysis/instructions.md).",
    )
    parser.add_argument(
        "--causes-json",
        type=Path,
        default=None,
        help="Optional override path for UC1 JSON output.",
    )
    parser.add_argument(
        "--reversals-json",
        type=Path,
        default=None,
        help="Optional override path for UC2 JSON output.",
    )
    parser.add_argument(
        "--json-output",
        type=Path,
        default=None,
        help="Optional override output path for the JSON report.",
    )
    parser.add_argument(
        "--md-output",
        type=Path,
        default=None,
        help="Optional override output path for the Markdown report.",
    )
    parser.add_argument(
        "--quiet",
        action="store_true",
        help="Suppress terminal output and only write the output files.",
    )
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    console = Console(quiet=args.quiet)

    agent = CorrelationAnalysisAgent(
        instructions_path=args.instructions,
        causes_json_override=args.causes_json,
        reversals_json_override=args.reversals_json,
        json_output_override=args.json_output,
        md_output_override=args.md_output,
    )

    try:
        result = agent.run()
    except Exception as exc:  # noqa: BLE001
        Console(stderr=True).print(f"[bold red]Error running UC3 agent:[/bold red] {exc}")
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
