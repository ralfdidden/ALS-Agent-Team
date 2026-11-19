"""Export van de Top-10 correlatieranglijst naar JSON, Markdown en Rich-terminalweergave."""

from __future__ import annotations

from pathlib import Path

from rich import box
from rich.console import Console
from rich.markup import escape
from rich.panel import Panel
from rich.table import Table
from rich.text import Text

from .models import CorrelationReport

TIER_LABELS: dict[str, str] = {
    "matig_tot_sterk": "Matig tot sterk",
    "matig": "Matig",
    "hypothetisch": "Hypothetisch",
    "zwak": "Zwak (N=1)",
    "onbekend": "Onbekend / Privacy",
    "weerlegd": "Weerlegd (negatief)",
}


def write_json_report(report: CorrelationReport, path: Path) -> Path:
    """Schrijf het Pydantic-gevalideerde correlatierapport als JSON voor andere agents."""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(report.model_dump_json(indent=2), encoding="utf-8")
    return path


def format_markdown_report(report: CorrelationReport) -> str:
    """Genereer een helder en feitelijk Markdown-rapport met de Top-10 ranglijst."""
    src_a1 = report.source_files.get("agent1_causes_json", "onbekend")
    src_a1_ts = report.source_files.get("agent1_generated_at", "onbekend")
    src_a2 = report.source_files.get("agent2_reversals_json", "onbekend")
    src_a2_ts = report.source_files.get("agent2_generated_at", "onbekend")

    lines: list[str] = [
        "# Top-10 Correlatie-analyse: Oorzaken van ALS vs. Gedocumenteerde Reversals (Dr. Bedlack)",
        "",
        f"- **Gegenereerd op:** {report.generated_at}",
        f"- **Bron Agent 1 (oorzaken):** `{src_a1}` (gegenereerd: {src_a1_ts})",
        f"- **Bron Agent 2 (reversals):** `{src_a2}` (gegenereerd: {src_a2_ts})",
        f"- **Instructiebestand:** `{report.instructions_file}`",
        "",
        f"> **Databeleid:** {report.data_policy}",
        "",
        f"**Methodiek:** {report.methodology}",
        "",
        "## Overzicht: Top-10 correlaties voor herstel (aflopend op plausibiliteit)",
        "",
        "| Rang | Oorzaak / factor | Beoogd effect op herstel | Bewijs- / zekerheidsniveau | Score |",
        "| :---: | --- | --- | --- | :---: |",
    ]

    for item in report.top_correlations:
        factor_safe = item.cause_or_factor.replace("|", "/")
        effect_safe = item.intended_effect_on_reversal.replace("|", "/")
        cert_safe = item.evidence_certainty_level.replace("|", "/")
        lines.append(
            f"| #{item.rank} | {factor_safe} | {effect_safe} | {cert_safe} | {item.plausibility_score:.1f} |"
        )

    lines.extend(["", "## Detailonderbouwing per rang (1 t/m 10)", ""])

    for item in report.top_correlations:
        tier_txt = TIER_LABELS.get(item.certainty_tier, item.certainty_tier)
        lines.extend([
            f"### #{item.rank}. {item.cause_or_factor}",
            "",
            f"- **Categorie:** {item.category}",
            f"- **Bewijs- / zekerheidsniveau:** {item.evidence_certainty_level} (`{tier_txt}`)",
            f"- **Plausibiliteitsscore:** {item.plausibility_score:.1f} / 100",
            f"- **Koppeling Agent 1 (oorzaken):** {item.linked_agent1_cause}",
            f"- **Koppeling Agent 2 (reversals):** {item.linked_agent2_reversal}",
            f"- **Beoogd effect op herstel (reversal):** {item.intended_effect_on_reversal}",
            "",
            f"**Onderbouwing op basis van beide bronbestanden:** {item.substantiation}",
            "",
            "**Ontbrekende gegevens, hypothesen en beperkingen:**",
        ])
        for note in item.missing_or_hypothetical_notes:
            lines.append(f"- {note}")
        lines.append("")

        if item.sources:
            lines.append("**Geverifieerde bronnen uit Agent 1 & Agent 2:**")
            for src in item.sources:
                origin_label = "Agent 1" if src.origin_agent == "agent1_oorzaken" else "Agent 2"
                yr = f" ({src.year})" if src.year else ""
                ident = f" `{src.identifier}`" if src.identifier else ""
                lines.append(f"- [{origin_label}] [{src.title}]({src.url}){yr}{ident}")
            lines.append("")

    if report.global_limitations:
        lines.extend(["## Overkoepelende beperkingen en datagaten", ""])
        for lim in report.global_limitations:
            lines.append(f"- {lim}")
        lines.append("")

    lines.extend(["---", "", f"*{report.disclaimer}*", ""])
    return "\n".join(lines)


def write_markdown_report(report: CorrelationReport, path: Path) -> Path:
    """Schrijf het Markdown-rapport naar schijf."""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(format_markdown_report(report), encoding="utf-8")
    return path


def render_terminal_summary(
    report: CorrelationReport,
    json_path: Path,
    md_path: Path,
    console: Console | None = None,
) -> None:
    """Toon een heldere Rich-samenvatting van de Top-10 correlaties in de terminal."""
    out = console or Console()

    header = Text()
    header.append(
        "Top-10 Correlatie-analyse: Mogelijke Oorzaken (Agent 1) ↔ ALS-Reversals (Agent 2)\n",
        style="bold magenta",
    )
    header.append(
        f"Gegenereerd op: {report.generated_at}  |  Aantal correlaties: {len(report.top_correlations)}",
        style="dim",
    )
    out.print()
    out.print(Panel(header, title="[bold white]Correlatie-analyse Agent[/bold white]", border_style="magenta"))

    table = Table(
        title="Top-10 ranglijst van verbanden/oorzaken die ALS-herstel beïnvloeden of verklaren",
        box=box.ROUNDED,
        header_style="bold cyan",
        expand=True,
    )
    table.add_column("#", justify="center", style="bold cyan", no_wrap=True)
    table.add_column("Oorzaak / factor", style="bold white", ratio=4)
    table.add_column("Beoogd effect op herstel", style="white", ratio=4)
    table.add_column("Zekerheidsniveau", style="yellow", ratio=2)
    table.add_column("Score", justify="right", style="bold green", no_wrap=True)

    for item in report.top_correlations:
        tier_txt = TIER_LABELS.get(item.certainty_tier, item.certainty_tier)
        table.add_row(
            str(item.rank),
            escape(item.cause_or_factor),
            escape(item.intended_effect_on_reversal),
            escape(tier_txt),
            f"{item.plausibility_score:.1f}",
        )

    out.print(table)
    out.print()
    out.print(
        Panel(
            f"[bold green]JSON (voor andere agents):[/bold green] {escape(str(json_path))}\n"
            f"[bold green]Markdown (om te lezen):[/bold green]   {escape(str(md_path))}",
            title="[bold white]Opgeslagen uitvoerbestanden[/bold white]",
            border_style="green",
        )
    )
    out.print()
