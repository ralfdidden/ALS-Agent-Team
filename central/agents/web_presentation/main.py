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

AGENT_DIR = Path(__file__).resolve().parent
CENTRAL_ROOT = AGENT_DIR.parent.parent
if str(CENTRAL_ROOT) not in sys.path:
    sys.path.insert(0, str(CENTRAL_ROOT))

from agents.web_presentation.agent import WebPresentationAgent  # noqa: E402
from agents.web_presentation.config import DEFAULT_INSTRUCTIONS_PATH  # noqa: E402


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description=(
            "Reads the JSON outputs of ALS Causes, ALS Reversals (HealingALS), Promising Treatments "
            "(Dr. Bedlack / ST.A.R. / R.O.A.R. / ClinicalTrials), and Correlation Analysis and generates "
            "a self-contained HTML web page (central/output/als_overview.html)."
        )
    )
    parser.add_argument(
        "--instructions",
        type=Path,
        default=DEFAULT_INSTRUCTIONS_PATH,
        help="Path to instructions.md (default: central/agents/web_presentation/instructions.md).",
    )
    parser.add_argument("--causes-json", type=Path, default=None, help="Override path for ALS Causes JSON.")
    parser.add_argument("--reversals-json", type=Path, default=None, help="Override path for ALS Reversals JSON.")
    parser.add_argument("--treatments-json", type=Path, default=None, help="Override path for Promising Treatments JSON.")
    parser.add_argument("--correlations-json", type=Path, default=None, help="Override path for Correlation Analysis JSON.")
    parser.add_argument("--suggestions-json", type=Path, default=None, help="Override path for Practical Suggestions JSON.")
    parser.add_argument("--output", type=Path, default=None, help="Override output path for the HTML page.")
    parser.add_argument("--quiet", action="store_true", help="Suppress terminal output and only write the HTML file.")
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    console = Console(quiet=args.quiet)

    agent = WebPresentationAgent(
        instructions_path=args.instructions,
        causes_json_override=args.causes_json,
        reversals_json_override=args.reversals_json,
        treatments_json_override=args.treatments_json,
        correlations_json_override=args.correlations_json,
        suggestions_json_override=args.suggestions_json,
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
            "1. ALS Probable Causes",
            f"Loaded ({result.causes_count} causes)" if result.causes_loaded else "[yellow]Missing[/yellow]",
        )
        summary.add_row(
            "2. ALS Reversals (HealingALS)",
            f"Loaded ({result.reversals_individuals_count} individuals)"
            if result.reversals_loaded
            else "[yellow]Missing[/yellow]",
        )
        summary.add_row(
            "3. Promising Treatments (Bedlack)",
            (
                f"Loaded ({result.treatments_entries_count} cohorts/cases, "
                f"{result.clinical_trials_count} ClinicalTrials)"
                if result.treatments_loaded
                else "[yellow]Missing[/yellow]"
            ),
        )
        summary.add_row(
            "4. Correlation Analysis (3-Source)",
            f"Loaded (Top-{result.correlations_count} correlations)"
            if result.correlations_loaded
            else "[yellow]Missing[/yellow]",
        )
        summary.add_row(
            "5. Practical Suggestions",
            f"Loaded (Top-{result.suggestions_count} pointers)"
            if result.suggestions_loaded
            else "[yellow]Missing[/yellow]",
        )
        summary.add_row("Audited Data Gaps", f"{len(result.gaps)} notices")
        summary.add_row(
            "Generated Pages",
            f"{len(result.generated_files)} HTML pages ({result.html_size_bytes / 1024:.1f} KB total)",
        )

        console.print()
        console.print(summary)
        pages_lines = "\n".join(f"  • {escape(str(p))}" for p in result.generated_files)
        console.print(
            Panel(
                f"[bold green]Entry page:[/bold green] {escape(str(result.output_html_path))}\n"
                f"[bold cyan]All generated pages:[/bold cyan]\n{pages_lines}",
                title="[bold white]Multi-Page Web Presentation Ready[/bold white]",
                border_style="green",
            )
        )
        console.print()

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
