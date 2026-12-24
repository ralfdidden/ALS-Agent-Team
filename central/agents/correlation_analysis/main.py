#!/usr/bin/env python3
"""CLI entry point for the standalone 3-source ALS Correlation Analysis Agent."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from rich.console import Console

AGENT_DIR = Path(__file__).resolve().parent
CENTRAL_ROOT = AGENT_DIR.parent.parent
if str(CENTRAL_ROOT) not in sys.path:
    sys.path.insert(0, str(CENTRAL_ROOT))

from agents.correlation_analysis.agent import CorrelationAnalysisAgent  # noqa: E402
from agents.correlation_analysis.config import DEFAULT_INSTRUCTIONS_PATH  # noqa: E402
from agents.correlation_analysis.exporter import render_terminal_summary  # noqa: E402


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description=(
            "Correlates the outputs of ALS Causes, ALS Reversals (HealingALS), and Promising Treatments "
            "(Dr. Bedlack / ST.A.R. / R.O.A.R. / ClinicalTrials) into a Top-10 ranking written to "
            "central/output/correlation_analysis.json and central/output/correlation_analysis.md."
        )
    )
    parser.add_argument(
        "--instructions",
        type=Path,
        default=DEFAULT_INSTRUCTIONS_PATH,
        help="Path to instructions.md (default: central/agents/correlation_analysis/instructions.md).",
    )
    parser.add_argument(
        "--causes-json",
        type=Path,
        default=None,
        help="Optional override path for ALS Causes JSON output.",
    )
    parser.add_argument(
        "--reversals-json",
        type=Path,
        default=None,
        help="Optional override path for ALS Reversals (HealingALS) JSON output.",
    )
    parser.add_argument(
        "--treatments-json",
        type=Path,
        default=None,
        help="Optional override path for Promising Treatments (Bedlack) JSON output.",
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
        treatments_json_override=args.treatments_json,
        json_output_override=args.json_output,
        md_output_override=args.md_output,
    )

    try:
        result = agent.run()
    except Exception as exc:  # noqa: BLE001
        Console(stderr=True).print(f"[bold red]Error running Correlation Analysis agent:[/bold red] {exc}")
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
