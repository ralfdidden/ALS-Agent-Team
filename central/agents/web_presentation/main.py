#!/usr/bin/env python3
"""CLI entry point for the standalone ALS Web Presentation Agent."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from rich import box
from rich.console import Console
from rich.markup import escape
from rich.panel import Panel
from rich.table import Table

# Ensure execution via `.venv/bin/python central/agents/web_presentation/main.py` always resolves package imports
AGENT_DIR = Path(__file__).resolve().parent
CENTRAL_ROOT = AGENT_DIR.parent.parent
if str(CENTRAL_ROOT) not in sys.path:
    sys.path.insert(0, str(CENTRAL_ROOT))

from agents.web_presentation.agent import WebPresentationAgent  # noqa: E402
from agents.web_presentation.config import DEFAULT_INSTRUCTIONS_PATH  # noqa: E402


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description=(
            "Reads the JSON output of ALS Causes (probable causes), ALS Reversals (documented reversals), "
            "and Correlation Analysis (Top-10 ranking) and generates a clean, self-contained HTML web page "
            "(central/output/als_overview.html)."
        )
    )
    parser.add_argument(
        "--instructions",
        type=Path,
        default=DEFAULT_INSTRUCTIONS_PATH,
        help="Path to instructions.md (default: central/agents/web_presentation/instructions.md).",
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
        help="Optional override path for ALS Reversals JSON output.",
    )
    parser.add_argument(
        "--correlations-json",
        type=Path,
        default=None,
        help="Optional override path for Correlation Analysis JSON output.",
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=None,
        help="Optional override output path for the HTML page (default from instructions.md).",
    )
    parser.add_argument(
        "--quiet",
        action="store_true",
        help="Suppress terminal output and only write the HTML file.",
    )
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    console = Console(quiet=args.quiet)

    agent = WebPresentationAgent(
        instructions_path=args.instructions,
        causes_json_override=args.causes_json,
        reversals_json_override=args.reversals_json,
        correlations_json_override=args.correlations_json,
        output_html_override=args.output,
    )

    try:
        result = agent.run()
    except Exception as exc:  # noqa: BLE001
        Console(stderr=True).print(f"[bold red]Error generating web presentation:[/bold red] {exc}")
        return 1

    if not args.quiet:
        summary = Table(
            title="ALS Web Presentation Agent — Build Summary",
            box=box.ROUNDED,
            header_style="bold cyan",
            expand=True,
        )
        summary.add_column("Component", style="bold white", ratio=3)
        summary.add_column("Status / Count", style="green", ratio=4)

        summary.add_row(
            "ALS Probable Causes",
            f"Loaded ({result.causes_count} causes)" if result.causes_loaded else "[yellow]Missing[/yellow]",
        )
        summary.add_row(
            "ALS Reversals",
            (
                f"Loaded ({result.reversals_entries_count} case/cohort entries, "
                f"{result.clinical_trials_count} ClinicalTrials)"
                if result.reversals_loaded
                else "[yellow]Missing[/yellow]"
            ),
        )
        summary.add_row(
            "Correlation Analysis",
            (
                f"Loaded (Top-{result.correlations_count} correlations)"
                if result.correlations_loaded
                else "[yellow]Missing[/yellow]"
            ),
        )
        summary.add_row("Transparently logged data gaps", str(len(result.gaps)))
        summary.add_row("HTML file size", f"{result.html_size_bytes / 1024:.1f} KB")
        console.print()
        console.print(summary)
        console.print(
            Panel(
                f"[bold green]HTML overview saved to:[/bold green] {escape(str(result.output_html_path))}",
                title="[bold white]Output File[/bold white]",
                border_style="green",
            )
        )
        console.print()

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
