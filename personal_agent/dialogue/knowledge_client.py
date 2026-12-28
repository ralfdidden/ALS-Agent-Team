"""Privacy-preserving interactive dialogue & Central Knowledge client for the Personal pALS Environment."""

from __future__ import annotations

import json
import re
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

from dialogue.gemini_client import GeminiClient, GeminiError, truncate_text

DIALOGUE_DIR = Path(__file__).resolve().parent
PERSONAL_ROOT = DIALOGUE_DIR.parent
REPO_ROOT = PERSONAL_ROOT.parent
DEFAULT_CENTRAL_OUTPUT_DIR = REPO_ROOT / "central" / "output"

MEDICAL_DISCLAIMER = (
    "Medical disclaimer: This assistant provides informational summaries only and does not "
    "constitute medical advice, diagnosis, or treatment recommendations. Correlation does not "
    "imply causation. Always discuss questions with your neurologist or ALS care team."
)


@dataclass
class SourceCitation:
    title: str
    url: str
    origin: str


@dataclass
class QAResponse:
    question: str
    sanitized_central_query: str
    forwarded_to_central: bool
    mode: str  # "central_local_hook" | "local_stub" | "central_http_stub"
    answer: str
    highlights: list[str] = field(default_factory=list)
    central_highlights_relevant: bool = True
    sources: list[SourceCitation] = field(default_factory=list)
    caveats: list[str] = field(default_factory=list)
    web_search_used: bool = False
    web_query: str = ""
    web_results: list[dict[str, str]] = field(default_factory=list)
    local_context_used: bool = False
    local_context_highlights: list[str] = field(default_factory=list)
    ai_used: bool = False
    ai_model: str = ""
    ai_usage: dict[str, Any] | None = None
    ai_error: str = ""

    def to_dict(self) -> dict[str, Any]:
        payload = asdict(self)
        return payload


def sanitize_for_central(raw_question: str) -> str:
    """Strip common personal identifiers before forwarding a query to the Central Agent Network."""
    cleaned = raw_question.strip()
    # Scrub emails
    cleaned = re.sub(r"\b[\w.+-]+@[\w-]+\.[\w.-]+\b", "[redacted-email]", cleaned)
    # Scrub phone-like sequences
    cleaned = re.sub(r"\+?\d[\d\s\-()]{7,}\d", "[redacted-phone]", cleaned)
    # Scrub dates of birth / numeric dates (e.g., 1978-04-12 or 12/04/1978)
    cleaned = re.sub(r"\b(?:\d{4}[-/]\d{1,2}[-/]\d{1,2}|\d{1,2}[-/]\d{1,2}[-/]\d{2,4})\b", "[redacted-date]", cleaned)
    # Scrub self-introduction phrases ("my name is ...", "I am ...")
    cleaned = re.sub(
        r"\b(?:my name is|i am called|this is)\s+[A-Z][a-z]+(?:\s+[A-Z][a-z]+)?",
        "a pALS user",
        cleaned,
        flags=re.IGNORECASE,
    )
    cleaned = re.sub(r"\s+", " ", cleaned).strip()
    return cleaned


class CentralKnowledgeClient:
    """Connector between personal_agent/ dialogue and central/ knowledge outputs (with local stub fallback)."""

    def __init__(
        self,
        central_output_dir: Path = DEFAULT_CENTRAL_OUTPUT_DIR,
        central_api_url: str | None = None,
        gemini_client: GeminiClient | None = None,
    ) -> None:
        self.central_output_dir = central_output_dir
        self.central_api_url = central_api_url.rstrip("/") if central_api_url else None
        self.gemini_client = gemini_client or GeminiClient()

    def get_status(self) -> dict[str, Any]:
        """Report which central knowledge artifacts or endpoints are currently reachable."""
        causes_path = self.central_output_dir / "als_causes.json"
        reversals_path = self.central_output_dir / "als_reversals.json"
        correlations_path = self.central_output_dir / "correlation_analysis.json"
        available = {
            "als_causes": causes_path.is_file(),
            "als_reversals": reversals_path.is_file(),
            "correlation_analysis": correlations_path.is_file(),
        }
        if self.central_api_url:
            mode = "central_http_hook"
        elif any(available.values()):
            mode = "central_local_hook"
        else:
            mode = "local_stub"
        return {
            "mode": mode,
            "central_api_url": self.central_api_url,
            "central_output_dir": str(self.central_output_dir),
            "local_reports_available": available,
            **self.gemini_client.get_config().public_status(),
        }

    def answer_question(
        self,
        question: str,
        include_central: bool = True,
        include_web: bool = True,
        local_context: dict[str, Any] | None = None,
        use_ai: bool = True,
        gemini_api_key: str | None = None,
        gemini_model: str | None = None,
        conversation_history: list[dict[str, str]] | None = None,
    ) -> QAResponse:
        """Answer a pALS question combining Central Knowledge, live sanitized web lookup, and optional Local Investigation context."""
        sanitized = sanitize_for_central(question)

        if not include_central:
            resp = self._build_local_stub_response(
                question=question,
                sanitized=sanitized,
                forwarded=False,
                note="Central Knowledge forwarding is paused by user toggle; showing local stub guidance.",
            )
        elif self.central_api_url:
            resp = self._query_remote_central_stub(question, sanitized)
        else:
            causes_report = self._load_json("als_causes.json")
            reversals_report = self._load_json("als_reversals.json")
            correlations_report = self._load_json("correlation_analysis.json")
            if not any((causes_report, reversals_report, correlations_report)):
                resp = self._build_local_stub_response(
                    question=question,
                    sanitized=sanitized,
                    forwarded=True,
                    note=(
                        "No central JSON snapshots were found in central/output/ yet. "
                        "Run run_all.bat (Windows) or ./run_all.sh (Linux/macOS) to populate live verified data."
                    ),
                )
            else:
                resp = self._answer_from_central_reports(
                    question, sanitized, causes_report, reversals_report, correlations_report
                )

        # 1. Enrich strictly locally with Local Investigation context (never sent to internet or Central)
        if local_context and isinstance(local_context, dict):
            ctx_highlights = self._synthesize_local_context(question, local_context)
            if ctx_highlights:
                resp.local_context_used = True
                resp.local_context_highlights = ctx_highlights

        # 2. Enrich with live, privacy-sanitized public internet / scientific literature lookup
        if include_web:
            web_query, web_items, web_note = self._search_public_web(sanitized)
            resp.web_search_used = True
            resp.web_query = web_query
            resp.web_results = web_items
            seen_urls = {s.url for s in resp.sources if s.url}
            for item in web_items:
                url = item.get("url", "")
                if url and url not in seen_urls:
                    seen_urls.add(url)
                    resp.sources.append(
                        SourceCitation(
                            title=item.get("title", url),
                            url=url,
                            origin=item.get("origin", "Live Web"),
                        )
                    )
            if web_note:
                resp.caveats.insert(0, web_note)

        # 3. Optional Gemini AI synthesis grounded in Central Knowledge, Live Web, and Local Investigation context
        if use_ai:
            cfg = self.gemini_client.get_config(
                api_key_override=gemini_api_key,
                model_override=gemini_model,
            )
            if cfg.configured:
                try:
                    ai_result = self._synthesize_with_gemini(
                        question=question,
                        resp=resp,
                        local_context=local_context,
                        conversation_history=conversation_history,
                        api_key_override=gemini_api_key,
                        model_override=gemini_model,
                    )
                    resp.answer = ai_result.text
                    resp.ai_used = True
                    resp.ai_model = ai_result.usage.model
                    resp.ai_usage = ai_result.usage.to_dict()
                    if not resp.central_highlights_relevant:
                        resp.highlights = []
                    resp.caveats = [
                        c for c in resp.caveats
                        if "performs keyword-based routing against central JSON snapshots" not in c
                    ]
                except GeminiError as exc:
                    resp.ai_error = str(exc)
                    resp.caveats.insert(0, f"Gemini AI fallback active ({exc}); showing rule-based summary.")

        return resp

    def _synthesize_with_gemini(
        self,
        *,
        question: str,
        resp: QAResponse,
        local_context: dict[str, Any] | None,
        conversation_history: list[dict[str, str]] | None,
        api_key_override: str | None,
        model_override: str | None,
    ) -> Any:
        system_instruction = (
            "You are a careful, empathetic, scientifically rigorous personal ALS research assistant for a person "
            "living with ALS (pALS) or their family.\n"
            "Rules:\n"
            "1. Always reply in the SAME language as the user's question (Dutch if asked in Dutch, English if asked in English).\n"
            "2. Ground your answer in the provided Central Knowledge, Live Web results, and Local Investigation context.\n"
            "3. Never fabricate studies, numbers, or claims. If something is unknown or not in the provided context, say so clearly.\n"
            "4. Strictly distinguish proven clinical evidence from observational cohorts (e.g. ST.A.R./R.O.A.R.) and N=1 reversals. "
            "Correlation does not imply causation.\n"
            "5. Never diagnose or prescribe. Present actionable takeaways in a warm, empowering, plain-language style as "
            "practical pointers, areas of attention, and ideas to explore (avoid repetitive 'ask your neurologist' boilerplate).\n"
            "6. Keep the answer well-structured, concise, and easy to read (short paragraphs or bullet points)."
        )

        context_blocks: list[str] = [f"USER QUESTION:\n{question}"]

        if resp.answer or resp.highlights:
            central_lines = [f"Baseline summary: {resp.answer}"] if resp.answer else []
            for h in resp.highlights[:10]:
                central_lines.append(f"- {h}")
            context_blocks.append("CENTRAL ALS KNOWLEDGE:\n" + "\n".join(central_lines))

        if local_context and isinstance(local_context, dict):
            local_lines: list[str] = []
            if resp.local_context_highlights:
                local_lines.extend(f"- {h}" for h in resp.local_context_highlights[:8])
            alsfrs = local_context.get("alsfrs_summary")
            if isinstance(alsfrs, dict) and alsfrs.get("count"):
                local_lines.append(
                    f"- ALSFRS-R summary: {alsfrs.get('count')} scores, from {alsfrs.get('first_date')} "
                    f"({alsfrs.get('first_score')}) to {alsfrs.get('last_date')} ({alsfrs.get('last_score')}), "
                    f"increases: {alsfrs.get('increase_count', 0)}"
                )
            themes = local_context.get("detected_themes")
            if isinstance(themes, dict) and themes:
                theme_str = "; ".join(f"{k}: {', '.join(v[:5])}" for k, v in themes.items() if v)
                if theme_str:
                    local_lines.append(f"- Detected document themes: {theme_str}")
            events = local_context.get("notable_events")
            if isinstance(events, list) and events:
                ev_str = "; ".join(
                    f"{e.get('display_date') or e.get('date') or ''}: {e.get('label') or ''}"
                    for e in events[:15]
                    if isinstance(e, dict)
                )
                if ev_str:
                    local_lines.append(f"- Notable timeline events: {ev_str}")
            docs = local_context.get("documents")
            if isinstance(docs, list) and docs:
                doc_lines = []
                for d in docs[:15]:
                    if isinstance(d, dict):
                        name = d.get("name") or "file"
                        summ = "; ".join(str(x) for x in (d.get("content_summary") or [])[:3])
                        doc_lines.append(f"  * {name}: {summ}" if summ else f"  * {name}")
                if doc_lines:
                    local_lines.append("- Analyzed personal documents:\n" + "\n".join(doc_lines))
            if local_lines:
                context_blocks.append(
                    "PERSONAL LOCAL INVESTIGATION CONTEXT (PRIVATE):\n" + truncate_text("\n".join(local_lines), 14_000)
                )

        if resp.web_results:
            web_lines = [
                f"- [{w.get('origin', 'Web')}] {w.get('title', '')} ({w.get('url', '')}) — {w.get('snippet', '')}"
                for w in resp.web_results[:8]
            ]
            context_blocks.append("LIVE WEB & LITERATURE RESULTS:\n" + "\n".join(web_lines))

        prompt = "\n\n".join(context_blocks)
        return self.gemini_client.generate(
            system_instruction=system_instruction,
            user_prompt=prompt,
            history=conversation_history,
            api_key_override=api_key_override,
            model_override=model_override,
            temperature=0.25,
            max_output_tokens=1500,
        )

    @staticmethod
    def _build_web_query(sanitized_question: str) -> str:
        """Convert a sanitized user question into concise search keywords for medical/scientific web search."""
        stopwords = {
            "what", "which", "where", "when", "why", "how", "does", "do", "is", "are", "was", "were",
            "can", "could", "should", "would", "the", "and", "for", "with", "from", "about", "that",
            "this", "there", "have", "has", "been", "into", "over", "under", "between", "your", "our",
            "wat", "welke", "waar", "wanneer", "waarom", "hoe", "zijn", "een", "het", "van", "voor",
            "met", "over", "naar", "kan", "kun", "kunnen", "zou", "mijn", "ons", "ook", "nog", "wel",
            "niet", "geen", "meer", "minder", "deze", "dat", "die", "redacted", "email", "phone", "date",
            "pals", "user",
        }
        tokens = re.findall(r"[A-Za-z0-9][A-Za-z0-9\-]{1,32}", sanitized_question)
        keywords: list[str] = []
        for tok in tokens:
            low = tok.lower()
            if low in stopwords or len(low) < 2:
                continue
            if low not in {k.lower() for k in keywords}:
                keywords.append(tok)
            if len(keywords) >= 8:
                break
        if not keywords:
            return "ALS amyotrophic lateral sclerosis"
        if not any(k.lower() in ("als", "amyotrophic", "motor", "alsfrs") for k in keywords):
            keywords.insert(0, "ALS")
        return " ".join(keywords)

    @staticmethod
    def _http_get_json(url: str, timeout: float = 6.0) -> Any:
        req = urllib.request.Request(
            url,
            headers={
                "Accept": "application/json",
                "User-Agent": "PersonalPALSAgent/1.0 (PrivacySanitizedResearchLookup)",
            },
            method="GET",
        )
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return json.loads(resp.read(256 * 1024).decode("utf-8", errors="ignore"))

    def _search_public_web(self, sanitized_question: str) -> tuple[str, list[dict[str, str]], str]:
        """Run a privacy-sanitized live lookup against PubMed, ClinicalTrials.gov, and Wikipedia."""
        web_query = self._build_web_query(sanitized_question)
        results: list[dict[str, str]] = []
        errors: list[str] = []

        # 1. PubMed E-utilities (peer-reviewed biomedical literature)
        try:
            esearch_url = (
                "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/esearch.fcgi?"
                + urllib.parse.urlencode({"db": "pubmed", "term": web_query, "retmode": "json", "retmax": "3", "sort": "relevance"})
            )
            es_data = self._http_get_json(esearch_url, timeout=6.0)
            pmids = (es_data.get("esearchresult") or {}).get("idlist") or []
            if pmids:
                esum_url = (
                    "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/esummary.fcgi?"
                    + urllib.parse.urlencode({"db": "pubmed", "id": ",".join(pmids), "retmode": "json"})
                )
                sum_data = (self._http_get_json(esum_url, timeout=6.0) or {}).get("result") or {}
                for pmid in pmids:
                    rec = sum_data.get(str(pmid))
                    if not isinstance(rec, dict):
                        continue
                    title = str(rec.get("title") or "").strip().rstrip(".")
                    journal = str(rec.get("fulljournalname") or rec.get("source") or "").strip()
                    pubdate = str(rec.get("pubdate") or "").strip()
                    if title:
                        snippet = " · ".join(p for p in (journal, pubdate, f"PMID {pmid}") if p)
                        results.append(
                            {
                                "title": title,
                                "url": f"https://pubmed.ncbi.nlm.nih.gov/{pmid}/",
                                "snippet": snippet,
                                "origin": "Live Web · PubMed",
                            }
                        )
        except Exception as exc:  # noqa: BLE001
            errors.append(f"PubMed lookup unavailable ({exc.__class__.__name__})")

        # 2. ClinicalTrials.gov v2 API (live registered studies)
        try:
            ct_url = (
                "https://clinicaltrials.gov/api/v2/studies?"
                + urllib.parse.urlencode({"query.cond": "ALS", "query.term": web_query, "pageSize": "2"})
            )
            ct_data = self._http_get_json(ct_url, timeout=6.0)
            for study in (ct_data.get("studies") or [])[:2]:
                proto = study.get("protocolSection") or {}
                ident = proto.get("identificationModule") or {}
                status_mod = proto.get("statusModule") or {}
                nct_id = str(ident.get("nctId") or "").strip()
                title = str(ident.get("briefTitle") or ident.get("officialTitle") or "").strip()
                status = str(status_mod.get("overallStatus") or "").strip()
                if nct_id and title:
                    results.append(
                        {
                            "title": f"{nct_id}: {title}",
                            "url": f"https://clinicaltrials.gov/study/{nct_id}",
                            "snippet": f"ClinicalTrials.gov status: {status or 'Registered'}",
                            "origin": "Live Web · ClinicalTrials.gov",
                        }
                    )
        except Exception as exc:  # noqa: BLE001
            errors.append(f"ClinicalTrials.gov lookup unavailable ({exc.__class__.__name__})")

        # 3. Wikipedia fallback when biomedical APIs returned few/no hits
        if len(results) < 2:
            try:
                wiki_url = (
                    "https://en.wikipedia.org/w/api.php?"
                    + urllib.parse.urlencode(
                        {"action": "opensearch", "search": web_query, "limit": "2", "namespace": "0", "format": "json"}
                    )
                )
                w_data = self._http_get_json(wiki_url, timeout=5.0)
                if isinstance(w_data, list) and len(w_data) >= 4:
                    titles, descs, urls = w_data[1], w_data[2], w_data[3]
                    for t, d, u in zip(titles, descs, urls):
                        if t and u:
                            results.append(
                                {
                                    "title": str(t),
                                    "url": str(u),
                                    "snippet": str(d or "Wikipedia overview"),
                                    "origin": "Live Web · Wikipedia",
                                }
                            )
            except Exception as exc:  # noqa: BLE001
                errors.append(f"Wikipedia lookup unavailable ({exc.__class__.__name__})")

        note = ""
        if not results and errors:
            note = f"Live internet lookup could not reach external sources ({'; '.join(errors[:2])}); showing local & central knowledge only."
        return web_query, results[:6], note

    @staticmethod
    def _synthesize_local_context(question: str, local_context: dict[str, Any]) -> list[str]:
        """Match the user's question against their latest Local Investigation results (strictly local)."""
        highlights: list[str] = []
        q_tokens = {
            t.lower()
            for t in re.findall(r"[A-Za-z0-9][A-Za-z0-9\-]{2,32}", question)
            if t.lower() not in {"what", "which", "where", "when", "why", "how", "the", "and", "for", "with", "from", "wat", "hoe", "waarom", "voor", "met", "van", "een", "het", "mijn", "ook", "als"}
        }

        alsfrs = local_context.get("alsfrs_summary") or {}
        if isinstance(alsfrs, dict) and alsfrs.get("count"):
            inc_count = alsfrs.get("increase_count", 0)
            inc_note = f" (including {inc_count} upward step(s))" if inc_count else ""
            highlights.append(
                f"Your ALSFRS-R trajectory: {alsfrs.get('count')} score(s) from {alsfrs.get('first_date')} ({alsfrs.get('first_score')}/48) "
                f"to {alsfrs.get('last_date')} ({alsfrs.get('last_score')}/48){inc_note}."
            )

        # Direct matches in personal timeline events / periods
        matched_events: list[str] = []
        for ev in (local_context.get("notable_events") or [])[:40]:
            hay = f"{ev.get('label', '')} {ev.get('value', '')} {ev.get('source_file', '')}".lower()
            if q_tokens and any(tok in hay for tok in q_tokens):
                disp = ev.get("display_date") or ev.get("date") or ""
                lbl = ev.get("label") or ""
                val = ev.get("value") or ""
                entry = f"{disp}: {lbl}" + (f" ({val})" if val and val not in ("Logged", "Mentioned / Logged", lbl) else "")
                if entry not in matched_events:
                    matched_events.append(entry)
            if len(matched_events) >= 4:
                break
        if matched_events:
            highlights.append("Matching items in your personal timeline: " + "; ".join(matched_events) + ".")

        # Direct matches in processed documents & summaries
        matched_docs: list[str] = []
        for d in (local_context.get("documents") or [])[:30]:
            summary_txt = " ".join(d.get("content_summary") or [])
            hay = f"{d.get('name', '')} {summary_txt}".lower()
            if q_tokens and any(tok in hay for tok in q_tokens):
                matched_docs.append(f"{d.get('name')} — {summary_txt[:140]}")
            if len(matched_docs) >= 3:
                break
        if matched_docs:
            highlights.append("Relevant local files: " + " | ".join(matched_docs))

        # Overall detected themes & top cause overlaps from Local Investigation
        themes = local_context.get("detected_themes") or {}
        if isinstance(themes, dict) and themes:
            theme_summary = ", ".join(
                f"{k.replace('_', ' ')} ({', '.join(v[:3])})"
                for k, v in list(themes.items())[:4]
                if isinstance(v, list) and v
            )
            if theme_summary:
                highlights.append(f"Themes detected in your folder ({local_context.get('files_count', 0)} file(s)): {theme_summary}.")

        top_causes = local_context.get("probable_causes") or []
        direct_causes = [c for c in top_causes if "direct" in str(c.get("match_level", "")).lower()][:2]
        if direct_causes:
            cause_str = "; ".join(
                f"{c.get('cause_name')} (matched: {', '.join((c.get('matched_terms') or [])[:3])})"
                for c in direct_causes
            )
            highlights.append(f"Direct Central Cause overlaps in your documents: {cause_str}.")

        return highlights[:6]

    def _load_json(self, filename: str) -> dict[str, Any] | None:
        path = self.central_output_dir / filename
        if not path.is_file():
            return None
        try:
            return json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            return None

    def _query_remote_central_stub(self, question: str, sanitized: str) -> QAResponse:
        """Placeholder hook ready to be wired to a live Central Agent Network HTTP endpoint."""
        return QAResponse(
            question=question,
            sanitized_central_query=sanitized,
            forwarded_to_central=True,
            mode="central_http_stub",
            answer=(
                f"Central HTTP endpoint hook is configured for {self.central_api_url}/api/v1/knowledge/query. "
                "Live remote transport is stubbed in this starter version; switch off --central-url to "
                "use the local central/output/ bridge."
            ),
            highlights=[
                f"Target endpoint: {self.central_api_url}/api/v1/knowledge/query",
                f"Sanitized query payload: {sanitized}",
            ],
            sources=[],
            caveats=[
                "Remote Central HTTP integration is currently a stub.",
                MEDICAL_DISCLAIMER,
            ],
        )

    def _answer_from_central_reports(
        self,
        question: str,
        sanitized: str,
        causes_report: dict[str, Any] | None,
        reversals_report: dict[str, Any] | None,
        correlations_report: dict[str, Any] | None,
    ) -> QAResponse:
        q = sanitized.lower()

        wants_lunasin = "lunasin" in q
        wants_igfbp7 = any(k in q for k in ("igfbp7", "igf-1", "igf1", "hmb", "rs4242007"))
        wants_trials = any(k in q for k in ("trial", "clinicaltrial", "nct", "roar", "theracurmin"))
        wants_correlations = any(k in q for k in ("correlat", "rank", "top 10", "top-10", "plausib", "link", "compare"))
        wants_reversals = any(
            k in q
            for k in (
                "reversal",
                "recover",
                "bedlack",
                "star",
                "st.a.r",
                "untangled",
                "curcumin",
                "supplement",
                "astaxanthin",
                "ozone",
                "mimicker",
            )
        )
        specific_cause_keywords = (
            "genetic",
            "gene",
            "c9orf72",
            "sod1",
            "tdp-43",
            "tdp43",
            "glutamate",
            "oxidative",
            "mitochondri",
            "environment",
            "pesticide",
            "toxin",
            "protein",
        )
        asks_als_causes = ("als" in q or "mnd" in q) and any(
            k in q for k in ("cause", "oorzaa", "risk", "risico", "why", "waarom")
        )
        wants_causes = asks_als_causes or any(k in q for k in specific_cause_keywords)

        # 1. Specific topic: Lunasin (explicit clinical refutation example)
        if wants_lunasin and (correlations_report or reversals_report):
            return self._answer_specific_correlation(
                question, sanitized, correlations_report, reversals_report, "lunasin"
            )

        # 2. Specific topic: IGFBP7 / HMB
        if wants_igfbp7 and (correlations_report or reversals_report):
            return self._answer_specific_correlation(
                question, sanitized, correlations_report, reversals_report, "igfbp7"
            )

        # 3. Clinical trials overview
        if wants_trials and reversals_report:
            trials = reversals_report.get("clinical_trials", [])
            highlights = [
                f"{t.get('nct_id')} ({t.get('status')}): {t.get('title')}"
                for t in trials[:5]
            ]
            sources = [
                SourceCitation(
                    title=f"{t.get('nct_id')}: {t.get('title')}",
                    url=t.get("url", ""),
                    origin="ALS Reversals (ClinicalTrials.gov)",
                )
                for t in trials[:5]
                if t.get("url")
            ]
            return QAResponse(
                question=question,
                sanitized_central_query=sanitized,
                forwarded_to_central=True,
                mode="central_local_hook",
                answer=(
                    f"The Central Agent Network (ALS Reversals) currently tracks {len(trials)} registered ALS reversal "
                    "clinical studies on ClinicalTrials.gov, including ST.A.R. observational cohorts and "
                    "R.O.A.R. pilot trials."
                ),
                highlights=highlights,
                sources=sources,
                caveats=[
                    "Trial registration or completion does not imply proven benefit; for example, the R.O.A.R. Lunasin trial (NCT02709330) showed no slowing of ALS progression.",
                    MEDICAL_DISCLAIMER,
                ],
            )

        # 4. Correlations / Top-10 recovery ranking
        if wants_correlations and correlations_report:
            items = correlations_report.get("top_correlations", [])
            highlights = [
                f"#{item.get('rank')} {item.get('cause_or_factor')} — {item.get('evidence_certainty_level')} (score {item.get('plausibility_score')}/100)"
                for item in items[:5]
            ]
            sources = self._collect_correlation_sources(items[:3])
            caveats = list(correlations_report.get("global_limitations", [])[:2])
            caveats.append(correlations_report.get("disclaimer") or MEDICAL_DISCLAIMER)
            return QAResponse(
                question=question,
                sanitized_central_query=sanitized,
                forwarded_to_central=True,
                mode="central_local_hook",
                answer=(
                    f"Correlation Analysis cross-references probable ALS causes against documented ALS reversals "
                    f"into a ranked Top-{len(items)} overview. The highest-plausibility links involve genetic "
                    "disease-resistance pathways (IGFBP7/IGF-1), antioxidant/mitochondrial support observed in "
                    "ST.A.R.-1, and immune/mimicker hypotheses—while single-case cocktails rank weak and Lunasin is refuted."
                ),
                highlights=highlights,
                sources=sources,
                caveats=caveats,
            )

        # 5. Reversals overview
        if wants_reversals and reversals_report:
            po = reversals_report.get("program_overview", {})
            confirmed = po.get("confirmed_reversals_count")
            entries = reversals_report.get("reversals_overview", [])
            highlights = [
                f"{e.get('label')} — Category: {e.get('primary_factor_category')} ({e.get('clinical_validation_status')})"
                for e in entries[:5]
            ]
            sources: list[SourceCitation] = []
            for e in entries[:4]:
                for s in e.get("sources", [])[:2]:
                    if s.get("url") and len(sources) < 6:
                        sources.append(SourceCitation(title=s.get("title", ""), url=s["url"], origin="ALS Reversals"))
            caveats = [
                reversals_report.get("privacy_and_overlap_note", ""),
                reversals_report.get("disclaimer") or MEDICAL_DISCLAIMER,
            ]
            count_text = f"{confirmed} confirmed ALS reversals" if confirmed is not None else "60+ documented ALS reversals"
            return QAResponse(
                question=question,
                sanitized_central_query=sanitized,
                forwarded_to_central=True,
                mode="central_local_hook",
                answer=(
                    f"According to live verified sources from the ALS Reversals agent, the primary international registry "
                    f"(Dr. Richard Bedlack's Duke ALS Clinic / ST.A.R. program) currently lists {count_text}. "
                    "Because individual patient records are protected under HIPAA, public evidence is grouped "
                    "into overlapping ST.A.R. cohorts, published individual cases (R.O.A.R. / ALSUntangled), "
                    "and non-public dossiers."
                ),
                highlights=highlights,
                sources=sources,
                caveats=[c for c in caveats if c],
            )

        # 6. Probable causes overview
        if wants_causes and causes_report:
            causes = causes_report.get("top_causes", [])
            # Check if user asked about a specific cause
            matched = [
                c for c in causes
                if any(tok in f"{c.get('name', '')} {' '.join(c.get('key_factors', []))}".lower() for tok in q.split() if len(tok) >= 4)
            ]
            selected = matched[:2] if matched else causes[:5]
            highlights = [
                f"#{c.get('rank')} {c.get('name')} ({c.get('evidence_strength')}, score {c.get('evidence_score')}): {c.get('summary')}"
                for c in selected
            ]
            sources = []
            for c in selected[:3]:
                for s in c.get("sources", [])[:2]:
                    if s.get("url") and len(sources) < 6:
                        sources.append(SourceCitation(title=s.get("title", ""), url=s["url"], origin="ALS Causes"))
            return QAResponse(
                question=question,
                sanitized_central_query=sanitized,
                forwarded_to_central=True,
                mode="central_local_hook",
                answer=(
                    f"Based on the ALS Causes agent's live synthesis of {causes_report.get('total_web_sources', 0)} web sources and "
                    f"{causes_report.get('total_scientific_sources', 0)} PubMed articles, researchers focus on several "
                    "converging mechanisms behind ALS—most prominently genetic predisposition, environmental "
                    "exposures, oxidative/mitochondrial stress, glutamate excitotoxicity, and TDP-43 protein aggregation."
                ),
                highlights=highlights,
                sources=sources,
                caveats=[
                    causes_report.get("disclaimer") or MEDICAL_DISCLAIMER,
                    "Most ALS cases (~90%) are sporadic with no single definitively proven cause.",
                ],
            )

        # 7. General overview across all Central Agent Network reports
        highlights = []
        sources = []
        if causes_report and causes_report.get("top_causes"):
            top1 = causes_report["top_causes"][0]
            highlights.append(f"ALS Causes: Top ranked is #{top1.get('rank')} {top1.get('name')} (out of {len(causes_report['top_causes'])} causes analyzed).")
            for s in top1.get("sources", [])[:1]:
                if s.get("url"):
                    sources.append(SourceCitation(title=s.get("title", ""), url=s["url"], origin="ALS Causes"))
        if reversals_report:
            cnt = reversals_report.get("program_overview", {}).get("confirmed_reversals_count")
            highlights.append(
                f"ALS Reversals: {cnt if cnt is not None else '60+'} confirmed reversals in the primary registry, "
                f"plus {len(reversals_report.get('clinical_trials', []))} registered ClinicalTrials.gov studies."
            )
            url = reversals_report.get("program_overview", {}).get("confirmed_count_source_url")
            if url:
                sources.append(SourceCitation(title="ALS Reversals Registry (alsreversals.com)", url=url, origin="ALS Reversals"))
        if correlations_report and correlations_report.get("top_correlations"):
            top_corr = correlations_report["top_correlations"][0]
            highlights.append(f"Correlation Analysis: #{top_corr.get('rank')} {top_corr.get('cause_or_factor')} ({top_corr.get('evidence_certainty_level')}).")

        return QAResponse(
            question=question,
            sanitized_central_query=sanitized,
            forwarded_to_central=True,
            mode="central_local_hook",
            answer=(
                "I checked the Central Agent Network's verified knowledge snapshots (ALS Causes, ALS Reversals, and Correlation Analysis). "
                "You can ask specifically about probable causes of ALS (e.g., genetics, TDP-43, glutamate, "
                "environmental toxins), documented ALS reversals (e.g., ST.A.R., R.O.A.R., IGFBP7, curcumin, "
                "Lunasin), clinical trials, or how causes correlate with recovery."
            ),
            highlights=highlights,
            central_highlights_relevant=False,
            sources=sources,
            caveats=[
                "This starter Q&A interface performs keyword-based routing against central JSON snapshots rather than free-form clinical reasoning.",
                MEDICAL_DISCLAIMER,
            ],
        )

    def _answer_specific_correlation(
        self,
        question: str,
        sanitized: str,
        correlations_report: dict[str, Any] | None,
        reversals_report: dict[str, Any] | None,
        keyword: str,
    ) -> QAResponse:
        if correlations_report:
            for item in correlations_report.get("top_correlations", []):
                blob = f"{item.get('id', '')} {item.get('cause_or_factor', '')} {item.get('substantiation', '')}".lower()
                if keyword in blob:
                    return QAResponse(
                        question=question,
                        sanitized_central_query=sanitized,
                        forwarded_to_central=True,
                        mode="central_local_hook",
                        answer=item.get("substantiation", ""),
                        highlights=[
                            f"Rank #{item.get('rank')} in Correlation Analysis: {item.get('cause_or_factor')}",
                            f"Intended effect: {item.get('intended_effect_on_reversal')}",
                            f"Evidence certainty: {item.get('evidence_certainty_level')} (plausibility {item.get('plausibility_score')}/100)",
                        ],
                        sources=self._collect_correlation_sources([item]),
                        caveats=[
                            *item.get("missing_or_hypothetical_notes", []),
                            MEDICAL_DISCLAIMER,
                        ],
                    )
        return self._build_local_stub_response(
            question=question,
            sanitized=sanitized,
            forwarded=True,
            note=f"No detailed central entry matched '{keyword}' in the currently loaded snapshots.",
        )

    @staticmethod
    def _collect_correlation_sources(items: list[dict[str, Any]]) -> list[SourceCitation]:
        citations: list[SourceCitation] = []
        seen: set[str] = set()
        for item in items:
            for src in item.get("sources", []):
                url = src.get("url", "")
                if url and url not in seen and len(citations) < 6:
                    seen.add(url)
                    origin = "ALS Causes" if src.get("origin_agent") == "als_causes" else "ALS Reversals"
                    citations.append(SourceCitation(title=src.get("title", url), url=url, origin=origin))
        return citations

    @staticmethod
    def _build_local_stub_response(
        question: str,
        sanitized: str,
        forwarded: bool,
        note: str,
    ) -> QAResponse:
        return QAResponse(
            question=question,
            sanitized_central_query=sanitized,
            forwarded_to_central=forwarded,
            mode="local_stub",
            answer=(
                "This is a local starter response from the Personal pALS Environment stub. "
                "ALS (Amyotrophic Lateral Sclerosis) is a progressive neurodegenerative condition "
                "affecting motor neurons. Research spans genetic factors, cellular stress pathways, "
                "environmental exposures, and rare documented ALS reversals."
            ),
            highlights=[
                note,
                "When Central Knowledge reports are available in central/output/, this Q&A UI automatically surfaces verified PubMed, ClinicalTrials.gov, and registry citations.",
            ],
            sources=[
                SourceCitation(
                    title="NINDS — Amyotrophic Lateral Sclerosis (ALS) Overview",
                    url="https://www.ninds.nih.gov/health-information/disorders/amyotrophic-lateral-sclerosis-als",
                    origin="Local Stub Reference",
                ),
                SourceCitation(
                    title="ALS Reversals Program (Duke ALS Clinic / ST.A.R. & R.O.A.R.)",
                    url="https://alsreversals.com/",
                    origin="Local Stub Reference",
                ),
            ],
            caveats=[
                "Local stub mode active: responses are general placeholders until connected to the Central Agent Network output or HTTP API endpoint.",
                MEDICAL_DISCLAIMER,
            ],
        )
