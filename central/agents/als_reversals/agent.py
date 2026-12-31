"""Core logic of ALSReversalsAgent: fetches HealingALS & ALS Winners (alswinners.com) individuals, cross-references Dr. Bedlack, and enriches missing approaches."""

from __future__ import annotations

import time
from collections.abc import Callable
from pathlib import Path

from .config import DEFAULT_INSTRUCTIONS_PATH, load_instructions
from .extractor import (
    compute_summary_stats,
    enrich_from_web_hits,
    merge_alswinners_individuals,
    parse_alswinners_individual,
    parse_healingals_individual,
)
from .models import (
    ALSReversalsReport,
    AgentStepLog,
    BedlackReference,
    ReversalIndividual,
    SourceReference,
)
from .tools import ALSWinnerTool, BedlackReferenceTool, HealingALSTool, WebSearchTool

ProgressCallback = Callable[[str], None]

CATEGORY_SORT_ORDER = {
    "Full ALS Reversal": 1,
    "Long-Term Survivor / Partial Reversal": 2,
    "ALS Reversal in Progress": 3,
    "Recent ALS Reversal": 4,
    "ALS Winners — Documented Recovery": 5,
}


class ALSReversalsAgent:
    """Catalogs documented individual ALS reversals from HealingALS.org & alswinners.com with Dr. Bedlack cross-reference."""

    def __init__(
        self,
        instructions_path: Path = DEFAULT_INSTRUCTIONS_PATH,
        max_web_lookups_override: int | None = None,
    ) -> None:
        self.instructions_path = instructions_path
        self.max_web_lookups_override = max_web_lookups_override
        self.healingals_tool = HealingALSTool()
        self.alswinners_tool = ALSWinnerTool()
        self.bedlack_tool = BedlackReferenceTool()
        self.web_tool = WebSearchTool()

    def run(self, on_progress: ProgressCallback | None = None) -> ALSReversalsReport:
        notify = on_progress or (lambda _msg: None)
        steps: list[AgentStepLog] = []
        verified_sources_by_url: dict[str, SourceReference] = {}

        # Step 1: Load instructions
        t0 = time.perf_counter()
        notify("Step 1/6: Loading HealingALS, ALS Winners & Bedlack configuration from instructions.md...")
        cfg = load_instructions(self.instructions_path)
        max_web_lookups = (
            self.max_web_lookups_override
            if self.max_web_lookups_override is not None
            else cfg.max_web_lookups
        )
        steps.append(
            AgentStepLog(
                step="1. Instructions",
                tool="ConfigLoader",
                detail=f"{cfg.path.name}: primary={cfg.primary_page_url}, alswinners={cfg.alswinners_url}, max_web_lookups={max_web_lookups}",
                items_found=1,
                duration_seconds=round(time.perf_counter() - t0, 2),
                status="ok",
            )
        )

        # Step 2: Fetch full HealingALS individual directory
        t1 = time.perf_counter()
        notify("Step 2/6: Fetching all individual ALS reversals from healingals.org...")
        raw_items = self.healingals_tool.fetch_all_individuals(cfg.primary_api_url)
        if not raw_items:
            raise RuntimeError(
                f"Could not retrieve individual ALS reversals from {cfg.primary_api_url}."
            )

        # Deduplicate by WordPress slug/ID and parse
        seen_ids: set[str] = set()
        individuals: list[ReversalIndividual] = []
        for raw in raw_items:
            person = parse_healingals_individual(raw)
            if person.id in seen_ids:
                continue
            seen_ids.add(person.id)
            individuals.append(person)

        verified_sources_by_url[cfg.primary_page_url] = SourceReference(
            title="HealingALS — ALS Reversals Directory",
            url=cfg.primary_page_url,
            source_type="healingals_directory",
            domain="healingals.org",
        )
        for person in individuals:
            verified_sources_by_url[person.source_url] = SourceReference(
                title=f"HealingALS Profile — {person.name}",
                url=person.source_url,
                source_type="healingals_directory",
                domain="healingals.org",
            )

        initial_known = sum(1 for p in individuals if p.approach_known)
        steps.append(
            AgentStepLog(
                step="2. HealingALS Directory",
                tool="HealingALSTool",
                detail=(
                    f"{len(individuals)} individuals fetched from healingals.org "
                    f"({initial_known} with approach on profile, {len(individuals) - initial_known} missing)"
                ),
                items_found=len(individuals),
                duration_seconds=round(time.perf_counter() - t1, 2),
                status="ok",
            )
        )

        # Step 2b: Fetch & merge ALS Winners (alswinners.com) directory & Kim Cherry's protocol
        t_aw = time.perf_counter()
        notify("Step 3/6: Fetching documented ALS recovery approaches from alswinners.com...")
        try:
            raw_aw_items = self.alswinners_tool.fetch_all_individuals(
                base_url=cfg.alswinners_url,
                others_url=cfg.alswinners_others_url,
            )
            parsed_aw = [parse_alswinners_individual(item) for item in raw_aw_items]
            individuals, aw_merged, aw_added = merge_alswinners_individuals(individuals, parsed_aw)
            verified_sources_by_url[cfg.alswinners_url] = SourceReference(
                title="ALS Winners (alswinners.com) — The Road to Recovery",
                url=cfg.alswinners_url,
                source_type="alswinners_directory",
                domain="alswinners.com",
            )
            verified_sources_by_url[cfg.alswinners_others_url] = SourceReference(
                title="ALS Winners — Others Winning the ALS Fight",
                url=cfg.alswinners_others_url,
                source_type="alswinners_directory",
                domain="alswinners.com",
            )
            steps.append(
                AgentStepLog(
                    step="3. ALS Winners Directory",
                    tool="ALSWinnerTool",
                    detail=(
                        f"{len(parsed_aw)} individuals fetched from alswinners.com "
                        f"({aw_merged} merged with HealingALS, {aw_added} newly added)"
                    ),
                    items_found=len(parsed_aw),
                    duration_seconds=round(time.perf_counter() - t_aw, 2),
                    status="ok" if parsed_aw else "warning",
                )
            )
        except Exception as exc:  # noqa: BLE001
            steps.append(
                AgentStepLog(
                    step="3. ALS Winners Directory",
                    tool="ALSWinnerTool",
                    detail=f"alswinners.com fetch failed (continuing with HealingALS): {exc}",
                    items_found=0,
                    duration_seconds=round(time.perf_counter() - t_aw, 2),
                    status="warning",
                )
            )

        # Step 4: Supplementary cross-reference from Dr. Richard Bedlack (alsreversals.com)
        t2 = time.perf_counter()
        notify("Step 4/6: Fetching Dr. Richard Bedlack's confirmed reversal count (alsreversals.com)...")
        bedlack_count = self.bedlack_tool.fetch_confirmed_count(cfg.bedlack_url)
        bedlack_ref = BedlackReference(
            registry_url=cfg.bedlack_url,
            confirmed_reversals_count=bedlack_count,
        )
        verified_sources_by_url[cfg.bedlack_url] = SourceReference(
            title="Dr. Richard Bedlack / Duke ST.A.R. — ALS Reversals Registry",
            url=cfg.bedlack_url,
            source_type="bedlack_registry",
            domain="alsreversals.com",
        )
        steps.append(
            AgentStepLog(
                step="4. Bedlack Cross-Ref",
                tool="BedlackReferenceTool",
                detail=(
                    f"alsreversals.com live count = {bedlack_count}"
                    if bedlack_count is not None
                    else "alsreversals.com reachable/count not parsed"
                ),
                items_found=1 if bedlack_count is not None else 0,
                duration_seconds=round(time.perf_counter() - t2, 2),
                status="ok" if bedlack_count is not None else "warning",
            )
        )

        # Step 5: Supplementary web search for individuals missing approach details
        t3 = time.perf_counter()
        missing_indices = [i for i, p in enumerate(individuals) if not p.approach_known]
        lookups_to_run = missing_indices[: max(0, max_web_lookups)]
        enriched_count = 0
        if lookups_to_run:
            notify(
                f"Step 5/6: Searching public web for {len(lookups_to_run)} individuals missing profile details..."
            )
            for idx_pos, person_idx in enumerate(lookups_to_run):
                if idx_pos > 0:
                    time.sleep(0.35)
                person = individuals[person_idx]
                query = f'"{person.name}" "ALS" reversal OR healing OR recovery'
                try:
                    hits = self.web_tool.search(query, max_results=cfg.results_per_lookup)
                    updated = enrich_from_web_hits(person, hits)
                    if updated.approach_known:
                        individuals[person_idx] = updated
                        enriched_count += 1
                        for src in updated.additional_sources:
                            verified_sources_by_url[src.url] = src
                except Exception:  # noqa: BLE001
                    continue

        steps.append(
            AgentStepLog(
                step="5. Web Enrichment",
                tool="WebSearchTool",
                detail=(
                    f"Searched {len(lookups_to_run)}/{len(missing_indices)} profiles lacking details -> "
                    f"found verifiable approaches for {enriched_count}"
                ),
                items_found=enriched_count,
                duration_seconds=round(time.perf_counter() - t3, 2),
                status="ok",
            )
        )

        # Step 6: Sort consistently and compute summary stats
        t4 = time.perf_counter()
        notify("Step 6/6: Compiling final HealingALS + ALS Winners individual table and summary statistics...")
        individuals.sort(
            key=lambda p: (CATEGORY_SORT_ORDER.get(p.category, 99), p.name.lower())
        )
        summary_stats = compute_summary_stats(individuals)
        steps.append(
            AgentStepLog(
                step="6. Summary",
                tool="ReversalsExtractor",
                detail=(
                    f"{summary_stats.total_individuals} total individuals: "
                    f"{summary_stats.approach_known_count} approach known, "
                    f"{summary_stats.approach_unknown_count} unknown"
                ),
                items_found=summary_stats.total_individuals,
                duration_seconds=round(time.perf_counter() - t4, 2),
                status="ok",
            )
        )

        all_sources = list(verified_sources_by_url.values())
        return ALSReversalsReport(
            instructions_file=str(cfg.path),
            primary_source_url=cfg.primary_page_url,
            secondary_source_urls=[cfg.alswinners_url, cfg.alswinners_others_url],
            bedlack_reference=bedlack_ref,
            summary_stats=summary_stats,
            individuals=individuals,
            total_sources_collected=len(all_sources),
            all_verified_sources=all_sources,
            steps=steps,
        )
