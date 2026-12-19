"""Structured terminal rendering of the ALS Probable Causes report using Rich."""

from __future__ import annotations

from rich import box
from rich.console import Console
from rich.markup import escape
from rich.panel import Panel
from rich.table import Table
from rich.text import Text

from .models import ALSCausesReport


def render_report(report: ALSCausesReport, console: Console | None = None, show_trace: bool = True) -> None:
    """Display the full structured ALS causes research report in the terminal."""
    out = console or Console()

    # Header / summary banner
    header_text = Text()
    header_text.append(f"{report.topic}\n", style="bold cyan")
    header_text.append(
        f"Generated: {report.generated_at}  |  "
        f"Web sources: {report.total_web_sources}  |  "
        f"Scientific articles: {report.total_scientific_sources}  |  "
        f"Pages fetched: {report.pages_fetched}",
        style="dim",
    )
    out.print()
    out.print(Panel(header_text, title="[bold white]ALS Probable Causes Agent[/bold white]", border_style="cyan"))

    # Optional trace of executed agent steps
    if show_trace and report.steps:
        trace_table = Table(
            title="Executed Agent Steps",
            box=box.SIMPLE_HEAVY,
            header_style="bold magenta",
            expand=True,
        )
        trace_table.add_column("Phase", style="bold", ratio=2)
        trace_table.add_column("Tool", style="cyan", ratio=2)
        trace_table.add_column("Action / Query", ratio=4, overflow="fold")
        trace_table.add_column("Items", justify="right", no_wrap=True)
        trace_table.add_column("Time", justify="right", no_wrap=True)
        trace_table.add_column("Status", justify="center", no_wrap=True)

        status_styles = {"ok": "[green]OK[/green]", "warning": "[yellow]WARN[/yellow]", "error": "[red]ERR[/red]"}
        for step in report.steps:
            trace_table.add_row(
                escape(step.step),
                escape(step.tool),
                escape(step.detail),
                str(step.items_found),
                f"{step.duration_seconds:.2f}s",
                status_styles.get(step.status, escape(step.status)),
            )
        out.print(trace_table)
        out.print()

    # Summary table of Top N causes
    summary_table = Table(
        title=f"Overview: Top {len(report.top_causes)} Most Suspected Probable Causes of ALS",
        box=box.ROUNDED,
        header_style="bold green",
        expand=True,
    )
    summary_table.add_column("#", justify="center", style="bold cyan", no_wrap=True)
    summary_table.add_column("Probable Cause", style="bold white", ratio=4)
    summary_table.add_column("Category", style="magenta", ratio=2)
    summary_table.add_column("Evidence Strength", style="yellow", ratio=2)
    summary_table.add_column("Score", justify="right", style="bold green", no_wrap=True)
    summary_table.add_column("Sources", justify="center", no_wrap=True)

    for cause in report.top_causes:
        summary_table.add_row(
            str(cause.rank),
            escape(cause.name),
            escape(cause.category),
            escape(cause.evidence_strength),
            f"{cause.evidence_score:.1f}",
            f"{cause.web_mentions}w/{cause.scientific_mentions}s",
        )
    out.print(summary_table)
    out.print()

    # Detailed cards per cause
    for cause in report.top_causes:
        lines: list[str] = [
            f"[bold cyan]Category:[/bold cyan] {escape(cause.category)}   "
            f"[bold cyan]Evidence strength:[/bold cyan] {escape(cause.evidence_strength)}   "
            f"[bold cyan]Evidence score:[/bold cyan] {cause.evidence_score:.1f}",
            "",
            f"[bold white]Summary:[/bold white]\n{escape(cause.summary)}",
            "",
            f"[bold white]Biological mechanism:[/bold white]\n{escape(cause.mechanism)}",
        ]

        if cause.key_factors:
            factors_str = ", ".join(escape(factor) for factor in cause.key_factors)
            lines.append("")
            lines.append(f"[bold white]Key factors identified in sources:[/bold white] {factors_str}")

        if cause.evidence_excerpts:
            lines.append("")
            lines.append("[bold white]Supporting excerpts from live sources:[/bold white]")
            for excerpt in cause.evidence_excerpts:
                lines.append(f"  • [italic]{escape(excerpt)}[/italic]")

        if cause.sources:
            lines.append("")
            lines.append("[bold white]Verified sources:[/bold white]")
            for src in cause.sources:
                badge = "Literature" if src.source_type == "scientific" else "Web"
                year_suffix = f" ({src.year})" if src.year else ""
                lines.append(
                    f"  • [{badge}] {escape(src.title)}{year_suffix}\n"
                    f"    [blue underline]{escape(src.url)}[/blue underline]"
                )

        panel = Panel(
            "\n".join(lines),
            title=f"[bold green]#{cause.rank} — {escape(cause.name)}[/bold green]",
            border_style="green",
            padding=(1, 2),
        )
        out.print(panel)

    # Disclaimer
    out.print(
        Panel(
            escape(report.disclaimer),
            title="[bold yellow]Medical Disclaimer[/bold yellow]",
            border_style="yellow",
        )
    )
    out.print()
