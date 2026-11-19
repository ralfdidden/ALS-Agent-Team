"""Genereert een zelfstandige, strakke en interactieve HTML5-webpagina uit de JSON-rapporten."""

from __future__ import annotations

import html
import re
from datetime import datetime, timezone

from .config import PresentationConfig
from .models import (
    CauseItem,
    CausesReportData,
    ClinicalTrialItem,
    CorrelationRankEntry,
    CorrelationReportData,
    DataGapNotice,
    ReversalEntryItem,
    ReversalsReportData,
)

ENTRY_TYPE_LABELS: dict[str, str] = {
    "individuele_casus": "Individuele casus",
    "geclusterd_cohort": "Geclusterd cohort",
    "niet_publiek_dossier": "Niet-publiek dossier",
}

CORRELATION_TIER_INFO: dict[str, tuple[str, str, str]] = {
    # certainty_tier -> (filter_group, badge_class, label)
    "matig_tot_sterk": ("onderbouwd", "badge-teal", "Matig tot sterk"),
    "matig": ("onderbouwd", "badge-blue", "Matig"),
    "hypothetisch": ("hypothetisch", "badge-violet", "Hypothetisch"),
    "zwak": ("zwak", "badge-neutral", "Zwak (N=1)"),
    "onbekend": ("onbekend_weerlegd", "badge-amber", "Onbekend / Privacy"),
    "weerlegd": ("onbekend_weerlegd", "badge-rose", "Weerlegd (negatief)"),
}


def _e(text: str | int | float | None) -> str:
    """Veilige HTML-escaping voor alle dynamische velden."""
    if text is None:
        return ""
    return html.escape(str(text), quote=True)


def _format_roar_item(raw: str) -> str:
    """Zet een R.O.A.R.-regel zoals 'LABEL (https://...)' om naar een klikbare HTML-link."""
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
        <section id="oorzaken" class="domain-section domain-causes" data-section="causes">
          <div class="section-banner causes-banner">
            <span class="section-kicker">Agent 1 · Oorzaken &amp; Risicofactoren</span>
            <h2>Mogelijke oorzaken en risicofactoren van ALS</h2>
          </div>
          <div class="callout callout-warn">
            <strong>Bronbestand niet beschikbaar:</strong> Het uitvoerbestand van Agent 1 kon niet worden ingelezen.
            Voer eerst <code>.venv/bin/python agents/als_causes/main.py --output output/als_report.json</code> uit.
          </div>
        </section>
        """

    causes = causes_data.top_causes
    max_score = max((c.evidence_score for c in causes), default=1.0) or 1.0
    strengths = list(dict.fromkeys(c.evidence_strength for c in causes if c.evidence_strength))

    filter_buttons = [
        '<button type="button" class="filter-pill active" data-cause-filter="all">Alle oorzaken '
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
    <section id="oorzaken" class="domain-section domain-causes" data-section="causes">
      <div class="section-banner causes-banner">
        <div>
          <span class="section-kicker">Agent 1 · Oorzaken &amp; Risicofactoren</span>
          <h2>{_e(causes_data.topic)}</h2>
          <p class="section-meta">
            Rapport gegenereerd: <strong>{_e(causes_data.generated_at)}</strong> ·
            Webbronnen: <strong>{causes_data.total_web_sources}</strong> ·
            Wetenschappelijke artikelen: <strong>{causes_data.total_scientific_sources}</strong> ·
            Uitgelezen webpagina's: <strong>{causes_data.pages_fetched}</strong>
          </p>
        </div>
      </div>

      <div class="toolbar">
        <div class="filter-group" role="group" aria-label="Filter oorzaken op bewijsniveau">
          {''.join(filter_buttons)}
        </div>
        <div class="search-box">
          <input type="search" id="cause-search" placeholder="Zoek op oorzaak, gen of mechanisme..." aria-label="Zoek in oorzaken" />
        </div>
      </div>

      <div class="table-wrap">
        <table class="data-table">
          <thead>
            <tr>
              <th>Rang</th>
              <th>Mogelijke oorzaak</th>
              <th>Categorie</th>
              <th>Bewijsniveau</th>
              <th>Bewijsscore</th>
              <th>Bronnen</th>
            </tr>
          </thead>
          <tbody>
            {''.join(table_rows) if table_rows else '<tr><td colspan="6" class="empty-cell">Geen oorzaken aanwezig in het bronbestand.</td></tr>'}
          </tbody>
        </table>
      </div>

      <div class="cards-grid" id="causes-cards">
        {''.join(cards_html)}
      </div>
      <p class="empty-filter-msg" id="causes-empty" hidden>Geen oorzaken gevonden die overeenkomen met het actieve filter.</p>
    </section>
    """


def _render_cause_card(cause: CauseItem, search_blob: str) -> str:
    factors_html = (
        "".join(f'<span class="chip chip-teal">{_e(f)}</span>' for f in cause.key_factors)
        if cause.key_factors
        else '<span class="muted">Geen specifieke sleutelfactoren vermeld in bronbestand.</span>'
    )

    if cause.evidence_excerpts:
        excerpts_html = (
            '<div class="card-block"><h4>Bewijsfragmenten uit geraadpleegde bronnen</h4>'
            + "".join(f'<blockquote class="excerpt">“{_e(ex)}”</blockquote>' for ex in cause.evidence_excerpts)
            + "</div>"
        )
    else:
        excerpts_html = (
            '<div class="card-block"><h4>Bewijsfragmenten</h4>'
            '<p class="muted">Geen letterlijke bewijsfragmenten opgenomen in het bronbestand.</p></div>'
        )

    if cause.sources:
        source_items = []
        for src in cause.sources:
            yr = f" ({src.year})" if src.year else ""
            stype = "Literatuur" if src.source_type == "scientific" else "Web"
            source_items.append(
                f'<li><span class="src-tag">{_e(stype)}</span> '
                f'<a href="{_e(src.url)}" target="_blank" rel="noopener noreferrer">{_e(src.title)}</a>'
                f'<span class="muted">{_e(yr)} · {_e(src.domain)}</span></li>'
            )
        sources_html = f'<ul class="source-list">{"".join(source_items)}</ul>'
    else:
        sources_html = '<p class="muted">Geen specifieke bronlinks aanwezig in het bronbestand.</p>'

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
            <h4>Samenvatting</h4>
            <p>{_e(cause.summary) or '<span class="muted">Niet vermeld in bronbestand.</span>'}</p>
          </div>
          <div class="card-block">
            <h4>Biologisch mechanisme</h4>
            <p>{_e(cause.mechanism) or '<span class="muted">Niet vermeld in bronbestand.</span>'}</p>
          </div>
        </div>

        <div class="card-block">
          <h4>Gevonden sleutelfactoren</h4>
          <div class="chip-list">{factors_html}</div>
        </div>

        {excerpts_html}

        <div class="card-block">
          <h4>Geverifieerde bronnen</h4>
          {sources_html}
        </div>
      </div>
    </article>
    """


def _render_reversals_section(reversals_data: ReversalsReportData | None) -> str:
    if reversals_data is None:
        return """
        <section id="reversals" class="domain-section domain-reversals" data-section="reversals">
          <div class="section-banner reversals-banner">
            <span class="section-kicker">Agent 2 · ALS-Reversals (Dr. Richard Bedlack)</span>
            <h2>Gedocumenteerde ALS-reversals</h2>
          </div>
          <div class="callout callout-warn">
            <strong>Bronbestand niet beschikbaar:</strong> Het uitvoerbestand van Agent 2 kon niet worden ingelezen.
            Voer eerst <code>.venv/bin/python agents/bedlack_reversals/main.py</code> uit.
          </div>
        </section>
        """

    entries = reversals_data.reversals_overview
    po = reversals_data.program_overview

    count_indiv = sum(1 for e in entries if e.entry_type == "individuele_casus")
    count_cohort = sum(1 for e in entries if e.entry_type == "geclusterd_cohort")
    count_nonpub = sum(1 for e in entries if e.entry_type == "niet_publiek_dossier")

    confirmed_badge = (
        f'<strong>{po.confirmed_reversals_count}</strong> bevestigde ALS-reversals'
        + (
            f' (<a href="{_e(po.confirmed_count_source_url)}" target="_blank" rel="noopener noreferrer">alsreversals.com ↗</a>)'
            if po.confirmed_count_source_url
            else ""
        )
        if po.confirmed_reversals_count is not None
        else "<strong>Niet beschikbaar in bronbestand</strong>"
    )

    roar_block = ""
    if po.roar_trials_listed:
        roar_chips = "".join(_format_roar_item(item) for item in po.roar_trials_listed)
        roar_block = f"""
        <div class="program-strip">
          <span class="strip-label">Genoemde R.O.A.R.-trials (alsreversals.com):</span>
          <div class="chip-list">{roar_chips}</div>
        </div>
        """

    privacy_banner = ""
    if reversals_data.privacy_and_overlap_note:
        privacy_banner = f"""
        <div class="callout callout-info">
          <strong>Privacy &amp; overlappende cohorten:</strong> {_e(reversals_data.privacy_and_overlap_note)}
        </div>
        """

    table_rows: list[str] = []
    cards_html: list[str] = []
    for idx, entry in enumerate(entries, start=1):
        is_unspecified = (
            entry.entry_type == "niet_publiek_dossier"
            or "niet publiek gespecificeerd" in entry.primary_factor_category.lower()
        )
        type_label = ENTRY_TYPE_LABELS.get(entry.entry_type, entry.entry_type)
        count_cell = (
            str(entry.documented_cases_count)
            if entry.documented_cases_count is not None
            else '<span class="muted">Niet gespecificeerd</span>'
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
              <td class="col-factors">{_e(top_factors_preview) or '<span class="muted">Niet publiek gespecificeerd</span>'}</td>
            </tr>
            """
        )

        cards_html.append(_render_reversal_card(idx, entry, type_label, is_unspecified, search_blob))

    return f"""
    <section id="reversals" class="domain-section domain-reversals" data-section="reversals">
      <div class="section-banner reversals-banner">
        <div>
          <span class="section-kicker">Agent 2 · ALS-Reversals (Dr. Richard Bedlack)</span>
          <h2>{_e(reversals_data.topic)}</h2>
          <p class="section-meta">
            Rapport gegenereerd: <strong>{_e(reversals_data.generated_at)}</strong> ·
            Officiële registratie: {confirmed_badge} ·
            Geraadpleegde bronnen: <strong>{reversals_data.total_sources_collected}</strong>
          </p>
        </div>
      </div>

      {privacy_banner}
      {roar_block}

      <div class="toolbar">
        <div class="filter-group" role="group" aria-label="Filter reversals op type">
          <button type="button" class="filter-pill active" data-reversal-filter="all">Alle ingangen ({len(entries)})</button>
          <button type="button" class="filter-pill" data-reversal-filter="individuele_casus">Individuele casussen ({count_indiv})</button>
          <button type="button" class="filter-pill" data-reversal-filter="geclusterd_cohort">Geclusterde cohorten ({count_cohort})</button>
          <button type="button" class="filter-pill" data-reversal-filter="niet_publiek_dossier">Niet-publiek / onbekend ({count_nonpub})</button>
        </div>
        <div class="search-box">
          <input type="search" id="reversal-search" placeholder="Zoek op supplement, gen, cohort of casus..." aria-label="Zoek in ALS-reversals" />
        </div>
      </div>

      <div class="table-wrap">
        <table class="data-table">
          <thead>
            <tr>
              <th>Type</th>
              <th>Geval / Geclusterde groep</th>
              <th>Aantal</th>
              <th>Prominente factor / reden</th>
              <th>Belangrijkste geassocieerde factoren</th>
            </tr>
          </thead>
          <tbody>
            {''.join(table_rows) if table_rows else '<tr><td colspan="5" class="empty-cell">Geen reversals aanwezig in het bronbestand.</td></tr>'}
          </tbody>
        </table>
      </div>

      <div class="cards-grid" id="reversals-cards">
        {''.join(cards_html)}
      </div>
      <p class="empty-filter-msg" id="reversals-empty" hidden>Geen reversals gevonden die overeenkomen met het actieve filter.</p>
    </section>
    """


def _render_reversal_card(
    idx: int,
    entry: ReversalEntryItem,
    type_label: str,
    is_unspecified: bool,
    search_blob: str,
) -> str:
    card_cls = "card-unspecified" if is_unspecified else "card-reversal"
    factor_badge_cls = "badge-amber" if is_unspecified else "badge-blue"
    chip_cls = "chip-amber" if is_unspecified else "chip-blue"

    count_text = (
        f"{entry.documented_cases_count} geval{'len' if entry.documented_cases_count != 1 else ''}"
        if entry.documented_cases_count is not None
        else "Aantal niet afzonderlijk publiek gespecificeerd"
    )

    factors_html = (
        "".join(f'<span class="chip {chip_cls}">{_e(f)}</span>' for f in entry.suspected_or_associated_factors)
        if entry.suspected_or_associated_factors
        else '<span class="chip chip-amber">Niet publiek gespecificeerd</span>'
    )

    if entry.evidence_excerpts:
        excerpts_html = (
            '<div class="card-block"><h4>Letterlijke bewijsfragmenten uit bronnen</h4>'
            + "".join(f'<blockquote class="excerpt">“{_e(ex)}”</blockquote>' for ex in entry.evidence_excerpts)
            + "</div>"
        )
    else:
        excerpts_html = (
            '<div class="card-block"><h4>Bewijsfragmenten</h4>'
            '<p class="muted">Geen letterlijk citaat aanwezig in het bronbestand.</p></div>'
        )

    if entry.sources:
        src_items = []
        for src in entry.sources:
            yr = f" ({src.year})" if src.year else ""
            ident = f' <code class="id-code">{_e(src.identifier)}</code>' if src.identifier else ""
            src_items.append(
                f'<li><span class="src-tag">{_e(src.source_type or "bron")}</span> '
                f'<a href="{_e(src.url)}" target="_blank" rel="noopener noreferrer">{_e(src.title)}</a>'
                f'<span class="muted">{_e(yr)}</span>{ident}</li>'
            )
        sources_html = f'<ul class="source-list">{"".join(src_items)}</ul>'
    else:
        sources_html = '<p class="muted">Geen specifieke bronlinks aanwezig in het bronbestand.</p>'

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
          <h4>Samenvatting</h4>
          <p>{_e(entry.summary) or '<span class="muted">Niet vermeld in bronbestand.</span>'}</p>
        </div>

        <div class="two-col">
          <div class="card-block">
            <h4>Cohort- / casuscontext</h4>
            <p>{_e(entry.cohort_note) or '<span class="muted">Niet gespecificeerd in bronbestand.</span>'}</p>
          </div>
          <div class="card-block">
            <h4>Klinische onderbouwing</h4>
            <p>{_e(entry.clinical_validation_status) or '<span class="muted">Niet gespecificeerd in bronbestand.</span>'}</p>
          </div>
        </div>

        <div class="card-block">
          <h4>Vermoedelijke / geassocieerde factoren</h4>
          <div class="chip-list">{factors_html}</div>
        </div>

        {excerpts_html}

        <div class="card-block">
          <h4>Geverifieerde bronnen</h4>
          {sources_html}
        </div>
      </div>
    </article>
    """


def _render_correlations_section(correlations_data: CorrelationReportData | None) -> str:
    if correlations_data is None:
        return """
        <section id="correlaties" class="domain-section domain-correlations" data-section="correlations">
          <div class="section-banner correlations-banner">
            <span class="section-kicker">Agent 3 · Correlatie-analyse (Oorzaken ↔ Herstel)</span>
            <h2>Top-10 correlaties voor herstel (reversal)</h2>
          </div>
          <div class="callout callout-warn">
            <strong>Bronbestand niet beschikbaar:</strong> Het uitvoerbestand van Agent 3 kon niet worden ingelezen.
            Voer eerst <code>.venv/bin/python agents/correlatie_analyse/main.py</code> uit.
          </div>
        </section>
        """

    items = correlations_data.top_correlations
    max_score = max((item.plausibility_score for item in items), default=100.0) or 100.0

    count_onderbouwd = sum(
        1 for i in items if CORRELATION_TIER_INFO.get(i.certainty_tier, ("", "", ""))[0] == "onderbouwd"
    )
    count_hypo = sum(
        1 for i in items if CORRELATION_TIER_INFO.get(i.certainty_tier, ("", "", ""))[0] == "hypothetisch"
    )
    count_zwak = sum(
        1 for i in items if CORRELATION_TIER_INFO.get(i.certainty_tier, ("", "", ""))[0] == "zwak"
    )
    count_unk_ref = sum(
        1 for i in items if CORRELATION_TIER_INFO.get(i.certainty_tier, ("", "", ""))[0] == "onbekend_weerlegd"
    )

    table_rows: list[str] = []
    cards_html: list[str] = []
    for item in items:
        tier_group, badge_cls, tier_label = CORRELATION_TIER_INFO.get(
            item.certainty_tier,
            ("hypothetisch", "badge-neutral", item.certainty_tier),
        )
        bar_pct = max(6, min(100, round((item.plausibility_score / max_score) * 100)))
        search_blob = " ".join(
            [
                item.cause_or_factor,
                item.category,
                item.intended_effect_on_reversal,
                item.linked_agent1_cause,
                item.linked_agent2_reversal,
                item.substantiation,
                item.evidence_certainty_level,
                *item.missing_or_hypothetical_notes,
            ]
        ).lower()

        row_cls = ""
        if item.certainty_tier == "onbekend":
            row_cls = "row-unspecified"
        elif item.certainty_tier == "weerlegd":
            row_cls = "row-refuted"

        table_rows.append(
            f"""
            <tr data-correlation-item data-tier-group="{_e(tier_group)}" data-search="{_e(search_blob)}" class="{row_cls}">
              <td class="col-rank"><span class="rank-badge rank-badge-violet">#{item.rank}</span></td>
              <td class="col-title"><a href="#correlatie-{item.rank}">{_e(item.cause_or_factor)}</a></td>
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
        f'<div class="callout callout-violet"><strong>Methodiek &amp; rangorde:</strong> {_e(correlations_data.methodology)}</div>'
        if correlations_data.methodology
        else ""
    )

    return f"""
    <section id="correlaties" class="domain-section domain-correlations" data-section="correlations">
      <div class="section-banner correlations-banner">
        <div>
          <span class="section-kicker">Agent 3 · Correlatie-analyse (Oorzaken ↔ Herstel)</span>
          <h2>Top-{len(items)} verbanden tussen ALS-oorzaken en gedocumenteerde reversals</h2>
          <p class="section-meta">
            Rapport gegenereerd: <strong>{_e(correlations_data.generated_at)}</strong> ·
            Gerangschikt op plausibiliteit (1 t/m {len(items)}) ·
            Bronnen: <strong>als_report.json</strong> &amp; <strong>bedlack_reversals.json</strong>
          </p>
        </div>
      </div>

      {method_block}

      <div class="toolbar">
        <div class="filter-group" role="group" aria-label="Filter correlaties op zekerheidsniveau">
          <button type="button" class="filter-pill active" data-correlation-filter="all">Alle ({len(items)})</button>
          <button type="button" class="filter-pill" data-correlation-filter="onderbouwd">Matig / Sterk ({count_onderbouwd})</button>
          <button type="button" class="filter-pill" data-correlation-filter="hypothetisch">Hypothetisch ({count_hypo})</button>
          <button type="button" class="filter-pill" data-correlation-filter="zwak">Zwak (N=1) ({count_zwak})</button>
          <button type="button" class="filter-pill" data-correlation-filter="onbekend_weerlegd">Onbekend / Weerlegd ({count_unk_ref})</button>
        </div>
        <div class="search-box">
          <input type="search" id="correlation-search" placeholder="Zoek op factor, gen, supplement of studie..." aria-label="Zoek in correlaties" />
        </div>
      </div>

      <div class="table-wrap">
        <table class="data-table">
          <thead>
            <tr>
              <th>Rang</th>
              <th>Oorzaak / factor</th>
              <th>Beoogd effect op herstel</th>
              <th>Zekerheidsniveau</th>
              <th>Plausibiliteit</th>
            </tr>
          </thead>
          <tbody>
            {''.join(table_rows) if table_rows else '<tr><td colspan="5" class="empty-cell">Geen correlaties aanwezig in het bronbestand.</td></tr>'}
          </tbody>
        </table>
      </div>

      <div class="cards-grid" id="correlations-cards">
        {''.join(cards_html)}
      </div>
      <p class="empty-filter-msg" id="correlations-empty" hidden>Geen correlaties gevonden die overeenkomen met het actieve filter.</p>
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
    if item.certainty_tier == "onbekend":
        card_cls = "card-correlation card-unspecified"
    elif item.certainty_tier == "weerlegd":
        card_cls = "card-correlation card-refuted"

    notes_html = (
        '<ul class="gap-list">'
        + "".join(f"<li>{_e(note)}</li>" for note in item.missing_or_hypothetical_notes)
        + "</ul>"
        if item.missing_or_hypothetical_notes
        else '<p class="muted">Geen aanvullende beperkingen vermeld in het correlatierapport.</p>'
    )

    if item.sources:
        src_items = []
        for src in item.sources:
            origin_label = "Agent 1" if src.origin_agent == "agent1_oorzaken" else "Agent 2"
            origin_cls = "src-tag-teal" if src.origin_agent == "agent1_oorzaken" else "src-tag-blue"
            yr = f" ({src.year})" if src.year else ""
            ident = f' <code class="id-code">{_e(src.identifier)}</code>' if src.identifier else ""
            src_items.append(
                f'<li><span class="src-tag {origin_cls}">{_e(origin_label)}</span> '
                f'<a href="{_e(src.url)}" target="_blank" rel="noopener noreferrer">{_e(src.title)}</a>'
                f'<span class="muted">{_e(yr)}</span>{ident}</li>'
            )
        sources_html = f'<ul class="source-list">{"".join(src_items)}</ul>'
    else:
        sources_html = '<p class="muted">Geen specifieke bronlinks gekoppeld in het correlatierapport.</p>'

    return f"""
    <article id="correlatie-{item.rank}" class="detail-card {card_cls}" data-correlation-item
             data-tier-group="{_e(tier_group)}" data-search="{_e(search_blob)}">
      <header class="card-header">
        <div class="card-title-row">
          <span class="rank-badge rank-badge-violet">#{item.rank}</span>
          <h3>{_e(item.cause_or_factor)}</h3>
        </div>
        <div class="badge-row">
          <span class="badge {badge_cls}">{_e(tier_label)}</span>
          <span class="badge badge-violet">{_e(item.category)}</span>
          <span class="badge badge-outline">Plausibiliteit {item.plausibility_score:.1f} / 100</span>
        </div>
      </header>

      <div class="card-body">
        <div class="two-col">
          <div class="card-block">
            <h4>Koppeling Agent 1 (Oorzaken)</h4>
            <p>{_e(item.linked_agent1_cause) or '<span class="muted">Niet gekoppeld.</span>'}</p>
          </div>
          <div class="card-block">
            <h4>Koppeling Agent 2 (Bedlack Reversals)</h4>
            <p>{_e(item.linked_agent2_reversal) or '<span class="muted">Niet gekoppeld.</span>'}</p>
          </div>
        </div>

        <div class="card-block">
          <h4>Beoogd effect op herstel (reversal)</h4>
          <p>{_e(item.intended_effect_on_reversal)}</p>
        </div>

        <div class="card-block">
          <h4>Onderbouwing op basis van beide bronbestanden</h4>
          <p>{_e(item.substantiation)}</p>
        </div>

        <div class="card-block gap-box">
          <h4>Bewijsniveau &amp; ontbrekende / hypothetische gegevens ({_e(item.evidence_certainty_level)})</h4>
          {notes_html}
        </div>

        <div class="card-block">
          <h4>Geverifieerde bronnen</h4>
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
              <td class="col-summary">{_e(trial.summary) or '<span class="muted">Geen samenvatting beschikbaar.</span>'}</td>
            </tr>
            """
        )

    return f"""
    <section id="studies" class="domain-section domain-trials" data-section="reversals">
      <div class="section-banner trials-banner">
        <div>
          <span class="section-kicker">Agent 2 · ClinicalTrials.gov</span>
          <h2>Geregistreerde ST.A.R.- en R.O.A.R.-studies</h2>
          <p class="section-meta">Direct uit het reversals-bronbestand ({len(trials)} geregistreerde studies)</p>
        </div>
      </div>
      <div class="table-wrap">
        <table class="data-table">
          <thead>
            <tr>
              <th>NCT-ID</th>
              <th>Status</th>
              <th>Studietitel</th>
              <th>Korte omschrijving</th>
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
    reversals_data: ReversalsReportData | None,
    correlations_data: CorrelationReportData | None,
    gaps: list[DataGapNotice],
) -> str:
    gap_items = (
        "".join(
            f'<li><span class="src-tag">{_e(g.section)}</span> <strong>{_e(g.item)}:</strong> {_e(g.detail)}</li>'
            for g in gaps
        )
        if gaps
        else '<li class="muted">Geen ontbrekende velden gedetecteerd in de ingelezen bestanden.</li>'
    )

    disclaimers: list[str] = []
    if reversals_data and reversals_data.data_policy:
        disclaimers.append(f"<p><strong>Databeleid (Agent 2):</strong> {_e(reversals_data.data_policy)}</p>")
    if correlations_data and correlations_data.data_policy:
        disclaimers.append(f"<p><strong>Databeleid (Agent 3):</strong> {_e(correlations_data.data_policy)}</p>")
    if causes_data and causes_data.disclaimer:
        disclaimers.append(f"<p><strong>Kanttekening Agent 1:</strong> {_e(causes_data.disclaimer)}</p>")
    if reversals_data and reversals_data.disclaimer:
        disclaimers.append(f"<p><strong>Kanttekening Agent 2:</strong> {_e(reversals_data.disclaimer)}</p>")
    if correlations_data and correlations_data.disclaimer:
        disclaimers.append(f"<p><strong>Kanttekening Agent 3:</strong> {_e(correlations_data.disclaimer)}</p>")

    limitations_html = ""
    if correlations_data and correlations_data.global_limitations:
        lim_items = "".join(f"<li>{_e(lim)}</li>" for lim in correlations_data.global_limitations)
        limitations_html = f"""
        <div class="info-card" style="margin-top: 1.1rem;">
          <h3>Overkoepelende beperkingen uit de correlatie-analyse (Agent 3)</h3>
          <ul class="gap-list">{lim_items}</ul>
        </div>
        """

    all_sources_details = ""
    if reversals_data and reversals_data.all_verified_sources:
        items = []
        for src in reversals_data.all_verified_sources:
            yr = f" ({src.year})" if src.year else ""
            ident = f' <code class="id-code">{_e(src.identifier)}</code>' if src.identifier else ""
            items.append(
                f'<li><span class="src-tag">{_e(src.source_type)}</span> '
                f'<a href="{_e(src.url)}" target="_blank" rel="noopener noreferrer">{_e(src.title)}</a>'
                f'<span class="muted">{_e(yr)}</span>{ident}</li>'
            )
        all_sources_details = f"""
        <details class="sources-accordion">
          <summary>Volledige bronnenlijst Agent 2 bekijken ({len(reversals_data.all_verified_sources)} bronnen)</summary>
          <ul class="source-list">{''.join(items)}</ul>
        </details>
        """

    return f"""
    <section id="verantwoording" class="domain-section domain-transparency">
      <div class="section-banner neutral-banner">
        <div>
          <span class="section-kicker">Transparantie &amp; Bronverantwoording</span>
          <h2>Ontbrekende gegevens, beperkingen en medische kanttekening</h2>
          <p class="section-meta">
            Deze pagina voegt geen extra medische claims toe buiten de uitvoer van Agent 1, Agent 2 en Agent 3.
          </p>
        </div>
      </div>

      <div class="two-col">
        <div class="info-card">
          <h3>Waar specifieke redenen, aantallen of bronvelden ontbreken</h3>
          <ul class="gap-list">{gap_items}</ul>
        </div>

        <div class="info-card">
          <h3>Medische kanttekening &amp; databeleid</h3>
          {''.join(disclaimers) or '<p class="muted">Geen aanvullende disclaimer opgenomen in de bronbestanden.</p>'}
          <div class="provenance-box">
            <div><strong>Instructiebestand:</strong> <code>{_e(config.instructions_path.name)}</code></div>
            <div><strong>Invoer Agent 1:</strong> <code>{_e(config.causes_json_path.name)}</code> ({'ingelezen' if causes_data else 'ontbreekt'})</div>
            <div><strong>Invoer Agent 2:</strong> <code>{_e(config.reversals_json_path.name)}</code> ({'ingelezen' if reversals_data else 'ontbreekt'})</div>
            <div><strong>Invoer Agent 3:</strong> <code>{_e(config.correlations_json_path.name)}</code> ({'ingelezen' if correlations_data else 'ontbreekt'})</div>
          </div>
        </div>
      </div>

      {limitations_html}
      {all_sources_details}
    </section>
    """


def render_html_page(
    config: PresentationConfig,
    causes_data: CausesReportData | None,
    reversals_data: ReversalsReportData | None,
    correlations_data: CorrelationReportData | None,
    gaps: list[DataGapNotice],
) -> str:
    """Bouw de volledige zelfstandige HTML5-pagina op basis van de ingelezen bronrapporten."""
    built_at = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")

    causes_count = len(causes_data.top_causes) if causes_data else 0
    causes_sources_total = (
        causes_data.total_web_sources + causes_data.total_scientific_sources if causes_data else 0
    )
    confirmed_reversals = (
        str(reversals_data.program_overview.confirmed_reversals_count)
        if reversals_data and reversals_data.program_overview.confirmed_reversals_count is not None
        else "Onbekend"
    )
    reversals_entries_count = len(reversals_data.reversals_overview) if reversals_data else 0
    correlations_count = len(correlations_data.top_correlations) if correlations_data else 0
    trials_count = len(reversals_data.clinical_trials) if reversals_data else 0

    causes_html = _render_causes_section(causes_data)
    reversals_html = _render_reversals_section(reversals_data)
    correlations_html = _render_correlations_section(correlations_data)
    trials_html = _render_trials_section(reversals_data.clinical_trials if reversals_data else [])
    transparency_html = _render_transparency_section(
        config, causes_data, reversals_data, correlations_data, gaps
    )

    return f"""<!DOCTYPE html>
<html lang="{_e(config.language)}">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1" />
  <title>{_e(config.page_title)}</title>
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
  </style>
</head>
<body>
  <nav class="topbar" aria-label="Hoofdnavigatie">
    <div class="topbar-inner">
      <div class="brand">ALS-Agent-Team · Onderzoeksoverzicht</div>
      <div class="view-switcher" role="group" aria-label="Toon sectie">
        <button type="button" class="view-btn active" data-view="all">Alles tonen</button>
        <button type="button" class="view-btn" data-view="causes">Alleen Oorzaken</button>
        <button type="button" class="view-btn" data-view="reversals">Alleen Reversals</button>
        <button type="button" class="view-btn" data-view="correlations">Alleen Correlaties</button>
      </div>
      <div class="nav-links">
        <a href="#oorzaken">Oorzaken</a>
        <a href="#reversals">Reversals</a>
        <a href="#correlaties">Top-10 Correlaties</a>
        <a href="#studies">Studies</a>
        <a href="#verantwoording">Lacunes &amp; Bronnen</a>
      </div>
    </div>
  </nav>

  <main class="container">
    <header class="hero">
      <span class="hero-tag">Gecombineerd brongestuurd rapport · Geen extra medische claims</span>
      <h1>{_e(config.page_title)}</h1>
      <p>{_e(config.page_subtitle)}</p>

      <div class="kpi-grid">
        <div class="kpi-card">
          <div class="kpi-label">Agent 1 · Mogelijke oorzaken</div>
          <div class="kpi-value">Top {causes_count}</div>
          <div class="kpi-sub">{causes_sources_total} geraadpleegde bronnen</div>
        </div>
        <div class="kpi-card">
          <div class="kpi-label">Agent 2 · Bevestigde ALS-reversals</div>
          <div class="kpi-value">{_e(confirmed_reversals)}</div>
          <div class="kpi-sub">Actuele teller via alsreversals.com</div>
        </div>
        <div class="kpi-card">
          <div class="kpi-label">Casus- &amp; cohortgroepen</div>
          <div class="kpi-value">{reversals_entries_count}</div>
          <div class="kpi-sub">Incl. expliciet niet-publieke dossiers</div>
        </div>
        <div class="kpi-card">
          <div class="kpi-label">Agent 3 · Correlaties voor herstel</div>
          <div class="kpi-value">Top {correlations_count}</div>
          <div class="kpi-sub">Gerangschikt op plausibiliteit</div>
        </div>
        <div class="kpi-card">
          <div class="kpi-label">ClinicalTrials.gov studies</div>
          <div class="kpi-value">{trials_count}</div>
          <div class="kpi-sub">ST.A.R.- &amp; R.O.A.R.-programma</div>
        </div>
      </div>
    </header>

    {causes_html}
    {reversals_html}
    {correlations_html}
    {trials_html}
    {transparency_html}

    <footer>
      <span>Gegenereerd door <strong>agents/web_presentatie</strong> op {_e(built_at)}</span>
      <span>Uitsluitend gebaseerd op <code>output/als_report.json</code>, <code>output/bedlack_reversals.json</code> en <code>output/correlatie_herstel.json</code></span>
    </footer>
  </main>

  <script>
    (function () {{
      // 1. Hoofdweergave-schakelaar (Alles / Oorzaken / Reversals / Correlaties)
      const viewButtons = document.querySelectorAll('[data-view]');
      const sections = document.querySelectorAll('[data-section]');
      viewButtons.forEach((btn) => {{
        btn.addEventListener('click', () => {{
          const target = btn.getAttribute('data-view');
          viewButtons.forEach((b) => b.classList.toggle('active', b === btn));
          sections.forEach((sec) => {{
            const kind = sec.getAttribute('data-section');
            sec.hidden = target !== 'all' && kind !== target;
          }});
        }});
      }});

      // 2. Oorzaken filteren op bewijsniveau + zoekterm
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

      // 3. Reversals filteren op type + zoekterm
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

      // 4. Correlaties filteren op zekerheidsniveau + zoekterm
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
</body>
</html>
"""
