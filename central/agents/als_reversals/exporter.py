"""Export ALS Reversals directory report to JSON, Markdown table, and Rich terminal summary."""

from __future__ import annotations

from pathlib import Path

from rich import box
from rich.console import Console
from rich.markup import escape
from rich.panel import Panel
from rich.table import Table
from rich.text import Text

from .models import ALSReversalsReport


def write_json_report(report: ALSReversalsReport, path: Path) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(report.model_dump_json(indent=2), encoding="utf-8")
    return path


def _md_cell(value: str) -> str:
    return value.replace("|", "\\|").replace("\n", " ").strip()


def format_markdown_report(report: ALSReversalsReport) -> str:
    stats = report.summary_stats
    bedlack = report.bedlack_reference
    bedlack_count_txt = (
        f"**{bedlack.confirmed_reversals_count}** confirmed ALS reversals"
        if bedlack.confirmed_reversals_count is not None
        else "**Unavailable in this run**"
    )

    lines: list[str] = [
        f"# {report.topic}",
        "",
        f"- **Agent:** `{report.agent_name}`",
        f"- **Generated at:** {report.generated_at}",
        f"- **Primary directory:** [{report.primary_source_url}]({report.primary_source_url})",
        f"- **Additional directory (ALS Winners):** "
        + ", ".join(f"[{u}]({u})" for u in (report.secondary_source_urls or ["https://www.alswinners.com/"])),
        f"- **Total individuals cataloged:** **{stats.total_individuals}** "
        f"({stats.approach_known_count} with documented approach, {stats.approach_unknown_count} unknown / not found)",
        f"- **Supplementary Dr. Richard Bedlack registry:** {bedlack_count_txt} "
        f"([{bedlack.registry_url}]({bedlack.registry_url}))",
        "",
        f"> **Data policy:** {report.data_policy}",
        "",
        "## 1. Summary by Category & Recovery Approach Themes",
        "",
        "### Categories on HealingALS.org",
    ]
    for cat, count in stats.by_category.items():
        lines.append(f"- **{cat}:** {count}")

    lines.extend(["", "### Most Frequently Reported Approach Themes (from documented profiles)"])
    if stats.theme_counts:
        for theme, count in stats.theme_counts.items():
            lines.append(f"- **{theme}:** {count} individuals")
    else:
        lines.append("- None detected.")

    lines.extend([
        "",
        "### Dr. Richard Bedlack Cross-Reference",
        f"> {bedlack.note}",
        "",
        "## 2. Complete Table of Individuals from HealingALS.org",
        "",
        "| # | Name | Category | Diagnosis | Documented Approach for Recovery | Themes | Source |",
        "| ---: | --- | --- | --- | --- | --- | --- |",
    ])

    for idx, person in enumerate(report.individuals, start=1):
        themes_str = ", ".join(person.approach_themes) if person.approach_themes else "Unknown"
        extra = ""
        if person.bedlack_case_number:
            extra = f" ({person.bedlack_case_number})"
        src_label = "ALS Winners" if "alswinners.com" in (person.source_url or "").lower() else "HealingALS"
        src_links = f"[{src_label}]({person.source_url})"
        if person.additional_sources:
            extra_links = ", ".join(
                f"[{_md_cell(s.domain or 'Web')}]({s.url})" for s in person.additional_sources[:2]
            )
            src_links = f"{src_links}; {extra_links}"
        lines.append(
            f"| {idx} | **{_md_cell(person.name)}**{_md_cell(extra)} | "
            f"{_md_cell(person.category)} | {_md_cell(person.diagnosis_info)} | "
            f"{_md_cell(person.recovery_approach)} | {_md_cell(themes_str)} | {src_links} |"
        )

    lines.extend(["", "---", "", f"*{report.disclaimer}*", ""])
    return "\n".join(lines)


def write_markdown_report(report: ALSReversalsReport, path: Path) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(format_markdown_report(report), encoding="utf-8")
    return path


def render_terminal_summary(
    report: ALSReversalsReport,
    json_path: Path,
    md_path: Path,
    console: Console | None = None,
) -> None:
    out = console or Console()
    stats = report.summary_stats
    bedlack = report.bedlack_reference

    header = Text()
    header.append(f"{report.topic}\n", style="bold cyan")
    header.append(
        f"HealingALS individuals: {stats.total_individuals}  |  "
        f"Approach known: {stats.approach_known_count}  |  "
        f"Unknown: {stats.approach_unknown_count}  |  "
        f"Bedlack ST.A.R. count: {bedlack.confirmed_reversals_count or 'n/a'}",
        style="dim",
    )
    out.print()
    out.print(Panel(header, title="[bold white]ALS Reversals Agent (HealingALS)[/bold white]", border_style="cyan"))

    trace = Table(title="Executed Steps", box=box.SIMPLE_HEAVY, header_style="bold magenta", expand=True)
    trace.add_column("Step", style="bold", ratio=2)
    trace.add_column("Tool", style="cyan", ratio=2)
    trace.add_column("Detail", ratio=5, overflow="fold")
    trace.add_column("Items", justify="right", no_wrap=True)
    trace.add_column("Time", justify="right", no_wrap=True)
    trace.add_column("Status", justify="center", no_wrap=True)
    styles = {"ok": "[green]OK[/green]", "warning": "[yellow]WARN[/yellow]", "error": "[red]ERR[/red]"}
    for step in report.steps:
        trace.add_row(
            escape(step.step),
            escape(step.tool),
            escape(step.detail),
            str(step.items_found),
            f"{step.duration_seconds:.2f}s",
            styles.get(step.status, escape(step.status)),
        )
    out.print(trace)
    out.print()

    preview = Table(
        title=f"HealingALS Individuals Preview (first 15 of {stats.total_individuals})",
        box=box.ROUNDED,
        header_style="bold green",
        expand=True,
    )
    preview.add_column("Name", style="bold white", ratio=2)
    preview.add_column("Category", style="cyan", ratio=2)
    preview.add_column("Diagnosis", ratio=2)
    preview.add_column("Recovery Approach", ratio=5, overflow="fold")
    for person in report.individuals[:15]:
        approach_style = "white" if person.approach_known else "yellow"
        preview.add_row(
            escape(person.name),
            escape(person.category),
            escape(person.diagnosis_info),
            f"[{approach_style}]{escape(person.recovery_approach[:140])}[/{approach_style}]",
        )
    out.print(preview)
    out.print()

    out.print(
        Panel(
            f"[bold green]JSON (for downstream agents):[/bold green] {escape(str(json_path))}\n"
            f"[bold green]Markdown (full table):[/bold green]        {escape(str(md_path))}",
            title="[bold white]Saved Output Files[/bold white]",
            border_style="green",
        )
    )
    out.print()
