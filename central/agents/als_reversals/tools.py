"""Live retrieval tools for HealingALS directory, ALS Winners (alswinners.com), Dr. Bedlack's registry cross-reference, and supplementary web search."""

from __future__ import annotations

import re
from dataclasses import dataclass
from urllib.parse import urljoin, urlparse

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


class ALSWinnerTool:
    """Fetches documented ALS recovery approaches live from alswinners.com (Kim Cherry's protocol + Other's Success)."""

    KIM_PROTOCOL_PATHS: tuple[str, ...] = (
        "/our-program.html",
        "/check-list.html",
        "/supplements.html",
        "/ozoneewot.html",
    )

    def __init__(self, timeout: float = 25.0) -> None:
        self.timeout = timeout

    @staticmethod
    def _extract_main_lines(html_text: str) -> list[str]:
        soup = BeautifulSoup(html_text, "html.parser")
        main = soup.find(id="wsite-content") or soup.find("div", class_="wsite-section-content") or soup.body
        if main is None:
            return []
        for tag in main(["script", "style", "nav", "iframe"]):
            tag.decompose()
        raw = main.get_text("\n", strip=True)
        return [re.sub(r"\s+", " ", ln.replace("\xa0", " ")).strip() for ln in raw.splitlines() if ln.strip()]

    @staticmethod
    def _heading_matches_name(line: str, listed_name: str) -> bool:
        """Match a section heading line on others-success.html against a name from its top directory list."""
        low_line = re.sub(r"[^a-z0-9\s]", " ", line.lower())
        low_line = re.sub(r"\s+", " ", low_line).strip()
        low_name = re.sub(r"[^a-z0-9\s]", " ", listed_name.lower())
        low_name = re.sub(r"\s+", " ", low_name).strip()
        if not low_line or not low_name or len(line) > 70:
            return False
        if low_line == low_name or low_line.startswith(low_name + " "):
            return True
        name_tokens = [t for t in low_name.split() if t not in {"dr", "mr", "mrs", "ms"}]
        if len(name_tokens) >= 2 and all(t in low_line.split() for t in name_tokens):
            return True
        return False

    def _parse_others_success(self, html_text: str, page_url: str) -> list[dict]:
        lines = self._extract_main_lines(html_text)
        if not lines:
            return []

        # Collect the directory list of names at the top of others-success.html
        listed_names: list[str] = []
        body_start_idx = 0
        in_toc = False
        for idx, ln in enumerate(lines):
            low = ln.lower()
            if "winning the als fight" in low:
                in_toc = True
                continue
            if not in_toc:
                continue
            if "healingals.org" in low or "excellent source" in low:
                body_start_idx = idx + 1
                break
            if listed_names and self._heading_matches_name(ln, listed_names[0]):
                body_start_idx = idx
                break
            if 3 <= len(ln) <= 50 and not ln.lower().startswith("http"):
                listed_names.append(ln)

        if not listed_names:
            return []

        # Split the body into per-person sections using the directory names
        sections: list[tuple[str, list[str]]] = []
        current_name: str | None = None
        current_lines: list[str] = []
        remaining_names = list(listed_names)

        for ln in lines[body_start_idx:]:
            matched_name: str | None = None
            for cand in remaining_names:
                if self._heading_matches_name(ln, cand):
                    matched_name = cand
                    break
            if matched_name is not None:
                if current_name is not None:
                    sections.append((current_name, current_lines))
                # Preserve fuller heading name (e.g. "Bernardo Pinto Coelho", "Joyce Brown, PhD, ND")
                cleaned_heading = re.sub(r"\s*\(Something\)\s*", "", ln, flags=re.I).strip()
                current_name = cleaned_heading or matched_name
                current_lines = []
                remaining_names.remove(matched_name)
                continue
            if current_name is not None:
                current_lines.append(ln)

        if current_name is not None:
            sections.append((current_name, current_lines))

        entries: list[dict] = []
        for name, body_lines in sections:
            text = "\n".join(body_lines).strip()
            entries.append(
                {
                    "name": name,
                    "text": text,
                    "url": page_url,
                    "category": "ALS Winners — Documented Recovery",
                }
            )
        return entries

    def fetch_all_individuals(
        self,
        base_url: str = "https://www.alswinners.com/",
        others_url: str = "https://www.alswinners.com/others-success.html",
    ) -> list[dict]:
        """Fetch Kim Cherry's documented protocol and all individuals listed on alswinners.com/others-success.html."""
        entries: list[dict] = []
        headers = {"User-Agent": USER_AGENT}
        with httpx.Client(timeout=self.timeout, follow_redirects=True, headers=headers) as client:
            # 1. Kim Cherry's own documented protocol across core pages
            kim_chunks: list[str] = []
            for path in self.KIM_PROTOCOL_PATHS:
                url = urljoin(base_url, path)
                try:
                    resp = client.get(url)
                    if resp.status_code == 200:
                        lines = self._extract_main_lines(resp.text)
                        if lines:
                            kim_chunks.append(" ".join(lines[:60]))
                except Exception:  # noqa: BLE001
                    continue

            if kim_chunks:
                entries.append(
                    {
                        "name": "Kim Cherry",
                        "text": (
                            "Diagnosed with bulbar ALS in November 2011. "
                            + "\n".join(kim_chunks)
                        ),
                        "url": urljoin(base_url, "/our-program.html"),
                        "category": "ALS Winners — Documented Recovery",
                    }
                )

            # 2. Other individuals featured on /others-success.html
            resp_others = client.get(others_url)
            resp_others.raise_for_status()
            entries.extend(self._parse_others_success(resp_others.text, others_url))

        return entries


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
