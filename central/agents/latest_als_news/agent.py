"""Core logic of LatestALSNewsAgent: surfs live sources for up to 60 seconds and compiles 20-25 recent items."""

from __future__ import annotations

import re
import time
from collections.abc import Callable
from datetime import datetime, timedelta, timezone
from pathlib import Path

from .config import DEFAULT_INSTRUCTIONS_PATH, load_news_config
from .models import (
    CurationLabel,
    LatestALSNewsReport,
    NewsCategory,
    NewsItem,
    NewsStepLog,
)
from .tools import (
    ClinicalTrialsRecentTool,
    DDGSCommunityTool,
    DDGSNewsTool,
    PubMedRecentTool,
    RSSFeedTool,
    RawNewsEntry,
)

ProgressCallback = Callable[[str], None]

ALS_RELEVANCE_RE = re.compile(
    r"\b(als|amyotrophic\s+lateral\s+sclerosis|motor\s+neuron|lou\s+gehrig|sod1|c9orf72|tdp-?43|bedlack|healingals)\b",
    flags=re.IGNORECASE,
)


def _is_curated_domain(domain: str, curated_domains: tuple[str, ...]) -> bool:
    d = domain.lower().strip()
    if not d:
        return False
    return any(d == allowed or d.endswith(f".{allowed}") for allowed in curated_domains)


def _classify_category(entry: RawNewsEntry) -> NewsCategory:
    text = f"{entry.title} {entry.summary}".lower()
    if entry.source_channel == "ClinicalTrials.gov" or "clinical trial" in text or "phase 1" in text or "phase 2" in text or "phase 3" in text or "nct0" in text:
        return "Clinical Trials"
    if any(kw in text for kw in ("reversal", "reversals", "healingals", "experiment", "protocol", "supplement", "off-label", "anecdotal")):
        return "Reversals & Experiments"
    if entry.source_channel == "PubMed" or any(kw in text for kw in ("study finds", "researchers", "peer-reviewed", "biomarker", "gene therapy", "pubmed")):
        return "Research"
    return "News"


class LatestALSNewsAgent:
    """Time-bounded (~60s) daily ALS news & community postings monitoring agent."""

    def __init__(
        self,
        instructions_path: Path = DEFAULT_INSTRUCTIONS_PATH,
        max_duration_override: int | None = None,
        max_items_override: int | None = None,
        lookback_days_override: int | None = None,
    ) -> None:
        self.instructions_path = instructions_path
        self.max_duration_override = max_duration_override
        self.max_items_override = max_items_override
        self.lookback_days_override = lookback_days_override

        self.rss_tool = RSSFeedTool()
        self.pubmed_tool = PubMedRecentTool()
        self.trials_tool = ClinicalTrialsRecentTool()
        self.news_tool = DDGSNewsTool()
        self.community_tool = DDGSCommunityTool()

    def run(self, on_progress: ProgressCallback | None = None) -> LatestALSNewsReport:
        notify = on_progress or (lambda _msg: None)
        started = time.perf_counter()
        cfg = load_news_config(self.instructions_path)

        max_duration = self.max_duration_override if self.max_duration_override is not None else cfg.max_duration_seconds
        max_items = self.max_items_override if self.max_items_override is not None else cfg.max_items
        lookback_days = self.lookback_days_override if self.lookback_days_override is not None else cfg.lookback_days

        # Reserve 2 seconds at the end for deduplication & export
        deadline = started + max(10, max_duration - 2)
        now_utc = datetime.now(timezone.utc)
        cutoff_dt = now_utc - timedelta(days=lookback_days)

        steps: list[NewsStepLog] = []
        raw_entries: list[RawNewsEntry] = []

        def _time_left() -> float:
            return deadline - time.perf_counter()

        # 1. Curated RSS Feeds
        for feed_url in cfg.rss_feeds:
            if _time_left() <= 2.0:
                break
            t0 = time.perf_counter()
            notify(f"Surfing RSS feed: {feed_url}...")
            try:
                found = self.rss_tool.fetch(feed_url, timeout=min(12.0, max(4.0, _time_left())))
                raw_entries.extend(found)
                steps.append(
                    NewsStepLog(
                        step="RSS Feed",
                        tool="RSSFeedTool",
                        detail=feed_url,
                        items_found=len(found),
                        duration_seconds=round(time.perf_counter() - t0, 2),
                        status="ok" if found else "warning",
                    )
                )
            except Exception as exc:  # noqa: BLE001
                steps.append(
                    NewsStepLog(
                        step="RSS Feed",
                        tool="RSSFeedTool",
                        detail=f"{feed_url} ({type(exc).__name__})",
                        items_found=0,
                        duration_seconds=round(time.perf_counter() - t0, 2),
                        status="warning",
                    )
                )

        # 2. ClinicalTrials.gov recently updated ALS trials
        for query in cfg.clinical_trials_queries:
            if _time_left() <= 2.0:
                break
            t0 = time.perf_counter()
            notify("Checking ClinicalTrials.gov for recent ALS trial updates...")
            try:
                found = self.trials_tool.search(
                    query, max_results=10, timeout=min(12.0, max(4.0, _time_left()))
                )
                raw_entries.extend(found)
                steps.append(
                    NewsStepLog(
                        step="ClinicalTrials.gov",
                        tool="ClinicalTrialsRecentTool",
                        detail=f"Recent ALS updates ({query})",
                        items_found=len(found),
                        duration_seconds=round(time.perf_counter() - t0, 2),
                        status="ok" if found else "warning",
                    )
                )
            except Exception as exc:  # noqa: BLE001
                steps.append(
                    NewsStepLog(
                        step="ClinicalTrials.gov",
                        tool="ClinicalTrialsRecentTool",
                        detail=f"Query failed ({type(exc).__name__})",
                        items_found=0,
                        duration_seconds=round(time.perf_counter() - t0, 2),
                        status="warning",
                    )
                )

        # 3. PubMed recent publications (last 30 days)
        for query in cfg.pubmed_queries:
            if _time_left() <= 2.0:
                break
            t0 = time.perf_counter()
            notify(f"Checking PubMed for publications in the last {lookback_days} days...")
            try:
                found = self.pubmed_tool.search(
                    query,
                    lookback_days=lookback_days,
                    max_results=10,
                    timeout=min(12.0, max(4.0, _time_left())),
                )
                raw_entries.extend(found)
                steps.append(
                    NewsStepLog(
                        step="PubMed Recent",
                        tool="PubMedRecentTool",
                        detail=f"Last {lookback_days} days",
                        items_found=len(found),
                        duration_seconds=round(time.perf_counter() - t0, 2),
                        status="ok" if found else "warning",
                    )
                )
            except Exception as exc:  # noqa: BLE001
                steps.append(
                    NewsStepLog(
                        step="PubMed Recent",
                        tool="PubMedRecentTool",
                        detail=f"PubMed failed ({type(exc).__name__})",
                        items_found=0,
                        duration_seconds=round(time.perf_counter() - t0, 2),
                        status="warning",
                    )
                )

        # 4. DuckDuckGo News queries (curated + general news)
        for query in cfg.news_queries:
            if _time_left() <= 2.5:
                break
            t0 = time.perf_counter()
            notify(f"Surfing news: {query}...")
            try:
                found = self.news_tool.search(query, max_results=8)
                raw_entries.extend(found)
                steps.append(
                    NewsStepLog(
                        step="News Search",
                        tool="DDGSNewsTool",
                        detail=query,
                        items_found=len(found),
                        duration_seconds=round(time.perf_counter() - t0, 2),
                        status="ok" if found else "warning",
                    )
                )
            except Exception as exc:  # noqa: BLE001
                steps.append(
                    NewsStepLog(
                        step="News Search",
                        tool="DDGSNewsTool",
                        detail=f"{query} ({type(exc).__name__})",
                        items_found=0,
                        duration_seconds=round(time.perf_counter() - t0, 2),
                        status="warning",
                    )
                )
            if _time_left() > 3.0:
                time.sleep(0.4)

        # 5. Community, Reversals & Experiments queries (Option B: broader postings, explicitly marked uncurated)
        for query in cfg.community_queries:
            if _time_left() <= 2.5:
                break
            t0 = time.perf_counter()
            notify(f"Surfing community & experiments: {query}...")
            try:
                found = self.community_tool.search(query, max_results=6)
                raw_entries.extend(found)
                steps.append(
                    NewsStepLog(
                        step="Community Search",
                        tool="DDGSCommunityTool",
                        detail=query,
                        items_found=len(found),
                        duration_seconds=round(time.perf_counter() - t0, 2),
                        status="ok" if found else "warning",
                    )
                )
            except Exception as exc:  # noqa: BLE001
                steps.append(
                    NewsStepLog(
                        step="Community Search",
                        tool="DDGSCommunityTool",
                        detail=f"{query} ({type(exc).__name__})",
                        items_found=0,
                        duration_seconds=round(time.perf_counter() - t0, 2),
                        status="warning",
                    )
                )
            if _time_left() > 3.0:
                time.sleep(0.4)

        # Deduplicate, filter to ALS-relevant + within lookback window, and classify curated vs community
        seen_urls: set[str] = set()
        seen_titles: set[str] = set()
        items: list[NewsItem] = []

        for raw in raw_entries:
            norm_url = raw.url.rstrip("/").lower()
            norm_title = re.sub(r"[^a-z0-9]+", "", raw.title.lower())[:70]
            if not norm_url or norm_url in seen_urls or (norm_title and norm_title in seen_titles):
                continue

            if not ALS_RELEVANCE_RE.search(f"{raw.title} {raw.summary} {raw.url}"):
                continue

            pub_dt = raw.published_dt
            if pub_dt is None:
                continue
            # Filter strictly to past lookback_days (allow slight timezone skew +1 day)
            if pub_dt < cutoff_dt or pub_dt > now_utc + timedelta(days=1):
                continue

            seen_urls.add(norm_url)
            if norm_title:
                seen_titles.add(norm_title)

            is_curated = _is_curated_domain(raw.domain, cfg.curated_domains)
            curation_label: CurationLabel = "Curated" if is_curated else "Community / Uncurated"
            category = _classify_category(raw)

            has_time = not (pub_dt.hour == 0 and pub_dt.minute == 0 and pub_dt.second == 0)
            if raw.source_channel == "Community Search":
                pub_display = f"{pub_dt.strftime('%Y-%m-%d')} (recent)"
            elif has_time:
                pub_display = pub_dt.strftime("%Y-%m-%d %H:%M UTC")
            else:
                pub_display = pub_dt.strftime("%Y-%m-%d")

            items.append(
                NewsItem(
                    title=raw.title,
                    summary=raw.summary,
                    published_at=pub_dt.strftime("%Y-%m-%dT%H:%M:%SZ"),
                    published_display=pub_display,
                    url=raw.url,
                    domain=raw.domain,
                    category=category,
                    is_curated=is_curated,
                    curation_label=curation_label,
                    source_channel=raw.source_channel,
                )
            )

        # Sort newest first, keeping up to max_items (ensure community items aren't drowned out if >25 total)
        items.sort(key=lambda x: x.published_at, reverse=True)
        selected = items[:max_items]

        curated_count = sum(1 for i in selected if i.is_curated)
        community_count = len(selected) - curated_count
        elapsed = round(time.perf_counter() - started, 2)

        return LatestALSNewsReport(
            instructions_file=str(cfg.path),
            lookback_days=lookback_days,
            max_duration_seconds=max_duration,
            actual_duration_seconds=elapsed,
            total_items=len(selected),
            curated_count=curated_count,
            community_count=community_count,
            items=selected,
            steps=steps,
        )
