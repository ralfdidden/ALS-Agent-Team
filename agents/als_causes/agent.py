"""Core logic of ALSResearchAgent: planning, live search, page extraction, and synthesis."""

from __future__ import annotations

import time
from collections.abc import Callable

from .models import ALSResearchReport, AgentStepLog, SearchDocument
from .synthesizer import synthesize_top_causes
from .tools import EuropePMCTool, PageFetcherTool, PubMedTool, WebSearchTool, is_authoritative_domain

DEFAULT_WEB_QUERIES: tuple[str, ...] = (
    "causes of ALS amyotrophic lateral sclerosis",
    "ALS genetic environmental risk factors pathogenesis",
)

DEFAULT_PUBMED_QUERIES: tuple[str, ...] = (
    '"amyotrophic lateral sclerosis"[Title] AND (etiology[Title/Abstract] OR pathogenesis[Title/Abstract]) AND review[Publication Type]',
    '"amyotrophic lateral sclerosis"[Title] AND ("risk factors"[Title/Abstract] OR "environmental"[Title/Abstract] OR "excitotoxicity"[Title/Abstract] OR "neuroinflammation"[Title/Abstract])',
)

ProgressCallback = Callable[[str], None]


class ALSResearchAgent:
    """Autonomous research agent that collects the top suspected causes of ALS from live sources."""

    def __init__(
        self,
        top_n: int = 5,
        max_web_results_per_query: int = 7,
        max_scientific_results_per_query: int = 10,
        max_pages_to_fetch: int = 5,
    ) -> None:
        self.top_n = top_n
        self.max_web_results_per_query = max_web_results_per_query
        self.max_scientific_results_per_query = max_scientific_results_per_query
        self.max_pages_to_fetch = max_pages_to_fetch

        self.web_tool = WebSearchTool()
        self.pubmed_tool = PubMedTool()
        self.epmc_tool = EuropePMCTool()
        self.page_tool = PageFetcherTool()

    def run(self, on_progress: ProgressCallback | None = None) -> ALSResearchReport:
        """Execute the full agent cycle and return a structured report."""
        notify = on_progress or (lambda _msg: None)
        steps: list[AgentStepLog] = []
        documents_by_url: dict[str, SearchDocument] = {}
        queries_executed: list[str] = []

        # Phase 1: Build research plan
        t0 = time.perf_counter()
        notify("Phase 1/5: Preparing research plan and search queries...")
        web_queries = list(DEFAULT_WEB_QUERIES)
        sci_queries = list(DEFAULT_PUBMED_QUERIES)
        steps.append(
            AgentStepLog(
                step="1. Research Plan",
                tool="Planner",
                detail=f"{len(web_queries)} web queries + {len(sci_queries)} PubMed literature queries",
                items_found=len(web_queries) + len(sci_queries),
                duration_seconds=round(time.perf_counter() - t0, 2),
                status="ok",
            )
        )

        # Phase 2: Live web search
        notify("Phase 2/5: Searching the live web for medical sources...")
        for idx, query in enumerate(web_queries):
            if idx > 0:
                time.sleep(0.4)
            queries_executed.append(query)
            step_start = time.perf_counter()
            try:
                docs = self.web_tool.search(query, max_results=self.max_web_results_per_query)
                added = self._merge_documents(documents_by_url, docs)
                steps.append(
                    AgentStepLog(
                        step="2. Web Search",
                        tool="WebSearchTool",
                        detail=query,
                        items_found=added,
                        duration_seconds=round(time.perf_counter() - step_start, 2),
                        status="ok" if added > 0 else "warning",
                    )
                )
            except Exception as exc:  # noqa: BLE001
                steps.append(
                    AgentStepLog(
                        step="2. Web Search",
                        tool="WebSearchTool",
                        detail=f"{query} -> failed ({type(exc).__name__})",
                        items_found=0,
                        duration_seconds=round(time.perf_counter() - step_start, 2),
                        status="warning",
                    )
                )

        # Phase 3: Peer-reviewed literature via PubMed (with Europe PMC fallback)
        notify("Phase 3/5: Searching peer-reviewed literature via PubMed...")
        sci_added_total = 0
        for idx, query in enumerate(sci_queries):
            if idx > 0:
                time.sleep(0.35)
            queries_executed.append(query)
            step_start = time.perf_counter()
            try:
                docs = self.pubmed_tool.search(query, max_results=self.max_scientific_results_per_query)
                added = self._merge_documents(documents_by_url, docs)
                sci_added_total += added
                steps.append(
                    AgentStepLog(
                        step="3. Literature",
                        tool="PubMedTool",
                        detail=query[:85] + ("..." if len(query) > 85 else ""),
                        items_found=added,
                        duration_seconds=round(time.perf_counter() - step_start, 2),
                        status="ok" if added > 0 else "warning",
                    )
                )
            except Exception as exc:  # noqa: BLE001
                steps.append(
                    AgentStepLog(
                        step="3. Literature",
                        tool="PubMedTool",
                        detail=f"PubMed query failed ({type(exc).__name__})",
                        items_found=0,
                        duration_seconds=round(time.perf_counter() - step_start, 2),
                        status="warning",
                    )
                )

        if sci_added_total == 0:
            fallback_query = "amyotrophic lateral sclerosis causes pathogenesis risk factors"
            queries_executed.append(fallback_query)
            step_start = time.perf_counter()
            try:
                docs = self.epmc_tool.search(fallback_query, max_results=12)
                added = self._merge_documents(documents_by_url, docs)
                steps.append(
                    AgentStepLog(
                        step="3b. Fallback Lit.",
                        tool="EuropePMCTool",
                        detail=fallback_query,
                        items_found=added,
                        duration_seconds=round(time.perf_counter() - step_start, 2),
                        status="ok" if added > 0 else "warning",
                    )
                )
            except Exception as exc:  # noqa: BLE001
                steps.append(
                    AgentStepLog(
                        step="3b. Fallback Lit.",
                        tool="EuropePMCTool",
                        detail=f"Europe PMC fallback failed ({type(exc).__name__})",
                        items_found=0,
                        duration_seconds=round(time.perf_counter() - step_start, 2),
                        status="warning",
                    )
                )

        all_docs = list(documents_by_url.values())
        if not all_docs:
            raise RuntimeError(
                "Could not retrieve any live internet results. Check your network connection and try again."
            )

        # Phase 4: Deep text extraction from authoritative web pages
        notify("Phase 4/5: Fetching full content from top authoritative web pages...")
        pages_fetched = self._enrich_top_web_pages(all_docs, steps)

        # Phase 5: Evidence synthesis and ranking of the top-N causes
        notify(f"Phase 5/5: Analyzing evidence and ranking top {self.top_n} causes...")
        synth_start = time.perf_counter()
        top_causes = synthesize_top_causes(all_docs, top_n=self.top_n)
        if not top_causes:
            raise RuntimeError(
                "The retrieved documents did not contain sufficient recognizable evidence about ALS causes."
            )

        steps.append(
            AgentStepLog(
                step="5. Synthesis",
                tool="Synthesizer",
                detail=f"{len(all_docs)} sources analyzed -> top {len(top_causes)} causes selected",
                items_found=len(top_causes),
                duration_seconds=round(time.perf_counter() - synth_start, 2),
                status="ok",
            )
        )

        web_count = sum(1 for doc in all_docs if doc.source_type == "web")
        sci_count = sum(1 for doc in all_docs if doc.source_type == "scientific")

        return ALSResearchReport(
            topic=f"Top {len(top_causes)} Most Suspected Potential Causes of ALS (Amyotrophic Lateral Sclerosis)",
            queries_executed=queries_executed,
            total_web_sources=web_count,
            total_scientific_sources=sci_count,
            pages_fetched=pages_fetched,
            top_causes=top_causes,
            steps=steps,
        )

    @staticmethod
    def _merge_documents(
        store: dict[str, SearchDocument],
        new_docs: list[SearchDocument],
    ) -> int:
        """Merge new documents into the store without duplicate URLs."""
        added = 0
        for doc in new_docs:
            normalized_url = doc.url.rstrip("/")
            if normalized_url not in store:
                store[normalized_url] = doc
                added += 1
        return added

    def _enrich_top_web_pages(
        self,
        documents: list[SearchDocument],
        steps: list[AgentStepLog],
    ) -> int:
        """Fetch full page text for a curated selection of top web sources."""
        candidates = [doc for doc in documents if doc.source_type == "web" and not doc.full_text]
        candidates.sort(
            key=lambda doc: (
                is_authoritative_domain(doc.domain),
                "als" in doc.title.lower() or "amyotrophic" in doc.title.lower(),
            ),
            reverse=True,
        )

        selected = candidates[: self.max_pages_to_fetch]
        fetched_count = 0
        step_start = time.perf_counter()
        fetched_domains: list[str] = []

        for doc in selected:
            try:
                text = self.page_tool.fetch_text(doc.url)
                if len(text) >= 200:
                    doc.full_text = text
                    fetched_count += 1
                    fetched_domains.append(doc.domain)
            except Exception:  # noqa: BLE001
                continue

        detail = (
            f"{fetched_count}/{len(selected)} pages fetched ({', '.join(fetched_domains[:4])})"
            if fetched_domains
            else f"0/{len(selected)} pages fetched (using snippets and abstracts)"
        )
        steps.append(
            AgentStepLog(
                step="4. Page Extraction",
                tool="PageFetcherTool",
                detail=detail,
                items_found=fetched_count,
                duration_seconds=round(time.perf_counter() - step_start, 2),
                status="ok" if fetched_count > 0 else "warning",
            )
        )
        return fetched_count
