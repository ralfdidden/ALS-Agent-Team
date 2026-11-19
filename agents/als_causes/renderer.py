"""Gestructureerde terminalweergave van het ALS-onderzoeksrapport met Rich."""

from __future__ import annotations

from rich import box
from rich.console import Console
from rich.markup import escape
from rich.panel import Panel
from rich.table import Table
from rich.text import Text

from .models import ALSResearchReport


def render_report(report: ALSResearchReport, console: Console | None = None, show_trace: bool = True) -> None:
    """Toon het volledige gestructureerde onderzoeksrapport in de terminal."""
    out = console or Console()

    # Koptekst / samenvattingsbanner
    header_text = Text()
    header_text.append(f"{report.topic}\n", style="bold cyan")
    header_text.append(
        f"Gegenereerd op: {report.generated_at}  |  "
        f"Webbronnen: {report.total_web_sources}  |  "
        f"Wetenschappelijke artikelen: {report.total_scientific_sources}  |  "
        f"Uitgelezen pagina's: {report.pages_fetched}",
        style="dim",
    )
    out.print()
    out.print(Panel(header_text, title="[bold white]ALS Onderzoeksagent[/bold white]", border_style="cyan"))

    # Optionele trace van agentstappen
    if show_trace and report.steps:
        trace_table = Table(
            title="Uitgevoerde Agent-stappen",
            box=box.SIMPLE_HEAVY,
            header_style="bold magenta",
            expand=True,
        )
        trace_table.add_column("Fase", style="bold", ratio=2)
        trace_table.add_column("Tool", style="cyan", ratio=2)
        trace_table.add_column("Actie / Zoekopdracht", ratio=4, overflow="fold")
        trace_table.add_column("Items", justify="right", no_wrap=True)
        trace_table.add_column("Tijd", justify="right", no_wrap=True)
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

    # Overzichtstabel Top 5
    summary_table = Table(
        title=f"Overzicht: Top {len(report.top_causes)} meest verdachte mogelijke oorzaken van ALS",
        box=box.ROUNDED,
        header_style="bold green",
        expand=True,
    )
    summary_table.add_column("#", justify="center", style="bold cyan", no_wrap=True)
    summary_table.add_column("Mogelijke oorzaak", style="bold white", ratio=4)
    summary_table.add_column("Categorie", style="magenta", ratio=2)
    summary_table.add_column("Bewijsniveau", style="yellow", ratio=2)
    summary_table.add_column("Score", justify="right", style="bold green", no_wrap=True)
    summary_table.add_column("Bronnen", justify="center", no_wrap=True)

    for cause in report.top_causes:
        summary_table.add_row(
            str(cause.rank),
            escape(cause.name),
            escape(cause.category),
            escape(cause.evidence_strength),
            f"{cause.evidence_score:.1f}",
            f"{cause.web_mentions}w/{cause.scientific_mentions}l",
        )
    out.print(summary_table)
    out.print()

    # Gedetailleerde kaarten per oorzaak
    for cause in report.top_causes:
        lines: list[str] = [
            f"[bold cyan]Categorie:[/bold cyan] {escape(cause.category)}   "
            f"[bold cyan]Bewijsniveau:[/bold cyan] {escape(cause.evidence_strength)}   "
            f"[bold cyan]Bewijsscore:[/bold cyan] {cause.evidence_score:.1f}",
            "",
            f"[bold white]Samenvatting:[/bold white]\n{escape(cause.summary)}",
            "",
            f"[bold white]Biologisch mechanisme:[/bold white]\n{escape(cause.mechanism)}",
        ]

        if cause.key_factors:
            factors_str = ", ".join(escape(factor) for factor in cause.key_factors)
            lines.append("")
            lines.append(f"[bold white]Gevonden sleutelfactoren in bronnen:[/bold white] {factors_str}")

        if cause.evidence_excerpts:
            lines.append("")
            lines.append("[bold white]Bewijsfragmenten uit live geraadpleegde bronnen:[/bold white]")
            for excerpt in cause.evidence_excerpts:
                lines.append(f"  • [italic]{escape(excerpt)}[/italic]")

        if cause.sources:
            lines.append("")
            lines.append("[bold white]Geverifieerde bronnen:[/bold white]")
            for src in cause.sources:
                badge = "Literatuur" if src.source_type == "scientific" else "Web"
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
            title="[bold yellow]Medische kanttekening[/bold yellow]",
            border_style="yellow",
        )
    )
    out.print()
