#!/usr/bin/env python3
"""CLI-startpunt voor de ALS-onderzoeksagent."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from rich.console import Console

# Zorg dat uitvoering via `.venv/bin/python agents/als_causes/main.py` altijd werkt
AGENT_DIR = Path(__file__).resolve().parent
REPO_ROOT = AGENT_DIR.parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from agents.als_causes import ALSResearchAgent  # noqa: E402
from agents.als_causes.renderer import render_report  # noqa: E402


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    """Parse command-line argumenten."""
    parser = argparse.ArgumentParser(
        description=(
            "Zoekt live op het internet en in peer-reviewed literatuur naar de 5 meest "
            "verdachte mogelijke oorzaken van ALS en toont deze gestructureerd."
        )
    )
    parser.add_argument(
        "--top",
        type=int,
        default=5,
        help="Aantal mogelijke oorzaken om weer te geven (standaard: 5).",
    )
    parser.add_argument(
        "--max-pages",
        type=int,
        default=5,
        help="Maximaal aantal webpagina's om volledig uit te lezen (standaard: 5).",
    )
    parser.add_argument(
        "--json",
        action="store_true",
        dest="as_json",
        help="Print het volledige gestructureerde rapport als JSON naar stdout.",
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=None,
        help="Sla het gestructureerde rapport ook op als JSON-bestand op het opgegeven pad.",
    )
    parser.add_argument(
        "--no-trace",
        action="store_true",
        help="Verberg de tabel met uitgevoerde agent-stappen in de terminalweergave.",
    )
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    """Voer de ALS-onderzoeksagent uit vanuit de terminal."""
    args = parse_args(argv)
    if args.top < 1 or args.top > 10:
        print("Fout: --top moet tussen 1 en 10 liggen.", file=sys.stderr)
        return 2

    console = Console(stderr=args.as_json)
    agent = ALSResearchAgent(
        top_n=args.top,
        max_pages_to_fetch=max(0, args.max_pages),
    )

    try:
        with console.status("[bold cyan]ALS-agent wordt gestart...[/bold cyan]", spinner="dots") as status:
            report = agent.run(on_progress=lambda msg: status.update(f"[bold cyan]{msg}[/bold cyan]"))
    except Exception as exc:  # noqa: BLE001
        console.print(f"[bold red]Fout tijdens uitvoeren van de agent:[/bold red] {exc}")
        return 1

    if args.output is not None:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(report.model_dump_json(indent=2), encoding="utf-8")
        console.print(f"[green]JSON-rapport opgeslagen naar:[/green] {args.output}")

    if args.as_json:
        print(report.model_dump_json(indent=2))
    else:
        render_report(report, console=console, show_trace=not args.no_trace)

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
