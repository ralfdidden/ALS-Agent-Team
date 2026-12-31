"""Generates a self-contained, clean, interactive HTML5 web page from the JSON reports."""

from __future__ import annotations

import html
import re
from datetime import datetime, timezone

from .config import PresentationConfig
from .models import (
    ALSReversalsDirectoryData,
    CauseItem,
    CausesReportData,
    ClinicalTrialItem,
    CorrelationRankEntry,
    CorrelationReportData,
    DataGapNotice,
    PracticalSuggestionsData,
    PromisingTreatmentsReportData,
    TreatmentEntryItem,
)

ENTRY_TYPE_LABELS: dict[str, str] = {
    "individual_case": "Individual case",
    "clustered_cohort": "Clustered cohort",
    "non_public_dossier": "Non-public dossier",
}

CORRELATION_TIER_INFO: dict[str, tuple[str, str, str]] = {
    # certainty_tier -> (filter_group, badge_class, label)
    "moderate_to_strong": ("supported", "badge-teal", "Moderate to strong"),
    "moderate": ("supported", "badge-blue", "Moderate"),
    "hypothetical": ("hypothetical", "badge-violet", "Hypothetical"),
    "weak": ("weak", "badge-neutral", "Weak (N=1)"),
    "unknown": ("unknown_refuted", "badge-amber", "Unknown / Privacy"),
    "refuted": ("unknown_refuted", "badge-rose", "Refuted (negative)"),
}


def _e(text: str | int | float | None) -> str:
    """Safe HTML escaping for all dynamic fields."""
    if text is None:
        return ""
    return html.escape(str(text), quote=True)


def _format_roar_item(raw: str) -> str:
    """Convert a R.O.A.R. entry such as 'LABEL (https://...)' into a clickable HTML link."""
    match = re.match(r"^(.+?)\s*\((https?://[^)]+)\)\s*$", raw.strip())
    if match:
        label, url = match.group(1).strip(), match.group(2).strip()
        return (
            f'<a class="chip-link" href="{_e(url)}" target="_blank" rel="noopener noreferrer">'
            f"{_e(label)} ↗</a>"
        )
    return f'<span class="chip">{_e(raw)}</span>'


def _trial_status_class(status: str) -> str:
    upper = status.upper()
    if "COMPLETED" in upper:
        return "status-completed"
    if "RECRUITING" in upper and "NOT" not in upper:
        return "status-active"
    return "status-pending"


def _render_causes_section(causes_data: CausesReportData | None) -> str:
    if causes_data is None:
        return """
        <section id="causes" class="domain-section domain-causes" data-section="causes">
          <div class="section-banner causes-banner">
            <span class="section-kicker">ALS Causes · Probable Causes &amp; Risk Factors</span>
            <h2>Suspected Causes and Risk Factors of ALS</h2>
          </div>
          <div class="callout callout-warn">
            <strong>Source file unavailable:</strong> The output file from the ALS Causes agent could not be loaded.
            First run <code>.venv/bin/python central/agents/als_causes/main.py</code>
            (or on Windows: <code>.venv\\Scripts\\python.exe central\\agents\\als_causes\\main.py</code>).
          </div>
        </section>
        """

    causes = causes_data.top_causes
    max_score = max((c.evidence_score for c in causes), default=1.0) or 1.0
    strengths = list(dict.fromkeys(c.evidence_strength for c in causes if c.evidence_strength))

    filter_buttons = [
        '<button type="button" class="filter-pill active" data-cause-filter="all">All causes '
        f'({len(causes)})</button>'
    ]
    for strength in strengths:
        count = sum(1 for c in causes if c.evidence_strength == strength)
        filter_buttons.append(
            f'<button type="button" class="filter-pill" data-cause-filter="{_e(strength.lower())}">'
            f"{_e(strength)} ({count})</button>"
        )

    table_rows: list[str] = []
    cards_html: list[str] = []
    for cause in causes:
        bar_pct = max(8, min(100, round((cause.evidence_score / max_score) * 100)))
        search_blob = " ".join(
            [
                cause.name,
                cause.category,
                cause.evidence_strength,
                cause.summary,
                cause.mechanism,
                *cause.key_factors,
            ]
        ).lower()

        table_rows.append(
            f"""
            <tr data-cause-item data-strength="{_e(cause.evidence_strength.lower())}" data-search="{_e(search_blob)}">
              <td class="col-rank"><span class="rank-badge">#{cause.rank}</span></td>
              <td class="col-title"><a href="#cause-{cause.rank}">{_e(cause.name)}</a></td>
              <td><span class="badge badge-teal">{_e(cause.category)}</span></td>
              <td><span class="badge badge-neutral">{_e(cause.evidence_strength)}</span></td>
              <td class="col-score">
                <div class="score-wrap">
                  <span class="score-num">{cause.evidence_score:.1f}</span>
                  <div class="score-bar"><div class="score-fill" style="width:{bar_pct}%"></div></div>
                </div>
              </td>
              <td class="col-counts">{cause.web_mentions} web / {cause.scientific_mentions} lit.</td>
            </tr>
            """
        )

        cards_html.append(_render_cause_card(cause, search_blob))

    return f"""
    <section id="causes" class="domain-section domain-causes" data-section="causes">
      <div class="section-banner causes-banner">
        <div>
          <span class="section-kicker">ALS Causes · Probable Causes &amp; Risk Factors</span>
          <h2>{_e(causes_data.topic)}</h2>
          <p class="section-meta">
            Report generated: <strong>{_e(causes_data.generated_at)}</strong> ·
            Web sources: <strong>{causes_data.total_web_sources}</strong> ·
            Scientific articles: <strong>{causes_data.total_scientific_sources}</strong> ·
            Web pages fetched: <strong>{causes_data.pages_fetched}</strong>
          </p>
        </div>
      </div>

      <div class="toolbar">
        <div class="filter-group" role="group" aria-label="Filter causes by evidence strength">
          {''.join(filter_buttons)}
        </div>
        <div class="search-box">
          <input type="search" id="cause-search" placeholder="Search by cause, gene, or mechanism..." aria-label="Search causes" />
        </div>
      </div>

      <div class="table-wrap">
        <table class="data-table">
          <thead>
            <tr>
              <th>Rank</th>
              <th>Suspected Cause</th>
              <th>Category</th>
              <th>Evidence Strength</th>
              <th>Evidence Score</th>
              <th>Sources</th>
            </tr>
          </thead>
          <tbody>
            {''.join(table_rows) if table_rows else '<tr><td colspan="6" class="empty-cell">No causes present in the source file.</td></tr>'}
          </tbody>
        </table>
      </div>

      <div class="cards-grid" id="causes-cards">
        {''.join(cards_html)}
      </div>
      <p class="empty-filter-msg" id="causes-empty" hidden>No causes match the active filter.</p>
    </section>
    """


def _render_cause_card(cause: CauseItem, search_blob: str) -> str:
    factors_html = (
        "".join(f'<span class="chip chip-teal">{_e(f)}</span>' for f in cause.key_factors)
        if cause.key_factors
        else '<span class="muted">No specific key factors listed in the source file.</span>'
    )

    if cause.evidence_excerpts:
        excerpts_html = (
            '<div class="card-block"><h4>Supporting Excerpts from Consulted Sources</h4>'
            + "".join(f'<blockquote class="excerpt">“{_e(ex)}”</blockquote>' for ex in cause.evidence_excerpts)
            + "</div>"
        )
    else:
        excerpts_html = (
            '<div class="card-block"><h4>Supporting Excerpts</h4>'
            '<p class="muted">No verbatim supporting excerpts recorded in the source file.</p></div>'
        )

    if cause.sources:
        source_items = []
        for src in cause.sources:
            yr = f" ({src.year})" if src.year else ""
            stype = "Literature" if src.source_type == "scientific" else "Web"
            source_items.append(
                f'<li><span class="src-tag">{_e(stype)}</span> '
                f'<a href="{_e(src.url)}" target="_blank" rel="noopener noreferrer">{_e(src.title)}</a>'
                f'<span class="muted">{_e(yr)} · {_e(src.domain)}</span></li>'
            )
        sources_html = f'<ul class="source-list">{"".join(source_items)}</ul>'
    else:
        sources_html = '<p class="muted">No specific source links present in the source file.</p>'

    return f"""
    <article id="cause-{cause.rank}" class="detail-card card-cause" data-cause-item
             data-strength="{_e(cause.evidence_strength.lower())}" data-search="{_e(search_blob)}">
      <header class="card-header">
        <div class="card-title-row">
          <span class="rank-badge">#{cause.rank}</span>
          <h3>{_e(cause.name)}</h3>
        </div>
        <div class="badge-row">
          <span class="badge badge-teal">{_e(cause.category)}</span>
          <span class="badge badge-neutral">{_e(cause.evidence_strength)}</span>
          <span class="badge badge-outline">Score {cause.evidence_score:.1f}</span>
          <span class="badge badge-outline">{cause.web_mentions} web · {cause.scientific_mentions} lit.</span>
        </div>
      </header>

      <div class="card-body">
        <div class="two-col">
          <div class="card-block">
            <h4>Summary</h4>
            <p>{_e(cause.summary) or '<span class="muted">Not provided in the source file.</span>'}</p>
          </div>
          <div class="card-block">
            <h4>Biological Mechanism</h4>
            <p>{_e(cause.mechanism) or '<span class="muted">Not provided in the source file.</span>'}</p>
          </div>
        </div>

        <div class="card-block">
          <h4>Key Factors Identified</h4>
          <div class="chip-list">{factors_html}</div>
        </div>

        {excerpts_html}

        <div class="card-block">
          <h4>Verified Sources</h4>
          {sources_html}
        </div>
      </div>
    </article>
    """


def _render_healingals_reversals_section(reversals_data: ALSReversalsDirectoryData | None) -> str:
    if reversals_data is None:
        return """
        <section id="reversals" class="domain-section domain-healingals" data-section="reversals">
          <div class="section-banner healingals-banner">
            <span class="section-kicker">ALS Reversals · HealingALS Individual Directory</span>
            <h2>Documented Individual ALS Reversals (HealingALS.org)</h2>
          </div>
          <div class="callout callout-warn">
            <strong>Source file unavailable:</strong> The output file from the ALS Reversals agent could not be loaded.
            First run <code>.venv/bin/python central/agents/als_reversals/main.py</code>.
          </div>
        </section>
        """

    stats = reversals_data.summary_stats
    bedlack = reversals_data.bedlack_reference
    individuals = reversals_data.individuals

    bedlack_badge = (
        f'<strong>{bedlack.confirmed_reversals_count}</strong> medically confirmed reversals'
        if bedlack.confirmed_reversals_count is not None
        else "<strong>Live count unavailable</strong>"
    )
    bedlack_callout = f"""
    <div class="callout callout-emerald">
      <strong>Primary directory &amp; Dr. Richard Bedlack cross-reference:</strong>
      The individual table below is sourced directly from
      <a href="{_e(reversals_data.primary_source_url)}" target="_blank" rel="noopener noreferrer">healingals.org/als-reversals/ ↗</a>
      (<strong>{stats.total_individuals}</strong> individuals: <strong>{stats.approach_known_count}</strong> with documented recovery approach,
      <strong>{stats.approach_unknown_count}</strong> unknown / not found online).
      As a supplementary registry reference, Dr. Richard Bedlack's Duke ST.A.R. program
      (<a href="{_e(bedlack.registry_url)}" target="_blank" rel="noopener noreferrer">alsreversals.com ↗</a>)
      currently tracks {bedlack_badge} under HIPAA privacy protections. Do not sum these two counts (individuals may overlap).
    </div>
    """

    themes_strip = ""
    if stats.theme_counts:
        theme_chips = "".join(
            f'<span class="chip chip-emerald">{_e(theme)} ({cnt})</span>'
            for theme, cnt in stats.theme_counts.items()
        )
        themes_strip = f"""
        <div class="program-strip">
          <span class="strip-label">Most frequently reported recovery approach themes (HealingALS):</span>
          <div class="chip-list">{theme_chips}</div>
        </div>
        """

    cat_buttons = [
        f'<button type="button" class="filter-pill active" data-healingals-filter="all">All ({len(individuals)})</button>',
        f'<button type="button" class="filter-pill" data-healingals-filter="known">Approach Known ({stats.approach_known_count})</button>',
        f'<button type="button" class="filter-pill" data-healingals-filter="unknown">Unknown Approach ({stats.approach_unknown_count})</button>',
    ]
    for cat_name, cat_count in stats.by_category.items():
        cat_slug = re.sub(r"[^a-z0-9]+", "_", cat_name.lower()).strip("_")
        cat_buttons.append(
            f'<button type="button" class="filter-pill" data-healingals-filter="cat_{_e(cat_slug)}">'
            f"{_e(cat_name)} ({cat_count})</button>"
        )

    rows_html: list[str] = []
    for idx, person in enumerate(individuals, start=1):
        cat_slug = re.sub(r"[^a-z0-9]+", "_", person.category.lower()).strip("_")
        known_flag = "known" if person.approach_known else "unknown"
        row_cls = "" if person.approach_known else "row-unspecified"

        bedlack_tag = (
            f' <span class="badge badge-blue">{_e(person.bedlack_case_number)}</span>'
            if person.bedlack_case_number
            else ""
        )
        if person.approach_known:
            approach_cell = f"{_e(person.recovery_approach)}"
            if person.source_origin == "Public web search":
                approach_cell += ' <span class="badge badge-outline">via web search</span>'
            elif person.source_origin == "ALS Winners":
                approach_cell += ' <span class="badge badge-outline">via ALS Winners</span>'
            elif person.source_origin == "HealingALS + ALS Winners":
                approach_cell += ' <span class="badge badge-outline">HealingALS + ALS Winners</span>'
        else:
            approach_cell = f'<span class="badge badge-amber">{_e(person.recovery_approach)}</span>'

        if person.approach_themes:
            themes_cell = "".join(
                f'<span class="chip chip-small">{_e(t)}</span>' for t in person.approach_themes
            )
        else:
            themes_cell = '<span class="muted">Unknown</span>'

        primary_link_label = (
            "ALS Winners ↗" if "alswinners.com" in (person.source_url or "").lower() else "HealingALS page ↗"
        )
        source_links = [
            f'<a class="chip-link" href="{_e(person.source_url)}" target="_blank" rel="noopener noreferrer">{primary_link_label}</a>'
        ]
        for extra_src in person.additional_sources[:2]:
            source_links.append(
                f'<a href="{_e(extra_src.url)}" target="_blank" rel="noopener noreferrer">{_e(extra_src.domain or "Web")} ↗</a>'
            )

        name_html = (
            f'<a href="{_e(person.source_url)}" target="_blank" rel="noopener noreferrer"><strong>{_e(person.name)}</strong> ↗</a>'
            if person.source_url
            else f"<strong>{_e(person.name)}</strong>"
        )

        search_blob = " ".join(
            [
                person.name,
                person.category,
                person.diagnosis_info,
                person.recovery_approach,
                *person.approach_themes,
                person.bedlack_case_number or "",
            ]
        ).lower()

        rows_html.append(
            f"""
            <tr data-healingals-item data-cat="cat_{_e(cat_slug)}" data-known="{known_flag}" data-search="{_e(search_blob)}" class="{row_cls}">
              <td class="col-center">{idx}</td>
              <td class="col-title">{name_html}{bedlack_tag}</td>
              <td><span class="badge badge-emerald">{_e(person.category)}</span></td>
              <td class="col-counts">{_e(person.diagnosis_info)}</td>
              <td class="col-approach">{approach_cell}</td>
              <td class="col-themes"><div class="chip-list">{themes_cell}</div></td>
              <td class="col-counts">{'<br/>'.join(source_links)}</td>
            </tr>
            """
        )

    return f"""
    <section id="reversals" class="domain-section domain-healingals" data-section="reversals">
      <div class="section-banner healingals-banner">
        <div>
          <span class="section-kicker">ALS Reversals · HealingALS.org Individual Directory</span>
          <h2>{_e(reversals_data.topic)}</h2>
          <p class="section-meta">
            Report generated: <strong>{_e(reversals_data.generated_at)}</strong> ·
            Total individuals: <strong>{stats.total_individuals}</strong> ·
            Documented approach: <strong>{stats.approach_known_count}</strong> ·
            Unknown: <strong>{stats.approach_unknown_count}</strong>
          </p>
        </div>
      </div>

      {bedlack_callout}
      {themes_strip}

      <div class="toolbar">
        <div class="filter-group" role="group" aria-label="Filter HealingALS reversals">
          {''.join(cat_buttons)}
        </div>
        <div class="search-box">
          <input type="search" id="healingals-search" placeholder="Search by name, diet, detox, amalgam, Lyme, mindset..." aria-label="Search ALS reversals" />
        </div>
      </div>

      <div class="table-wrap">
        <table class="data-table">
          <thead>
            <tr>
              <th>#</th>
              <th>Name</th>
              <th>Category</th>
              <th>Diagnosis</th>
              <th>Documented Approach for Recovery</th>
              <th>Themes</th>
              <th>Source</th>
            </tr>
          </thead>
          <tbody>
            {''.join(rows_html) if rows_html else '<tr><td colspan="7" class="empty-cell">No individuals loaded.</td></tr>'}
          </tbody>
        </table>
      </div>
      <p class="empty-filter-msg" id="healingals-empty" hidden>No individuals match the active filter.</p>
    </section>
    """


def _render_treatments_section(treatments_data: PromisingTreatmentsReportData | None) -> str:
    if treatments_data is None:
        return """
        <section id="treatments" class="domain-section domain-reversals" data-section="treatments">
          <div class="section-banner reversals-banner">
            <span class="section-kicker">Promising Treatments · Dr. Bedlack / ST.A.R. / R.O.A.R. / ALSUntangled</span>
            <h2>Promising Treatments, Supplements &amp; Clinical Studies</h2>
          </div>
          <div class="callout callout-warn">
            <strong>Source file unavailable:</strong> The output file from the Promising Treatments agent could not be loaded.
            First run <code>.venv/bin/python central/agents/promising_treatments/main.py</code>.
          </div>
        </section>
        """

    entries = treatments_data.treatments_overview
    po = treatments_data.program_overview

    count_indiv = sum(1 for e in entries if e.entry_type == "individual_case")
    count_cohort = sum(1 for e in entries if e.entry_type == "clustered_cohort")
    count_nonpub = sum(1 for e in entries if e.entry_type == "non_public_dossier")

    confirmed_badge = (
        f'<strong>{po.confirmed_reversals_count}</strong> confirmed ALS reversals'
        + (
            f' (<a href="{_e(po.confirmed_count_source_url)}" target="_blank" rel="noopener noreferrer">alsreversals.com ↗</a>)'
            if po.confirmed_count_source_url
            else ""
        )
        if po.confirmed_reversals_count is not None
        else "<strong>Unavailable in source file</strong>"
    )

    roar_block = ""
    if po.roar_trials_listed:
        roar_chips = "".join(_format_roar_item(item) for item in po.roar_trials_listed)
        roar_block = f"""
        <div class="program-strip">
          <span class="strip-label">Listed R.O.A.R. trials (alsreversals.com):</span>
          <div class="chip-list">{roar_chips}</div>
        </div>
        """

    privacy_banner = ""
    if treatments_data.privacy_and_overlap_note:
        privacy_banner = f"""
        <div class="callout callout-info">
          <strong>Privacy &amp; overlapping cohorts:</strong> {_e(treatments_data.privacy_and_overlap_note)}
        </div>
        """

    table_rows: list[str] = []
    cards_html: list[str] = []
    for idx, entry in enumerate(entries, start=1):
        is_unspecified = (
            entry.entry_type == "non_public_dossier"
            or "not publicly specified" in entry.primary_factor_category.lower()
        )
        type_label = ENTRY_TYPE_LABELS.get(entry.entry_type, entry.entry_type)
        count_cell = (
            str(entry.documented_cases_count)
            if entry.documented_cases_count is not None
            else '<span class="muted">Not specified</span>'
        )
        factor_badge_cls = "badge-amber" if is_unspecified else "badge-blue"
        type_badge_cls = "badge-amber-outline" if is_unspecified else "badge-outline"

        search_blob = " ".join(
            [
                entry.label,
                type_label,
                entry.primary_factor_category,
                entry.cohort_note,
                entry.clinical_validation_status,
                entry.summary,
                *entry.suspected_or_associated_factors,
            ]
        ).lower()

        top_factors_preview = "; ".join(entry.suspected_or_associated_factors[:3])
        if len(entry.suspected_or_associated_factors) > 3:
            top_factors_preview += f" (+{len(entry.suspected_or_associated_factors) - 3})"

        table_rows.append(
            f"""
            <tr data-reversal-item data-entry-type="{_e(entry.entry_type)}" data-search="{_e(search_blob)}"
                class="{'row-unspecified' if is_unspecified else ''}">
              <td><span class="badge {type_badge_cls}">{_e(type_label)}</span></td>
              <td class="col-title"><a href="#reversal-{idx}">{_e(entry.label)}</a></td>
              <td class="col-center">{count_cell}</td>
              <td><span class="badge {factor_badge_cls}">{_e(entry.primary_factor_category)}</span></td>
              <td class="col-factors">{_e(top_factors_preview) or '<span class="muted">Not publicly specified</span>'}</td>
            </tr>
            """
        )

        cards_html.append(_render_reversal_card(idx, entry, type_label, is_unspecified, search_blob))

    return f"""
    <section id="treatments" class="domain-section domain-reversals" data-section="treatments">
      <div class="section-banner reversals-banner">
        <div>
          <span class="section-kicker">Promising Treatments · Dr. Bedlack / ST.A.R. / R.O.A.R. / ALSUntangled</span>
          <h2>{_e(treatments_data.topic)}</h2>
          <p class="section-meta">
            Report generated: <strong>{_e(treatments_data.generated_at)}</strong> ·
            Official registry: {confirmed_badge} ·
            Sources consulted: <strong>{treatments_data.total_sources_collected}</strong>
          </p>
        </div>
      </div>

      {privacy_banner}
      {roar_block}

      <div class="toolbar">
        <div class="filter-group" role="group" aria-label="Filter reversals by entry type">
          <button type="button" class="filter-pill active" data-reversal-filter="all">All entries ({len(entries)})</button>
          <button type="button" class="filter-pill" data-reversal-filter="individual_case">Individual cases ({count_indiv})</button>
          <button type="button" class="filter-pill" data-reversal-filter="clustered_cohort">Clustered cohorts ({count_cohort})</button>
          <button type="button" class="filter-pill" data-reversal-filter="non_public_dossier">Non-public / unknown ({count_nonpub})</button>
        </div>
        <div class="search-box">
          <input type="search" id="reversal-search" placeholder="Search by supplement, gene, cohort, or case..." aria-label="Search ALS reversals" />
        </div>
      </div>

      <div class="table-wrap">
        <table class="data-table">
          <thead>
            <tr>
              <th>Type</th>
              <th>Case / Clustered Group</th>
              <th>Count</th>
              <th>Primary Factor / Reason</th>
              <th>Key Associated Factors</th>
            </tr>
          </thead>
          <tbody>
            {''.join(table_rows) if table_rows else '<tr><td colspan="5" class="empty-cell">No reversals present in the source file.</td></tr>'}
          </tbody>
        </table>
      </div>

      <div class="cards-grid" id="reversals-cards">
        {''.join(cards_html)}
      </div>
      <p class="empty-filter-msg" id="reversals-empty" hidden>No reversals match the active filter.</p>
    </section>
    """


def _render_reversal_card(
    idx: int,
    entry: TreatmentEntryItem,
    type_label: str,
    is_unspecified: bool,
    search_blob: str,
) -> str:
    card_cls = "card-unspecified" if is_unspecified else "card-reversal"
    factor_badge_cls = "badge-amber" if is_unspecified else "badge-blue"
    chip_cls = "chip-amber" if is_unspecified else "chip-blue"

    count_text = (
        f"{entry.documented_cases_count} case{'s' if entry.documented_cases_count != 1 else ''}"
        if entry.documented_cases_count is not None
        else "Count not separately specified publicly"
    )

    factors_html = (
        "".join(f'<span class="chip {chip_cls}">{_e(f)}</span>' for f in entry.suspected_or_associated_factors)
        if entry.suspected_or_associated_factors
        else '<span class="chip chip-amber">Not publicly specified</span>'
    )

    if entry.evidence_excerpts:
        excerpts_html = (
            '<div class="card-block"><h4>Verbatim Supporting Excerpts from Sources</h4>'
            + "".join(f'<blockquote class="excerpt">“{_e(ex)}”</blockquote>' for ex in entry.evidence_excerpts)
            + "</div>"
        )
    else:
        excerpts_html = (
            '<div class="card-block"><h4>Supporting Excerpts</h4>'
            '<p class="muted">No verbatim excerpt present in the source file.</p></div>'
        )

    if entry.sources:
        src_items = []
        for src in entry.sources:
            yr = f" ({src.year})" if src.year else ""
            ident = f' <code class="id-code">{_e(src.identifier)}</code>' if src.identifier else ""
            src_items.append(
                f'<li><span class="src-tag">{_e(src.source_type or "source")}</span> '
                f'<a href="{_e(src.url)}" target="_blank" rel="noopener noreferrer">{_e(src.title)}</a>'
                f'<span class="muted">{_e(yr)}</span>{ident}</li>'
            )
        sources_html = f'<ul class="source-list">{"".join(src_items)}</ul>'
    else:
        sources_html = '<p class="muted">No specific source links present in the source file.</p>'

    return f"""
    <article id="reversal-{idx}" class="detail-card {card_cls}" data-reversal-item
             data-entry-type="{_e(entry.entry_type)}" data-search="{_e(search_blob)}">
      <header class="card-header">
        <div class="card-title-row">
          <h3>{_e(entry.label)}</h3>
        </div>
        <div class="badge-row">
          <span class="badge {factor_badge_cls}">{_e(entry.primary_factor_category)}</span>
          <span class="badge badge-neutral">{_e(type_label)}</span>
          <span class="badge badge-outline">{_e(count_text)}</span>
        </div>
      </header>

      <div class="card-body">
        <div class="card-block">
          <h4>Summary</h4>
          <p>{_e(entry.summary) or '<span class="muted">Not provided in the source file.</span>'}</p>
        </div>

        <div class="two-col">
          <div class="card-block">
            <h4>Cohort / Case Context</h4>
            <p>{_e(entry.cohort_note) or '<span class="muted">Not specified in the source file.</span>'}</p>
          </div>
          <div class="card-block">
            <h4>Clinical Validation Status</h4>
            <p>{_e(entry.clinical_validation_status) or '<span class="muted">Not specified in the source file.</span>'}</p>
          </div>
        </div>

        <div class="card-block">
          <h4>Suspected / Associated Factors</h4>
          <div class="chip-list">{factors_html}</div>
        </div>

        {excerpts_html}

        <div class="card-block">
          <h4>Verified Sources</h4>
          {sources_html}
        </div>
      </div>
    </article>
    """


def _render_correlations_section(correlations_data: CorrelationReportData | None) -> str:
    if correlations_data is None:
        return """
        <section id="correlations" class="domain-section domain-correlations" data-section="correlations">
          <div class="section-banner correlations-banner">
            <span class="section-kicker">Correlation Analysis · Causes ↔ Recovery</span>
            <h2>Top-10 Correlations for Recovery (Reversal)</h2>
          </div>
          <div class="callout callout-warn">
            <strong>Source file unavailable:</strong> The output file from the Correlation Analysis agent could not be loaded.
            First run <code>.venv/bin/python central/agents/correlation_analysis/main.py</code>
            (or on Windows: <code>.venv\\Scripts\\python.exe central\\agents\\correlation_analysis\\main.py</code>).
          </div>
        </section>
        """

    items = correlations_data.top_correlations
    max_score = max((item.plausibility_score for item in items), default=100.0) or 100.0

    count_supported = sum(
        1 for i in items if CORRELATION_TIER_INFO.get(i.certainty_tier, ("", "", ""))[0] == "supported"
    )
    count_hypo = sum(
        1 for i in items if CORRELATION_TIER_INFO.get(i.certainty_tier, ("", "", ""))[0] == "hypothetical"
    )
    count_weak = sum(
        1 for i in items if CORRELATION_TIER_INFO.get(i.certainty_tier, ("", "", ""))[0] == "weak"
    )
    count_unk_ref = sum(
        1 for i in items if CORRELATION_TIER_INFO.get(i.certainty_tier, ("", "", ""))[0] == "unknown_refuted"
    )

    table_rows: list[str] = []
    cards_html: list[str] = []
    for item in items:
        tier_group, badge_cls, tier_label = CORRELATION_TIER_INFO.get(
            item.certainty_tier,
            ("hypothetical", "badge-neutral", item.certainty_tier),
        )
        bar_pct = max(6, min(100, round((item.plausibility_score / max_score) * 100)))
        search_blob = " ".join(
            [
                item.cause_or_factor,
                item.category,
                item.intended_effect_on_reversal,
                item.linked_cause,
                item.linked_reversal,
                item.linked_treatment,
                item.substantiation,
                item.evidence_certainty_level,
                *item.missing_or_hypothetical_notes,
            ]
        ).lower()

        row_cls = ""
        if item.certainty_tier == "unknown":
            row_cls = "row-unspecified"
        elif item.certainty_tier == "refuted":
            row_cls = "row-refuted"

        table_rows.append(
            f"""
            <tr data-correlation-item data-tier-group="{_e(tier_group)}" data-search="{_e(search_blob)}" class="{row_cls}">
              <td class="col-rank"><span class="rank-badge rank-badge-violet">#{item.rank}</span></td>
              <td class="col-title"><a href="#correlation-{item.rank}">{_e(item.cause_or_factor)}</a></td>
              <td class="col-factors">{_e(item.intended_effect_on_reversal)}</td>
              <td><span class="badge {badge_cls}">{_e(tier_label)}</span></td>
              <td class="col-score">
                <div class="score-wrap">
                  <span class="score-num">{item.plausibility_score:.1f}</span>
                  <div class="score-bar"><div class="score-fill score-fill-violet" style="width:{bar_pct}%"></div></div>
                </div>
              </td>
            </tr>
            """
        )
        cards_html.append(_render_correlation_card(item, tier_group, badge_cls, tier_label, search_blob))

    method_block = (
        f'<div class="callout callout-violet"><strong>Methodology &amp; ranking:</strong> {_e(correlations_data.methodology)}</div>'
        if correlations_data.methodology
        else ""
    )

    return f"""
    <section id="correlations" class="domain-section domain-correlations" data-section="correlations">
      <div class="section-banner correlations-banner">
        <div>
          <span class="section-kicker">Correlation Analysis · 3-Source Synthesis</span>
          <h2>Top-{len(items)} Correlations Across ALS Causes, ALS Reversals &amp; Promising Treatments</h2>
          <p class="section-meta">
            Report generated: <strong>{_e(correlations_data.generated_at)}</strong> ·
            Ranked by plausibility (1 to {len(items)}) ·
            Sources: <strong>als_causes.json</strong>, <strong>als_reversals.json</strong> &amp; <strong>promising_treatments.json</strong>
          </p>
        </div>
      </div>

      {method_block}

      <div class="toolbar">
        <div class="filter-group" role="group" aria-label="Filter correlations by certainty level">
          <button type="button" class="filter-pill active" data-correlation-filter="all">All ({len(items)})</button>
          <button type="button" class="filter-pill" data-correlation-filter="supported">Moderate / Strong ({count_supported})</button>
          <button type="button" class="filter-pill" data-correlation-filter="hypothetical">Hypothetical ({count_hypo})</button>
          <button type="button" class="filter-pill" data-correlation-filter="weak">Weak (N=1) ({count_weak})</button>
          <button type="button" class="filter-pill" data-correlation-filter="unknown_refuted">Unknown / Refuted ({count_unk_ref})</button>
        </div>
        <div class="search-box">
          <input type="search" id="correlation-search" placeholder="Search by factor, gene, supplement, or study..." aria-label="Search correlations" />
        </div>
      </div>

      <div class="table-wrap">
        <table class="data-table">
          <thead>
            <tr>
              <th>Rank</th>
              <th>Cause / Factor</th>
              <th>Intended Effect on Recovery</th>
              <th>Certainty Tier</th>
              <th>Plausibility</th>
            </tr>
          </thead>
          <tbody>
            {''.join(table_rows) if table_rows else '<tr><td colspan="5" class="empty-cell">No correlations present in the source file.</td></tr>'}
          </tbody>
        </table>
      </div>

      <div class="cards-grid" id="correlations-cards">
        {''.join(cards_html)}
      </div>
      <p class="empty-filter-msg" id="correlations-empty" hidden>No correlations match the active filter.</p>
    </section>
    """


def _render_correlation_card(
    item: CorrelationRankEntry,
    tier_group: str,
    badge_cls: str,
    tier_label: str,
    search_blob: str,
) -> str:
    card_cls = "card-correlation"
    if item.certainty_tier == "unknown":
        card_cls = "card-correlation card-unspecified"
    elif item.certainty_tier == "refuted":
        card_cls = "card-correlation card-refuted"

    notes_html = (
        '<ul class="gap-list">'
        + "".join(f"<li>{_e(note)}</li>" for note in item.missing_or_hypothetical_notes)
        + "</ul>"
        if item.missing_or_hypothetical_notes
        else '<p class="muted">No additional limitations listed in the correlation report.</p>'
    )

    if item.sources:
        src_items = []
        for src in item.sources:
            if src.origin_agent == "als_causes":
                origin_label, origin_cls = "ALS Causes", "src-tag-teal"
            elif src.origin_agent == "als_reversals":
                origin_label, origin_cls = "ALS Reversals (HealingALS)", "src-tag-emerald"
            else:
                origin_label, origin_cls = "Promising Treatments (Bedlack)", "src-tag-blue"
            yr = f" ({src.year})" if src.year else ""
            ident = f' <code class="id-code">{_e(src.identifier)}</code>' if src.identifier else ""
            src_items.append(
                f'<li><span class="src-tag {origin_cls}">{_e(origin_label)}</span> '
                f'<a href="{_e(src.url)}" target="_blank" rel="noopener noreferrer">{_e(src.title)}</a>'
                f'<span class="muted">{_e(yr)}</span>{ident}</li>'
            )
        sources_html = f'<ul class="source-list">{"".join(src_items)}</ul>'
    else:
        sources_html = '<p class="muted">No specific source links attached in the correlation report.</p>'

    return f"""
    <article id="correlation-{item.rank}" class="detail-card {card_cls}" data-correlation-item
             data-tier-group="{_e(tier_group)}" data-search="{_e(search_blob)}">
      <header class="card-header">
        <div class="card-title-row">
          <span class="rank-badge rank-badge-violet">#{item.rank}</span>
          <h3>{_e(item.cause_or_factor)}</h3>
        </div>
        <div class="badge-row">
          <span class="badge {badge_cls}">{_e(tier_label)}</span>
          <span class="badge badge-violet">{_e(item.category)}</span>
          <span class="badge badge-outline">Plausibility {item.plausibility_score:.1f} / 100</span>
        </div>
      </header>

      <div class="card-body">
        <div class="three-col">
          <div class="card-block">
            <h4>1. Linked ALS Cause</h4>
            <p>{_e(item.linked_cause) or '<span class="muted">Not linked.</span>'}</p>
          </div>
          <div class="card-block">
            <h4>2. Linked ALS Reversals (HealingALS)</h4>
            <p>{_e(item.linked_reversal) or '<span class="muted">Not linked.</span>'}</p>
          </div>
          <div class="card-block">
            <h4>3. Linked Promising Treatments (Bedlack)</h4>
            <p>{_e(item.linked_treatment) or '<span class="muted">Not linked.</span>'}</p>
          </div>
        </div>

        <div class="card-block">
          <h4>Intended Effect on Recovery (Reversal)</h4>
          <p>{_e(item.intended_effect_on_reversal)}</p>
        </div>

        <div class="card-block">
          <h4>3-Source Substantiation</h4>
          <p>{_e(item.substantiation)}</p>
        </div>

        <div class="card-block gap-box">
          <h4>Evidence Level &amp; Missing / Hypothetical Data ({_e(item.evidence_certainty_level)})</h4>
          {notes_html}
        </div>

        <div class="card-block">
          <h4>Verified Sources</h4>
          {sources_html}
        </div>
      </div>
    </article>
    """


def _render_trials_section(trials: list[ClinicalTrialItem]) -> str:
    if not trials:
        return ""
    rows = []
    for trial in trials:
        cls = _trial_status_class(trial.status)
        nct_link = (
            f'<a href="{_e(trial.url)}" target="_blank" rel="noopener noreferrer">{_e(trial.nct_id)} ↗</a>'
            if trial.url
            else _e(trial.nct_id)
        )
        rows.append(
            f"""
            <tr>
              <td class="col-nct"><strong>{nct_link}</strong></td>
              <td><span class="badge {cls}">{_e(trial.status)}</span></td>
              <td class="col-title">{_e(trial.title)}</td>
              <td class="col-summary">{_e(trial.summary) or '<span class="muted">No summary available.</span>'}</td>
            </tr>
            """
        )

    return f"""
    <section id="trials" class="domain-section domain-trials" data-section="treatments">
      <div class="section-banner trials-banner">
        <div>
          <span class="section-kicker">Promising Treatments · ClinicalTrials.gov</span>
          <h2>Registered ALS Reversal &amp; Promising Treatment Studies</h2>
          <p class="section-meta">Directly from the promising treatments source file ({len(trials)} registered studies)</p>
        </div>
      </div>
      <div class="table-wrap">
        <table class="data-table">
          <thead>
            <tr>
              <th>NCT ID</th>
              <th>Status</th>
              <th>Study Title</th>
              <th>Brief Summary</th>
            </tr>
          </thead>
          <tbody>
            {''.join(rows)}
          </tbody>
        </table>
      </div>
    </section>
    """


def _render_transparency_section(
    config: PresentationConfig,
    causes_data: CausesReportData | None,
    reversals_data: ALSReversalsDirectoryData | None,
    treatments_data: PromisingTreatmentsReportData | None,
    correlations_data: CorrelationReportData | None,
    gaps: list[DataGapNotice],
) -> str:
    gap_items = (
        "".join(
            f'<li><span class="src-tag">{_e(g.section)}</span> <strong>{_e(g.item)}:</strong> {_e(g.detail)}</li>'
            for g in gaps
        )
        if gaps
        else '<li class="muted">No missing fields detected in the loaded source files.</li>'
    )

    disclaimers: list[str] = []
    if reversals_data and reversals_data.data_policy:
        disclaimers.append(f"<p><strong>Data Policy (ALS Reversals / HealingALS):</strong> {_e(reversals_data.data_policy)}</p>")
    if treatments_data and treatments_data.data_policy:
        disclaimers.append(f"<p><strong>Data Policy (Promising Treatments / Bedlack):</strong> {_e(treatments_data.data_policy)}</p>")
    if correlations_data and correlations_data.data_policy:
        disclaimers.append(f"<p><strong>Data Policy (Correlation Analysis):</strong> {_e(correlations_data.data_policy)}</p>")
    if causes_data and causes_data.disclaimer:
        disclaimers.append(f"<p><strong>ALS Causes Disclaimer:</strong> {_e(causes_data.disclaimer)}</p>")
    if reversals_data and reversals_data.disclaimer:
        disclaimers.append(f"<p><strong>ALS Reversals Disclaimer:</strong> {_e(reversals_data.disclaimer)}</p>")
    if treatments_data and treatments_data.disclaimer:
        disclaimers.append(f"<p><strong>Promising Treatments Disclaimer:</strong> {_e(treatments_data.disclaimer)}</p>")
    if correlations_data and correlations_data.disclaimer:
        disclaimers.append(f"<p><strong>Correlation Analysis Disclaimer:</strong> {_e(correlations_data.disclaimer)}</p>")

    limitations_html = ""
    if correlations_data and correlations_data.global_limitations:
        lim_items = "".join(f"<li>{_e(lim)}</li>" for lim in correlations_data.global_limitations)
        limitations_html = f"""
        <div class="info-card" style="margin-top: 1.1rem;">
          <h3>Overarching Limitations from 3-Source Correlation Analysis</h3>
          <ul class="gap-list">{lim_items}</ul>
        </div>
        """

    all_sources_details = ""
    if treatments_data and treatments_data.all_verified_sources:
        items = []
        for src in treatments_data.all_verified_sources:
            yr = f" ({src.year})" if src.year else ""
            ident = f' <code class="id-code">{_e(src.identifier)}</code>' if src.identifier else ""
            items.append(
                f'<li><span class="src-tag">{_e(src.source_type)}</span> '
                f'<a href="{_e(src.url)}" target="_blank" rel="noopener noreferrer">{_e(src.title)}</a>'
                f'<span class="muted">{_e(yr)}</span>{ident}</li>'
            )
        all_sources_details = f"""
        <details class="sources-accordion">
          <summary>View complete Promising Treatments (Bedlack / PubMed / ClinicalTrials) source list ({len(treatments_data.all_verified_sources)} sources)</summary>
          <ul class="source-list">{''.join(items)}</ul>
        </details>
        """

    return f"""
    <section id="transparency" class="domain-section domain-transparency">
      <div class="section-banner neutral-banner">
        <div>
          <span class="section-kicker">Transparency &amp; Source Provenance</span>
          <h2>Data Gaps, Limitations, and Medical Disclaimer</h2>
          <p class="section-meta">
            This page adds no extra medical claims beyond the verified outputs of ALS Causes, ALS Reversals (HealingALS), Promising Treatments (Dr. Bedlack), and Correlation Analysis.
          </p>
        </div>
      </div>

      <div class="two-col">
        <div class="info-card">
          <h3>Where Specific Reasons, Counts, or Source Fields Are Missing</h3>
          <ul class="gap-list">{gap_items}</ul>
        </div>

        <div class="info-card">
          <h3>Medical Disclaimer &amp; Data Policy</h3>
          {''.join(disclaimers) or '<p class="muted">No additional disclaimer recorded in the source files.</p>'}
          <div class="provenance-box">
            <div><strong>Instructions file:</strong> <code>{_e(config.instructions_path.name)}</code></div>
            <div><strong>1. ALS Causes input:</strong> <code>{_e(config.causes_json_path.name)}</code> ({'loaded' if causes_data else 'missing'})</div>
            <div><strong>2. ALS Reversals input:</strong> <code>{_e(config.reversals_json_path.name)}</code> ({'loaded' if reversals_data else 'missing'})</div>
            <div><strong>3. Promising Treatments input:</strong> <code>{_e(config.treatments_json_path.name)}</code> ({'loaded' if treatments_data else 'missing'})</div>
            <div><strong>4. Correlation Analysis input:</strong> <code>{_e(config.correlations_json_path.name)}</code> ({'loaded' if correlations_data else 'missing'})</div>
          </div>
        </div>
      </div>

      {limitations_html}
      {all_sources_details}
    </section>
    """


def _build_document_shell(
    page_title: str,
    language: str,
    active_page: str,
    home_filename: str,
    main_content: str,
    built_at: str,
) -> str:
    """Wrap page content in the shared self-contained HTML5 shell with multi-page navigation."""
    nav_items = [
        ("home", home_filename, "Overview"),
        ("pointers", "pointers.html", "Practical Pointers"),
        ("causes", "causes.html", "Causes"),
        ("reversals", "reversals.html", "ALS Reversals"),
        ("treatments", "treatments.html", "Promising Treatments"),
        ("correlations", "correlations.html", "Correlations"),
        ("news", "news.html", "Latest News"),
        ("transparency", "transparency.html", "Gaps & Sources"),
    ]
    nav_links_html = "".join(
        f'<a class="page-nav-link{" active" if key == active_page else ""}" href="{_e(href)}">{_e(label)}</a>'
        for key, href, label in nav_items
    )

    return f"""<!DOCTYPE html>
<html lang="{_e(language)}">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1" />
  <title>{_e(page_title)}</title>
  <style>
    :root {{
      --bg: #f5f7fa;
      --surface: #ffffff;
      --surface-soft: #f8fafc;
      --ink: #0f172a;
      --ink-secondary: #334155;
      --muted: #64748b;
      --border: #e2e8f0;
      --teal: #0f766e;
      --teal-soft: #f0fdfa;
      --teal-border: #99f6e4;
      --blue: #1d4ed8;
      --blue-soft: #eff6ff;
      --blue-border: #bfdbfe;
      --amber: #b45309;
      --amber-soft: #fffbeb;
      --amber-border: #fde68a;
      --violet: #6d28d9;
      --violet-soft: #f5f3ff;
      --violet-border: #ddd6fe;
      --rose: #be123c;
      --rose-soft: #fff1f2;
      --rose-border: #fecdd3;
      --radius: 14px;
      --shadow: 0 1px 3px rgba(15, 23, 42, 0.06), 0 6px 18px rgba(15, 23, 42, 0.04);
    }}

    * {{ box-sizing: border-box; }}
    html {{ scroll-behavior: smooth; }}
    body {{
      margin: 0;
      font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, "Helvetica Neue", Arial, sans-serif;
      background: var(--bg);
      color: var(--ink);
      line-height: 1.65;
      -webkit-font-smoothing: antialiased;
    }}

    a {{ color: var(--blue); text-decoration: none; }}
    a:hover {{ text-decoration: underline; }}

    .topbar {{
      position: sticky;
      top: 0;
      z-index: 40;
      background: rgba(255, 255, 255, 0.94);
      backdrop-filter: blur(8px);
      border-bottom: 1px solid var(--border);
    }}
    .topbar-inner {{
      max-width: 1180px;
      margin: 0 auto;
      padding: 0.75rem 1.25rem;
      display: flex;
      flex-wrap: wrap;
      align-items: center;
      justify-content: space-between;
      gap: 0.75rem;
    }}
    .brand {{
      font-weight: 700;
      font-size: 0.95rem;
      letter-spacing: -0.01em;
      color: var(--ink);
    }}
    .view-switcher {{
      display: flex;
      flex-wrap: wrap;
      gap: 0.4rem;
    }}
    .view-btn {{
      border: 1px solid var(--border);
      background: var(--surface);
      color: var(--ink-secondary);
      padding: 0.4rem 0.85rem;
      border-radius: 999px;
      font-size: 0.84rem;
      font-weight: 600;
      cursor: pointer;
      transition: all 0.15s ease;
    }}
    .view-btn:hover {{ background: var(--surface-soft); }}
    .view-btn.active {{
      background: var(--ink);
      color: #ffffff;
      border-color: var(--ink);
    }}
    .nav-links {{
      display: flex;
      gap: 1rem;
      font-size: 0.85rem;
      font-weight: 500;
    }}
    .nav-links a {{ color: var(--ink-secondary); }}

    .container {{
      max-width: 1180px;
      margin: 0 auto;
      padding: 2rem 1.25rem 4rem;
    }}

    .hero {{
      background: linear-gradient(135deg, #0f172a 0%, #1e293b 55%, #0f766e 100%);
      color: #ffffff;
      border-radius: 20px;
      padding: 2.25rem 2.25rem 2rem;
      box-shadow: var(--shadow);
      margin-bottom: 1.75rem;
    }}
    .hero-tag {{
      display: inline-block;
      font-size: 0.76rem;
      font-weight: 700;
      text-transform: uppercase;
      letter-spacing: 0.08em;
      background: rgba(255, 255, 255, 0.14);
      padding: 0.25rem 0.7rem;
      border-radius: 999px;
      margin-bottom: 0.85rem;
    }}
    .hero h1 {{
      margin: 0 0 0.65rem;
      font-size: clamp(1.55rem, 2.8vw, 2.25rem);
      line-height: 1.2;
      letter-spacing: -0.02em;
    }}
    .hero p {{
      margin: 0;
      max-width: 78ch;
      color: rgba(255, 255, 255, 0.86);
      font-size: 0.98rem;
    }}
    .kpi-grid {{
      display: grid;
      grid-template-columns: repeat(auto-fit, minmax(210px, 1fr));
      gap: 0.9rem;
      margin-top: 1.6rem;
    }}
    .kpi-card {{
      background: rgba(255, 255, 255, 0.1);
      border: 1px solid rgba(255, 255, 255, 0.16);
      border-radius: 12px;
      padding: 0.95rem 1.1rem;
    }}
    .kpi-label {{
      font-size: 0.76rem;
      text-transform: uppercase;
      letter-spacing: 0.05em;
      color: rgba(255, 255, 255, 0.76);
    }}
    .kpi-value {{
      font-size: 1.55rem;
      font-weight: 800;
      line-height: 1.2;
      margin-top: 0.2rem;
    }}
    .kpi-sub {{
      font-size: 0.8rem;
      color: rgba(255, 255, 255, 0.75);
      margin-top: 0.15rem;
    }}

    .domain-section {{
      margin-top: 2.5rem;
    }}
    .section-banner {{
      border-radius: var(--radius);
      padding: 1.35rem 1.5rem;
      margin-bottom: 1.15rem;
      border: 1px solid var(--border);
    }}
    .causes-banner {{
      background: var(--teal-soft);
      border-color: var(--teal-border);
      border-left: 6px solid var(--teal);
    }}
    .reversals-banner {{
      background: var(--blue-soft);
      border-color: var(--blue-border);
      border-left: 6px solid var(--blue);
    }}
    .correlations-banner {{
      background: var(--violet-soft);
      border-color: var(--violet-border);
      border-left: 6px solid var(--violet);
    }}
    .trials-banner {{
      background: #f8fafc;
      border-left: 6px solid #475569;
    }}
    .neutral-banner {{
      background: var(--surface);
      border-left: 6px solid #64748b;
    }}
    .section-kicker {{
      display: inline-block;
      font-size: 0.75rem;
      font-weight: 700;
      text-transform: uppercase;
      letter-spacing: 0.07em;
      color: var(--ink-secondary);
      margin-bottom: 0.25rem;
    }}
    .section-banner h2 {{
      margin: 0;
      font-size: clamp(1.25rem, 2.1vw, 1.6rem);
      line-height: 1.25;
      letter-spacing: -0.015em;
    }}
    .section-meta {{
      margin: 0.45rem 0 0;
      font-size: 0.88rem;
      color: var(--ink-secondary);
    }}

    .callout {{
      border-radius: 12px;
      padding: 0.95rem 1.15rem;
      margin-bottom: 1rem;
      font-size: 0.92rem;
      border: 1px solid var(--border);
    }}
    .callout-info {{
      background: #eff6ff;
      border-color: var(--blue-border);
      color: #1e3a8a;
    }}
    .callout-violet {{
      background: var(--violet-soft);
      border-color: var(--violet-border);
      color: #4c1d95;
    }}
    .callout-warn {{
      background: var(--amber-soft);
      border-color: var(--amber-border);
      color: #78350f;
    }}

    .program-strip {{
      background: var(--surface);
      border: 1px solid var(--border);
      border-radius: 12px;
      padding: 0.9rem 1.15rem;
      margin-bottom: 1rem;
      display: flex;
      flex-wrap: wrap;
      align-items: center;
      gap: 0.7rem;
    }}
    .strip-label {{
      font-size: 0.84rem;
      font-weight: 700;
      color: var(--ink-secondary);
    }}

    .toolbar {{
      display: flex;
      flex-wrap: wrap;
      align-items: center;
      justify-content: space-between;
      gap: 0.75rem;
      margin-bottom: 1rem;
    }}
    .filter-group {{
      display: flex;
      flex-wrap: wrap;
      gap: 0.45rem;
    }}
    .filter-pill {{
      border: 1px solid var(--border);
      background: var(--surface);
      color: var(--ink-secondary);
      padding: 0.42rem 0.82rem;
      border-radius: 999px;
      font-size: 0.83rem;
      font-weight: 600;
      cursor: pointer;
      transition: all 0.15s ease;
    }}
    .filter-pill:hover {{ border-color: #94a3b8; }}
    .domain-causes .filter-pill.active {{
      background: var(--teal);
      border-color: var(--teal);
      color: #ffffff;
    }}
    .domain-reversals .filter-pill.active {{
      background: var(--blue);
      border-color: var(--blue);
      color: #ffffff;
    }}
    .domain-correlations .filter-pill.active {{
      background: var(--violet);
      border-color: var(--violet);
      color: #ffffff;
    }}
    .search-box input {{
      width: 280px;
      max-width: 100%;
      padding: 0.5rem 0.85rem;
      border-radius: 999px;
      border: 1px solid var(--border);
      background: var(--surface);
      font-size: 0.88rem;
      color: var(--ink);
    }}
    .search-box input:focus {{
      outline: 2px solid var(--blue-border);
      border-color: var(--blue);
    }}

    .table-wrap {{
      background: var(--surface);
      border: 1px solid var(--border);
      border-radius: var(--radius);
      box-shadow: var(--shadow);
      overflow-x: auto;
      margin-bottom: 1.4rem;
    }}
    .data-table {{
      width: 100%;
      border-collapse: collapse;
      font-size: 0.9rem;
    }}
    .data-table th {{
      text-align: left;
      font-size: 0.76rem;
      text-transform: uppercase;
      letter-spacing: 0.05em;
      color: var(--muted);
      background: var(--surface-soft);
      padding: 0.8rem 0.95rem;
      border-bottom: 1px solid var(--border);
      white-space: nowrap;
    }}
    .data-table td {{
      padding: 0.85rem 0.95rem;
      border-bottom: 1px solid var(--border);
      vertical-align: top;
    }}
    .data-table tbody tr:last-child td {{ border-bottom: none; }}
    .data-table tbody tr:hover {{ background: #fafcff; }}
    .row-unspecified {{ background: #fffdf5; }}
    .row-refuted {{ background: #fff7f8; }}
    .col-rank, .col-center {{ text-align: center; white-space: nowrap; }}
    .col-title {{ font-weight: 600; min-width: 210px; }}
    .col-counts, .col-nct {{ white-space: nowrap; }}
    .col-factors {{ max-width: 340px; font-size: 0.86rem; color: var(--ink-secondary); }}
    .col-summary {{ font-size: 0.86rem; color: var(--ink-secondary); }}
    .empty-cell {{ text-align: center; color: var(--muted); padding: 1.5rem; }}

    .score-wrap {{
      display: flex;
      align-items: center;
      gap: 0.55rem;
      min-width: 115px;
    }}
    .score-num {{ font-weight: 700; font-variant-numeric: tabular-nums; width: 3.1rem; }}
    .score-bar {{
      flex: 1;
      height: 7px;
      border-radius: 999px;
      background: #e2e8f0;
      overflow: hidden;
    }}
    .score-fill {{
      height: 100%;
      background: var(--teal);
      border-radius: 999px;
    }}
    .score-fill-violet {{ background: var(--violet); }}

    .cards-grid {{
      display: grid;
      grid-template-columns: 1fr;
      gap: 1.15rem;
    }}
    .detail-card {{
      background: var(--surface);
      border: 1px solid var(--border);
      border-radius: var(--radius);
      box-shadow: var(--shadow);
      overflow: hidden;
    }}
    .card-cause {{ border-top: 4px solid var(--teal); }}
    .card-reversal {{ border-top: 4px solid var(--blue); }}
    .card-correlation {{ border-top: 4px solid var(--violet); }}
    .card-unspecified {{
      border-top: 4px solid var(--amber);
      background: #fffefa;
    }}
    .card-refuted {{
      border-top: 4px solid var(--rose);
      background: #fffafb;
    }}
    .card-header {{
      padding: 1.15rem 1.35rem 0.9rem;
      border-bottom: 1px solid var(--border);
      background: var(--surface-soft);
    }}
    .card-title-row {{
      display: flex;
      align-items: center;
      gap: 0.65rem;
      flex-wrap: wrap;
    }}
    .card-header h3 {{
      margin: 0;
      font-size: 1.12rem;
      line-height: 1.35;
    }}
    .badge-row {{
      display: flex;
      flex-wrap: wrap;
      gap: 0.45rem;
      margin-top: 0.65rem;
    }}
    .card-body {{
      padding: 1.2rem 1.35rem 1.3rem;
      display: flex;
      flex-direction: column;
      gap: 1rem;
    }}
    .card-block h4 {{
      margin: 0 0 0.35rem;
      font-size: 0.8rem;
      text-transform: uppercase;
      letter-spacing: 0.05em;
      color: var(--muted);
    }}
    .card-block p {{
      margin: 0;
      color: var(--ink-secondary);
      font-size: 0.94rem;
    }}

    .two-col {{
      display: grid;
      grid-template-columns: repeat(auto-fit, minmax(280px, 1fr));
      gap: 1rem 1.4rem;
    }}

    .rank-badge {{
      display: inline-flex;
      align-items: center;
      justify-content: center;
      background: var(--teal);
      color: #ffffff;
      font-weight: 800;
      font-size: 0.82rem;
      padding: 0.18rem 0.55rem;
      border-radius: 8px;
    }}
    .rank-badge-violet {{ background: var(--violet); }}
    .badge {{
      display: inline-block;
      padding: 0.2rem 0.62rem;
      border-radius: 999px;
      font-size: 0.78rem;
      font-weight: 600;
      line-height: 1.35;
    }}
    .badge-teal {{ background: var(--teal-soft); color: var(--teal); border: 1px solid var(--teal-border); }}
    .badge-blue {{ background: var(--blue-soft); color: var(--blue); border: 1px solid var(--blue-border); }}
    .badge-violet {{ background: var(--violet-soft); color: var(--violet); border: 1px solid var(--violet-border); }}
    .badge-rose {{ background: var(--rose-soft); color: var(--rose); border: 1px solid var(--rose-border); }}
    .badge-amber {{ background: var(--amber-soft); color: var(--amber); border: 1px solid var(--amber-border); }}
    .badge-amber-outline {{ background: #ffffff; color: var(--amber); border: 1px solid var(--amber-border); }}
    .badge-neutral {{ background: #f1f5f9; color: #334155; border: 1px solid #cbd5e1; }}
    .badge-outline {{ background: #ffffff; color: var(--ink-secondary); border: 1px solid var(--border); }}
    .status-completed {{ background: #ecfdf5; color: #047857; border: 1px solid #a7f3d0; }}
    .status-active {{ background: var(--blue-soft); color: var(--blue); border: 1px solid var(--blue-border); }}
    .status-pending {{ background: var(--amber-soft); color: var(--amber); border: 1px solid var(--amber-border); }}

    .chip-list {{
      display: flex;
      flex-wrap: wrap;
      gap: 0.45rem;
    }}
    .chip, .chip-link {{
      display: inline-block;
      font-size: 0.82rem;
      padding: 0.26rem 0.65rem;
      border-radius: 8px;
      border: 1px solid var(--border);
      background: var(--surface-soft);
      color: var(--ink-secondary);
      font-weight: 500;
    }}
    .chip-teal {{ background: #f0fdfa; border-color: #ccfbf1; color: #115e59; }}
    .chip-blue {{ background: #eff6ff; border-color: #dbeafe; color: #1e40af; }}
    .chip-amber {{ background: #fffbeb; border-color: #fde68a; color: #92400e; }}
    .chip-link {{ color: var(--blue); border-color: var(--blue-border); background: var(--blue-soft); }}

    .excerpt {{
      margin: 0.35rem 0 0;
      padding: 0.65rem 0.9rem;
      border-left: 3px solid #cbd5e1;
      background: var(--surface-soft);
      border-radius: 0 8px 8px 0;
      font-size: 0.88rem;
      font-style: italic;
      color: var(--ink-secondary);
    }}

    .source-list, .gap-list {{
      margin: 0.35rem 0 0;
      padding-left: 1.1rem;
      display: flex;
      flex-direction: column;
      gap: 0.45rem;
      font-size: 0.88rem;
    }}
    .src-tag {{
      display: inline-block;
      font-size: 0.72rem;
      font-weight: 700;
      text-transform: uppercase;
      background: #f1f5f9;
      color: #475569;
      padding: 0.1rem 0.45rem;
      border-radius: 5px;
      margin-right: 0.3rem;
    }}
    .src-tag-teal {{ background: var(--teal-soft); color: var(--teal); }}
    .src-tag-blue {{ background: var(--blue-soft); color: var(--blue); }}
    .gap-box {{
      background: #fafaf9;
      border: 1px solid var(--border);
      border-radius: 10px;
      padding: 0.85rem 1rem;
    }}
    .id-code {{
      font-size: 0.78rem;
      background: #f1f5f9;
      padding: 0.08rem 0.35rem;
      border-radius: 4px;
      color: var(--ink-secondary);
    }}
    .muted {{ color: var(--muted); }}

    .info-card {{
      background: var(--surface);
      border: 1px solid var(--border);
      border-radius: var(--radius);
      padding: 1.25rem 1.4rem;
      box-shadow: var(--shadow);
    }}
    .info-card h3 {{
      margin: 0 0 0.75rem;
      font-size: 1rem;
    }}
    .info-card p {{
      font-size: 0.9rem;
      color: var(--ink-secondary);
      margin: 0 0 0.7rem;
    }}
    .provenance-box {{
      margin-top: 0.9rem;
      padding-top: 0.8rem;
      border-top: 1px solid var(--border);
      font-size: 0.83rem;
      color: var(--muted);
      display: flex;
      flex-direction: column;
      gap: 0.25rem;
    }}

    .sources-accordion {{
      margin-top: 1.1rem;
      background: var(--surface);
      border: 1px solid var(--border);
      border-radius: var(--radius);
      padding: 0.95rem 1.25rem;
    }}
    .sources-accordion summary {{
      cursor: pointer;
      font-weight: 600;
      font-size: 0.92rem;
      color: var(--ink);
    }}

    .empty-filter-msg {{
      text-align: center;
      padding: 1.5rem;
      color: var(--muted);
      background: var(--surface);
      border: 1px dashed var(--border);
      border-radius: var(--radius);
    }}

    footer {{
      margin-top: 2.5rem;
      padding-top: 1.2rem;
      border-top: 1px solid var(--border);
      font-size: 0.82rem;
      color: var(--muted);
      display: flex;
      flex-wrap: wrap;
      justify-content: space-between;
      gap: 0.5rem;
    }}

    @media (max-width: 720px) {{
      .hero {{ padding: 1.5rem 1.25rem; }}
      .search-box {{ width: 100%; }}
      .search-box input {{ width: 100%; }}
      .nav-links {{ display: none; }}
    }}
    @media print {{
      .topbar, .toolbar {{ display: none !important; }}
      body {{ background: #ffffff; }}
      .detail-card, .table-wrap, .info-card {{ box-shadow: none; break-inside: avoid; }}
    }}

    /* Emerald accent styles for ALS Reversals (HealingALS Directory) */
    .healingals-banner {{
      border-left: 5px solid #047857;
      background: linear-gradient(135deg, #ecfdf5 0%, #ffffff 100%);
    }}
    .healingals-banner .section-kicker {{ color: #047857; }}
    .callout-emerald {{
      background: #ecfdf5;
      border-left: 4px solid #047857;
      color: #064e3b;
    }}
    .badge-emerald {{
      background: #d1fae5;
      color: #065f46;
      border: 1px solid #a7f3d0;
    }}
    .chip-emerald {{
      background: #ecfdf5;
      color: #065f46;
      border: 1px solid #a7f3d0;
    }}
    .chip-small {{
      font-size: 0.72rem;
      padding: 0.14rem 0.45rem;
    }}
    .src-tag-emerald {{
      background: #d1fae5;
      color: #065f46;
    }}
    .three-col {{
      display: grid;
      grid-template-columns: repeat(auto-fit, minmax(220px, 1fr));
      gap: 0.9rem;
    }}
    .col-approach {{
      min-width: 260px;
      max-width: 480px;
      line-height: 1.48;
      font-size: 0.87rem;
    }}
    .col-themes {{
      min-width: 150px;
    }}
    a.kpi-card {{
      display: block;
      text-decoration: none;
      color: inherit;
      cursor: pointer;
      transition: transform 0.16s ease, background 0.16s ease, border-color 0.16s ease, box-shadow 0.16s ease;
    }}
    a.kpi-card:hover, a.kpi-card:focus-visible {{
      transform: translateY(-2px);
      background: rgba(255, 255, 255, 0.16);
      border-color: rgba(255, 255, 255, 0.38);
      box-shadow: 0 8px 20px rgba(0, 0, 0, 0.18);
      outline: none;
    }}
    .brand-link {{
      text-decoration: none;
      color: var(--ink);
      font-weight: 700;
      font-size: 0.96rem;
      white-space: nowrap;
    }}
    .page-nav {{
      display: flex;
      flex-wrap: wrap;
      gap: 0.35rem;
      align-items: center;
    }}
    .page-nav-link {{
      text-decoration: none;
      color: var(--ink-secondary);
      font-size: 0.85rem;
      font-weight: 600;
      padding: 0.4rem 0.78rem;
      border-radius: 999px;
      border: 1px solid transparent;
      transition: background 0.14s ease, color 0.14s ease, border-color 0.14s ease;
    }}
    .page-nav-link:hover {{
      background: var(--surface-soft);
      color: var(--ink);
      border-color: var(--border);
    }}
    .page-nav-link.active {{
      background: var(--ink);
      color: #ffffff;
      border-color: var(--ink);
    }}
    .dashboard-grid {{
      display: grid;
      grid-template-columns: repeat(auto-fit, minmax(290px, 1fr));
      gap: 1.15rem;
      margin-top: 1.6rem;
    }}
    .dashboard-card {{
      background: var(--surface);
      border: 1px solid var(--border);
      border-radius: var(--radius);
      padding: 1.25rem 1.35rem;
      box-shadow: var(--shadow);
      display: flex;
      flex-direction: column;
      justify-content: space-between;
      gap: 0.85rem;
    }}
    .dashboard-card.accent-teal {{ border-top: 4px solid var(--teal); }}
    .dashboard-card.accent-emerald {{ border-top: 4px solid #047857; }}
    .dashboard-card.accent-blue {{ border-top: 4px solid var(--blue); }}
    .dashboard-card.accent-violet {{ border-top: 4px solid var(--violet); }}
    .dashboard-card h3 {{
      margin: 0.25rem 0 0.45rem;
      font-size: 1.08rem;
      color: var(--ink);
    }}
    .dashboard-card p {{
      margin: 0;
      font-size: 0.9rem;
      color: var(--ink-secondary);
      line-height: 1.5;
    }}
    .dashboard-list {{
      margin: 0.55rem 0 0;
      padding-left: 1.15rem;
      font-size: 0.88rem;
      color: var(--ink-secondary);
      line-height: 1.5;
    }}
    .dashboard-list li {{ margin-bottom: 0.28rem; }}
    .dashboard-cta {{
      display: inline-flex;
      align-items: center;
      gap: 0.35rem;
      align-self: flex-start;
      text-decoration: none;
      font-weight: 600;
      font-size: 0.86rem;
      color: var(--blue);
      padding: 0.42rem 0.82rem;
      border-radius: 8px;
      background: var(--blue-soft);
      border: 1px solid var(--blue-border);
      transition: background 0.14s ease, transform 0.14s ease;
    }}
    .dashboard-cta:hover {{
      transform: translateX(2px);
      background: #dbeafe;
    }}
    .back-bar {{
      margin-bottom: 1rem;
      display: flex;
      justify-content: space-between;
      align-items: center;
      flex-wrap: wrap;
      gap: 0.5rem;
      font-size: 0.85rem;
      color: var(--muted);
    }}
    .back-bar a {{
      text-decoration: none;
      color: var(--blue);
      font-weight: 600;
    }}
    .back-bar a:hover {{ text-decoration: underline; }}

    /* Clean, calm layman-friendly Practical Pointers section on index.html */
    .pointers-section {{
      margin-top: 2rem;
    }}
    .pointers-intro {{
      margin-bottom: 1.25rem;
    }}
    .pointers-intro h2 {{
      margin: 0 0 0.35rem;
      font-size: 1.45rem;
      color: var(--ink);
    }}
    .pointers-intro p {{
      margin: 0;
      color: var(--ink-secondary);
      font-size: 0.96rem;
      max-width: 760px;
      line-height: 1.55;
    }}
    .pointers-stack {{
      display: flex;
      flex-direction: column;
      gap: 1.1rem;
    }}
    .pointer-card {{
      background: var(--surface);
      border: 1px solid var(--border);
      border-radius: 14px;
      padding: 1.35rem 1.5rem;
      box-shadow: var(--shadow);
    }}
    .pointer-top {{
      display: flex;
      justify-content: space-between;
      align-items: flex-start;
      flex-wrap: wrap;
      gap: 0.65rem;
      margin-bottom: 0.65rem;
    }}
    .pointer-title-wrap {{
      display: flex;
      align-items: center;
      gap: 0.7rem;
      flex-wrap: wrap;
    }}
    .pointer-rank {{
      display: inline-flex;
      align-items: center;
      justify-content: center;
      width: 2rem;
      height: 2rem;
      border-radius: 999px;
      background: var(--ink);
      color: #ffffff;
      font-weight: 700;
      font-size: 0.9rem;
      flex-shrink: 0;
    }}
    .pointer-card h3 {{
      margin: 0;
      font-size: 1.12rem;
      color: var(--ink);
    }}
    .pointer-summary {{
      margin: 0.35rem 0 0.85rem;
      font-size: 0.96rem;
      color: var(--ink-secondary);
      line-height: 1.6;
    }}
    .pointer-explore {{
      margin: 0 0 0.85rem;
      padding-left: 1.2rem;
      color: var(--ink-secondary);
      font-size: 0.92rem;
      line-height: 1.55;
    }}
    .pointer-explore li {{ margin-bottom: 0.3rem; }}
    .pointer-caution {{
      background: #fffbeb;
      border-left: 3px solid #d97706;
      border-radius: 6px;
      padding: 0.55rem 0.85rem;
      font-size: 0.85rem;
      color: #78350f;
      margin-bottom: 0.85rem;
      line-height: 1.48;
    }}
    .pointer-footer {{
      display: flex;
      flex-wrap: wrap;
      justify-content: space-between;
      align-items: flex-start;
      gap: 0.75rem;
      padding-top: 0.75rem;
      border-top: 1px solid var(--border);
    }}
    .pointer-sources {{
      font-size: 0.83rem;
      color: var(--muted);
      flex: 1 1 320px;
    }}
    .pointer-sources strong {{
      color: var(--ink-secondary);
      display: block;
      margin-bottom: 0.25rem;
    }}
    .pointer-sources ul {{
      margin: 0;
      padding-left: 1.1rem;
      line-height: 1.45;
    }}
    .pointer-sources a {{
      color: var(--blue);
      text-decoration: none;
    }}
    .pointer-sources a:hover {{ text-decoration: underline; }}
    .pointer-pages {{
      display: flex;
      flex-wrap: wrap;
      gap: 0.4rem;
      align-items: center;
    }}
  </style>
</head>
<body>
  <nav class="topbar" aria-label="Main navigation">
    <div class="topbar-inner">
      <a class="brand-link" href="{_e(home_filename)}">ALS-Agent-Team · Research Overview</a>
      <div class="page-nav" role="navigation" aria-label="Pages">
        {nav_links_html}
      </div>
    </div>
  </nav>

  <main class="container">
    {main_content}

    <footer>
      <span>Generated by <strong>central/agents/web_presentation</strong> on {_e(built_at)}</span>
      <span>Strictly based on <code>als_causes.json</code>, <code>als_reversals.json</code>, <code>promising_treatments.json</code>, and <code>correlation_analysis.json</code></span>
    </footer>
  </main>

  <script>
    (function () {{
      // 1. Filter causes
      let activeCauseFilter = 'all';
      const causeButtons = document.querySelectorAll('[data-cause-filter]');
      const causeSearch = document.getElementById('cause-search');
      const causeItems = document.querySelectorAll('[data-cause-item]');
      const causesEmpty = document.getElementById('causes-empty');

      function applyCauseFilters() {{
        const q = (causeSearch ? causeSearch.value : '').trim().toLowerCase();
        let visibleCards = 0;
        causeItems.forEach((el) => {{
          const strength = el.getAttribute('data-strength') || '';
          const haystack = el.getAttribute('data-search') || '';
          const matchesPill = activeCauseFilter === 'all' || strength === activeCauseFilter;
          const matchesQuery = !q || haystack.includes(q);
          const show = matchesPill && matchesQuery;
          el.hidden = !show;
          if (show && el.tagName === 'ARTICLE') visibleCards += 1;
        }});
        if (causesEmpty) causesEmpty.hidden = visibleCards > 0;
      }}

      causeButtons.forEach((btn) => {{
        btn.addEventListener('click', () => {{
          activeCauseFilter = btn.getAttribute('data-cause-filter') || 'all';
          causeButtons.forEach((b) => b.classList.toggle('active', b === btn));
          applyCauseFilters();
        }});
      }});
      if (causeSearch) causeSearch.addEventListener('input', applyCauseFilters);

      // 2. Filter HealingALS reversals table
      let activeHealingFilter = 'all';
      const healingButtons = document.querySelectorAll('[data-healingals-filter]');
      const healingSearch = document.getElementById('healingals-search');
      const healingItems = document.querySelectorAll('[data-healingals-item]');
      const healingEmpty = document.getElementById('healingals-empty');

      function applyHealingFilters() {{
        const q = (healingSearch ? healingSearch.value : '').trim().toLowerCase();
        let visibleRows = 0;
        healingItems.forEach((el) => {{
          const cat = el.getAttribute('data-cat') || '';
          const known = el.getAttribute('data-known') || '';
          const haystack = el.getAttribute('data-search') || '';
          let matchesPill = true;
          if (activeHealingFilter === 'known' || activeHealingFilter === 'unknown') {{
            matchesPill = known === activeHealingFilter;
          }} else if (activeHealingFilter !== 'all') {{
            matchesPill = cat === activeHealingFilter;
          }}
          const matchesQuery = !q || haystack.includes(q);
          const show = matchesPill && matchesQuery;
          el.hidden = !show;
          if (show) visibleRows += 1;
        }});
        if (healingEmpty) healingEmpty.hidden = visibleRows > 0;
      }}

      healingButtons.forEach((btn) => {{
        btn.addEventListener('click', () => {{
          activeHealingFilter = btn.getAttribute('data-healingals-filter') || 'all';
          healingButtons.forEach((b) => b.classList.toggle('active', b === btn));
          applyHealingFilters();
        }});
      }});
      if (healingSearch) healingSearch.addEventListener('input', applyHealingFilters);

      // 3. Filter promising treatments (Bedlack / ST.A.R. / R.O.A.R.)
      let activeReversalFilter = 'all';
      const reversalButtons = document.querySelectorAll('[data-reversal-filter]');
      const reversalSearch = document.getElementById('reversal-search');
      const reversalItems = document.querySelectorAll('[data-reversal-item]');
      const reversalsEmpty = document.getElementById('reversals-empty');

      function applyReversalFilters() {{
        const q = (reversalSearch ? reversalSearch.value : '').trim().toLowerCase();
        let visibleCards = 0;
        reversalItems.forEach((el) => {{
          const etype = el.getAttribute('data-entry-type') || '';
          const haystack = el.getAttribute('data-search') || '';
          const matchesPill = activeReversalFilter === 'all' || etype === activeReversalFilter;
          const matchesQuery = !q || haystack.includes(q);
          const show = matchesPill && matchesQuery;
          el.hidden = !show;
          if (show && el.tagName === 'ARTICLE') visibleCards += 1;
        }});
        if (reversalsEmpty) reversalsEmpty.hidden = visibleCards > 0;
      }}

      reversalButtons.forEach((btn) => {{
        btn.addEventListener('click', () => {{
          activeReversalFilter = btn.getAttribute('data-reversal-filter') || 'all';
          reversalButtons.forEach((b) => b.classList.toggle('active', b === btn));
          applyReversalFilters();
        }});
      }});
      if (reversalSearch) reversalSearch.addEventListener('input', applyReversalFilters);

      // 4. Filter correlations
      let activeCorrFilter = 'all';
      const corrButtons = document.querySelectorAll('[data-correlation-filter]');
      const corrSearch = document.getElementById('correlation-search');
      const corrItems = document.querySelectorAll('[data-correlation-item]');
      const corrEmpty = document.getElementById('correlations-empty');

      function applyCorrelationFilters() {{
        const q = (corrSearch ? corrSearch.value : '').trim().toLowerCase();
        let visibleCards = 0;
        corrItems.forEach((el) => {{
          const tgroup = el.getAttribute('data-tier-group') || '';
          const haystack = el.getAttribute('data-search') || '';
          const matchesPill = activeCorrFilter === 'all' || tgroup === activeCorrFilter;
          const matchesQuery = !q || haystack.includes(q);
          const show = matchesPill && matchesQuery;
          el.hidden = !show;
          if (show && el.tagName === 'ARTICLE') visibleCards += 1;
        }});
        if (corrEmpty) corrEmpty.hidden = visibleCards > 0;
      }}

      corrButtons.forEach((btn) => {{
        btn.addEventListener('click', () => {{
          activeCorrFilter = btn.getAttribute('data-correlation-filter') || 'all';
          corrButtons.forEach((b) => b.classList.toggle('active', b === btn));
          applyCorrelationFilters();
        }});
      }});
      if (corrSearch) corrSearch.addEventListener('input', applyCorrelationFilters);
    }})();
  </script>
  <script data-goatcounter="https://als-agent-team.goatcounter.com/count" async src="https://gc.zgo.at/count.js"></script>
</body>
</html>
"""


def _render_pointers_section(suggestions_data: PracticalSuggestionsData | None) -> str:
    """Render the dedicated plain-language Practical Pointers page (pointers.html)."""
    tier_badges = {
        "clinical_research": "badge-teal",
        "mixed_signals": "badge-blue",
        "patient_reported": "badge-emerald",
    }

    suggestion_cards: list[str] = []
    if suggestions_data and suggestions_data.top_suggestions:
        for item in suggestions_data.top_suggestions:
            ev_badge = tier_badges.get(item.evidence_tier, "badge-neutral")
            explore_li = "".join(f"<li>{_e(tip)}</li>" for tip in item.what_to_explore)
            sources_li = "".join(
                f'<li><a href="{_e(s.url)}" target="_blank" rel="noopener noreferrer">{_e(s.title)} ↗</a></li>'
                for s in item.sources
            )
            page_links = "".join(
                f'<a class="dashboard-cta" href="{_e(p.href)}">{_e(p.label)} →</a>'
                for p in item.related_pages
            )
            hals_badge = (
                f'<span class="badge badge-emerald">Mentioned in {item.healingals_mention_count} of {item.healingals_documented_total} documented stories</span>'
                if item.healingals_documented_total > 0
                else ""
            )

            suggestion_cards.append(
                f"""
                <article class="pointer-card">
                  <div class="pointer-top">
                    <div class="pointer-title-wrap">
                      <span class="pointer-rank">#{item.rank}</span>
                      <h3>{_e(item.title)}</h3>
                    </div>
                    <div class="badge-row">
                      <span class="badge {ev_badge}">{_e(item.evidence_label)}</span>
                      {hals_badge}
                    </div>
                  </div>

                  <p class="pointer-summary">{_e(item.plain_summary)}</p>
                  <ul class="pointer-explore">{explore_li}</ul>

                  <div class="pointer-caution">
                    <strong>Keep in mind:</strong> {_e(item.caution_note)}
                  </div>

                  <div class="pointer-footer">
                    <div class="pointer-sources">
                      <strong>Supporting sources:</strong>
                      <ul>{sources_li or '<li class="muted">See detailed pages for full source lists.</li>'}</ul>
                    </div>
                    <div class="pointer-pages">{page_links}</div>
                  </div>
                </article>
                """
            )
    else:
        suggestion_cards.append(
            '<div class="callout callout-warn">Practical suggestions have not been generated yet. Run <code>central/agents/practical_suggestions/main.py</code>.</div>'
        )

    disclaimer_text = (
        suggestions_data.disclaimer
        if suggestions_data and suggestions_data.disclaimer
        else "These pointers are informational starting points for exploration and do not constitute medical advice."
    )

    return f"""
    <section id="pointers" class="domain-section">
      <div class="section-banner healingals-banner">
        <div>
          <span class="section-kicker">Plain-Language Guide · Practical Pointers</span>
          <h2>5 Practical Pointers Worth Exploring</h2>
          <p class="section-meta">
            Ordered first by how often each theme appears in personal ALS recovery stories, and second by scientific research signals.
          </p>
        </div>
      </div>

      <div class="pointers-stack">
        {''.join(suggestion_cards)}
      </div>

      <div class="callout callout-info" style="margin-top: 1.4rem;">
        <strong>Please note:</strong> {_e(disclaimer_text)}
      </div>
    </section>
    """


def _render_home_dashboard(
    config: PresentationConfig,
    causes_data: CausesReportData | None,
    reversals_data: ALSReversalsDirectoryData | None,
    treatments_data: PromisingTreatmentsReportData | None,
    correlations_data: CorrelationReportData | None,
    gaps: list[DataGapNotice],
    suggestions_data: PracticalSuggestionsData | None = None,
) -> str:
    causes_count = len(causes_data.top_causes) if causes_data else 0
    causes_sources_total = (
        causes_data.total_web_sources + causes_data.total_scientific_sources if causes_data else 0
    )
    healingals_total = reversals_data.summary_stats.total_individuals if reversals_data else 0
    healingals_known = reversals_data.summary_stats.approach_known_count if reversals_data else 0
    confirmed_bedlack = (
        str(treatments_data.program_overview.confirmed_reversals_count)
        if treatments_data and treatments_data.program_overview.confirmed_reversals_count is not None
        else (
            str(reversals_data.bedlack_reference.confirmed_reversals_count)
            if reversals_data and reversals_data.bedlack_reference.confirmed_reversals_count is not None
            else "Unknown"
        )
    )
    treatments_entries_count = len(treatments_data.treatments_overview) if treatments_data else 0
    correlations_count = len(correlations_data.top_correlations) if correlations_data else 0
    trials_count = len(treatments_data.clinical_trials) if treatments_data else 0
    pointers_count = len(suggestions_data.top_suggestions) if suggestions_data else 5

    disclaimer_text = (
        suggestions_data.disclaimer
        if suggestions_data and suggestions_data.disclaimer
        else "This website is for informational exploration only and does not constitute medical advice."
    )

    return f"""
    <header class="hero">
      <span class="hero-tag">Plain-language starting point · Updated weekly &amp; daily from public research</span>
      <h1>{_e(config.page_title)}</h1>
      <p>{_e(config.page_subtitle)}</p>

      <div class="kpi-grid" style="grid-template-columns: repeat(auto-fit, minmax(260px, 1fr));">
        <a class="kpi-card" href="pointers.html">
          <div class="kpi-label">Practical Pointers</div>
          <div class="kpi-value">Top {pointers_count}</div>
          <div class="kpi-sub">Plain-language ideas to explore →</div>
        </a>
        <a class="kpi-card" href="causes.html">
          <div class="kpi-label">Possible Causes</div>
          <div class="kpi-value">Top {causes_count}</div>
          <div class="kpi-sub">{causes_sources_total} public sources →</div>
        </a>
        <a class="kpi-card" href="reversals.html">
          <div class="kpi-label">Recovery Stories (HealingALS)</div>
          <div class="kpi-value">{healingals_total}</div>
          <div class="kpi-sub">{healingals_known} with documented approach →</div>
        </a>
        <a class="kpi-card" href="treatments.html">
          <div class="kpi-label">Researched Treatments</div>
          <div class="kpi-value">{_e(confirmed_bedlack)}</div>
          <div class="kpi-sub">{treatments_entries_count} groups · {trials_count} clinical trials →</div>
        </a>
        <a class="kpi-card" href="correlations.html">
          <div class="kpi-label">Research Connections</div>
          <div class="kpi-value">Top {correlations_count}</div>
          <div class="kpi-sub">Linking causes, stories &amp; trials →</div>
        </a>
        <a class="kpi-card" href="news.html">
          <div class="kpi-label">Latest ALS News</div>
          <div class="kpi-value">Daily</div>
          <div class="kpi-sub">Trials, research &amp; postings →</div>
        </a>
      </div>
    </header>

    <div class="callout callout-info" style="margin-top: 1.5rem;">
      <strong>Please note:</strong> {_e(disclaimer_text)}
      We openly document <strong>{len(gaps)}</strong> data gaps and limitations.
      <a href="transparency.html" style="font-weight:700; margin-left:0.35rem;">Read Data Gaps, Disclaimers &amp; Full Sources →</a>
    </div>
    """


def render_multipage_site(
    config: PresentationConfig,
    causes_data: CausesReportData | None,
    reversals_data: ALSReversalsDirectoryData | None,
    treatments_data: PromisingTreatmentsReportData | None,
    correlations_data: CorrelationReportData | None,
    gaps: list[DataGapNotice],
    home_filename: str = "index.html",
    suggestions_data: PracticalSuggestionsData | None = None,
) -> dict[str, str]:
    """Render the complete 7-page static HTML5 site (Ultra-Clean Overview + 6 dedicated pages; news.html built daily)."""
    built_at = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    back_link = f'<div class="back-bar"><a href="{_e(home_filename)}">← Back to Overview</a><span>Updated {_e(built_at)}</span></div>'

    home_body = _render_home_dashboard(
        config, causes_data, reversals_data, treatments_data, correlations_data, gaps, suggestions_data
    )
    pointers_body = back_link + _render_pointers_section(suggestions_data)
    causes_body = back_link + _render_causes_section(causes_data)
    reversals_body = back_link + _render_healingals_reversals_section(reversals_data)
    treatments_body = (
        back_link
        + _render_treatments_section(treatments_data)
        + _render_trials_section(treatments_data.clinical_trials if treatments_data else [])
    )
    correlations_body = back_link + _render_correlations_section(correlations_data)
    transparency_body = back_link + _render_transparency_section(
        config, causes_data, reversals_data, treatments_data, correlations_data, gaps
    )

    return {
        home_filename: _build_document_shell(
            config.page_title, config.language, "home", home_filename, home_body, built_at
        ),
        "pointers.html": _build_document_shell(
            f"5 Practical Pointers — {config.page_title}", config.language, "pointers", home_filename, pointers_body, built_at
        ),
        "causes.html": _build_document_shell(
            f"Probable Causes — {config.page_title}", config.language, "causes", home_filename, causes_body, built_at
        ),
        "reversals.html": _build_document_shell(
            f"ALS Reversals (HealingALS) — {config.page_title}", config.language, "reversals", home_filename, reversals_body, built_at
        ),
        "treatments.html": _build_document_shell(
            f"Promising Treatments & Trials — {config.page_title}", config.language, "treatments", home_filename, treatments_body, built_at
        ),
        "correlations.html": _build_document_shell(
            f"Top-10 Correlations — {config.page_title}", config.language, "correlations", home_filename, correlations_body, built_at
        ),
        "transparency.html": _build_document_shell(
            f"Transparency & Sources — {config.page_title}", config.language, "transparency", home_filename, transparency_body, built_at
        ),
    }


def render_html_page(
    config: PresentationConfig,
    causes_data: CausesReportData | None,
    reversals_data: ALSReversalsDirectoryData | None,
    treatments_data: PromisingTreatmentsReportData | None,
    correlations_data: CorrelationReportData | None,
    gaps: list[DataGapNotice],
) -> str:
    """Backward-compatible helper returning the Overview dashboard HTML page."""
    pages = render_multipage_site(
        config, causes_data, reversals_data, treatments_data, correlations_data, gaps, home_filename="index.html"
    )
    return pages["index.html"]
