"""Source-driven generator for 5 plain-language practical pointers (Option B frequency first, then Option A clinical strength)."""

from __future__ import annotations

from typing import Any

from .config import SuggestionsConfig
from .models import (
    PracticalSuggestionItem,
    PracticalSuggestionsReport,
    RelatedPageLink,
    SuggestionSourceRef,
)


def _match_individuals(
    reversals_raw: dict[str, Any],
    themes: tuple[str, ...] = (),
    keywords: tuple[str, ...] = (),
) -> list[dict[str, Any]]:
    matched: list[dict[str, Any]] = []
    for person in reversals_raw.get("individuals", []):
        if not person.get("approach_known"):
            continue
        p_themes = person.get("approach_themes", [])
        text_lower = str(person.get("recovery_approach", "")).lower()
        if any(t in p_themes for t in themes) or any(kw.lower() in text_lower for kw in keywords):
            matched.append(person)
    return matched


def _find_corr(corr_raw: dict[str, Any], *ids_or_keywords: str) -> dict[str, Any] | None:
    for item in corr_raw.get("top_correlations", []):
        cid = str(item.get("id", "")).lower()
        title = str(item.get("cause_or_factor", "")).lower()
        if any(k.lower() in cid or k.lower() in title for k in ids_or_keywords):
            return item
    return None


def _find_cause(causes_raw: dict[str, Any], *keywords: str) -> dict[str, Any] | None:
    for c in causes_raw.get("top_causes", []):
        hay = f"{c.get('name', '')} {c.get('category', '')}".lower()
        if any(k.lower() in hay for k in keywords):
            return c
    return None


def _collect_refs(
    individuals: list[dict[str, Any]],
    corr_item: dict[str, Any] | None = None,
    cause_item: dict[str, Any] | None = None,
    extra_refs: list[SuggestionSourceRef] | None = None,
    max_refs: int = 5,
) -> list[SuggestionSourceRef]:
    refs: list[SuggestionSourceRef] = []
    seen: set[str] = set()

    def _add(ref: SuggestionSourceRef) -> None:
        norm = ref.url.rstrip("/")
        if norm and norm not in seen and len(refs) < max_refs:
            seen.add(norm)
            refs.append(ref)

    for person in individuals[:2]:
        url = str(person.get("source_url", "")).strip()
        if url:
            _add(
                SuggestionSourceRef(
                    title=f"HealingALS story: {person.get('name', 'Individual')}",
                    url=url,
                    origin_agent="als_reversals",
                )
            )

    if corr_item:
        for src in corr_item.get("sources", [])[:3]:
            url = str(src.get("url", "")).strip()
            origin = src.get("origin_agent", "correlation_analysis")
            if origin not in ("als_causes", "als_reversals", "promising_treatments", "correlation_analysis"):
                origin = "correlation_analysis"
            if url:
                _add(
                    SuggestionSourceRef(
                        title=str(src.get("title", url)),
                        url=url,
                        origin_agent=origin,
                    )
                )

    if cause_item:
        for src in cause_item.get("sources", [])[:2]:
            url = str(src.get("url", "")).strip()
            if url:
                _add(
                    SuggestionSourceRef(
                        title=str(src.get("title", url)),
                        url=url,
                        origin_agent="als_causes",
                    )
                )

    for ref in extra_refs or []:
        _add(ref)

    return refs


def build_practical_suggestions(
    config: SuggestionsConfig,
    causes_raw: dict[str, Any],
    reversals_raw: dict[str, Any],
    treatments_raw: dict[str, Any],
    corr_raw: dict[str, Any],
) -> PracticalSuggestionsReport:
    """Build Top-N plain-language practical pointers ranked by HealingALS frequency first, then clinical strength."""
    stats = reversals_raw.get("summary_stats", {})
    doc_total = int(stats.get("approach_known_count", 0) or 0)
    total_hals = int(stats.get("total_individuals", 0) or 0)

    # Dynamic HealingALS matches per practical area
    m_mindbody = _match_individuals(
        reversals_raw,
        themes=("Mind-Body / Emotional / Spiritual", "Lifestyle / Physical & Breathing Therapy"),
        keywords=("stress", "mindset", "breathing", "sleep", "meditat", "emotional"),
    )
    m_supplements = _match_individuals(
        reversals_raw,
        themes=("Supplements & Nutraceuticals",),
        keywords=("supplement", "curcumin", "vitamin", "glutathione", "coq10"),
    )
    m_nutrition = _match_individuals(
        reversals_raw,
        themes=("Nutrition & Diet",),
        keywords=("diet", "nutrition", "organic", "anti-inflammatory", "keto", "vegan"),
    )
    m_detox_env = _match_individuals(
        reversals_raw,
        themes=("Detoxification", "Dental / Amalgam Removal"),
        keywords=("detox", "heavy metal", "mercury", "amalgam", "mold", "toxin", "pesticide"),
    )
    m_infections_med = _match_individuals(
        reversals_raw,
        themes=("Infections / Lyme & Coinfections", "Integrative / Off-Label / Medical"),
        keywords=("lyme", "infection", "genetic", "trial", "mimicker"),
    )

    corr_mind = _find_corr(corr_raw, "mindbody", "mind-body")
    corr_supp = _find_corr(corr_raw, "curcumin", "theracurmin")
    corr_nutr = _find_corr(corr_raw, "nutrition", "multimodal")
    corr_env = _find_corr(corr_raw, "environmental", "detox")
    corr_gen = _find_corr(corr_raw, "genetics", "igfbp7")
    corr_inf = _find_corr(corr_raw, "infections", "mimickers")

    cause_gen = _find_cause(causes_raw, "genetic")
    cause_oxid = _find_cause(causes_raw, "oxidative", "mitochondri")
    cause_neuro = _find_cause(causes_raw, "neuroinflammat", "immune")
    cause_env = _find_cause(causes_raw, "environmental", "toxin")

    def _plaus(c: dict[str, Any] | None, default: float = 40.0) -> float:
        return float(c.get("plausibility_score", default)) if c else default

    def _priority(hals_count: int, clinical_plaus: float) -> float:
        # Option B (HealingALS patient-reported frequency) weighted first, Option A (clinical plausibility) second
        return round(hals_count * 2.5 + clinical_plaus * 0.35, 1)

    bedlack_url = str(
        treatments_raw.get("program_overview", {}).get("confirmed_count_source_url")
        or "https://alsreversals.com/"
    )
    bedlack_ref = SuggestionSourceRef(
        title="Dr. Richard Bedlack — Duke ST.A.R. & R.O.A.R. Programs (alsreversals.com)",
        url=bedlack_url,
        origin_agent="promising_treatments",
    )

    candidates: list[PracticalSuggestionItem] = [
        PracticalSuggestionItem(
            rank=1,
            id="tip_mindbody_lifestyle",
            title="Support Calm, Restorative Sleep, Breathing & Emotional Well-Being",
            category="Daily Lifestyle & Stress Reduction",
            plain_summary=(
                "The single most common theme across documented recovery stories is actively lowering chronic "
                "stress, caring for emotional well-being, and keeping gentle daily routines for sleep, "
                "breathing, and movement."
            ),
            what_to_explore=[
                "Explore simple daily stress-reduction habits (such as breathwork, quiet reflection, meditation, or emotional support) that feel sustainable and calming.",
                "Pay attention to sleep quality and gentle, fatigue-respecting movement or stretching.",
                "Read how individuals on HealingALS combined emotional and lifestyle shifts alongside other changes.",
            ],
            why_it_ranks_here=(
                f"Mentioned in {len(m_mindbody)} of {doc_total} HealingALS profiles with documented approaches "
                f"(the most frequent patient-reported theme), alongside research linking chronic inflammation and stress pathways."
            ),
            evidence_label="Very common in recovery stories · Low risk · No clinical trials yet",
            evidence_tier="patient_reported",
            caution_note=(
                "Gentle stress reduction and good sleep are generally safe and helpful for quality of life, "
                "but have not been proven in clinical trials to slow or reverse ALS on their own."
            ),
            healingals_mention_count=len(m_mindbody),
            healingals_documented_total=doc_total,
            priority_score=_priority(len(m_mindbody), _plaus(corr_mind, 40.0)),
            related_pages=[
                RelatedPageLink(label="ALS Reversals Table", href="reversals.html"),
                RelatedPageLink(label="Top-10 Correlations", href="correlations.html"),
            ],
            sources=_collect_refs(m_mindbody, corr_mind, cause_neuro),
        ),
        PracticalSuggestionItem(
            rank=2,
            id="tip_supplements_evidence",
            title="Look Closely at Researched Supplements (and Skip Disproven Ones)",
            category="Supplements & Research Signals",
            plain_summary=(
                "Many people who experienced improvement took targeted supplements, and Dr. Bedlack's research "
                "has statistically compared which ones show up most often (such as bioavailable curcumin/Theracurmin, "
                "vitamin D, fish oil, glutathione, or CoQ10) while ruling out others like Lunasin."
            ),
            what_to_explore=[
                "Compare which supplements appear in both HealingALS stories and Dr. Bedlack's ST.A.R. / R.O.A.R. studies before trying anything new.",
                "Note that some heavily publicized supplements (such as Lunasin) showed no benefit in clinical testing.",
                "Check independent safety and interaction summaries (such as ALSUntangled reviews) to avoid unnecessary cost or side effects.",
            ],
            why_it_ranks_here=(
                f"Reported by {len(m_supplements)} of {doc_total} documented HealingALS individuals and supported by "
                "Dr. Bedlack's ST.A.R.-1 supplement cohort and R.O.A.R. pilot studies (including Theracurmin)."
            ),
            evidence_label="Frequent in stories + Pilot research · Efficacy not yet proven",
            evidence_tier="mixed_signals",
            caution_note=(
                "Supplements can interact with medications or cause side effects, and taking many at once makes it "
                "impossible to know what helps. None are clinically proven ALS cures."
            ),
            healingals_mention_count=len(m_supplements),
            healingals_documented_total=doc_total,
            priority_score=_priority(len(m_supplements), _plaus(corr_supp, 65.0)),
            related_pages=[
                RelatedPageLink(label="Promising Treatments & Trials", href="treatments.html"),
                RelatedPageLink(label="ALS Reversals Table", href="reversals.html"),
                RelatedPageLink(label="Top-10 Correlations", href="correlations.html"),
            ],
            sources=_collect_refs(m_supplements, corr_supp, cause_oxid, extra_refs=[bedlack_ref]),
        ),
        PracticalSuggestionItem(
            rank=3,
            id="tip_nutrition_diet",
            title="Focus on Nutrient-Dense, Anti-Inflammatory Everyday Nutrition",
            category="Food & Nutrition",
            plain_summary=(
                "Clean, whole-food, anti-inflammatory eating is a recurring pillar in recovery stories and aligns "
                "with research showing that oxidative stress and cellular energy strain play a central role in ALS."
            ),
            what_to_explore=[
                "Explore whole-food, minimally processed meals rich in colorful vegetables, healthy fats, and adequate protein/calories.",
                "Avoid extreme restrictive diets that cause unintended weight loss—maintaining body weight and energy is widely considered important in ALS.",
                "Review the nutrition patterns described across HealingALS profiles and see how they connect to oxidative-stress research.",
            ],
            why_it_ranks_here=(
                f"Highlighted by {len(m_nutrition)} of {doc_total} documented HealingALS individuals, aligning with "
                "oxidative stress & mitochondrial findings in ALS Causes and ST.A.R.-1 cohort observations."
            ),
            evidence_label="Frequent in stories + Biological rationale · Observational",
            evidence_tier="mixed_signals",
            caution_note=(
                "No single diet is proven to reverse ALS. Be cautious with overly restrictive diets if weight loss "
                "or swallowing difficulties are a concern."
            ),
            healingals_mention_count=len(m_nutrition),
            healingals_documented_total=doc_total,
            priority_score=_priority(len(m_nutrition), _plaus(corr_nutr, 60.0)),
            related_pages=[
                RelatedPageLink(label="ALS Reversals Table", href="reversals.html"),
                RelatedPageLink(label="Probable Causes", href="causes.html"),
                RelatedPageLink(label="Top-10 Correlations", href="correlations.html"),
            ],
            sources=_collect_refs(m_nutrition, corr_nutr, cause_oxid),
        ),
        PracticalSuggestionItem(
            rank=4,
            id="tip_environment_exposures",
            title="Check & Reduce Everyday Environmental Exposures (Mold, Pesticides, Metals)",
            category="Home & Environment",
            plain_summary=(
                "Environmental factors—such as pesticides, heavy metals, or water-damaged indoor mold—show up in "
                "ALS cause research, Dr. Bedlack's StARLiTE exposure study, and many personal HealingALS accounts."
            ),
            what_to_explore=[
                "Audit simple, low-risk everyday exposures at home: clean drinking water, good indoor air quality, checking for dampness/mold, and minimizing pesticide or solvent contact.",
                "Read about environmental exposure research (StARLiTE) and why researchers study gene-environment interactions.",
                "Approach aggressive 'detox' or dental amalgam removal procedures with extra caution and thorough research first.",
            ],
            why_it_ranks_here=(
                f"Cited by {len(m_detox_env)} of {doc_total} documented HealingALS individuals (detoxification and/or "
                "dental amalgam removal), converging with Environmental Risk Factors in ALS Causes and the StARLiTE study."
            ),
            evidence_label="Convergent across all 3 sources · Observational only",
            evidence_tier="mixed_signals",
            caution_note=(
                "Reducing everyday exposure to mold or chemicals is low-risk, but aggressive chelation or unguided "
                "amalgam removal can carry real health risks and lacks controlled clinical trial proof."
            ),
            healingals_mention_count=len(m_detox_env),
            healingals_documented_total=doc_total,
            priority_score=_priority(len(m_detox_env), _plaus(corr_env, 60.0)),
            related_pages=[
                RelatedPageLink(label="Probable Causes", href="causes.html"),
                RelatedPageLink(label="ALS Reversals Table", href="reversals.html"),
                RelatedPageLink(label="Top-10 Correlations", href="correlations.html"),
            ],
            sources=_collect_refs(m_detox_env, corr_env, cause_env),
        ),
        PracticalSuggestionItem(
            rank=5,
            id="tip_genetics_trials_mimickers",
            title="Learn About Genetics, Look-Alike Conditions & Active Research Studies",
            category="Science, Genetics & Clinical Studies",
            plain_summary=(
                "The strongest scientific clues behind ALS and ALS reversals involve genetics (such as protective "
                "variants in the IGFBP7 pathway now tested with HMB), treatable look-alike conditions ('mimickers'), "
                "and ongoing clinical trials."
            ),
            what_to_explore=[
                "Explore whether genetic factors or protective pathways (such as the ST.A.R.-2 IGFBP7 / ROAR-HMB research) are relevant to follow.",
                "Learn about treatable conditions that can sometimes mimic ALS symptoms (such as certain infections or immune conditions).",
                "Browse currently registered ClinicalTrials.gov studies linked to reversal research and promising treatments.",
            ],
            why_it_ranks_here=(
                f"Highest-ranked scientific correlation (#1 IGFBP7 / genetic resistance + active R.O.A.R. trials) "
                f"combined with {len(m_infections_med)} HealingALS profiles mentioning infections or integrative medical workups."
            ),
            evidence_label="Strongest scientific backing · Active clinical trials",
            evidence_tier="clinical_research",
            caution_note=(
                "Genetic findings like IGFBP7 come from small reversal cohorts (n=22) and pilot trials like ROAR-HMB "
                "are still early-stage—not yet proven therapies."
            ),
            healingals_mention_count=len(m_infections_med),
            healingals_documented_total=doc_total,
            priority_score=_priority(len(m_infections_med), max(_plaus(corr_gen, 85.0), _plaus(corr_inf, 50.0))),
            related_pages=[
                RelatedPageLink(label="Promising Treatments & Trials", href="treatments.html"),
                RelatedPageLink(label="Probable Causes", href="causes.html"),
                RelatedPageLink(label="Top-10 Correlations", href="correlations.html"),
            ],
            sources=_collect_refs(m_infections_med, corr_gen, cause_gen, extra_refs=[bedlack_ref]),
        ),
    ]

    # Sort strictly by Option B (HealingALS frequency) first, then Option A (clinical plausibility)
    candidates.sort(key=lambda item: (-item.healingals_mention_count, -item.priority_score))
    top_items = candidates[: config.top_n]
    for idx, item in enumerate(top_items, start=1):
        item.rank = idx

    return PracticalSuggestionsReport(
        instructions_file=str(config.instructions_path),
        source_files={
            "causes_json": str(config.causes_json_path),
            "reversals_json": str(config.reversals_json_path),
            "treatments_json": str(config.treatments_json_path),
            "correlations_json": str(config.correlations_json_path),
            "healingals_total_individuals": str(total_hals),
            "healingals_documented_approaches": str(doc_total),
        },
        top_suggestions=top_items,
    )
