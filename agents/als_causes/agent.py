"""Kernlogica van de ALSResearchAgent: plannen, live zoeken, bronnen uitlezen en synthetiseren."""

from __future__ import annotations

import time
from collections.abc import Callable

from .models import ALSResearchReport, AgentStepLog, SearchDocument
from .synthesizer import synthesize_top_causes
from .tools import EuropePMCTool, PageFetcherTool, PubMedTool, WebSearchTool, is_authoritative_domain

DEFAULT_WEB_QUERIES: tuple[str, ...] = (
    "causes of ALS amyotrophic lateral sclerosis",
    "ALS oorzaken genetisch omgevingsfactoren",
)

DEFAULT_PUBMED_QUERIES: tuple[str, ...] = (
    '"amyotrophic lateral sclerosis"[Title] AND (etiology[Title/Abstract] OR pathogenesis[Title/Abstract]) AND review[Publication Type]',
    '"amyotrophic lateral sclerosis"[Title] AND ("risk factors"[Title/Abstract] OR "environmental"[Title/Abstract] OR "excitotoxicity"[Title/Abstract] OR "neuroinflammation"[Title/Abstract])',
)

ProgressCallback = Callable[[str], None]


class ALSResearchAgent:
    """Autonome onderzoeksagent die live op internet de 5 meest verdachte oorzaken van ALS verzamelt."""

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
        """Voer de volledige agent-cyclus uit en retourneer een gestructureerd rapport."""
        notify = on_progress or (lambda _msg: None)
        steps: list[AgentStepLog] = []
        documents_by_url: dict[str, SearchDocument] = {}
        queries_executed: list[str] = []

        # Fase 1: Onderzoeksplan opstellen
        t0 = time.perf_counter()
        notify("Fase 1/5: Onderzoeksplan en zoekvragen samenstellen...")
        web_queries = list(DEFAULT_WEB_QUERIES)
        sci_queries = list(DEFAULT_PUBMED_QUERIES)
        steps.append(
            AgentStepLog(
                step="1. Onderzoeksplan",
                tool="Planner",
                detail=f"{len(web_queries)} webzoekvragen + {len(sci_queries)} PubMed-literatuurvragen",
                items_found=len(web_queries) + len(sci_queries),
                duration_seconds=round(time.perf_counter() - t0, 2),
                status="ok",
            )
        )

        # Fase 2: Live webzoektocht
        notify("Fase 2/5: Live zoeken op het internet (webbronnen)...")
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
                        step="2. Webzoektocht",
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
                        step="2. Webzoektocht",
                        tool="WebSearchTool",
                        detail=f"{query} -> mislukt ({type(exc).__name__})",
                        items_found=0,
                        duration_seconds=round(time.perf_counter() - step_start, 2),
                        status="warning",
                    )
                )

        # Fase 3: Wetenschappelijke literatuur via PubMed (met Europe PMC fallback)
        notify("Fase 3/5: Peer-reviewed literatuur doorzoeken via PubMed...")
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
                        step="3. Literatuur",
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
                        step="3. Literatuur",
                        tool="PubMedTool",
                        detail=f"PubMed-query mislukt ({type(exc).__name__})",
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
                        step="3b. Fallback-lit.",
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
                        step="3b. Fallback-lit.",
                        tool="EuropePMCTool",
                        detail=f"Europe PMC fallback mislukt ({type(exc).__name__})",
                        items_found=0,
                        duration_seconds=round(time.perf_counter() - step_start, 2),
                        status="warning",
                    )
                )

        all_docs = list(documents_by_url.values())
        if not all_docs:
            raise RuntimeError(
                "Geen enkel internetresultaat kunnen ophalen. Controleer de netwerkverbinding en probeer opnieuw."
            )

        # Fase 4: Verdiepende tekstextractie van gezaghebbende webpagina's
        notify("Fase 4/5: Inhoud ophalen van meest gezaghebbende webpagina's...")
        pages_fetched = self._enrich_top_web_pages(all_docs, steps)

        # Fase 5: Synthese en rangschikking van de top-N oorzaken
        notify(f"Fase 5/5: Bewijs analyseren en top {self.top_n} oorzaken rangschikken...")
        synth_start = time.perf_counter()
        top_causes = synthesize_top_causes(all_docs, top_n=self.top_n)
        if not top_causes:
            raise RuntimeError(
                "De opgehaalde documenten bevatten onvoldoende herkenbare aanwijzingen over ALS-oorzaken."
            )

        steps.append(
            AgentStepLog(
                step="5. Bewijssynthese",
                tool="Synthesizer",
                detail=f"{len(all_docs)} bronnen geanalyseerd -> top {len(top_causes)} oorzaken geselecteerd",
                items_found=len(top_causes),
                duration_seconds=round(time.perf_counter() - synth_start, 2),
                status="ok",
            )
        )

        web_count = sum(1 for doc in all_docs if doc.source_type == "web")
        sci_count = sum(1 for doc in all_docs if doc.source_type == "scientific")

        return ALSResearchReport(
            topic=f"De {len(top_causes)} meest verdachte mogelijke oorzaken van ALS (Amyotrofische Laterale Sclerose)",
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
        """Voeg nieuwe documenten toe zonder dubbele URLs."""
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
        """Haal volledige paginatekst op voor een selectie van de beste webbronnen."""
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
            f"{fetched_count}/{len(selected)} pagina's uitgelezen ({', '.join(fetched_domains[:4])})"
            if fetched_domains
            else f"0/{len(selected)} pagina's uitgelezen (snippets en abstracts gebruikt)"
        )
        steps.append(
            AgentStepLog(
                step="4. Pagina-extractie",
                tool="PageFetcherTool",
                detail=detail,
                items_found=fetched_count,
                duration_seconds=round(time.perf_counter() - step_start, 2),
                status="ok" if fetched_count > 0 else "warning",
            )
        )
        return fetched_count
