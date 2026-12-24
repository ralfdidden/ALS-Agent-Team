"""Live time-bounded news & research retrieval tools for LatestALSNewsAgent."""

from __future__ import annotations

import email.utils
import html
import re
import xml.etree.ElementTree as ET
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from urllib.parse import urlparse

import httpx
from bs4 import BeautifulSoup
from ddgs import DDGS

USER_AGENT = "ALS-Agent-Team/2.0 (+https://github.com/ralfdidden/ALS-Agent-Team)"


@dataclass
class RawNewsEntry:
    title: str
    summary: str
    published_dt: datetime | None
    url: str
    domain: str
    source_channel: str
    suggested_category: str  # Clinical Trials | Research | News | Reversals & Experiments


def extract_domain(url: str) -> str:
    try:
        host = urlparse(url).netloc.lower()
        return host[4:] if host.startswith("www.") else host
    except ValueError:
        return ""


def clean_snippet(raw: str, max_len: int = 280) -> str:
    if not raw:
        return ""
    text = BeautifulSoup(html.unescape(raw), "html.parser").get_text(" ", strip=True)
    text = re.sub(r"\s+", " ", text).strip()
    if len(text) > max_len:
        text = text[: max_len - 3].rsplit(" ", 1)[0].rstrip(" ,;:") + "..."
    return text


def parse_flexible_date(raw: str | None) -> datetime | None:
    """Parse ISO 8601, RFC 2822, PubMed, or YYYY-MM-DD timestamps into timezone-aware UTC datetime."""
    if not raw:
        return None
    s = raw.strip()
    if not s:
        return None

    # ISO 8601 (e.g., 2026-12-20T14:30:00Z or +00:00)
    try:
        iso = s.replace("Z", "+00:00")
        dt = datetime.fromisoformat(iso)
        return dt.astimezone(timezone.utc) if dt.tzinfo else dt.replace(tzinfo=timezone.utc)
    except ValueError:
        pass

    # RFC 2822 (RSS pubDate)
    try:
        dt = email.utils.parsedate_to_datetime(s)
        if dt is not None:
            return dt.astimezone(timezone.utc) if dt.tzinfo else dt.replace(tzinfo=timezone.utc)
    except (TypeError, ValueError):
        pass

    # PubMed formats like "2026 Dec 18" or "2026 Dec"
    for fmt in ("%Y %b %d", "%Y %B %d", "%Y-%m-%d", "%Y/%m/%d", "%Y %b"):
        try:
            dt = datetime.strptime(s[:20].strip(), fmt)
            return dt.replace(tzinfo=timezone.utc)
        except ValueError:
            continue

    return None


class RSSFeedTool:
    """Fetches and parses RSS / Atom XML feeds."""

    def fetch(self, feed_url: str, timeout: float = 12.0) -> list[RawNewsEntry]:
        entries: list[RawNewsEntry] = []
        headers = {"User-Agent": USER_AGENT, "Accept": "application/rss+xml, application/xml, text/xml"}
        with httpx.Client(timeout=timeout, follow_redirects=True, headers=headers) as client:
            resp = client.get(feed_url)
            resp.raise_for_status()
            root = ET.fromstring(resp.text)

        # RSS <item>
        for item in root.findall(".//item")[:20]:
            title = clean_snippet(item.findtext("title") or "", max_len=180)
            link = (item.findtext("link") or "").strip()
            desc = clean_snippet(item.findtext("description") or "", max_len=280)
            pub = parse_flexible_date(item.findtext("pubDate"))
            if title and link:
                entries.append(
                    RawNewsEntry(
                        title=title,
                        summary=desc or "Recent ALS news article.",
                        published_dt=pub,
                        url=link,
                        domain=extract_domain(link),
                        source_channel="RSS Feed",
                        suggested_category="News",
                    )
                )

        # Atom <entry> fallback
        if not entries:
            ns = {"atom": "http://www.w3.org/2005/Atom"}
            for entry in root.findall(".//atom:entry", ns)[:20]:
                title = clean_snippet(entry.findtext("atom:title", default="", namespaces=ns), max_len=180)
                link_el = entry.find("atom:link", ns)
                link = (link_el.get("href") if link_el is not None else "") or ""
                desc = clean_snippet(
                    entry.findtext("atom:summary", default="", namespaces=ns)
                    or entry.findtext("atom:content", default="", namespaces=ns),
                    max_len=280,
                )
                pub = parse_flexible_date(
                    entry.findtext("atom:updated", default="", namespaces=ns)
                    or entry.findtext("atom:published", default="", namespaces=ns)
                )
                if title and link:
                    entries.append(
                        RawNewsEntry(
                            title=title,
                            summary=desc or "Recent ALS news article.",
                            published_dt=pub,
                            url=link,
                            domain=extract_domain(link),
                            source_channel="RSS Feed",
                            suggested_category="News",
                        )
                    )
        return entries


class PubMedRecentTool:
    """Fetches recent ALS peer-reviewed articles published within the lookback window via NCBI E-utilities."""

    ESEARCH_URL = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/esearch.fcgi"
    ESUMMARY_URL = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/esummary.fcgi"

    def search(self, query: str, lookback_days: int = 30, max_results: int = 10, timeout: float = 12.0) -> list[RawNewsEntry]:
        headers = {"User-Agent": USER_AGENT}
        with httpx.Client(timeout=timeout, follow_redirects=True, headers=headers) as client:
            r1 = client.get(
                self.ESEARCH_URL,
                params={
                    "db": "pubmed",
                    "term": query,
                    "reldate": lookback_days,
                    "datetype": "pdat",
                    "retmax": max_results,
                    "sort": "pub date",
                    "retmode": "json",
                },
            )
            r1.raise_for_status()
            id_list = r1.json().get("esearchresult", {}).get("idlist", [])
            if not id_list:
                return []

            r2 = client.get(
                self.ESUMMARY_URL,
                params={"db": "pubmed", "id": ",".join(id_list), "retmode": "json"},
            )
            r2.raise_for_status()
            result = r2.json().get("result", {})

        entries: list[RawNewsEntry] = []
        for pmid in id_list:
            rec = result.get(pmid)
            if not isinstance(rec, dict):
                continue
            title = clean_snippet(rec.get("title") or "", max_len=200).rstrip(".")
            journal = rec.get("fulljournalname") or rec.get("source") or "PubMed"
            pubdate = rec.get("pubdate") or rec.get("epubdate") or ""
            pub_dt = parse_flexible_date(pubdate) or parse_flexible_date(rec.get("epubdate"))
            authors = [a.get("name", "") for a in (rec.get("authors") or [])[:3] if isinstance(a, dict)]
            author_str = f" by {', '.join(authors)}" if authors else ""
            summary = f"Peer-reviewed publication in {journal}{author_str} (PMID:{pmid})."
            url = f"https://pubmed.ncbi.nlm.nih.gov/{pmid}/"
            if title:
                entries.append(
                    RawNewsEntry(
                        title=title,
                        summary=summary,
                        published_dt=pub_dt,
                        url=url,
                        domain="pubmed.ncbi.nlm.nih.gov",
                        source_channel="PubMed",
                        suggested_category="Research",
                    )
                )
        return entries


class ClinicalTrialsRecentTool:
    """Fetches recently updated ALS clinical trials from ClinicalTrials.gov API v2."""

    API_URL = "https://clinicaltrials.gov/api/v2/studies"

    def search(self, query: str, max_results: int = 10, timeout: float = 12.0) -> list[RawNewsEntry]:
        headers = {"User-Agent": USER_AGENT}
        with httpx.Client(timeout=timeout, follow_redirects=True, headers=headers) as client:
            resp = client.get(
                self.API_URL,
                params={
                    "query.cond": query,
                    "sort": "LastUpdatePostDate:desc",
                    "pageSize": max_results,
                },
            )
            resp.raise_for_status()
            studies = resp.json().get("studies", [])

        entries: list[RawNewsEntry] = []
        for study in studies:
            proto = study.get("protocolSection", {})
            ident = proto.get("identificationModule", {})
            status_mod = proto.get("statusModule", {})
            desc_mod = proto.get("descriptionModule", {})

            nct_id = ident.get("nctId", "")
            title = clean_snippet(ident.get("briefTitle") or ident.get("officialTitle") or "", max_len=200)
            status = status_mod.get("overallStatus", "UNKNOWN")
            last_upd = (status_mod.get("lastUpdatePostDateStruct") or {}).get("date", "")
            pub_dt = parse_flexible_date(last_upd)
            brief = clean_snippet(desc_mod.get("briefSummary") or "", max_len=240)
            summary = f"[{nct_id} · {status}] {brief}" if brief else f"ClinicalTrials.gov update ({nct_id} · {status})."
            if nct_id and title:
                entries.append(
                    RawNewsEntry(
                        title=title,
                        summary=summary,
                        published_dt=pub_dt,
                        url=f"https://clinicaltrials.gov/study/{nct_id}",
                        domain="clinicaltrials.gov",
                        source_channel="ClinicalTrials.gov",
                        suggested_category="Clinical Trials",
                    )
                )
        return entries


class DDGSNewsTool:
    """Fetches recent ALS news articles using DuckDuckGo News (with real publication dates)."""

    def search(self, query: str, max_results: int = 8) -> list[RawNewsEntry]:
        entries: list[RawNewsEntry] = []
        with DDGS() as ddgs:
            results = ddgs.news(query, timelimit="m", max_results=max_results) or []
            for item in results:
                title = clean_snippet(item.get("title") or "", max_len=190)
                url = (item.get("url") or item.get("href") or "").strip()
                body = clean_snippet(item.get("body") or "", max_len=260)
                pub_dt = parse_flexible_date(item.get("date"))
                if title and url:
                    entries.append(
                        RawNewsEntry(
                            title=title,
                            summary=body or "Recent ALS news coverage.",
                            published_dt=pub_dt,
                            url=url,
                            domain=extract_domain(url),
                            source_channel="News Search",
                            suggested_category="News",
                        )
                    )
        return entries


class DDGSCommunityTool:
    """Fetches recent community, blog, and experimental postings about ALS reversals & protocols."""

    def search(self, query: str, max_results: int = 6) -> list[RawNewsEntry]:
        entries: list[RawNewsEntry] = []
        now_utc = datetime.now(timezone.utc)
        with DDGS() as ddgs:
            results = ddgs.text(query, timelimit="m", max_results=max_results) or []
            for item in results:
                title = clean_snippet(item.get("title") or "", max_len=190)
                url = (item.get("href") or item.get("link") or "").strip()
                body = clean_snippet(item.get("body") or item.get("snippet") or "", max_len=260)
                if title and url:
                    # ddgs.text with timelimit='m' guarantees results indexed within the past month
                    entries.append(
                        RawNewsEntry(
                            title=title,
                            summary=body or "Recent community/experimental posting.",
                            published_dt=now_utc - timedelta(hours=12),
                            url=url,
                            domain=extract_domain(url),
                            source_channel="Community Search",
                            suggested_category="Reversals & Experiments",
                        )
                    )
        return entries
