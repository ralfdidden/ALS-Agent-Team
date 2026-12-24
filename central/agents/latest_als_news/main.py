#!/usr/bin/env python3
"""CLI entry point for the daily Latest ALS News Agent."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from rich.console import Console

AGENT_DIR = Path(__file__).resolve().parent
CENTRAL_ROOT = AGENT_DIR.parent.parent
if str(CENTRAL_ROOT) not in sys.path:
    sys.path.insert(0, str(CENTRAL_ROOT))

from agents.latest_als_news.agent import LatestALSNewsAgent  # noqa: E402
from agents.latest_als_news.config import DEFAULT_INSTRUCTIONS_PATH  # noqa: E402
from agents.latest_als_news.exporter import (  # noqa: E402
    render_terminal_summary,
    write_html_report,
    write_json_report,
    write_markdown_report,
)

DEFAULT_JSON_PATH = CENTRAL_ROOT / "output" / "latest_als_news.json"
DEFAULT_MD_PATH = CENTRAL_ROOT / "output" / "latest_als_news.md"
DEFAULT_HTML_PATH = CENTRAL_ROOT / "output" / "news.html"


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description=(
            "Surfs the live web for up to 1 minute for the latest 20-25 ALS postings, clinical trials, "
            "research, and community/experimental updates from the past 30 days, writing JSON, Markdown, and news.html."
        )
    )
    parser.add_argument("--instructions", type=Path, default=DEFAULT_INSTRUCTIONS_PATH)
    parser.add_argument("--json-output", type=Path, default=DEFAULT_JSON_PATH)
    parser.add_argument("--md-output", type=Path, default=DEFAULT_MD_PATH)
    parser.add_argument(
        "--html-output",
        type=Path,
        default=DEFAULT_HTML_PATH,
        help="Output HTML page path (default: central/output/news.html; pass docs/news.html for GitHub Pages).",
    )
    parser.add_argument(
        "--home-filename",
        type=str,
        default=None,
        help="Filename used for the Overview back-link (auto-detected: index.html in docs/, als_overview.html in central/output/).",
    )
    parser.add_argument("--max-duration", type=int, default=None, help="Max surf duration in seconds (default: 60).")
    parser.add_argument("--max-items", type=int, default=None, help="Max items to include (default: 25).")
    parser.add_argument("--lookback-days", type=int, default=None, help="Lookback window in days (default: 30).")
    parser.add_argument("--quiet", action="store_true")
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    console = Console(quiet=args.quiet)

    agent = LatestALSNewsAgent(
        instructions_path=args.instructions,
        max_duration_override=args.max_duration,
        max_items_override=args.max_items,
        lookback_days_override=args.lookback_days,
    )
    try:
        if args.quiet:
            report = agent.run()
        else:
            with console.status(
                "[bold cyan]Surfing live web for latest ALS news, trials & postings (up to 60s)...[/bold cyan]",
                spinner="dots",
            ) as status:
                report = agent.run(
                    on_progress=lambda msg: status.update(f"[bold cyan]{msg}[/bold cyan]")
                )
    except Exception as exc:  # noqa: BLE001
        Console(stderr=True).print(f"[bold red]Error running Latest ALS News agent:[/bold red] {exc}")
        return 1

    home_filename = args.home_filename
    if not home_filename:
        home_filename = "index.html" if args.html_output.parent.name == "docs" else "als_overview.html"

    json_path = write_json_report(report, args.json_output)
    md_path = write_markdown_report(report, args.md_output)
    html_path = write_html_report(report, args.html_output, home_filename=home_filename)

    if not args.quiet:
        render_terminal_summary(
            report,
            json_path=json_path,
            md_path=md_path,
            html_path=html_path,
            console=console,
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
