"""Exports the 3-source Top-10 correlation ranking to JSON, Markdown, and Rich terminal summary."""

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
    "moderate_to_strong": "Moderate to strong",
    "moderate": "Moderate",
    "hypothetical": "Hypothetical",
    "weak": "Weak (N=1)",
    "unknown": "Unknown / Privacy",
    "refuted": "Refuted (negative)",
}

ORIGIN_LABELS: dict[str, str] = {
    "als_causes": "ALS Causes",
    "als_reversals": "ALS Reversals (HealingALS)",
    "promising_treatments": "Promising Treatments (Bedlack)",
}


def write_json_report(report: CorrelationReport, path: Path) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(report.model_dump_json(indent=2), encoding="utf-8")
    return path


def format_markdown_report(report: CorrelationReport) -> str:
    src_causes = report.source_files.get("causes_json", "unknown")
    src_causes_ts = report.source_files.get("causes_generated_at", "unknown")
    src_reversals = report.source_files.get("reversals_json", "unknown")
    src_reversals_ts = report.source_files.get("reversals_generated_at", "unknown")
    src_treatments = report.source_files.get("treatments_json", "unknown")
    src_treatments_ts = report.source_files.get("treatments_generated_at", "unknown")

    lines: list[str] = [
        "# Top-10 Correlation Analysis: ALS Causes vs. ALS Reversals vs. Promising Treatments",
        "",
        f"- **Agent:** `{report.agent_name}`",
        f"- **Generated at:** {report.generated_at}",
        f"- **1. ALS Causes source:** `{src_causes}` (generated: {src_causes_ts})",
        f"- **2. ALS Reversals source:** `{src_reversals}` (generated: {src_reversals_ts})",
        f"- **3. Promising Treatments source:** `{src_treatments}` (generated: {src_treatments_ts})",
        f"- **Instructions file:** `{report.instructions_file}`",
        "",
        f"> **Data policy:** {report.data_policy}",
        "",
        f"**Methodology:** {report.methodology}",
        "",
        "## Overview: Top-10 Correlations for Recovery (Descending by Plausibility)",
        "",
        "| Rank | Cause / Factor | Intended Effect on Recovery | Evidence / Certainty Level | Score |",
        "| :---: | --- | --- | --- | :---: |",
    ]

    for item in report.top_correlations:
        factor_safe = item.cause_or_factor.replace("|", "/")
        effect_safe = item.intended_effect_on_reversal.replace("|", "/")
        cert_safe = item.evidence_certainty_level.replace("|", "/")
        lines.append(
            f"| #{item.rank} | {factor_safe} | {effect_safe} | {cert_safe} | {item.plausibility_score:.1f} |"
        )

    lines.extend(["", "## Detailed 3-Source Substantiation by Rank (1 to 10)", ""])

    for item in report.top_correlations:
        tier_txt = TIER_LABELS.get(item.certainty_tier, item.certainty_tier)
        lines.extend([
            f"### #{item.rank}. {item.cause_or_factor}",
            "",
            f"- **Category:** {item.category}",
            f"- **Evidence / certainty level:** {item.evidence_certainty_level} (`{tier_txt}`)",
            f"- **Plausibility score:** {item.plausibility_score:.1f} / 100",
            f"- **1. Linked ALS Cause:** {item.linked_cause}",
            f"- **2. Linked ALS Reversals (HealingALS):** {item.linked_reversal}",
            f"- **3. Linked Promising Treatments (Bedlack):** {item.linked_treatment or 'No direct match'}",
            f"- **Intended effect on recovery (reversal):** {item.intended_effect_on_reversal}",
            "",
            f"**3-Source Substantiation:** {item.substantiation}",
            "",
            "**Missing data, hypotheses, and limitations:**",
        ])
        for note in item.missing_or_hypothetical_notes:
            lines.append(f"- {note}")
        lines.append("")

        if item.sources:
            lines.append("**Verified sources across all 3 upstream agents:**")
            for src in item.sources:
                origin_label = ORIGIN_LABELS.get(src.origin_agent, src.origin_agent)
                yr = f" ({src.year})" if src.year else ""
                ident = f" `{src.identifier}`" if src.identifier else ""
                lines.append(f"- [{origin_label}] [{src.title}]({src.url}){yr}{ident}")
            lines.append("")

    if report.global_limitations:
        lines.extend(["## Overarching Limitations and Data Gaps", ""])
        for lim in report.global_limitations:
            lines.append(f"- {lim}")
        lines.append("")

    lines.extend(["---", "", f"*{report.disclaimer}*", ""])
    return "\n".join(lines)


def write_markdown_report(report: CorrelationReport, path: Path) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(format_markdown_report(report), encoding="utf-8")
    return path


def render_terminal_summary(
    report: CorrelationReport,
    json_path: Path,
    md_path: Path,
    console: Console | None = None,
) -> None:
    out = console or Console()
    header = Text()
    header.append("3-Source Correlation Analysis: Causes + HealingALS Reversals + Promising Treatments\n", style="bold cyan")
    header.append(
        f"Generated: {report.generated_at}  |  Ranked items: {len(report.top_correlations)}",
        style="dim",
    )
    out.print()
    out.print(Panel(header, title="[bold white]ALS Correlation Analysis Agent[/bold white]", border_style="cyan"))

    table = Table(
        title="Top-10 Correlations (3-Source Synthesis)",
        box=box.ROUNDED,
        header_style="bold green",
        expand=True,
    )
    table.add_column("#", justify="center", no_wrap=True)
    table.add_column("Cause / Factor", style="bold white", ratio=4)
    table.add_column("Certainty Tier", style="yellow", ratio=2)
    table.add_column("Score", justify="right", no_wrap=True)

    for item in report.top_correlations:
        table.add_row(
            f"#{item.rank}",
            escape(item.cause_or_factor),
            escape(TIER_LABELS.get(item.certainty_tier, item.certainty_tier)),
            f"{item.plausibility_score:.1f}",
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
