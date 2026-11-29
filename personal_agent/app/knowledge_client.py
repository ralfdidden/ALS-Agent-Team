"""Privacy-preserving Central Knowledge client and local stub for the Personal pALS Agent (UC3)."""

from __future__ import annotations

import json
import re
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

APP_DIR = Path(__file__).resolve().parent
PERSONAL_ROOT = APP_DIR.parent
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
    sources: list[SourceCitation] = field(default_factory=list)
    caveats: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        payload = asdict(self)
        return payload


def sanitize_for_central(raw_question: str) -> str:
    """Strip common personal identifiers before forwarding a query to the Central Agent Network (UC3)."""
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
    """Connector between personal_agent/ (UC3) and central/ (UC6 interface hook + local fallback)."""

    def __init__(
        self,
        central_output_dir: Path = DEFAULT_CENTRAL_OUTPUT_DIR,
        central_api_url: str | None = None,
    ) -> None:
        self.central_output_dir = central_output_dir
        self.central_api_url = central_api_url.rstrip("/") if central_api_url else None

    def get_status(self) -> dict[str, Any]:
        """Report which central knowledge artifacts or endpoints are currently reachable."""
        uc1_path = self.central_output_dir / "uc1_als_causes.json"
        uc2_path = self.central_output_dir / "uc2_als_reversals.json"
        uc3_path = self.central_output_dir / "uc3_correlation_analysis.json"
        available = {
            "uc1_causes": uc1_path.is_file(),
            "uc2_reversals": uc2_path.is_file(),
            "uc3_correlations": uc3_path.is_file(),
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
        }

    def answer_question(self, question: str, include_central: bool = True) -> QAResponse:
        """Answer a pALS question using the Central hook (UC3) or local stub fallback."""
        sanitized = sanitize_for_central(question)

        if not include_central:
            return self._build_local_stub_response(
                question=question,
                sanitized=sanitized,
                forwarded=False,
                note="Central Knowledge forwarding (UC3) is paused by user toggle; showing local stub guidance.",
            )

        # Future HTTP endpoint hook for Central Agent Network UC6 (Connect Personal pALS Environment)
        if self.central_api_url:
            return self._query_remote_central_stub(question, sanitized)

        # Local bridge to central/output/*.json snapshots when present
        uc1 = self._load_json("uc1_als_causes.json")
        uc2 = self._load_json("uc2_als_reversals.json")
        uc3 = self._load_json("uc3_correlation_analysis.json")

        if not any((uc1, uc2, uc3)):
            return self._build_local_stub_response(
                question=question,
                sanitized=sanitized,
                forwarded=True,
                note=(
                    "No central JSON snapshots were found in central/output/ yet. "
                    "Run run_all.bat (Windows) or ./run_all.sh (Linux/macOS) to populate live verified data."
                ),
            )

        return self._answer_from_central_reports(question, sanitized, uc1, uc2, uc3)

    def _load_json(self, filename: str) -> dict[str, Any] | None:
        path = self.central_output_dir / filename
        if not path.is_file():
            return None
        try:
            return json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            return None

    def _query_remote_central_stub(self, question: str, sanitized: str) -> QAResponse:
        """Placeholder hook ready to be wired to a live Central UC6 HTTP endpoint."""
        return QAResponse(
            question=question,
            sanitized_central_query=sanitized,
            forwarded_to_central=True,
            mode="central_http_stub",
            answer=(
                f"Central HTTP endpoint hook is configured for {self.central_api_url}/api/v1/uc6/query. "
                "Live remote transport is stubbed in this starter version; switch off --central-url to "
                "use the local central/output/ bridge."
            ),
            highlights=[
                f"Target endpoint: {self.central_api_url}/api/v1/uc6/query",
                f"Sanitized query payload: {sanitized}",
            ],
            sources=[],
            caveats=[
                "Remote Central UC6 HTTP integration is currently a stub.",
                MEDICAL_DISCLAIMER,
            ],
        )

    def _answer_from_central_reports(
        self,
        question: str,
        sanitized: str,
        uc1: dict[str, Any] | None,
        uc2: dict[str, Any] | None,
        uc3: dict[str, Any] | None,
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
        wants_causes = any(
            k in q
            for k in (
                "cause",
                "risk",
                "why",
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
        )

        # 1. Specific topic: Lunasin (explicit clinical refutation example)
        if wants_lunasin and (uc3 or uc2):
            return self._answer_specific_correlation(question, sanitized, uc3, uc2, "lunasin")

        # 2. Specific topic: IGFBP7 / HMB
        if wants_igfbp7 and (uc3 or uc2):
            return self._answer_specific_correlation(question, sanitized, uc3, uc2, "igfbp7")

        # 3. Clinical trials overview
        if wants_trials and uc2:
            trials = uc2.get("clinical_trials", [])
            highlights = [
                f"{t.get('nct_id')} ({t.get('status')}): {t.get('title')}"
                for t in trials[:5]
            ]
            sources = [
                SourceCitation(
                    title=f"{t.get('nct_id')}: {t.get('title')}",
                    url=t.get("url", ""),
                    origin="UC2 (ClinicalTrials.gov)",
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
                    f"The Central Agent Network (UC2) currently tracks {len(trials)} registered ALS reversal "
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

        # 4. Correlations / Top-10 recovery ranking (UC3)
        if wants_correlations and uc3:
            items = uc3.get("top_correlations", [])
            highlights = [
                f"#{item.get('rank')} {item.get('cause_or_factor')} — {item.get('evidence_certainty_level')} (score {item.get('plausibility_score')}/100)"
                for item in items[:5]
            ]
            sources = self._collect_uc3_sources(items[:3])
            caveats = list(uc3.get("global_limitations", [])[:2])
            caveats.append(uc3.get("disclaimer") or MEDICAL_DISCLAIMER)
            return QAResponse(
                question=question,
                sanitized_central_query=sanitized,
                forwarded_to_central=True,
                mode="central_local_hook",
                answer=(
                    f"UC3 cross-references probable ALS causes (UC1) against documented ALS reversals (UC2) "
                    f"into a ranked Top-{len(items)} overview. The highest-plausibility links involve genetic "
                    "disease-resistance pathways (IGFBP7/IGF-1), antioxidant/mitochondrial support observed in "
                    "ST.A.R.-1, and immune/mimicker hypotheses—while single-case cocktails rank weak and Lunasin is refuted."
                ),
                highlights=highlights,
                sources=sources,
                caveats=caveats,
            )

        # 5. Reversals overview (UC2)
        if wants_reversals and uc2:
            po = uc2.get("program_overview", {})
            confirmed = po.get("confirmed_reversals_count")
            entries = uc2.get("reversals_overview", [])
            highlights = [
                f"{e.get('label')} — Category: {e.get('primary_factor_category')} ({e.get('clinical_validation_status')})"
                for e in entries[:5]
            ]
            sources: list[SourceCitation] = []
            for e in entries[:4]:
                for s in e.get("sources", [])[:2]:
                    if s.get("url") and len(sources) < 6:
                        sources.append(SourceCitation(title=s.get("title", ""), url=s["url"], origin="UC2 (ALS Reversals)"))
            caveats = [
                uc2.get("privacy_and_overlap_note", ""),
                uc2.get("disclaimer") or MEDICAL_DISCLAIMER,
            ]
            count_text = f"{confirmed} confirmed ALS reversals" if confirmed is not None else "60+ documented ALS reversals"
            return QAResponse(
                question=question,
                sanitized_central_query=sanitized,
                forwarded_to_central=True,
                mode="central_local_hook",
                answer=(
                    f"According to UC2's live verified sources, the primary international registry "
                    f"(Dr. Richard Bedlack's Duke ALS Clinic / ST.A.R. program) currently lists {count_text}. "
                    "Because individual patient records are protected under HIPAA, public evidence is grouped "
                    "into overlapping ST.A.R. cohorts, published individual cases (R.O.A.R. / ALSUntangled), "
                    "and non-public dossiers."
                ),
                highlights=highlights,
                sources=sources,
                caveats=[c for c in caveats if c],
            )

        # 6. Probable causes overview (UC1)
        if wants_causes and uc1:
            causes = uc1.get("top_causes", [])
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
                        sources.append(SourceCitation(title=s.get("title", ""), url=s["url"], origin="UC1 (Probable Causes)"))
            return QAResponse(
                question=question,
                sanitized_central_query=sanitized,
                forwarded_to_central=True,
                mode="central_local_hook",
                answer=(
                    f"Based on UC1's live synthesis of {uc1.get('total_web_sources', 0)} web sources and "
                    f"{uc1.get('total_scientific_sources', 0)} PubMed articles, researchers focus on several "
                    "converging mechanisms behind ALS—most prominently genetic predisposition, environmental "
                    "exposures, oxidative/mitochondrial stress, glutamate excitotoxicity, and TDP-43 protein aggregation."
                ),
                highlights=highlights,
                sources=sources,
                caveats=[
                    uc1.get("disclaimer") or MEDICAL_DISCLAIMER,
                    "Most ALS cases (~90%) are sporadic with no single definitively proven cause.",
                ],
            )

        # 7. General overview across UC1 + UC2 + UC3
        highlights = []
        sources = []
        if uc1 and uc1.get("top_causes"):
            top1 = uc1["top_causes"][0]
            highlights.append(f"UC1 (Probable Causes): Top ranked is #{top1.get('rank')} {top1.get('name')} (out of {len(uc1['top_causes'])} causes analyzed).")
            for s in top1.get("sources", [])[:1]:
                if s.get("url"):
                    sources.append(SourceCitation(title=s.get("title", ""), url=s["url"], origin="UC1"))
        if uc2:
            cnt = uc2.get("program_overview", {}).get("confirmed_reversals_count")
            highlights.append(
                f"UC2 (ALS Reversals): {cnt if cnt is not None else '60+'} confirmed reversals in the primary registry, "
                f"plus {len(uc2.get('clinical_trials', []))} registered ClinicalTrials.gov studies."
            )
            url = uc2.get("program_overview", {}).get("confirmed_count_source_url")
            if url:
                sources.append(SourceCitation(title="ALS Reversals Registry (alsreversals.com)", url=url, origin="UC2"))
        if uc3 and uc3.get("top_correlations"):
            top_corr = uc3["top_correlations"][0]
            highlights.append(f"UC3 (Correlations): #{top_corr.get('rank')} {top_corr.get('cause_or_factor')} ({top_corr.get('evidence_certainty_level')}).")

        return QAResponse(
            question=question,
            sanitized_central_query=sanitized,
            forwarded_to_central=True,
            mode="central_local_hook",
            answer=(
                "I checked the Central Agent Network's verified knowledge snapshots (UC1–UC3). "
                "You can ask specifically about probable causes of ALS (e.g., genetics, TDP-43, glutamate, "
                "environmental toxins), documented ALS reversals (e.g., ST.A.R., R.O.A.R., IGFBP7, curcumin, "
                "Lunasin), clinical trials, or how causes correlate with recovery."
            ),
            highlights=highlights,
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
        uc3: dict[str, Any] | None,
        uc2: dict[str, Any] | None,
        keyword: str,
    ) -> QAResponse:
        if uc3:
            for item in uc3.get("top_correlations", []):
                blob = f"{item.get('id', '')} {item.get('cause_or_factor', '')} {item.get('substantiation', '')}".lower()
                if keyword in blob:
                    return QAResponse(
                        question=question,
                        sanitized_central_query=sanitized,
                        forwarded_to_central=True,
                        mode="central_local_hook",
                        answer=item.get("substantiation", ""),
                        highlights=[
                            f"Rank #{item.get('rank')} in UC3: {item.get('cause_or_factor')}",
                            f"Intended effect: {item.get('intended_effect_on_reversal')}",
                            f"Evidence certainty: {item.get('evidence_certainty_level')} (plausibility {item.get('plausibility_score')}/100)",
                        ],
                        sources=self._collect_uc3_sources([item]),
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
    def _collect_uc3_sources(items: list[dict[str, Any]]) -> list[SourceCitation]:
        citations: list[SourceCitation] = []
        seen: set[str] = set()
        for item in items:
            for src in item.get("sources", []):
                url = src.get("url", "")
                if url and url not in seen and len(citations) < 6:
                    seen.add(url)
                    origin = "UC1" if src.get("origin_agent") == "uc1_als_causes" else "UC2"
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
                "Local stub mode active: responses are general placeholders until connected to the Central Agent Network output or UC6 API endpoint.",
                MEDICAL_DISCLAIMER,
            ],
        )
