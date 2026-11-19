#!/usr/bin/env python3
"""CLI-startpunt voor de zelfstandige ALS Webpresentatie Agent."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from rich import box
from rich.console import Console
from rich.markup import escape
from rich.panel import Panel
from rich.table import Table

# Zorg dat uitvoering via `.venv/bin/python agents/web_presentatie/main.py` altijd werkt
AGENT_DIR = Path(__file__).resolve().parent
REPO_ROOT = AGENT_DIR.parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from agents.web_presentatie.agent import WebPresentationAgent  # noqa: E402
from agents.web_presentatie.config import DEFAULT_INSTRUCTIONS_PATH  # noqa: E402


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description=(
            "Leest de JSON-uitvoer van Agent 1 (ALS-oorzaken), Agent 2 (Bedlack ALS-reversals) "
            "en Agent 3 (correlatie-analyse) en genereert een zelfstandige HTML-webpagina "
            "(output/als_overzicht.html)."
        )
    )
    parser.add_argument(
        "--instructions",
        type=Path,
        default=DEFAULT_INSTRUCTIONS_PATH,
        help="Pad naar instructies.md (standaard: agents/web_presentatie/instructies.md).",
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
        "--correlations-json",
        type=Path,
        default=None,
        help="Optioneel alternatief pad naar de JSON-uitvoer van Agent 3.",
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=None,
        help="Optioneel alternatief uitvoerpad voor de HTML-pagina (standaard uit instructies.md).",
    )
    parser.add_argument(
        "--quiet",
        action="store_true",
        help="Onderdruk de terminalweergave en schrijf alleen het HTML-bestand weg.",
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
        Console(stderr=True).print(f"[bold red]Fout tijdens genereren van webpresentatie:[/bold red] {exc}")
        return 1

    if not args.quiet:
        summary = Table(
            title="ALS Webpresentatie Agent — Generatieoverzicht",
            box=box.ROUNDED,
            header_style="bold cyan",
            expand=True,
        )
        summary.add_column("Onderdeel", style="bold white", ratio=3)
        summary.add_column("Status / Aantal", style="green", ratio=4)

        summary.add_row(
            "Agent 1 (ALS-oorzaken)",
            f"Ingelezen ({result.causes_count} oorzaken)" if result.causes_loaded else "[yellow]Ontbreekt[/yellow]",
        )
        summary.add_row(
            "Agent 2 (Bedlack reversals)",
            (
                f"Ingelezen ({result.reversals_entries_count} casus/cohort-ingangen, "
                f"{result.clinical_trials_count} ClinicalTrials)"
                if result.reversals_loaded
                else "[yellow]Ontbreekt[/yellow]"
            ),
        )
        summary.add_row(
            "Agent 3 (Correlatie-analyse)",
            (
                f"Ingelezen (Top-{result.correlations_count} correlaties)"
                if result.correlations_loaded
                else "[yellow]Ontbreekt[/yellow]"
            ),
        )
        summary.add_row("Transparant vermelde lacunes", str(len(result.gaps)))
        summary.add_row("Bestandsgrootte HTML", f"{result.html_size_bytes / 1024:.1f} KB")
        console.print()
        console.print(summary)
        console.print(
            Panel(
                f"[bold green]HTML-overzicht opgeslagen:[/bold green] {escape(str(result.output_html_path))}",
                title="[bold white]Uitvoerbestand[/bold white]",
                border_style="green",
            )
        )
        console.print()

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
