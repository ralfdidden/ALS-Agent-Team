"""Internettoegangstools voor de ALS-onderzoeksagent (webzoeken, PubMed, Europe PMC, pagina-extractie)."""

from __future__ import annotations

import re
import time
import xml.etree.ElementTree as ET
from urllib.parse import urlparse

import httpx
from bs4 import BeautifulSoup
from ddgs import DDGS

from .models import SearchDocument

USER_AGENT = (
    "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/128.0.0.0 Safari/537.36 ALSResearchAgent/1.0"
)

AUTHORITATIVE_DOMAINS: tuple[str, ...] = (
    "ninds.nih.gov",
    "nih.gov",
    "ncbi.nlm.nih.gov",
    "pubmed.ncbi.nlm.nih.gov",
    "pmc.ncbi.nlm.nih.gov",
    "europepmc.org",
    "mayoclinic.org",
    "als.org",
    "als-centrum.nl",
    "stichtingals.nl",
    "als.nl",
    "hopkinsmedicine.org",
    "clevelandclinic.org",
    "mndassociation.org",
    "nature.com",
    "thelancet.com",
    "bmj.com",
    "nejm.org",
    "who.int",
    "wikipedia.org",
    "medlineplus.gov",
    "nhs.uk",
)


def extract_domain(url: str) -> str:
    """Extraheer een schone domeinnaam zonder 'www.' uit een URL."""
    try:
        netloc = urlparse(url).netloc.lower()
        return netloc.removeprefix("www.")
    except ValueError:
        return ""


def is_authoritative_domain(domain: str) -> bool:
    """Controleer of het domein een erkende medische of wetenschappelijke bron is."""
    return any(domain == auth or domain.endswith(f".{auth}") for auth in AUTHORITATIVE_DOMAINS)


class WebSearchTool:
    """Zoekt live op het internet via DDGS (multi-backend webzoekmachine)."""

    def __init__(self, timeout: int = 12) -> None:
        self.timeout = timeout

    def search(self, query: str, max_results: int = 8, region: str = "wt-wt") -> list[SearchDocument]:
        """Voer een live webzoekopdracht uit met automatische backend-fallback bij storingen."""
        raw_items: list[dict[str, object]] = []
        last_exc: Exception | None = None
        for idx, backend in enumerate(("auto", "brave", "yahoo")):
            if idx > 0:
                time.sleep(0.6)
            try:
                raw_items = (
                    DDGS(timeout=self.timeout).text(
                        query,
                        region=region,
                        safesearch="moderate",
                        max_results=max_results,
                        backend=backend,
                    )
                    or []
                )
                if raw_items:
                    break
            except Exception as exc:  # noqa: BLE001
                last_exc = exc
                continue

        if not raw_items and last_exc is not None:
            raise last_exc

        results: list[SearchDocument] = []
        for item in raw_items:
            url = str(item.get("href") or item.get("url") or "").strip()
            title = str(item.get("title") or "").strip()
            body = str(item.get("body") or item.get("snippet") or "").strip()
            if not url or not title:
                continue
            results.append(
                SearchDocument(
                    title=title,
                    url=url,
                    snippet=body,
                    source_type="web",
                    domain=extract_domain(url),
                    query=query,
                )
            )
        return results


class PubMedTool:
    """Raadpleegt de openbare NCBI PubMed E-utilities API voor peer-reviewed biomedische literatuur."""

    ESEARCH_URL = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/esearch.fcgi"
    EFETCH_URL = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/efetch.fcgi"

    def __init__(self, timeout: float = 12.0) -> None:
        self.timeout = timeout

    def search(self, query: str, max_results: int = 12) -> list[SearchDocument]:
        """Zoek PubMed-artikelen en haal titel, publicatiejaar en volledig abstract op."""
        headers = {"User-Agent": USER_AGENT}
        with httpx.Client(timeout=self.timeout, headers=headers, follow_redirects=True) as client:
            search_resp = client.get(
                self.ESEARCH_URL,
                params={
                    "db": "pubmed",
                    "term": query,
                    "retmax": str(max_results),
                    "sort": "relevance",
                    "retmode": "json",
                },
            )
            search_resp.raise_for_status()
            id_list: list[str] = search_resp.json().get("esearchresult", {}).get("idlist", [])
            if not id_list:
                return []

            fetch_resp = client.get(
                self.EFETCH_URL,
                params={
                    "db": "pubmed",
                    "id": ",".join(id_list),
                    "retmode": "xml",
                },
            )
            fetch_resp.raise_for_status()
            xml_text = fetch_resp.text

        return self._parse_pubmed_xml(xml_text, query)

    @staticmethod
    def _parse_pubmed_xml(xml_text: str, query: str) -> list[SearchDocument]:
        """Parseer PubMed XML-artikelen naar SearchDocument-objecten."""
        root = ET.fromstring(xml_text)
        documents: list[SearchDocument] = []

        for article in root.findall(".//PubmedArticle"):
            pmid = (article.findtext(".//MedlineCitation/PMID") or "").strip()
            title_el = article.find(".//Article/ArticleTitle")
            title = "".join(title_el.itertext()).strip().rstrip(".") if title_el is not None else ""
            if not pmid or not title:
                continue

            abstract_parts: list[str] = []
            for abs_el in article.findall(".//Article/Abstract/AbstractText"):
                chunk = "".join(abs_el.itertext()).strip()
                if chunk:
                    abstract_parts.append(chunk)
            abstract = re.sub(r"\s+", " ", " ".join(abstract_parts)).strip()

            year_str = (
                article.findtext(".//Article/Journal/JournalIssue/PubDate/Year")
                or article.findtext(".//Article/Journal/JournalIssue/PubDate/MedlineDate")
                or ""
            )
            year_match = re.search(r"\b(19|20)\d{2}\b", year_str)
            year = int(year_match.group(0)) if year_match else None

            documents.append(
                SearchDocument(
                    title=title,
                    url=f"https://pubmed.ncbi.nlm.nih.gov/{pmid}/",
                    snippet=abstract[:500],
                    full_text=abstract,
                    source_type="scientific",
                    domain="pubmed.ncbi.nlm.nih.gov",
                    year=year,
                    query=query,
                )
            )
        return documents


class EuropePMCTool:
    """Fallback-tool voor de openbare Europe PMC REST API."""

    ENDPOINT = "https://www.ebi.ac.uk/europepmc/webservices/rest/search"

    def __init__(self, timeout: float = 12.0) -> None:
        self.timeout = timeout

    def search(self, query: str, max_results: int = 10) -> list[SearchDocument]:
        """Zoek wetenschappelijke artikelen inclusief samenvattingen via Europe PMC."""
        params = {
            "query": query,
            "format": "json",
            "resultType": "core",
            "pageSize": str(max_results),
        }
        headers = {"User-Agent": USER_AGENT, "Accept": "application/json"}
        with httpx.Client(timeout=self.timeout, headers=headers, follow_redirects=True) as client:
            response = client.get(self.ENDPOINT, params=params)
            response.raise_for_status()
            payload = response.json()

        documents: list[SearchDocument] = []
        for entry in payload.get("resultList", {}).get("result", []):
            title = (entry.get("title") or "").strip().rstrip(".")
            abstract_raw = entry.get("abstractText") or ""
            abstract = self._clean_html_text(abstract_raw)
            pmid = entry.get("pmid")
            pmcid = entry.get("pmcid")
            doi = entry.get("doi")

            if pmid:
                url = f"https://pubmed.ncbi.nlm.nih.gov/{pmid}/"
                domain = "pubmed.ncbi.nlm.nih.gov"
            elif pmcid:
                url = f"https://europepmc.org/article/PMC/{pmcid}"
                domain = "europepmc.org"
            elif doi:
                url = f"https://doi.org/{doi}"
                domain = "doi.org"
            else:
                continue

            year_str = entry.get("pubYear")
            year = int(year_str) if year_str and str(year_str).isdigit() else None
            if not title:
                continue

            documents.append(
                SearchDocument(
                    title=title,
                    url=url,
                    snippet=abstract[:500],
                    full_text=abstract,
                    source_type="scientific",
                    domain=domain,
                    year=year,
                    query=query,
                )
            )
        return documents

    @staticmethod
    def _clean_html_text(text: str) -> str:
        """Verwijder inline XML/HTML-tags uit Europe PMC abstracts."""
        if not text:
            return ""
        cleaned = BeautifulSoup(text, "html.parser").get_text(" ", strip=True)
        return re.sub(r"\s+", " ", cleaned).strip()


class PageFetcherTool:
    """Haalt leesbare hoofdtekst op van geselecteerde webpagina's."""

    def __init__(self, timeout: float = 10.0, max_chars: int = 8000) -> None:
        self.timeout = timeout
        self.max_chars = max_chars

    def fetch_text(self, url: str) -> str:
        """Download een HTML-pagina en extraheer schone paragraaftekst."""
        if url.lower().endswith(".pdf"):
            return ""

        headers = {
            "User-Agent": USER_AGENT,
            "Accept": "text/html,application/xhtml+xml;q=0.9,*/*;q=0.8",
            "Accept-Language": "en-US,en;q=0.9,nl;q=0.8",
        }
        with httpx.Client(timeout=self.timeout, headers=headers, follow_redirects=True) as client:
            response = client.get(url)
            response.raise_for_status()
            content_type = response.headers.get("content-type", "").lower()
            if "text/html" not in content_type and "application/xhtml" not in content_type:
                return ""
            html = response.text

        soup = BeautifulSoup(html, "html.parser")
        for tag in soup(["script", "style", "noscript", "header", "footer", "nav", "aside", "form"]):
            tag.decompose()

        root = soup.find("main") or soup.find("article") or soup.body or soup
        paragraphs = [
            re.sub(r"\s+", " ", p.get_text(" ", strip=True))
            for p in root.find_all(["p", "li"])
        ]
        meaningful = [p for p in paragraphs if len(p) >= 40]
        text = "\n".join(meaningful)
        return text[: self.max_chars]
