"""Live retrieval tools for HealingALS directory, Dr. Bedlack's registry cross-reference, and supplementary web search."""

from __future__ import annotations

import re
from dataclasses import dataclass
from urllib.parse import urlparse

import httpx
from bs4 import BeautifulSoup
from ddgs import DDGS

USER_AGENT = "ALS-Agent-Team/2.0 (+https://github.com/ralfdidden/ALS-Agent-Team)"


@dataclass
class WebSearchHit:
    title: str
    url: str
    domain: str
    snippet: str


def extract_domain(url: str) -> str:
    try:
        host = urlparse(url).netloc.lower()
        return host[4:] if host.startswith("www.") else host
    except ValueError:
        return ""


class HealingALSTool:
    """Fetches all individual ALS reversal entries live from HealingALS via its WordPress REST API."""

    def __init__(self, timeout: float = 25.0) -> None:
        self.timeout = timeout

    def fetch_all_individuals(self, api_url: str) -> list[dict]:
        """Retrieve all pages of the `alsreversals` custom post type from healingals.org."""
        all_items: list[dict] = []
        page = 1
        headers = {
            "User-Agent": USER_AGENT,
            "Accept": "application/json",
        }
        with httpx.Client(timeout=self.timeout, follow_redirects=True, headers=headers) as client:
            while True:
                resp = client.get(api_url, params={"per_page": 100, "page": page})
                resp.raise_for_status()
                batch = resp.json()
                if not isinstance(batch, list) or not batch:
                    break
                all_items.extend(batch)
                total_pages = int(resp.headers.get("X-WP-TotalPages", "1") or "1")
                if page >= total_pages:
                    break
                page += 1
        return all_items


class BedlackReferenceTool:
    """Fetches Dr. Richard Bedlack's live confirmed reversals count from alsreversals.com as a cross-reference."""

    def __init__(self, timeout: float = 20.0) -> None:
        self.timeout = timeout

    def fetch_confirmed_count(self, url: str = "https://alsreversals.com/") -> int | None:
        headers = {"User-Agent": USER_AGENT}
        try:
            with httpx.Client(timeout=self.timeout, follow_redirects=True, headers=headers) as client:
                resp = client.get(url)
                resp.raise_for_status()
                soup = BeautifulSoup(resp.text, "html.parser")
                text = soup.get_text(" ", strip=True)
        except Exception:  # noqa: BLE001
            return None

        patterns = [
            r"\b(\d{2,3})\s+confirmed\s+als\s+reversals?\b",
            r"confirmed\s+als\s+reversals?\s*[:\-–]?\s*(\d{2,3})\b",
            r"\b(\d{2,3})\s+als\s+reversals?\s+(?:have\s+been\s+)?confirmed\b",
        ]
        for pat in patterns:
            match = re.search(pat, text, flags=re.IGNORECASE)
            if match:
                return int(match.group(1))
        return None


class WebSearchTool:
    """Supplementary web search for HealingALS individuals whose profile lacks recovery approach details."""

    def search(self, query: str, max_results: int = 4) -> list[WebSearchHit]:
        hits: list[WebSearchHit] = []
        with DDGS() as ddgs:
            results = ddgs.text(query, max_results=max_results) or []
            for item in results:
                url = (item.get("href") or item.get("link") or "").strip()
                title = (item.get("title") or "").strip()
                snippet = (item.get("body") or item.get("snippet") or "").strip()
                if not url or not title:
                    continue
                hits.append(
                    WebSearchHit(
                        title=title,
                        url=url,
                        domain=extract_domain(url),
                        snippet=snippet,
                    )
                )
        return hits
