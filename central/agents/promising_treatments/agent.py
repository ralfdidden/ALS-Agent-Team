"""Core logic of PromisingTreatmentsAgent: loads instructions.md, gathers live Dr. Bedlack/ST.A.R./R.O.A.R./ClinicalTrials sources, and builds the report."""

from __future__ import annotations

import time
from collections.abc import Callable
from pathlib import Path

from .config import DEFAULT_INSTRUCTIONS_PATH, load_instructions
from .extractor import build_reversals_overview
from .models import (
    AgentStepLog,
    ClinicalTrialInfo,
    PromisingTreatmentsReport,
    SourceDocument,
    SourceReference,
)
from .tools import (
    ClinicalTrialsTool,
    OfficialSiteTool,
    PageFetcherTool,
    PubMedTool,
    WebSearchTool,
    is_preferred_domain,
)

ProgressCallback = Callable[[str], None]


class PromisingTreatmentsAgent:
    """Standalone research agent for cataloging promising ALS treatments, supplements, cohorts, and clinical trials."""

    def __init__(
        self,
        instructions_path: Path = DEFAULT_INSTRUCTIONS_PATH,
        max_pubmed_per_query: int = 12,
        max_web_per_query: int = 6,
        max_web_pages_to_fetch: int = 3,
    ) -> None:
        self.instructions_path = instructions_path
        self.max_pubmed_per_query = max_pubmed_per_query
        self.max_web_per_query = max_web_per_query
        self.max_web_pages_to_fetch = max_web_pages_to_fetch

        self.official_tool = OfficialSiteTool()
        self.pubmed_tool = PubMedTool()
        self.trials_tool = ClinicalTrialsTool()
        self.web_tool = WebSearchTool()
        self.page_tool = PageFetcherTool()

    def run(self, on_progress: ProgressCallback | None = None) -> PromisingTreatmentsReport:
        """Execute the full live promising treatments & clinical trials research flow and return a validated report."""
        notify = on_progress or (lambda _msg: None)
        steps: list[AgentStepLog] = []
        docs_by_url: dict[str, SourceDocument] = {}
        trials_by_nct: dict[str, ClinicalTrialInfo] = {}

        # Step 1: Load system instructions and preferred sources from instructions.md
        t0 = time.perf_counter()
        notify("Step 1/6: Loading system instructions and preferred sources from instructions.md...")
        cfg = load_instructions(self.instructions_path)
        steps.append(
            AgentStepLog(
                step="1. Instructions",
                tool="ConfigLoader",
                detail=(
                    f"{cfg.path.name}: {len(cfg.preferred_domains)} domains, "
                    f"{len(cfg.seed_urls)} seed URLs, {len(cfg.pubmed_queries)} PubMed queries"
                ),
                items_found=len(cfg.seed_urls) + len(cfg.pubmed_queries) + len(cfg.web_queries),
                duration_seconds=round(time.perf_counter() - t0, 2),
                status="ok",
            )
        )

        # Step 2: Fetch official registry seed pages (primary registry: alsreversals.com)
        notify("Step 2/6: Fetching primary ALS reversals registry pages (alsreversals.com)...")
        t_site = time.perf_counter()
        official_docs, program_overview = self.official_tool.fetch_seed_pages(cfg.seed_urls)
        added_official = self._merge_docs(docs_by_url, official_docs)
        count_txt = (
            f"counter={program_overview.confirmed_reversals_count}"
            if program_overview.confirmed_reversals_count is not None
            else "counter not found"
        )
        steps.append(
            AgentStepLog(
                step="2. Primary Registry",
                tool="OfficialSiteTool",
                detail=f"{added_official}/{len(cfg.seed_urls)} pages fetched ({count_txt})",
                items_found=added_official,
                duration_seconds=round(time.perf_counter() - t_site, 2),
                status="ok" if added_official > 0 else "warning",
            )
        )

        # Step 3: Peer-reviewed literature via PubMed (ST.A.R., R.O.A.R., ALSUntangled, general case reports)
        notify("Step 3/6: Searching peer-reviewed ALS reversal literature via PubMed...")
        for idx, query in enumerate(cfg.pubmed_queries):
            if idx > 0:
                time.sleep(0.35)
            t_pm = time.perf_counter()
            try:
                pm_docs = self.pubmed_tool.search(query, max_results=self.max_pubmed_per_query)
                added = self._merge_docs(docs_by_url, pm_docs)
                steps.append(
                    AgentStepLog(
                        step="3. PubMed",
                        tool="PubMedTool",
                        detail=query[:80] + ("..." if len(query) > 80 else ""),
                        items_found=added,
                        duration_seconds=round(time.perf_counter() - t_pm, 2),
                        status="ok" if added > 0 else "warning",
                    )
                )
            except Exception as exc:  # noqa: BLE001
                steps.append(
                    AgentStepLog(
                        step="3. PubMed",
                        tool="PubMedTool",
                        detail=f"PubMed query failed ({type(exc).__name__})",
                        items_found=0,
                        duration_seconds=round(time.perf_counter() - t_pm, 2),
                        status="warning",
                    )
                )

        # Step 4: Clinical studies via ClinicalTrials.gov API v2
        notify("Step 4/6: Fetching ALS reversal trials via ClinicalTrials.gov...")
        for query in cfg.clinical_trials_queries:
            t_ct = time.perf_counter()
            try:
                trials, trial_docs = self.trials_tool.search(query, max_results=15)
                # Keep only genuinely ALS-related clinical studies
                als_trials = [
                    t for t in trials
                    if any(tok in f"{t.title} {t.summary}".lower() for tok in ("als", "amyotrophic"))
                ]
                als_ncts = {t.nct_id for t in als_trials}
                als_trial_docs = [d for d in trial_docs if d.nct_id in als_ncts]
                for trial in als_trials:
                    trials_by_nct[trial.nct_id] = trial
                added = self._merge_docs(docs_by_url, als_trial_docs)
                steps.append(
                    AgentStepLog(
                        step="4. ClinicalTrials",
                        tool="ClinicalTrialsTool",
                        detail=f"{len(als_trials)} ALS trials found ({query[:50]})",
                        items_found=added,
                        duration_seconds=round(time.perf_counter() - t_ct, 2),
                        status="ok" if als_trials else "warning",
                    )
                )
            except Exception as exc:  # noqa: BLE001
                steps.append(
                    AgentStepLog(
                        step="4. ClinicalTrials",
                        tool="ClinicalTrialsTool",
                        detail=f"ClinicalTrials query failed ({type(exc).__name__})",
                        items_found=0,
                        duration_seconds=round(time.perf_counter() - t_ct, 2),
                        status="warning",
                    )
                )

        # Step 5: Supplementary live web search (registries, case reports, ALSUntangled, etc.)
        notify("Step 5/6: Searching supplementary live web sources...")
        web_added_total = 0
        for idx, query in enumerate(cfg.web_queries):
            if idx > 0:
                time.sleep(0.5)
            t_w = time.perf_counter()
            try:
                web_docs = self.web_tool.search(query, max_results=self.max_web_per_query)
                added = self._merge_docs(docs_by_url, web_docs)
                web_added_total += added
                steps.append(
                    AgentStepLog(
                        step="5. Web Search",
                        tool="WebSearchTool",
                        detail=query,
                        items_found=added,
                        duration_seconds=round(time.perf_counter() - t_w, 2),
                        status="ok" if added > 0 else "warning",
                    )
                )
            except Exception as exc:  # noqa: BLE001
                steps.append(
                    AgentStepLog(
                        step="5. Web Search",
                        tool="WebSearchTool",
                        detail=f"{query} -> no results ({type(exc).__name__})",
                        items_found=0,
                        duration_seconds=round(time.perf_counter() - t_w, 2),
                        status="warning",
                    )
                )

        # Fetch full text from top preferred web pages (if any found)
        if web_added_total > 0 and self.max_web_pages_to_fetch > 0:
            self._enrich_preferred_web_pages(
                list(docs_by_url.values()),
                cfg.preferred_domains,
                steps,
            )

        all_docs = list(docs_by_url.values())
        if not all_docs:
            raise RuntimeError(
                "Could not retrieve any live internet results. Check your network connection."
            )

        # Step 6: Source-driven synthesis of cases & clustered cohorts (no fabricated data)
        notify("Step 6/6: Building structured overview from verified sources...")
        t_syn = time.perf_counter()
        clinical_trials = list(trials_by_nct.values())
        reversals_overview = build_reversals_overview(all_docs, program_overview, clinical_trials)
        steps.append(
            AgentStepLog(
                step="6. Synthesis",
                tool="ReversalsExtractor",
                detail=f"{len(all_docs)} live sources -> {len(reversals_overview)} case/cohort entries",
                items_found=len(reversals_overview),
                duration_seconds=round(time.perf_counter() - t_syn, 2),
                status="ok",
            )
        )

        # Summary of all unique sources by type
        sources_by_type: dict[str, int] = {}
        all_verified_sources: list[SourceReference] = []
        for doc in all_docs:
            sources_by_type[doc.source_type] = sources_by_type.get(doc.source_type, 0) + 1
            all_verified_sources.append(
                SourceReference(
                    title=doc.title,
                    url=doc.url,
                    source_type=doc.source_type,
                    domain=doc.domain,
                    year=doc.year,
                    identifier=(f"PMID:{doc.pmid}" if doc.pmid else doc.nct_id),
                )
            )

        return PromisingTreatmentsReport(
            instructions_file=str(cfg.path),
            program_overview=program_overview,
            treatments_overview=reversals_overview,
            clinical_trials=clinical_trials,
            total_sources_collected=len(all_docs),
            sources_by_type=sources_by_type,
            all_verified_sources=all_verified_sources,
            steps=steps,
        )

    @staticmethod
    def _merge_docs(store: dict[str, SourceDocument], new_docs: list[SourceDocument]) -> int:
        added = 0
        for doc in new_docs:
            key = doc.url.rstrip("/")
            if key not in store:
                store[key] = doc
                added += 1
        return added

    def _enrich_preferred_web_pages(
        self,
        documents: list[SourceDocument],
        preferred_domains: tuple[str, ...],
        steps: list[AgentStepLog],
    ) -> None:
        candidates = [d for d in documents if d.source_type == "web" and not d.full_text]
        candidates.sort(
            key=lambda d: (
                is_preferred_domain(d.domain, preferred_domains),
                "reversal" in d.title.lower() or "bedlack" in d.combined_text.lower(),
            ),
            reverse=True,
        )
        selected = candidates[: self.max_web_pages_to_fetch]
        if not selected:
            return

        t0 = time.perf_counter()
        fetched_domains: list[str] = []
        for doc in selected:
            try:
                text = self.page_tool.fetch_text(doc.url)
                if len(text) >= 200:
                    doc.full_text = text
                    fetched_domains.append(doc.domain)
            except Exception:  # noqa: BLE001
                continue

        steps.append(
            AgentStepLog(
                step="5b. Page Extraction",
                tool="PageFetcherTool",
                detail=(
                    f"{len(fetched_domains)}/{len(selected)} web pages fetched "
                    f"({', '.join(fetched_domains)})"
                    if fetched_domains
                    else f"0/{len(selected)} extra web pages fetched"
                ),
                items_found=len(fetched_domains),
                duration_seconds=round(time.perf_counter() - t0, 2),
                status="ok" if fetched_domains else "warning",
            )
        )
