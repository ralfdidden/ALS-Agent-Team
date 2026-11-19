#!/usr/bin/env python3
"""CLI-startpunt voor de zelfstandige Bedlack ALS Reversals onderzoeksagent."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from rich.console import Console

# Zorg dat uitvoering via `.venv/bin/python agents/bedlack_reversals/main.py` altijd werkt
AGENT_DIR = Path(__file__).resolve().parent
REPO_ROOT = AGENT_DIR.parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from agents.bedlack_reversals.agent import BedlackReversalsAgent  # noqa: E402
from agents.bedlack_reversals.config import DEFAULT_INSTRUCTIONS_PATH  # noqa: E402
from agents.bedlack_reversals.exporter import (  # noqa: E402
    render_terminal_summary,
    write_json_report,
    write_markdown_report,
)

DEFAULT_JSON_PATH = REPO_ROOT / "output" / "bedlack_reversals.json"
DEFAULT_MD_PATH = REPO_ROOT / "output" / "bedlack_reversals.md"


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description=(
            "Zoekt live naar de gedocumenteerde ALS-reversals van Dr. Richard Bedlack "
            "(Duke ALS Clinic, ST.A.R., R.O.A.R., ALSUntangled, PubMed) en schrijft het "
            "resultaat weg naar output/bedlack_reversals.json en output/bedlack_reversals.md."
        )
    )
    parser.add_argument(
        "--instructions",
        type=Path,
        default=DEFAULT_INSTRUCTIONS_PATH,
        help="Pad naar het instructies.md bestand (standaard: agents/bedlack_reversals/instructies.md).",
    )
    parser.add_argument(
        "--json-output",
        type=Path,
        default=DEFAULT_JSON_PATH,
        help="Uitvoerpad voor het JSON-rapport (standaard: output/bedlack_reversals.json).",
    )
    parser.add_argument(
        "--md-output",
        type=Path,
        default=DEFAULT_MD_PATH,
        help="Uitvoerpad voor het Markdown-rapport (standaard: output/bedlack_reversals.md).",
    )
    parser.add_argument(
        "--quiet",
        action="store_true",
        help="Onderdruk de terminalweergave en schrijf uitsluitend de uitvoerbestanden weg.",
    )
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    console = Console(quiet=args.quiet)

    agent = BedlackReversalsAgent(instructions_path=args.instructions)
    try:
        if args.quiet:
            report = agent.run()
        else:
            with console.status(
                "[bold cyan]Bedlack ALS Reversals agent wordt gestart...[/bold cyan]",
                spinner="dots",
            ) as status:
                report = agent.run(
                    on_progress=lambda msg: status.update(f"[bold cyan]{msg}[/bold cyan]")
                )
    except Exception as exc:  # noqa: BLE001
        Console(stderr=True).print(f"[bold red]Fout tijdens uitvoeren van de agent:[/bold red] {exc}")
        return 1

    json_path = write_json_report(report, args.json_output)
    md_path = write_markdown_report(report, args.md_output)

    if not args.quiet:
        render_terminal_summary(report, json_path=json_path, md_path=md_path, console=console)

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
