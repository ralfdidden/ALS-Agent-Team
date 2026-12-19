"""Exports the Top-10 correlation ranking to JSON, Markdown, and Rich terminal summary."""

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


def write_json_report(report: CorrelationReport, path: Path) -> Path:
    """Write the Pydantic-validated correlation report as JSON for downstream agents."""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(report.model_dump_json(indent=2), encoding="utf-8")
    return path


def format_markdown_report(report: CorrelationReport) -> str:
    """Generate a clear, factual English Markdown report with the Top-10 correlation ranking."""
    src_causes = report.source_files.get("causes_json", "unknown")
    src_causes_ts = report.source_files.get("causes_generated_at", "unknown")
    src_reversals = report.source_files.get("reversals_json", "unknown")
    src_reversals_ts = report.source_files.get("reversals_generated_at", "unknown")

    lines: list[str] = [
        "# Top-10 Correlation Analysis: Probable Causes of ALS vs. Documented Reversals",
        "",
        f"- **Agent:** `{report.agent_name}`",
        f"- **Generated at:** {report.generated_at}",
        f"- **ALS Causes source:** `{src_causes}` (generated: {src_causes_ts})",
        f"- **ALS Reversals source:** `{src_reversals}` (generated: {src_reversals_ts})",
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

    lines.extend(["", "## Detailed Substantiation by Rank (1 to 10)", ""])

    for item in report.top_correlations:
        tier_txt = TIER_LABELS.get(item.certainty_tier, item.certainty_tier)
        lines.extend([
            f"### #{item.rank}. {item.cause_or_factor}",
            "",
            f"- **Category:** {item.category}",
            f"- **Evidence / certainty level:** {item.evidence_certainty_level} (`{tier_txt}`)",
            f"- **Plausibility score:** {item.plausibility_score:.1f} / 100",
            f"- **Linked ALS Cause:** {item.linked_cause}",
            f"- **Linked ALS Reversal:** {item.linked_reversal}",
            f"- **Intended effect on recovery (reversal):** {item.intended_effect_on_reversal}",
            "",
            f"**Substantiation from both source files:** {item.substantiation}",
            "",
            "**Missing data, hypotheses, and limitations:**",
        ])
        for note in item.missing_or_hypothetical_notes:
            lines.append(f"- {note}")
        lines.append("")

        if item.sources:
            lines.append("**Verified sources from ALS Causes & ALS Reversals:**")
            for src in item.sources:
                origin_label = "ALS Causes" if src.origin_agent == "als_causes" else "ALS Reversals"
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
    """Write the Markdown report to disk."""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(format_markdown_report(report), encoding="utf-8")
    return path


def render_terminal_summary(
    report: CorrelationReport,
    json_path: Path,
    md_path: Path,
    console: Console | None = None,
) -> None:
    """Display a clear Rich summary of the Top-10 correlations in the terminal."""
    out = console or Console()

    header = Text()
    header.append(
        "Top-10 Correlation Analysis: Probable Causes ↔ ALS Reversals\n",
        style="bold magenta",
    )
    header.append(
        f"Generated at: {report.generated_at}  |  Correlations ranked: {len(report.top_correlations)}",
        style="dim",
    )
    out.print()
    out.print(Panel(header, title="[bold white]Correlation Analysis Agent[/bold white]", border_style="magenta"))

    table = Table(
        title="Top-10 Ranking of Links/Factors That May Influence or Explain ALS Recovery",
        box=box.ROUNDED,
        header_style="bold cyan",
        expand=True,
    )
    table.add_column("#", justify="center", style="bold cyan", no_wrap=True)
    table.add_column("Cause / Factor", style="bold white", ratio=4)
    table.add_column("Intended Effect on Recovery", style="white", ratio=4)
    table.add_column("Certainty Tier", style="yellow", ratio=2)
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
            f"[bold green]JSON (for downstream agents):[/bold green] {escape(str(json_path))}\n"
            f"[bold green]Markdown (human-readable):[/bold green]    {escape(str(md_path))}",
            title="[bold white]Saved Output Files[/bold white]",
            border_style="green",
        )
    )
    out.print()
