"""Export Latest ALS News report to JSON, Markdown, standalone HTML (news.html), and Rich terminal summary."""

from __future__ import annotations

import html
from pathlib import Path

from rich import box
from rich.console import Console
from rich.markup import escape
from rich.panel import Panel
from rich.table import Table
from rich.text import Text

from .models import LatestALSNewsReport


def _e(value: str | int | float | None) -> str:
    return html.escape(str(value or ""), quote=True)


def write_json_report(report: LatestALSNewsReport, path: Path) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(report.model_dump_json(indent=2), encoding="utf-8")
    return path


def _md_cell(value: str) -> str:
    return value.replace("|", "\\|").replace("\n", " ").strip()


def format_markdown_report(report: LatestALSNewsReport) -> str:
    lines: list[str] = [
        "# Latest ALS News, Trials & Community Postings",
        "",
        f"- **Agent:** `{report.agent_name}`",
        f"- **Generated at:** {report.generated_at}",
        f"- **Window:** Last {report.lookback_days} days (surf time: {report.actual_duration_seconds:.1f}s / {report.max_duration_seconds}s budget)",
        f"- **Items collected:** **{report.total_items}** ({report.curated_count} Curated · {report.community_count} Community / Uncurated)",
        "",
        "| Timestamp | Curated? | Category | Title & Short Summary | Link |",
        "| --- | --- | --- | --- | --- |",
    ]
    for item in report.items:
        lines.append(
            f"| {_md_cell(item.published_display)} | **{_md_cell(item.curation_label)}** | "
            f"{_md_cell(item.category)} | **{_md_cell(item.title)}** — {_md_cell(item.summary)} | "
            f"[{_md_cell(item.domain or 'Link')}]({item.url}) |"
        )
    lines.extend(["", "---", "", f"*{report.disclaimer}*", ""])
    return "\n".join(lines)


def write_markdown_report(report: LatestALSNewsReport, path: Path) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(format_markdown_report(report), encoding="utf-8")
    return path


def render_news_html(report: LatestALSNewsReport, home_filename: str = "index.html") -> str:
    """Render the standalone news.html page matching the multi-page site's shared navigation & styling."""
    cat_counts: dict[str, int] = {}
    for item in report.items:
        cat_counts[item.category] = cat_counts.get(item.category, 0) + 1

    rows_html: list[str] = []
    for item in report.items:
        curation_cls = "badge-teal" if item.is_curated else "badge-amber"
        curation_key = "curated" if item.is_curated else "community"
        cat_key = item.category.lower().replace(" ", "_").replace("&", "and")
        row_cls = "" if item.is_curated else "row-community"
        search_blob = f"{item.title} {item.summary} {item.domain} {item.category} {item.curation_label}".lower()

        rows_html.append(
            f"""
            <tr data-news-item data-curation="{curation_key}" data-cat="{_e(cat_key)}" data-search="{_e(search_blob)}" class="{row_cls}">
              <td class="col-time">{_e(item.published_display)}</td>
              <td><span class="badge {curation_cls}">{_e(item.curation_label)}</span></td>
              <td><span class="badge badge-neutral">{_e(item.category)}</span></td>
              <td class="col-main">
                <div class="news-title">
                  <a href="{_e(item.url)}" target="_blank" rel="noopener noreferrer">{_e(item.title)}</a>
                </div>
                <div class="news-summary">{_e(item.summary)}</div>
              </td>
              <td class="col-link">
                <a class="ext-link" href="{_e(item.url)}" target="_blank" rel="noopener noreferrer">{_e(item.domain or 'Open')} ↗</a>
              </td>
            </tr>
            """
        )

    cat_buttons = "".join(
        f'<button type="button" class="filter-pill" data-news-filter="cat:{_e(cat.lower().replace(" ", "_").replace("&", "and"))}">'
        f"{_e(cat)} ({cnt})</button>"
        for cat, cnt in cat_counts.items()
    )

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1" />
  <title>Latest ALS News, Trials &amp; Postings — ALS-Agent-Team</title>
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
      --amber: #b45309;
      --amber-soft: #fffbeb;
      --amber-border: #fcd34d;
      --radius: 12px;
      --shadow: 0 2px 10px rgba(15, 23, 42, 0.05);
    }}
    * {{ box-sizing: border-box; }}
    body {{
      margin: 0;
      font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, Helvetica, Arial, sans-serif;
      background: var(--bg);
      color: var(--ink);
      line-height: 1.55;
    }}
    .topbar {{
      position: sticky;
      top: 0;
      z-index: 50;
      background: rgba(255, 255, 255, 0.94);
      backdrop-filter: blur(8px);
      border-bottom: 1px solid var(--border);
    }}
    .topbar-inner {{
      max-width: 1260px;
      margin: 0 auto;
      padding: 0.72rem 1.25rem;
      display: flex;
      flex-wrap: wrap;
      align-items: center;
      justify-content: space-between;
      gap: 0.75rem;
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
    .container {{
      max-width: 1260px;
      margin: 0 auto;
      padding: 1.6rem 1.25rem 3rem;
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
    .section-banner {{
      background: linear-gradient(135deg, #fff7ed 0%, #ffffff 100%);
      border: 1px solid var(--border);
      border-left: 5px solid #c2410c;
      border-radius: var(--radius);
      padding: 1.35rem 1.5rem;
      margin-bottom: 1.15rem;
      box-shadow: var(--shadow);
    }}
    .section-kicker {{
      display: block;
      font-size: 0.78rem;
      font-weight: 700;
      text-transform: uppercase;
      letter-spacing: 0.06em;
      color: #c2410c;
      margin-bottom: 0.25rem;
    }}
    .section-banner h1 {{
      margin: 0 0 0.35rem;
      font-size: 1.5rem;
      color: var(--ink);
    }}
    .section-meta {{
      margin: 0;
      font-size: 0.88rem;
      color: var(--ink-secondary);
    }}
    .callout {{
      background: var(--amber-soft);
      border: 1px solid var(--amber-border);
      border-left: 4px solid var(--amber);
      border-radius: 10px;
      padding: 0.85rem 1.05rem;
      font-size: 0.88rem;
      color: #78350f;
      margin-bottom: 1.15rem;
    }}
    .toolbar {{
      display: flex;
      flex-wrap: wrap;
      justify-content: space-between;
      align-items: center;
      gap: 0.75rem;
      margin-bottom: 1rem;
    }}
    .filter-group {{
      display: flex;
      flex-wrap: wrap;
      gap: 0.4rem;
    }}
    .filter-pill {{
      border: 1px solid var(--border);
      background: var(--surface);
      color: var(--ink-secondary);
      padding: 0.4rem 0.78rem;
      border-radius: 999px;
      font-size: 0.82rem;
      font-weight: 600;
      cursor: pointer;
    }}
    .filter-pill.active {{
      background: var(--ink);
      color: #ffffff;
      border-color: var(--ink);
    }}
    .search-box input {{
      width: 280px;
      max-width: 100%;
      padding: 0.48rem 0.85rem;
      border-radius: 999px;
      border: 1px solid var(--border);
      background: var(--surface);
      font-size: 0.86rem;
    }}
    .table-wrap {{
      background: var(--surface);
      border: 1px solid var(--border);
      border-radius: var(--radius);
      overflow-x: auto;
      box-shadow: var(--shadow);
    }}
    table {{
      width: 100%;
      border-collapse: collapse;
      font-size: 0.89rem;
    }}
    thead th {{
      text-align: left;
      padding: 0.8rem 0.9rem;
      background: var(--surface-soft);
      border-bottom: 1px solid var(--border);
      font-size: 0.78rem;
      text-transform: uppercase;
      letter-spacing: 0.04em;
      color: var(--muted);
      white-space: nowrap;
    }}
    tbody td {{
      padding: 0.85rem 0.9rem;
      border-bottom: 1px solid var(--border);
      vertical-align: top;
    }}
    tbody tr:last-child td {{ border-bottom: none; }}
    tbody tr.row-community {{ background: #fffdf7; }}
    .col-time {{
      white-space: nowrap;
      font-size: 0.82rem;
      color: var(--muted);
      font-variant-numeric: tabular-nums;
    }}
    .col-main {{
      min-width: 300px;
      max-width: 620px;
    }}
    .news-title a {{
      color: var(--ink);
      font-weight: 700;
      text-decoration: none;
    }}
    .news-title a:hover {{
      color: var(--blue);
      text-decoration: underline;
    }}
    .news-summary {{
      margin-top: 0.25rem;
      color: var(--ink-secondary);
      font-size: 0.85rem;
      line-height: 1.48;
    }}
    .col-link {{ white-space: nowrap; }}
    .ext-link {{
      color: var(--blue);
      text-decoration: none;
      font-weight: 600;
      font-size: 0.83rem;
    }}
    .ext-link:hover {{ text-decoration: underline; }}
    .badge {{
      display: inline-block;
      padding: 0.2rem 0.58rem;
      border-radius: 999px;
      font-size: 0.74rem;
      font-weight: 700;
      white-space: nowrap;
    }}
    .badge-teal {{
      background: var(--teal-soft);
      color: var(--teal);
      border: 1px solid var(--teal-border);
    }}
    .badge-amber {{
      background: var(--amber-soft);
      color: var(--amber);
      border: 1px solid var(--amber-border);
    }}
    .badge-neutral {{
      background: #f1f5f9;
      color: #334155;
      border: 1px solid #cbd5e1;
    }}
    .empty-msg {{
      text-align: center;
      color: var(--muted);
      padding: 1.5rem;
    }}
    footer {{
      margin-top: 2.2rem;
      padding-top: 1.1rem;
      border-top: 1px solid var(--border);
      font-size: 0.82rem;
      color: var(--muted);
      display: flex;
      flex-wrap: wrap;
      justify-content: space-between;
      gap: 0.5rem;
    }}
  </style>
</head>
<body>
  <nav class="topbar" aria-label="Main navigation">
    <div class="topbar-inner">
      <a class="brand-link" href="{_e(home_filename)}">ALS-Agent-Team · Research Overview</a>
      <div class="page-nav" role="navigation" aria-label="Pages">
        <a class="page-nav-link" href="{_e(home_filename)}">Overview</a>
        <a class="page-nav-link" href="pointers.html">Practical Pointers</a>
        <a class="page-nav-link" href="causes.html">Causes</a>
        <a class="page-nav-link" href="reversals.html">ALS Reversals</a>
        <a class="page-nav-link" href="treatments.html">Promising Treatments</a>
        <a class="page-nav-link" href="correlations.html">Correlations</a>
        <a class="page-nav-link active" href="news.html">Latest News</a>
        <a class="page-nav-link" href="transparency.html">Gaps &amp; Sources</a>
      </div>
    </div>
  </nav>

  <main class="container">
    <div class="back-bar">
      <a href="{_e(home_filename)}">← Back to Simple Overview</a>
      <span>Updated daily · Last run: {_e(report.generated_at)}</span>
    </div>

    <header class="section-banner">
      <span class="section-kicker">Daily Monitor · Latest ALS News, Trials &amp; Experiments</span>
      <h1>Latest ALS Postings (Last {report.lookback_days} Days)</h1>
      <p class="section-meta">
        Showing <strong>{report.total_items}</strong> recent items
        (<strong>{report.curated_count}</strong> Curated · <strong>{report.community_count}</strong> Community / Uncurated) ·
        Live surf duration: <strong>{report.actual_duration_seconds:.1f}s</strong>
      </p>
    </header>

    <div class="callout">
      <strong>Curated vs. Community / Uncurated:</strong>
      Items marked <strong>Curated</strong> come from peer-reviewed journals (PubMed), ClinicalTrials.gov, or established ALS/medical news outlets.
      Items marked <strong>Community / Uncurated</strong> come from broader web searches, blogs, or patient forums and are not medically reviewed.
    </div>

    <div class="toolbar">
      <div class="filter-group" role="group" aria-label="Filter latest ALS news">
        <button type="button" class="filter-pill active" data-news-filter="all">All ({report.total_items})</button>
        <button type="button" class="filter-pill" data-news-filter="curation:curated">Curated Only ({report.curated_count})</button>
        <button type="button" class="filter-pill" data-news-filter="curation:community">Community / Uncurated ({report.community_count})</button>
        {cat_buttons}
      </div>
      <div class="search-box">
        <input type="search" id="news-search" placeholder="Search title, summary, or domain..." aria-label="Search news" />
      </div>
    </div>

    <div class="table-wrap">
      <table>
        <thead>
          <tr>
            <th>Timestamp</th>
            <th>Source Type</th>
            <th>Category</th>
            <th>Title &amp; Short Summary</th>
            <th>Link</th>
          </tr>
        </thead>
        <tbody>
          {''.join(rows_html) if rows_html else '<tr><td colspan="5" class="empty-msg">No recent items found in this run.</td></tr>'}
        </tbody>
      </table>
    </div>
    <p class="empty-msg" id="news-empty" hidden>No postings match the active filter.</p>

    <footer>
      <span>Generated daily by <strong>central/agents/latest_als_news</strong> on {_e(report.generated_at)}</span>
      <span>{_e(report.disclaimer)}</span>
    </footer>
  </main>

  <script>
    (function () {{
      let activeFilter = 'all';
      const buttons = document.querySelectorAll('[data-news-filter]');
      const searchInput = document.getElementById('news-search');
      const rows = document.querySelectorAll('[data-news-item]');
      const emptyMsg = document.getElementById('news-empty');

      function applyFilters() {{
        const q = (searchInput ? searchInput.value : '').trim().toLowerCase();
        let visible = 0;
        rows.forEach((row) => {{
          const curation = row.getAttribute('data-curation') || '';
          const cat = row.getAttribute('data-cat') || '';
          const haystack = row.getAttribute('data-search') || '';
          let matchesPill = true;
          if (activeFilter.startsWith('curation:')) {{
            matchesPill = curation === activeFilter.slice(9);
          }} else if (activeFilter.startsWith('cat:')) {{
            matchesPill = cat === activeFilter.slice(4);
          }}
          const matchesQuery = !q || haystack.includes(q);
          const show = matchesPill && matchesQuery;
          row.hidden = !show;
          if (show) visible += 1;
        }});
        if (emptyMsg) emptyMsg.hidden = visible > 0;
      }}

      buttons.forEach((btn) => {{
        btn.addEventListener('click', () => {{
          activeFilter = btn.getAttribute('data-news-filter') || 'all';
          buttons.forEach((b) => b.classList.toggle('active', b === btn));
          applyFilters();
        }});
      }});
      if (searchInput) searchInput.addEventListener('input', applyFilters);
    }})();
  </script>
  <script data-goatcounter="https://als-agent-team.goatcounter.com/count" async src="https://gc.zgo.at/count.js"></script>
</body>
</html>
"""


def write_html_report(report: LatestALSNewsReport, path: Path, home_filename: str = "index.html") -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(render_news_html(report, home_filename=home_filename), encoding="utf-8")
    return path


def render_terminal_summary(
    report: LatestALSNewsReport,
    json_path: Path,
    md_path: Path,
    html_path: Path,
    console: Console | None = None,
) -> None:
    out = console or Console()
    header = Text()
    header.append("Latest ALS News, Trials & Community Postings\n", style="bold cyan")
    header.append(
        f"Items: {report.total_items} ({report.curated_count} Curated · {report.community_count} Community)  |  "
        f"Window: {report.lookback_days}d  |  Surf time: {report.actual_duration_seconds:.1f}s",
        style="dim",
    )
    out.print()
    out.print(Panel(header, title="[bold white]Latest ALS News Agent[/bold white]", border_style="cyan"))

    table = Table(
        title=f"Latest {report.total_items} ALS Postings (Newest First)",
        box=box.ROUNDED,
        header_style="bold green",
        expand=True,
    )
    table.add_column("Timestamp", style="dim", no_wrap=True)
    table.add_column("Source Type", no_wrap=True)
    table.add_column("Category", style="cyan", no_wrap=True)
    table.add_column("Title", style="bold white", ratio=4, overflow="fold")
    for item in report.items[:15]:
        cur_style = "[green]Curated[/green]" if item.is_curated else "[yellow]Community[/yellow]"
        table.add_row(
            escape(item.published_display),
            cur_style,
            escape(item.category),
            escape(item.title),
        )
    out.print(table)
    out.print()
    out.print(
        Panel(
            f"[bold green]JSON:[/bold green]     {escape(str(json_path))}\n"
            f"[bold green]Markdown:[/bold green] {escape(str(md_path))}\n"
            f"[bold green]HTML:[/bold green]     {escape(str(html_path))}",
            title="[bold white]Saved Output Files[/bold white]",
            border_style="green",
        )
    )
    out.print()
