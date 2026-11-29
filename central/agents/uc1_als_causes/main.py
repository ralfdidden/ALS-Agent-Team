#!/usr/bin/env python3
"""CLI entry point for UC1 — ALS Probable Causes Research Agent."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from rich.console import Console

# Ensure execution via `.venv/bin/python central/agents/uc1_als_causes/main.py` always resolves package imports
AGENT_DIR = Path(__file__).resolve().parent
CENTRAL_ROOT = AGENT_DIR.parent.parent
if str(CENTRAL_ROOT) not in sys.path:
    sys.path.insert(0, str(CENTRAL_ROOT))

from agents.uc1_als_causes import ALSCausesAgent  # noqa: E402
from agents.uc1_als_causes.renderer import render_report  # noqa: E402

DEFAULT_OUTPUT_PATH = CENTRAL_ROOT / "output" / "uc1_als_causes.json"


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    """Parse command-line arguments."""
    parser = argparse.ArgumentParser(
        description=(
            "UC1: Searches the live web and peer-reviewed literature for the top 5 most "
            "suspected probable causes of ALS and writes a structured report."
        )
    )
    parser.add_argument(
        "--top",
        type=int,
        default=5,
        help="Number of suspected causes to display (default: 5).",
    )
    parser.add_argument(
        "--max-pages",
        type=int,
        default=5,
        help="Maximum number of web pages to fetch in full (default: 5).",
    )
    parser.add_argument(
        "--json",
        action="store_true",
        dest="as_json",
        help="Print the full structured report as JSON to stdout.",
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=DEFAULT_OUTPUT_PATH,
        help="Output path for the JSON report (default: central/output/uc1_als_causes.json).",
    )
    parser.add_argument(
        "--no-trace",
        action="store_true",
        help="Hide the table of executed agent steps in the terminal view.",
    )
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    """Run the UC1 ALS Causes Research Agent from the command line."""
    args = parse_args(argv)
    if args.top < 1 or args.top > 10:
        print("Error: --top must be between 1 and 10.", file=sys.stderr)
        return 2

    console = Console(stderr=args.as_json)
    agent = ALSCausesAgent(
        top_n=args.top,
        max_pages_to_fetch=max(0, args.max_pages),
    )

    try:
        with console.status("[bold cyan]Starting UC1 — ALS Probable Causes Agent...[/bold cyan]", spinner="dots") as status:
            report = agent.run(on_progress=lambda msg: status.update(f"[bold cyan]{msg}[/bold cyan]"))
    except Exception as exc:  # noqa: BLE001
        console.print(f"[bold red]Error running UC1 agent:[/bold red] {exc}")
        return 1

    if args.output is not None:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(report.model_dump_json(indent=2), encoding="utf-8")
        console.print(f"[green]JSON report saved to:[/green] {args.output}")

    if args.as_json:
        print(report.model_dump_json(indent=2))
    else:
        render_report(report, console=console, show_trace=not args.no_trace)

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
