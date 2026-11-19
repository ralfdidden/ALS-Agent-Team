"""Export naar JSON (voor andere agents), Markdown (voor gebruikers) en Rich-terminalweergave."""

from __future__ import annotations

from pathlib import Path

from rich import box
from rich.console import Console
from rich.markup import escape
from rich.panel import Panel
from rich.table import Table
from rich.text import Text

from .models import BedlackReversalsReport

ENTRY_TYPE_LABELS: dict[str, str] = {
    "individuele_casus": "Individuele casus",
    "geclusterd_cohort": "Geclusterd cohort",
    "niet_publiek_dossier": "Niet-publiek dossier",
}


def write_json_report(report: BedlackReversalsReport, path: Path) -> Path:
    """Schrijf het gevalideerde Pydantic-rapport als gestructureerde JSON voor andere agents."""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(report.model_dump_json(indent=2), encoding="utf-8")
    return path


def format_markdown_report(report: BedlackReversalsReport) -> str:
    """Genereer een overzichtelijk, mensleesbaar Nederlands Markdown-rapport."""
    po = report.program_overview
    confirmed_str = (
        f"**{po.confirmed_reversals_count}** bevestigde ALS-reversals"
        if po.confirmed_reversals_count is not None
        else "**Onbekend (live teller niet bereikbaar)**"
    )

    lines: list[str] = [
        f"# {report.topic}",
        "",
        f"- **Gegenereerd op:** {report.generated_at}",
        f"- **Actuele officiële registratie:** {confirmed_str}"
        + (f" ([alsreversals.com]({po.confirmed_count_source_url}))" if po.confirmed_count_source_url else ""),
        f"- **Aantal geraadpleegde live bronnen:** {report.total_sources_collected} "
        f"({', '.join(f'{k}: {v}' for k, v in sorted(report.sources_by_type.items()))})",
        f"- **Instructiebestand:** `{report.instructions_file}`",
        "",
        f"> **Databeleid:** {report.data_policy}",
        "",
    ]

    # Sectie 1: Programma-overzicht (ST.A.R. & R.O.A.R.)
    lines.extend(["## 1. Overzicht ST.A.R.- en R.O.A.R.-programma (Duke ALS Clinic)", ""])
    if po.official_definition:
        lines.extend([f"**Officiële definitie van een ALS-reversal (ST.A.R.):** {po.official_definition}", ""])
    if po.proposed_explanations:
        lines.append("**Vier hoofdhypothesen volgens Dr. Richard Bedlack (`alsreversals.com`):**")
        for exp in po.proposed_explanations:
            lines.append(f"- {exp}")
        lines.append("")
    if po.roar_trials_listed:
        lines.append("**Genoemde R.O.A.R.-trials (Replication of ALS Reversals):**")
        for item in po.roar_trials_listed:
            lines.append(f"- {item}")
        lines.append("")
    if po.collaborations:
        lines.append("**Samenwerkende onderzoeksinstellingen (ST.A.R.):**")
        for collab in po.collaborations:
            lines.append(f"- {collab}")
        lines.append("")

    # Sectie 2: Overzichtstabel van casussen & geclusterde groepen
    lines.extend([
        "## 2. Gestructureerd overzicht van gedocumenteerde ALS-reversals en geassocieerde factoren",
        "",
        f"> **Let op (privacy & overlappende cohorten):** {report.privacy_and_overlap_note}",
        "",
        "| Type | Geval / Geclusterde groep | Aantal | Hoofdcategorie factor | Belangrijkste geassocieerde factoren |",
        "| --- | --- | :---: | --- | --- |",
    ])
    for entry in report.reversals_overview:
        type_label = ENTRY_TYPE_LABELS.get(entry.entry_type, entry.entry_type)
        count_cell = str(entry.documented_cases_count) if entry.documented_cases_count is not None else "n.v.t."
        factors_cell = "; ".join(entry.suspected_or_associated_factors[:3]).replace("|", "/")
        label_cell = entry.label.replace("|", "/")
        cat_cell = entry.primary_factor_category.replace("|", "/")
        lines.append(f"| {type_label} | {label_cell} | {count_cell} | {cat_cell} | {factors_cell} |")
    lines.append("")

    # Sectie 3: Detailbeschrijving per geval / geclusterde groep
    lines.extend(["## 3. Detailoverzicht per geval of geclusterde groep", ""])
    for idx, entry in enumerate(report.reversals_overview, start=1):
        type_label = ENTRY_TYPE_LABELS.get(entry.entry_type, entry.entry_type)
        count_txt = (
            str(entry.documented_cases_count)
            if entry.documented_cases_count is not None
            else "Niet afzonderlijk publiek gespecificeerd"
        )
        lines.extend([
            f"### {idx}. {entry.label}",
            "",
            f"- **Type:** {type_label}",
            f"- **Aantal gevallen:** {count_txt}",
            f"- **Meest prominente categorie / reden:** {entry.primary_factor_category}",
            f"- **Cohort-/casuscontext:** {entry.cohort_note}",
            f"- **Klinische onderbouwing:** {entry.clinical_validation_status}",
            "",
            f"{entry.summary}",
            "",
            "**Gevonden geassocieerde factoren:**",
        ])
        for factor in entry.suspected_or_associated_factors:
            lines.append(f"- {factor}")
        lines.append("")

        if entry.evidence_excerpts:
            lines.append("**Letterlijke bewijsfragmenten uit live geraadpleegde bronnen:**")
            for exc in entry.evidence_excerpts:
                lines.append(f"- *\"{exc}\"*")
            lines.append("")

        if entry.sources:
            lines.append("**Geverifieerde bronnen:**")
            for src in entry.sources:
                yr = f" ({src.year})" if src.year else ""
                ident = f" `{src.identifier}`" if src.identifier else ""
                lines.append(f"- [{src.title}]({src.url}){yr}{ident}")
            lines.append("")

    # Sectie 4: Geregistreerde ST.A.R.- en R.O.A.R.-trials op ClinicalTrials.gov
    if report.clinical_trials:
        lines.extend([
            "## 4. Geregistreerde ST.A.R.- en R.O.A.R.-studies (ClinicalTrials.gov)",
            "",
            "| NCT-ID | Status | Studietitel |",
            "| --- | --- | --- |",
        ])
        for trial in report.clinical_trials:
            title_safe = trial.title.replace("|", "/")
            lines.append(f"| [{trial.nct_id}]({trial.url}) | {trial.status} | {title_safe} |")
        lines.append("")

    # Sectie 5: Alle geraadpleegde bronnen
    lines.extend(["## 5. Volledige bronnenlijst (live opgehaald)", ""])
    for src in report.all_verified_sources:
        yr = f" ({src.year})" if src.year else ""
        ident = f" — `{src.identifier}`" if src.identifier else ""
        lines.append(f"- [{src.source_type}] [{src.title}]({src.url}){yr}{ident}")

    lines.extend(["", "---", "", f"*{report.disclaimer}*", ""])
    return "\n".join(lines)


def write_markdown_report(report: BedlackReversalsReport, path: Path) -> Path:
    """Schrijf het leesbare Markdown-rapport naar schijf."""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(format_markdown_report(report), encoding="utf-8")
    return path


def render_terminal_summary(
    report: BedlackReversalsReport,
    json_path: Path,
    md_path: Path,
    console: Console | None = None,
) -> None:
    """Toon een heldere, compacte Rich-samenvatting in de terminal."""
    out = console or Console()
    po = report.program_overview
    confirmed_label = (
        f"{po.confirmed_reversals_count} bevestigde ALS-reversals"
        if po.confirmed_reversals_count is not None
        else "live teller niet uitgelezen"
    )

    header = Text()
    header.append(f"{report.topic}\n", style="bold cyan")
    header.append(
        f"Actuele registratie (alsreversals.com): {confirmed_label}  |  "
        f"Live bronnen: {report.total_sources_collected}  |  "
        f"ClinicalTrials: {len(report.clinical_trials)}",
        style="dim",
    )
    out.print()
    out.print(Panel(header, title="[bold white]Bedlack ALS Reversals Agent[/bold white]", border_style="cyan"))

    # Stappen-trace
    trace = Table(
        title="Uitgevoerde stappen",
        box=box.SIMPLE_HEAVY,
        header_style="bold magenta",
        expand=True,
    )
    trace.add_column("Stap", style="bold", ratio=2)
    trace.add_column("Tool", style="cyan", ratio=2)
    trace.add_column("Detail", ratio=4, overflow="fold")
    trace.add_column("Items", justify="right", no_wrap=True)
    trace.add_column("Tijd", justify="right", no_wrap=True)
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

    # Overzichtstabel casussen & geclusterde groepen
    table = Table(
        title="Overzicht gevonden ALS-reversals & geassocieerde factoren (zonder verzonnen data)",
        box=box.ROUNDED,
        header_style="bold green",
        expand=True,
    )
    table.add_column("Type", style="cyan", ratio=2)
    table.add_column("Geval / Geclusterde groep", style="bold white", ratio=4)
    table.add_column("Aantal", justify="center", no_wrap=True)
    table.add_column("Vermoedelijke / geassocieerde factor", style="yellow", ratio=3)

    for entry in report.reversals_overview:
        tlabel = ENTRY_TYPE_LABELS.get(entry.entry_type, entry.entry_type)
        cnt = str(entry.documented_cases_count) if entry.documented_cases_count is not None else "n.v.t."
        table.add_row(
            escape(tlabel),
            escape(entry.label),
            cnt,
            escape(entry.primary_factor_category),
        )
    out.print(table)
    out.print()

    # Uitvoerpaden
    out.print(
        Panel(
            f"[bold green]JSON (voor andere agents):[/bold green] {escape(str(json_path))}\n"
            f"[bold green]Markdown (om te lezen):[/bold green]   {escape(str(md_path))}",
            title="[bold white]Opgeslagen uitvoerbestanden[/bold white]",
            border_style="green",
        )
    )
    out.print()
