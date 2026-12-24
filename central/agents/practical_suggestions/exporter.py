"""Export Practical Suggestions report to JSON, Markdown, and Rich terminal summary."""

from __future__ import annotations

from pathlib import Path

from rich import box
from rich.console import Console
from rich.markup import escape
from rich.panel import Panel
from rich.table import Table
from rich.text import Text

from .models import PracticalSuggestionsReport


def write_json_report(report: PracticalSuggestionsReport, path: Path) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(report.model_dump_json(indent=2), encoding="utf-8")
    return path


def format_markdown_report(report: PracticalSuggestionsReport) -> str:
    lines: list[str] = [
        "# 5 Practical Pointers to Explore (Plain-Language Overview)",
        "",
        f"- **Agent:** `{report.agent_name}`",
        f"- **Generated at:** {report.generated_at}",
        f"- **Ranking method:** {report.prioritization_method}",
        "",
        f"> **Disclaimer:** {report.disclaimer}",
        "",
    ]

    for item in report.top_suggestions:
        lines.extend([
            f"## #{item.rank}. {item.title}",
            "",
            f"- **Category:** {item.category}",
            f"- **Evidence level:** {item.evidence_label}",
            f"- **HealingALS mentions:** {item.healingals_mention_count} of {item.healingals_documented_total} documented stories",
            "",
            item.plain_summary,
            "",
            "**Ideas to explore:**",
        ])
        for tip in item.what_to_explore:
            lines.append(f"- {tip}")
        lines.extend([
            "",
            f"**Why it ranks #{item.rank}:** {item.why_it_ranks_here}",
            "",
            f"> **Caution:** {item.caution_note}",
            "",
        ])
        if item.sources:
            lines.append("**Supporting sources:**")
            for src in item.sources:
                lines.append(f"- [{src.title}]({src.url})")
            lines.append("")

    return "\n".join(lines)


def write_markdown_report(report: PracticalSuggestionsReport, path: Path) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(format_markdown_report(report), encoding="utf-8")
    return path


def render_terminal_summary(
    report: PracticalSuggestionsReport,
    json_path: Path,
    md_path: Path,
    console: Console | None = None,
) -> None:
    out = console or Console()
    header = Text()
    header.append("5 Practical Pointers to Explore (HealingALS Frequency First, Then Clinical Strength)\n", style="bold cyan")
    header.append(f"Generated: {report.generated_at}", style="dim")
    out.print()
    out.print(Panel(header, title="[bold white]Practical Suggestions Agent[/bold white]", border_style="cyan"))

    table = Table(title="Top-5 Prioritized Practical Pointers", box=box.ROUNDED, header_style="bold green", expand=True)
    table.add_column("#", justify="center", no_wrap=True)
    table.add_column("Pointer", style="bold white", ratio=4)
    table.add_column("HealingALS", justify="center", no_wrap=True)
    table.add_column("Evidence Level", style="yellow", ratio=3)
    for item in report.top_suggestions:
        table.add_row(
            f"#{item.rank}",
            escape(item.title),
            f"{item.healingals_mention_count}/{item.healingals_documented_total}",
            escape(item.evidence_label),
        )
    out.print(table)
    out.print()
    out.print(
        Panel(
            f"[bold green]JSON:[/bold green]     {escape(str(json_path))}\n"
            f"[bold green]Markdown:[/bold green] {escape(str(md_path))}",
            title="[bold white]Saved Output Files[/bold white]",
            border_style="green",
        )
    )
    out.print()
