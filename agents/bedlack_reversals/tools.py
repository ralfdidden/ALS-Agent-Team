"""Zelfstandige internettools voor de Bedlack ALS Reversals onderzoeksagent."""

from __future__ import annotations

import re
import time
import xml.etree.ElementTree as ET
from urllib.parse import urlparse

import httpx
from bs4 import BeautifulSoup
from ddgs import DDGS

from .models import ClinicalTrialInfo, ProgramOverview, SourceDocument

USER_AGENT = (
    "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/128.0.0.0 Safari/537.36 BedlackReversalsAgent/1.0"
)


def extract_domain(url: str) -> str:
    """Extraheer domeinnaam zonder 'www.'."""
    try:
        return urlparse(url).netloc.lower().removeprefix("www.")
    except ValueError:
        return ""


def is_preferred_domain(domain: str, preferred_domains: tuple[str, ...]) -> bool:
    """Controleer of het domein behoort tot de voorkeursbronnen uit instructies.md."""
    return any(domain == pref or domain.endswith(f".{pref}") for pref in preferred_domains)


def _clean_whitespace(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip()


class OfficialSiteTool:
    """Leest officiële startpagina's (zoals alsreversals.com) en extraheert live programmagegevens."""

    def __init__(self, timeout: float = 12.0) -> None:
        self.timeout = timeout

    def fetch_seed_pages(
        self,
        urls: tuple[str, ...],
    ) -> tuple[list[SourceDocument], ProgramOverview]:
        """Haal alle officiële start-URL's op en parseer live teller, uitleg en ROAR-trials."""
        documents: list[SourceDocument] = []
        overview = ProgramOverview()
        headers = {
            "User-Agent": USER_AGENT,
            "Accept": "text/html,application/xhtml+xml;q=0.9,*/*;q=0.8",
        }

        with httpx.Client(timeout=self.timeout, headers=headers, follow_redirects=True) as client:
            for url in urls:
                try:
                    resp = client.get(url)
                    resp.raise_for_status()
                except Exception:  # noqa: BLE001
                    continue

                html = resp.text
                soup = BeautifulSoup(html, "html.parser")
                title = _clean_whitespace(soup.title.get_text(" ", strip=True)) if soup.title else url

                # Live teller op alsreversals.com (bijv. <div class="clb-counter-raw-number" akhi="66">)
                if overview.confirmed_reversals_count is None:
                    counter_el = soup.find(class_=re.compile(r"clb-counter-raw-number"))
                    if counter_el is not None:
                        raw_val = (
                            counter_el.get("akhi")
                            or counter_el.get("data-to")
                            or counter_el.get_text(strip=True)
                        )
                        if raw_val and str(raw_val).isdigit() and int(str(raw_val)) > 0:
                            overview.confirmed_reversals_count = int(str(raw_val))
                            overview.confirmed_count_source_url = url

                # Parseer gestructureerde secties van ST.A.R. en R.O.A.R. pagina's
                if "st-a-r-program" in url.lower():
                    self._parse_star_page(soup, overview)
                if "r-o-a-r-program" in url.lower():
                    self._parse_roar_page(soup, overview)

                # Schone hoofdtekst voor analyse
                for tag in soup(["script", "style", "noscript", "nav", "footer", "header", "form"]):
                    tag.decompose()
                root = soup.find("main") or soup.find("article") or soup.body or soup
                paragraphs = [
                    _clean_whitespace(el.get_text(" ", strip=True))
                    for el in root.find_all(["h1", "h2", "h3", "p", "li"])
                ]
                clean_text = "\n".join(p for p in paragraphs if len(p) >= 20)[:10000]

                documents.append(
                    SourceDocument(
                        title=title,
                        url=url,
                        source_type="official_site",
                        domain=extract_domain(url),
                        snippet=clean_text[:500],
                        full_text=clean_text,
                        query="official_seed_url",
                    )
                )

        return documents, overview

    @staticmethod
    def _parse_star_page(soup: BeautifulSoup, overview: ProgramOverview) -> None:
        """Extraheer live definitie, 4 mogelijke verklaringen en samenwerkingen van de ST.A.R.-pagina."""
        main_el = soup.find("main") or soup.body or soup
        current_section: str | None = None
        definition_parts: list[str] = []

        for el in main_el.find_all(["h2", "h3", "h4", "p", "li"]):
            txt = _clean_whitespace(el.get_text(" ", strip=True))
            if not txt:
                continue

            if el.name in ("h2", "h3", "h4"):
                low = txt.lower()
                if "how we define" in low:
                    current_section = "definition"
                elif "possible explanations" in low:
                    current_section = "explanations"
                elif "collaborations" in low:
                    current_section = "collaborations"
                else:
                    current_section = None
                continue

            # Sla tekst over die deel is van een geneste lijst als de ouder-tag al gepakt wordt
            if current_section == "definition" and el.name in ("p", "li"):
                if txt not in definition_parts and len(txt) >= 15:
                    definition_parts.append(txt)
            elif current_section == "explanations" and el.name == "li":
                if txt not in overview.proposed_explanations and len(txt) >= 10:
                    overview.proposed_explanations.append(txt)
            elif current_section == "collaborations" and el.name == "li":
                if txt not in overview.collaborations and len(txt) >= 10:
                    overview.collaborations.append(txt)

        if definition_parts and not overview.official_definition:
            overview.official_definition = " ".join(definition_parts)[:600]

    @staticmethod
    def _parse_roar_page(soup: BeautifulSoup, overview: ProgramOverview) -> None:
        """Extraheer genoemde R.O.A.R.-trials rechtstreeks van de officiële R.O.A.R.-pagina."""
        skip_labels = {
            "about",
            "r.o.a.r. program",
            "st.a.r. program",
            "contact",
            "sponsors",
            "als reversals",
            "skip to main content",
            "search",
            "code the dream",
        }
        main_el = soup.find("main") or soup.body or soup
        for a in main_el.find_all("a", href=True):
            label = _clean_whitespace(a.get_text(" ", strip=True))
            href = str(a["href"]).strip()
            if not label or label.lower() in skip_labels or href.startswith("#"):
                continue
            if any(token in href.lower() for token in (".pdf", "doi", "wiley", "pubmed", "clinicaltrials")):
                entry = f"{label} ({href})"
                if entry not in overview.roar_trials_listed:
                    overview.roar_trials_listed.append(entry)


class PubMedTool:
    """Raadpleegt NCBI PubMed E-utilities voor peer-reviewed artikelen en volledige abstracts."""

    ESEARCH_URL = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/esearch.fcgi"
    EFETCH_URL = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/efetch.fcgi"

    def __init__(self, timeout: float = 12.0) -> None:
        self.timeout = timeout

    def search(self, query: str, max_results: int = 15) -> list[SourceDocument]:
        """Zoek PubMed-artikelen en retourneer SourceDocument-objecten met abstracts."""
        headers = {"User-Agent": USER_AGENT}
        with httpx.Client(timeout=self.timeout, headers=headers, follow_redirects=True) as client:
            s_resp = client.get(
                self.ESEARCH_URL,
                params={
                    "db": "pubmed",
                    "term": query,
                    "retmax": str(max_results),
                    "sort": "relevance",
                    "retmode": "json",
                },
            )
            s_resp.raise_for_status()
            ids: list[str] = s_resp.json().get("esearchresult", {}).get("idlist", [])
            if not ids:
                return []

            f_resp = client.get(
                self.EFETCH_URL,
                params={"db": "pubmed", "id": ",".join(ids), "retmode": "xml"},
            )
            f_resp.raise_for_status()
            xml_text = f_resp.text

        return self._parse_xml(xml_text, query)

    @staticmethod
    def _parse_xml(xml_text: str, query: str) -> list[SourceDocument]:
        root = ET.fromstring(xml_text)
        docs: list[SourceDocument] = []
        for art in root.findall(".//PubmedArticle"):
            pmid = (art.findtext(".//MedlineCitation/PMID") or "").strip()
            title_el = art.find(".//Article/ArticleTitle")
            title = _clean_whitespace("".join(title_el.itertext())).rstrip(".") if title_el is not None else ""
            if not pmid or not title:
                continue

            abstract_parts = [
                _clean_whitespace("".join(el.itertext()))
                for el in art.findall(".//Article/Abstract/AbstractText")
            ]
            abstract = " ".join(part for part in abstract_parts if part)

            year_raw = (
                art.findtext(".//Article/Journal/JournalIssue/PubDate/Year")
                or art.findtext(".//Article/Journal/JournalIssue/PubDate/MedlineDate")
                or ""
            )
            ym = re.search(r"\b(19|20)\d{2}\b", year_raw)
            year = int(ym.group(0)) if ym else None

            docs.append(
                SourceDocument(
                    title=title,
                    url=f"https://pubmed.ncbi.nlm.nih.gov/{pmid}/",
                    source_type="pubmed",
                    domain="pubmed.ncbi.nlm.nih.gov",
                    year=year,
                    pmid=pmid,
                    snippet=abstract[:500],
                    full_text=abstract,
                    query=query,
                )
            )
        return docs


class ClinicalTrialsTool:
    """Raadpleegt ClinicalTrials.gov REST API v2 voor ST.A.R.- en R.O.A.R.-studies."""

    ENDPOINT = "https://clinicaltrials.gov/api/v2/studies"

    def __init__(self, timeout: float = 12.0) -> None:
        self.timeout = timeout

    def search(self, query: str, max_results: int = 15) -> tuple[list[ClinicalTrialInfo], list[SourceDocument]]:
        """Zoek klinische trials en retourneer gestructureerde trial-info + SourceDocuments."""
        headers = {"User-Agent": USER_AGENT, "Accept": "application/json"}
        with httpx.Client(timeout=self.timeout, headers=headers, follow_redirects=True) as client:
            resp = client.get(
                self.ENDPOINT,
                params={"query.term": query, "pageSize": str(max_results)},
            )
            resp.raise_for_status()
            payload = resp.json()

        trials: list[ClinicalTrialInfo] = []
        docs: list[SourceDocument] = []
        for study in payload.get("studies", []):
            proto = study.get("protocolSection", {})
            ident = proto.get("identificationModule", {})
            nct_id = (ident.get("nctId") or "").strip()
            title = (ident.get("briefTitle") or ident.get("officialTitle") or "").strip()
            status = (proto.get("statusModule", {}).get("overallStatus") or "UNKNOWN").strip()
            brief_summary = _clean_whitespace(
                proto.get("descriptionModule", {}).get("briefSummary") or ""
            )
            if not nct_id or not title:
                continue

            url = f"https://clinicaltrials.gov/study/{nct_id}"
            trials.append(
                ClinicalTrialInfo(
                    nct_id=nct_id,
                    title=title,
                    status=status,
                    summary=brief_summary[:600],
                    url=url,
                )
            )
            docs.append(
                SourceDocument(
                    title=f"{nct_id}: {title}",
                    url=url,
                    source_type="clinical_trial",
                    domain="clinicaltrials.gov",
                    nct_id=nct_id,
                    snippet=brief_summary[:500],
                    full_text=brief_summary,
                    query=query,
                )
            )

        return trials, docs


class WebSearchTool:
    """Zoekt live op het web via DDGS met automatische backend-fallback."""

    def __init__(self, timeout: int = 12) -> None:
        self.timeout = timeout

    def search(self, query: str, max_results: int = 7) -> list[SourceDocument]:
        """Voer een live webzoekopdracht uit."""
        raw_items: list[dict[str, object]] = []
        last_exc: Exception | None = None
        for idx, backend in enumerate(("auto", "brave", "yahoo", "duckduckgo")):
            if idx > 0:
                time.sleep(0.5)
            try:
                raw_items = (
                    DDGS(timeout=self.timeout).text(
                        query,
                        region="wt-wt",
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

        docs: list[SourceDocument] = []
        for item in raw_items:
            url = str(item.get("href") or item.get("url") or "").strip()
            title = str(item.get("title") or "").strip()
            body = str(item.get("body") or item.get("snippet") or "").strip()
            if not url or not title:
                continue
            docs.append(
                SourceDocument(
                    title=title,
                    url=url,
                    source_type="web",
                    domain=extract_domain(url),
                    snippet=body,
                    query=query,
                )
            )
        return docs


class PageFetcherTool:
    """Haalt schone hoofdtekst op van geselecteerde webpagina's uit zoekresultaten."""

    def __init__(self, timeout: float = 10.0, max_chars: int = 8000) -> None:
        self.timeout = timeout
        self.max_chars = max_chars

    def fetch_text(self, url: str) -> str:
        """Download een HTML-pagina en extraheer leesbare paragrafen."""
        if url.lower().endswith(".pdf"):
            return ""
        headers = {
            "User-Agent": USER_AGENT,
            "Accept": "text/html,application/xhtml+xml;q=0.9,*/*;q=0.8",
        }
        with httpx.Client(timeout=self.timeout, headers=headers, follow_redirects=True) as client:
            resp = client.get(url)
            resp.raise_for_status()
            ctype = resp.headers.get("content-type", "").lower()
            if "text/html" not in ctype and "application/xhtml" not in ctype:
                return ""
            html = resp.text

        soup = BeautifulSoup(html, "html.parser")
        for tag in soup(["script", "style", "noscript", "header", "footer", "nav", "aside", "form"]):
            tag.decompose()
        root = soup.find("main") or soup.find("article") or soup.body or soup
        paragraphs = [
            _clean_whitespace(p.get_text(" ", strip=True))
            for p in root.find_all(["p", "li"])
        ]
        meaningful = [p for p in paragraphs if len(p) >= 40]
        return "\n".join(meaningful)[: self.max_chars]
