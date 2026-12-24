#!/usr/bin/env python3
"""CLI entry point for the ALS Reversals Research Agent (Primary Directory: HealingALS.org)."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from rich.console import Console

AGENT_DIR = Path(__file__).resolve().parent
CENTRAL_ROOT = AGENT_DIR.parent.parent
if str(CENTRAL_ROOT) not in sys.path:
    sys.path.insert(0, str(CENTRAL_ROOT))

from agents.als_reversals.agent import ALSReversalsAgent  # noqa: E402
from agents.als_reversals.config import DEFAULT_INSTRUCTIONS_PATH  # noqa: E402
from agents.als_reversals.exporter import (  # noqa: E402
    render_terminal_summary,
    write_json_report,
    write_markdown_report,
)

DEFAULT_JSON_PATH = CENTRAL_ROOT / "output" / "als_reversals.json"
DEFAULT_MD_PATH = CENTRAL_ROOT / "output" / "als_reversals.md"


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description=(
            "Fetches all individuals listed on healingals.org/als-reversals/ (with Dr. Richard Bedlack's "
            "alsreversals.com as supplementary cross-reference), extracts each person's recovery approach "
            "(or marks it unknown if not found online), and writes central/output/als_reversals.json and .md."
        )
    )
    parser.add_argument(
        "--instructions",
        type=Path,
        default=DEFAULT_INSTRUCTIONS_PATH,
        help="Path to instructions.md (default: central/agents/als_reversals/instructions.md).",
    )
    parser.add_argument(
        "--json-output",
        type=Path,
        default=DEFAULT_JSON_PATH,
        help="Output path for JSON report (default: central/output/als_reversals.json).",
    )
    parser.add_argument(
        "--md-output",
        type=Path,
        default=DEFAULT_MD_PATH,
        help="Output path for Markdown report (default: central/output/als_reversals.md).",
    )
    parser.add_argument(
        "--max-web-lookups",
        type=int,
        default=None,
        help="Optional override for maximum supplementary web searches for profiles missing approach details.",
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

    agent = ALSReversalsAgent(
        instructions_path=args.instructions,
        max_web_lookups_override=args.max_web_lookups,
    )
    try:
        if args.quiet:
            report = agent.run()
        else:
            with console.status(
                "[bold cyan]Starting ALS Reversals Agent (HealingALS.org)...[/bold cyan]",
                spinner="dots",
            ) as status:
                report = agent.run(
                    on_progress=lambda msg: status.update(f"[bold cyan]{msg}[/bold cyan]")
                )
    except Exception as exc:  # noqa: BLE001
        Console(stderr=True).print(f"[bold red]Error running ALS Reversals agent:[/bold red] {exc}")
        return 1

    json_path = write_json_report(report, args.json_output)
    md_path = write_markdown_report(report, args.md_output)

    if not args.quiet:
        render_terminal_summary(report, json_path=json_path, md_path=md_path, console=console)

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
