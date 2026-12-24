#!/usr/bin/env python3
"""CLI entry point for the Promising Treatments & Medications Agent (Dr. Bedlack / ST.A.R. / R.O.A.R. / ClinicalTrials)."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from rich.console import Console

# Ensure execution via `.venv/bin/python central/agents/promising_treatments/main.py` always resolves package imports
AGENT_DIR = Path(__file__).resolve().parent
CENTRAL_ROOT = AGENT_DIR.parent.parent
if str(CENTRAL_ROOT) not in sys.path:
    sys.path.insert(0, str(CENTRAL_ROOT))

from agents.promising_treatments.agent import PromisingTreatmentsAgent  # noqa: E402
from agents.promising_treatments.config import DEFAULT_INSTRUCTIONS_PATH  # noqa: E402
from agents.promising_treatments.exporter import (  # noqa: E402
    render_terminal_summary,
    write_json_report,
    write_markdown_report,
)

DEFAULT_JSON_PATH = CENTRAL_ROOT / "output" / "promising_treatments.json"
DEFAULT_MD_PATH = CENTRAL_ROOT / "output" / "promising_treatments.md"


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description=(
            "Searches live Dr. Richard Bedlack's Duke ST.A.R./R.O.A.R./ALSUntangled programs, PubMed, "
            "and ClinicalTrials.gov for promising ALS treatments, supplements, and clinical studies, "
            "writing central/output/promising_treatments.json and central/output/promising_treatments.md."
        )
    )
    parser.add_argument(
        "--instructions",
        type=Path,
        default=DEFAULT_INSTRUCTIONS_PATH,
        help="Path to the instructions.md file (default: central/agents/promising_treatments/instructions.md).",
    )
    parser.add_argument(
        "--json-output",
        type=Path,
        default=DEFAULT_JSON_PATH,
        help="Output path for the JSON report (default: central/output/promising_treatments.json).",
    )
    parser.add_argument(
        "--md-output",
        type=Path,
        default=DEFAULT_MD_PATH,
        help="Output path for the Markdown report (default: central/output/promising_treatments.md).",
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

    agent = PromisingTreatmentsAgent(instructions_path=args.instructions)
    try:
        if args.quiet:
            report = agent.run()
        else:
            with console.status(
                "[bold cyan]Starting Promising Treatments & Medications Agent...[/bold cyan]",
                spinner="dots",
            ) as status:
                report = agent.run(
                    on_progress=lambda msg: status.update(f"[bold cyan]{msg}[/bold cyan]")
                )
    except Exception as exc:  # noqa: BLE001
        Console(stderr=True).print(
            f"[bold red]Error running Promising Treatments agent:[/bold red] {exc}"
        )
        return 1

    json_path = write_json_report(report, args.json_output)
    md_path = write_markdown_report(report, args.md_output)

    if not args.quiet:
        render_terminal_summary(report, json_path=json_path, md_path=md_path, console=console)

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
