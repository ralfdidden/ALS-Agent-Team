"""Export to JSON (for downstream agents), Markdown (for human readers), and Rich terminal summary."""

from __future__ import annotations

from pathlib import Path

from rich import box
from rich.console import Console
from rich.markup import escape
from rich.panel import Panel
from rich.table import Table
from rich.text import Text

from .models import PromisingTreatmentsReport

ENTRY_TYPE_LABELS: dict[str, str] = {
    "individual_case": "Individual case",
    "clustered_cohort": "Clustered cohort",
    "non_public_dossier": "Non-public dossier",
}


def write_json_report(report: PromisingTreatmentsReport, path: Path) -> Path:
    """Write the validated Pydantic report as structured JSON for downstream agents."""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(report.model_dump_json(indent=2), encoding="utf-8")
    return path


def format_markdown_report(report: PromisingTreatmentsReport) -> str:
    """Generate a clear, human-readable English Markdown report."""
    po = report.program_overview
    confirmed_str = (
        f"**{po.confirmed_reversals_count}** confirmed ALS reversals"
        if po.confirmed_reversals_count is not None
        else "**Unknown (live counter unreachable)**"
    )

    lines: list[str] = [
        f"# {report.topic}",
        "",
        f"- **Agent:** `{report.agent_name}`",
        f"- **Generated at:** {report.generated_at}",
        f"- **Primary official registry count:** {confirmed_str}"
        + (f" ([alsreversals.com]({po.confirmed_count_source_url}))" if po.confirmed_count_source_url else ""),
        f"- **Total live sources consulted:** {report.total_sources_collected} "
        f"({', '.join(f'{k}: {v}' for k, v in sorted(report.sources_by_type.items()))})",
        f"- **Instructions file:** `{report.instructions_file}`",
        "",
        f"> **Data policy:** {report.data_policy}",
        "",
    ]

    # Section 1: Primary Registry Overview (Duke ST.A.R. & R.O.A.R.)
    lines.extend(["## 1. Primary Registry Overview — ST.A.R. and R.O.A.R. Programs (Duke ALS Clinic)", ""])
    if po.official_definition:
        lines.extend([f"**Official definition of an ALS reversal (ST.A.R.):** {po.official_definition}", ""])
    if po.proposed_explanations:
        lines.append("**Four primary hypotheses according to Dr. Richard Bedlack (`alsreversals.com`):**")
        for exp in po.proposed_explanations:
            lines.append(f"- {exp}")
        lines.append("")
    if po.roar_trials_listed:
        lines.append("**Listed R.O.A.R. trials (Replication of ALS Reversals):**")
        for item in po.roar_trials_listed:
            lines.append(f"- {item}")
        lines.append("")
    if po.collaborations:
        lines.append("**Collaborating research institutions (ST.A.R.):**")
        for collab in po.collaborations:
            lines.append(f"- {collab}")
        lines.append("")

    # Section 2: Summary table of cases & clustered cohorts
    lines.extend([
        "## 2. Structured Overview of Documented ALS Reversals and Associated Factors",
        "",
        f"> **Note (privacy & overlapping cohorts):** {report.privacy_and_overlap_note}",
        "",
        "| Type | Case / Clustered Group | Count | Primary Factor Category | Key Associated Factors |",
        "| --- | --- | :---: | --- | --- |",
    ])
    for entry in report.treatments_overview:
        type_label = ENTRY_TYPE_LABELS.get(entry.entry_type, entry.entry_type)
        count_cell = str(entry.documented_cases_count) if entry.documented_cases_count is not None else "n/a"
        factors_cell = "; ".join(entry.suspected_or_associated_factors[:3]).replace("|", "/")
        label_cell = entry.label.replace("|", "/")
        cat_cell = entry.primary_factor_category.replace("|", "/")
        lines.append(f"| {type_label} | {label_cell} | {count_cell} | {cat_cell} | {factors_cell} |")
    lines.append("")

    # Section 3: Detailed breakdown per case / clustered group
    lines.extend(["## 3. Detailed Breakdown per Case or Clustered Group", ""])
    for idx, entry in enumerate(report.treatments_overview, start=1):
        type_label = ENTRY_TYPE_LABELS.get(entry.entry_type, entry.entry_type)
        count_txt = (
            str(entry.documented_cases_count)
            if entry.documented_cases_count is not None
            else "Not separately specified publicly"
        )
        lines.extend([
            f"### {idx}. {entry.label}",
            "",
            f"- **Type:** {type_label}",
            f"- **Case count:** {count_txt}",
            f"- **Primary factor category / reason:** {entry.primary_factor_category}",
            f"- **Cohort / case context:** {entry.cohort_note}",
            f"- **Clinical validation status:** {entry.clinical_validation_status}",
            "",
            f"{entry.summary}",
            "",
            "**Identified associated factors:**",
        ])
        for factor in entry.suspected_or_associated_factors:
            lines.append(f"- {factor}")
        lines.append("")

        if entry.evidence_excerpts:
            lines.append("**Verbatim supporting excerpts from live sources:**")
            for exc in entry.evidence_excerpts:
                lines.append(f'- *"{exc}"*')
            lines.append("")

        if entry.sources:
            lines.append("**Verified sources:**")
            for src in entry.sources:
                yr = f" ({src.year})" if src.year else ""
                ident = f" `{src.identifier}`" if src.identifier else ""
                lines.append(f"- [{src.title}]({src.url}){yr}{ident}")
            lines.append("")

    # Section 4: Registered clinical studies on ClinicalTrials.gov
    if report.clinical_trials:
        lines.extend([
            "## 4. Registered ALS Reversal Studies (ClinicalTrials.gov)",
            "",
            "| NCT ID | Status | Study Title |",
            "| --- | --- | --- |",
        ])
        for trial in report.clinical_trials:
            title_safe = trial.title.replace("|", "/")
            lines.append(f"| [{trial.nct_id}]({trial.url}) | {trial.status} | {title_safe} |")
        lines.append("")

    # Section 5: All consulted sources
    lines.extend(["## 5. Complete Source List (Live-Fetched)", ""])
    for src in report.all_verified_sources:
        yr = f" ({src.year})" if src.year else ""
        ident = f" — `{src.identifier}`" if src.identifier else ""
        lines.append(f"- [{src.source_type}] [{src.title}]({src.url}){yr}{ident}")

    lines.extend(["", "---", "", f"*{report.disclaimer}*", ""])
    return "\n".join(lines)


def write_markdown_report(report: PromisingTreatmentsReport, path: Path) -> Path:
    """Write the human-readable Markdown report to disk."""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(format_markdown_report(report), encoding="utf-8")
    return path


def render_terminal_summary(
    report: PromisingTreatmentsReport,
    json_path: Path,
    md_path: Path,
    console: Console | None = None,
) -> None:
    """Display a clear, compact Rich summary in the terminal."""
    out = console or Console()
    po = report.program_overview
    confirmed_label = (
        f"{po.confirmed_reversals_count} confirmed ALS reversals"
        if po.confirmed_reversals_count is not None
        else "live counter unavailable"
    )

    header = Text()
    header.append(f"{report.topic}\n", style="bold cyan")
    header.append(
        f"Primary registry (alsreversals.com): {confirmed_label}  |  "
        f"Live sources: {report.total_sources_collected}  |  "
        f"ClinicalTrials: {len(report.clinical_trials)}",
        style="dim",
    )
    out.print()
    out.print(Panel(header, title="[bold white]Promising Treatments & Medications Agent[/bold white]", border_style="cyan"))

    # Step trace
    trace = Table(
        title="Executed Steps",
        box=box.SIMPLE_HEAVY,
        header_style="bold magenta",
        expand=True,
    )
    trace.add_column("Step", style="bold", ratio=2)
    trace.add_column("Tool", style="cyan", ratio=2)
    trace.add_column("Detail", ratio=4, overflow="fold")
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

    # Summary table of cases & clustered cohorts
    table = Table(
        title="Overview of Promising Treatments, Cohorts & Clinical Studies (No Fabricated Data)",
        box=box.ROUNDED,
        header_style="bold green",
        expand=True,
    )
    table.add_column("Type", style="cyan", ratio=2)
    table.add_column("Case / Clustered Group", style="bold white", ratio=4)
    table.add_column("Count", justify="center", no_wrap=True)
    table.add_column("Suspected / Associated Factor", style="yellow", ratio=3)

    for entry in report.treatments_overview:
        tlabel = ENTRY_TYPE_LABELS.get(entry.entry_type, entry.entry_type)
        cnt = str(entry.documented_cases_count) if entry.documented_cases_count is not None else "n/a"
        table.add_row(
            escape(tlabel),
            escape(entry.label),
            cnt,
            escape(entry.primary_factor_category),
        )
    out.print(table)
    out.print()

    # Output paths
    out.print(
        Panel(
            f"[bold green]JSON (for downstream agents):[/bold green] {escape(str(json_path))}\n"
            f"[bold green]Markdown (human-readable):[/bold green]    {escape(str(md_path))}",
            title="[bold white]Saved Output Files[/bold white]",
            border_style="green",
        )
    )
    out.print()
