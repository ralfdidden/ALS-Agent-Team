#!/usr/bin/env python3
"""CLI-startpunt voor de zelfstandige ALS Correlatie-analyse Agent."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from rich.console import Console

# Zorg dat uitvoering vanuit elke werkmap en onder zowel Linux als Windows altijd werkt
AGENT_DIR = Path(__file__).resolve().parent
REPO_ROOT = AGENT_DIR.parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from agents.correlatie_analyse.agent import CorrelationAnalysisAgent  # noqa: E402
from agents.correlatie_analyse.config import DEFAULT_INSTRUCTIONS_PATH  # noqa: E402
from agents.correlatie_analyse.exporter import render_terminal_summary  # noqa: E402


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description=(
            "Correleert de uitvoer van Agent 1 (mogelijke oorzaken van ALS) en Agent 2 "
            "(ALS-reversals van Dr. Richard Bedlack) en schrijft een Top-10 ranglijst weg naar "
            "output/correlatie_herstel.json en output/correlatie_herstel.md."
        )
    )
    parser.add_argument(
        "--instructions",
        type=Path,
        default=DEFAULT_INSTRUCTIONS_PATH,
        help="Pad naar instructies.md (standaard: agents/correlatie_analyse/instructies.md).",
    )
    parser.add_argument(
        "--causes-json",
        type=Path,
        default=None,
        help="Optioneel alternatief pad naar de JSON-uitvoer van Agent 1.",
    )
    parser.add_argument(
        "--reversals-json",
        type=Path,
        default=None,
        help="Optioneel alternatief pad naar de JSON-uitvoer van Agent 2.",
    )
    parser.add_argument(
        "--json-output",
        type=Path,
        default=None,
        help="Optioneel alternatief uitvoerpad voor het JSON-rapport.",
    )
    parser.add_argument(
        "--md-output",
        type=Path,
        default=None,
        help="Optioneel alternatief uitvoerpad voor het Markdown-rapport.",
    )
    parser.add_argument(
        "--quiet",
        action="store_true",
        help="Onderdruk de terminalweergave en schrijf alleen de uitvoerbestanden weg.",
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
        Console(stderr=True).print(f"[bold red]Fout tijdens correlatie-analyse:[/bold red] {exc}")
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
