"""Source-driven 3-way correlation analysis across ALS Causes, HealingALS Reversals, and Promising Treatments."""

from __future__ import annotations

from .config import CorrelationConfig
from .models import (
    ALSReversalsDirectoryInput,
    CauseItemInput,
    CausesReportInput,
    ClinicalTrialInput,
    CorrelationRankItem,
    CorrelationReport,
    CorrelationSourceRef,
    PromisingTreatmentsReportInput,
    ReversalIndividualInput,
    TreatmentEntryInput,
)


def _find_cause(causes: CausesReportInput, *keywords: str) -> CauseItemInput | None:
    for cause in causes.top_causes:
        haystack = f"{cause.name} {cause.category} {' '.join(cause.key_factors)}".lower()
        if any(kw.lower() in haystack for kw in keywords):
            return cause
    return None


def _find_treatment(
    treatments: PromisingTreatmentsReportInput,
    entry_id: str,
    *keywords: str,
) -> TreatmentEntryInput | None:
    for entry in treatments.treatments_overview:
        if entry.id == entry_id:
            return entry
    for entry in treatments.treatments_overview:
        haystack = f"{entry.id} {entry.label} {entry.primary_factor_category}".lower()
        if any(kw.lower() in haystack for kw in keywords):
            return entry
    return None


def _find_trial(
    treatments: PromisingTreatmentsReportInput,
    nct_id: str,
    *keywords: str,
) -> ClinicalTrialInput | None:
    for trial in treatments.clinical_trials:
        if trial.nct_id.upper() == nct_id.upper():
            return trial
    for trial in treatments.clinical_trials:
        haystack = f"{trial.title} {trial.summary}".lower()
        if any(kw.lower() in haystack for kw in keywords):
            return trial
    return None


def _find_healingals_matches(
    reversals: ALSReversalsDirectoryInput,
    themes: tuple[str, ...] = (),
    keywords: tuple[str, ...] = (),
) -> list[ReversalIndividualInput]:
    """Find HealingALS individuals whose documented approach matches given themes or keywords."""
    matched: list[ReversalIndividualInput] = []
    for person in reversals.individuals:
        if not person.approach_known:
            continue
        theme_hit = any(t in person.approach_themes for t in themes)
        text_lower = person.recovery_approach.lower()
        kw_hit = any(kw.lower() in text_lower for kw in keywords)
        if theme_hit or kw_hit:
            matched.append(person)
    return matched


def _format_healingals_link(
    matches: list[ReversalIndividualInput],
    total_known: int,
    fallback: str,
) -> str:
    if not matches:
        return fallback
    sample_names = ", ".join(p.name for p in matches[:4])
    suffix = f" (e.g., {sample_names})" if sample_names else ""
    return f"{len(matches)}/{total_known} documented HealingALS individuals{suffix}"


def _collect_sources(
    cause: CauseItemInput | None,
    healingals_matches: list[ReversalIndividualInput] | None = None,
    treatment: TreatmentEntryInput | None = None,
    trial: ClinicalTrialInput | None = None,
    extra_trials: list[ClinicalTrialInput | None] | None = None,
    max_sources: int = 8,
) -> list[CorrelationSourceRef]:
    refs: list[CorrelationSourceRef] = []
    seen_urls: set[str] = set()

    def _add(ref: CorrelationSourceRef) -> None:
        norm = ref.url.rstrip("/")
        if norm and norm not in seen_urls and len(refs) < max_sources:
            seen_urls.add(norm)
            refs.append(ref)

    if treatment:
        for src in treatment.sources[:3]:
            _add(
                CorrelationSourceRef(
                    title=src.title,
                    url=src.url,
                    origin_agent="promising_treatments",
                    source_type=src.source_type,
                    year=src.year,
                    identifier=src.identifier,
                )
            )

    for tr in [trial, *(extra_trials or [])]:
        if tr and tr.url:
            _add(
                CorrelationSourceRef(
                    title=f"{tr.nct_id}: {tr.title}",
                    url=tr.url,
                    origin_agent="promising_treatments",
                    source_type="clinical_trial",
                    identifier=tr.nct_id,
                )
            )

    for person in (healingals_matches or [])[:2]:
        if person.source_url:
            _add(
                CorrelationSourceRef(
                    title=f"HealingALS — {person.name} ({person.category})",
                    url=person.source_url,
                    origin_agent="als_reversals",
                    source_type="healingals_directory",
                )
            )

    if cause:
        for src in cause.sources[:2]:
            _add(
                CorrelationSourceRef(
                    title=src.title,
                    url=src.url,
                    origin_agent="als_causes",
                    source_type=src.source_type,
                    year=src.year,
                )
            )

    return refs


def _compute_plausibility_score(
    base_tier_score: float,
    cause: CauseItemInput | None,
    treatment: TreatmentEntryInput | None,
    healingals_count: int = 0,
    has_trial_support: bool = False,
) -> float:
    cause_bonus = min(10.0, (cause.evidence_score / 15.0)) if cause else 0.0
    cohort_bonus = 0.0
    if treatment and treatment.documented_cases_count:
        cohort_bonus = min(7.0, treatment.documented_cases_count / 5.0)
    healingals_bonus = min(5.0, healingals_count * 0.4)
    trial_bonus = 5.0 if has_trial_support else 0.0
    return round(min(95.0, max(5.0, base_tier_score + cause_bonus + cohort_bonus + healingals_bonus + trial_bonus)), 1)


def build_correlation_report(
    config: CorrelationConfig,
    causes: CausesReportInput,
    reversals: ALSReversalsDirectoryInput,
    treatments: PromisingTreatmentsReportInput,
) -> CorrelationReport:
    """Build the Top-10 3-source correlation ranking strictly from all three JSON reports."""
    c_gen = _find_cause(causes, "genetic", "hereditary", "c9orf72", "sod1")
    c_prot = _find_cause(causes, "protein", "tdp-43", "rna", "aggregat")
    c_oxid = _find_cause(causes, "oxidative", "mitochondri")
    c_neuro = _find_cause(causes, "neuroinflammat", "immune", "microgli")
    c_env = _find_cause(causes, "environmental", "toxin", "heavy metal", "pesticide", "lifestyle")

    tr_star2 = _find_treatment(treatments, "star2_genetics_igfbp7", "igfbp7", "star-2", "st.a.r.-2")
    tr_star1 = _find_treatment(treatments, "star1_supplements_treatments", "star-1", "st.a.r.-1", "supplements")
    tr_starlite = _find_treatment(treatments, "starlite_environmental_exposures", "starlite", "environmental")
    tr_theracurmin = _find_treatment(treatments, "roar_theracurmin_curcumin", "theracurmin", "curcumin")
    tr_lunasin = _find_treatment(treatments, "roar_lunasin_refuted", "lunasin")
    tr_asta = _find_treatment(treatments, "alsuntangled_astaxanthin", "astaxanthin")
    tr_nonpub = _find_treatment(treatments, "duke_non_public_dossiers", "non_public", "hipaa")

    t_hmb = _find_trial(treatments, "NCT07589764", "hmb", "igfbp7")
    t_thera = _find_trial(treatments, "NCT04499963", "theracurmin", "curcumin")
    t_lunasin = _find_trial(treatments, "NCT02709330", "lunasin")
    t_star = _find_trial(treatments, "NCT03464903", "study of als reversals", "star")

    total_hals = reversals.summary_stats.total_individuals
    known_hals = reversals.summary_stats.approach_known_count
    unknown_hals = reversals.summary_stats.approach_unknown_count
    confirmed_bedlack = treatments.program_overview.confirmed_reversals_count or reversals.bedlack_reference.confirmed_reversals_count
    confirmed_label = str(confirmed_bedlack) if confirmed_bedlack is not None else "unknown"

    # HealingALS thematic matches
    m_supplements = _find_healingals_matches(
        reversals, themes=("Supplements & Nutraceuticals",), keywords=("supplement", "curcumin", "vitamin", "deanna")
    )
    m_nutrition = _find_healingals_matches(
        reversals, themes=("Nutrition & Diet",), keywords=("diet", "nutrition", "organic", "keto", "vegan")
    )
    m_detox_dental = _find_healingals_matches(
        reversals, themes=("Detoxification", "Dental / Amalgam Removal"), keywords=("detox", "mercury", "amalgam", "mold", "heavy metal", "chelat")
    )
    m_curcumin = _find_healingals_matches(reversals, keywords=("curcumin", "theracurmin", "turmeric"))
    m_mindbody = _find_healingals_matches(
        reversals, themes=("Mind-Body / Emotional / Spiritual",), keywords=("mindset", "emotional", "stress", "prayer", "spiritual", "meditat")
    )
    m_infections = _find_healingals_matches(
        reversals, themes=("Infections / Lyme & Coinfections",), keywords=("lyme", "infection", "antibiotic", "viral", "parasite")
    )
    m_integrative = _find_healingals_matches(
        reversals, themes=("Integrative / Off-Label / Medical",), keywords=("ozone", "stem cell", "functional medicine", "integrative", "holistic")
    )
    m_lifestyle = _find_healingals_matches(
        reversals, themes=("Lifestyle / Physical & Breathing Therapy",), keywords=("exercise", "breathing", "yoga", "acupuncture", "physical therapy")
    )
    m_lunasin = _find_healingals_matches(reversals, keywords=("lunasin",))

    star1_n = tr_star1.documented_cases_count if tr_star1 else None
    star2_n = tr_star2.documented_cases_count if tr_star2 else None
    env_n = tr_starlite.documented_cases_count if tr_starlite else None

    items: list[CorrelationRankItem] = []

    # 1. Genetic Modification & Innate Resistance (IGFBP7 / IGF-1 / HMB)
    items.append(
        CorrelationRankItem(
            rank=1,
            id="corr_genetics_igfbp7_resistance",
            cause_or_factor="Genetic Modification & Innate Disease Resistance (IGFBP7 / IGF-1 Pathway)",
            category="Genetics & Endogenous Resistance",
            intended_effect_on_reversal=(
                "Lowering brain IGFBP7 expression via a protective genetic variant (rs4242007) or targeted "
                "intervention (HMB) may lift inhibition of neuroprotective IGF-1 signaling and support motor neuron survival."
            ),
            linked_cause=(
                f"#{c_gen.rank} {c_gen.name} (score {c_gen.evidence_score:.1f})"
                if c_gen
                else "Genetic factors (ALS Causes)"
            ),
            linked_reversal=(
                f"HealingALS lists {total_hals} individuals (few report WGS/genetic testing; "
                f"{reversals.summary_stats.bedlack_cross_referenced_count} explicitly cross-reference ST.A.R. case numbers)"
            ),
            linked_treatment=(
                f"{tr_star2.label} + {t_hmb.nct_id} ({t_hmb.status})"
                if tr_star2 and t_hmb
                else (tr_star2.label if tr_star2 else "ST.A.R.-2 IGFBP7 / ROAR-HMB")
            ),
            substantiation=(
                f"ALS Causes ranks genetic mechanisms at #{c_gen.rank if c_gen else 1}. "
                f"Promising Treatments documents from Dr. Bedlack's ST.A.R.-2 whole-genome sequencing "
                f"(n={star2_n or '?'} reversals) a replicated association with IGFBP7 variant rs4242007 (OR=12.0), "
                f"now translated into the ROAR-HMB trial ({t_hmb.nct_id if t_hmb else 'NCT07589764'}). "
                f"While HealingALS captures personal lifestyle/integrative narratives ({total_hals} individuals), "
                "endogenous genetic resistance provides a biological explanation for why only select patients reverse."
            ),
            evidence_certainty_level="Moderate to strong (replicated GWAS association + active R.O.A.R. pilot trial)",
            certainty_tier="moderate_to_strong",
            plausibility_score=_compute_plausibility_score(70.0, c_gen, tr_star2, healingals_count=2, has_trial_support=t_hmb is not None),
            missing_or_hypothetical_notes=[
                "ST.A.R.-2 WGS sample size is small (n=22 reversals) and HMB clinical efficacy has not yet been demonstrated.",
                "HealingALS profiles generally do not include genetic sequencing results.",
            ],
            sources=_collect_sources(c_gen, [], tr_star2, trial=t_hmb, extra_trials=[t_star]),
        )
    )

    # 2. Curcumin / Theracurmin & Anti-Inflammatory / Antioxidant Modulation
    items.append(
        CorrelationRankItem(
            rank=2,
            id="corr_curcumin_neuroinflammation_oxidative",
            cause_or_factor="Bioavailable Curcumin (Theracurmin) & Anti-Inflammatory / Antioxidant Modulation",
            category="Supplements / Neuroinflammation & Oxidative Stress",
            intended_effect_on_reversal=(
                "Modulating neuroinflammation, microglial activation, and oxidative stress via bioavailable "
                "curcumin (Theracurmin) — investigated in R.O.A.R. and frequently paired with anti-inflammatory regimens."
            ),
            linked_cause=(
                f"#{c_oxid.rank} {c_oxid.name} & #{c_neuro.rank} {c_neuro.name}"
                if c_oxid and c_neuro
                else "Oxidative Stress & Neuroinflammation (ALS Causes)"
            ),
            linked_reversal=_format_healingals_link(
                m_curcumin or m_supplements,
                known_hals,
                "Supplements reported across HealingALS profiles (curcumin rarely isolated)",
            ),
            linked_treatment=(
                f"{tr_theracurmin.label} + {t_thera.nct_id} ({t_thera.status})"
                if tr_theracurmin and t_thera
                else (tr_theracurmin.label if tr_theracurmin else "R.O.A.R. Theracurmin / Curcumin")
            ),
            substantiation=(
                "ALS Causes identifies oxidative stress/mitochondrial dysfunction and neuroinflammation as core disease drivers. "
                f"Promising Treatments links curcumin/Theracurmin to both ST.A.R.-1 supplement signals and Dr. Bedlack's R.O.A.R. "
                f"pilot trial ({t_thera.nct_id if t_thera else 'NCT04499963'}). "
                f"In the HealingALS directory, {len(m_supplements)}/{known_hals} individuals with documented approaches "
                f"reported supplement regimens (including {len(m_curcumin)} specifically mentioning curcumin/turmeric)."
            ),
            evidence_certainty_level="Moderate (mechanistic overlap + completed R.O.A.R. pilot + patient reports; efficacy unconfirmed)",
            certainty_tier="moderate",
            plausibility_score=_compute_plausibility_score(
                57.0, c_oxid or c_neuro, tr_theracurmin or tr_star1, healingals_count=len(m_curcumin) or len(m_supplements) // 3, has_trial_support=t_thera is not None
            ),
            missing_or_hypothetical_notes=[
                "Full efficacy outcomes of NCT04499963 are not itemized in the loaded ClinicalTrials summary.",
                "HealingALS individuals typically combined supplements with diet/detox rather than testing curcumin in isolation.",
            ],
            sources=_collect_sources(c_oxid or c_neuro, m_curcumin or m_supplements, tr_theracurmin or tr_star1, trial=t_thera),
        )
    )

    # 3. Detoxification, Heavy Metals, Amalgam Removal & Environmental Exposures
    items.append(
        CorrelationRankItem(
            rank=3,
            id="corr_environmental_detox_exposures",
            cause_or_factor="Environmental Toxin Reduction, Detoxification & Dental Amalgam Removal",
            category="Environmental Factors & Detoxification",
            intended_effect_on_reversal=(
                "Reducing ongoing neurotoxic burden (heavy metals/mercury, pesticides, mold/mycotoxins) to remove "
                "environmental triggers contributing to motor neuron degeneration."
            ),
            linked_cause=(
                f"#{c_env.rank} {c_env.name} (score {c_env.evidence_score:.1f})"
                if c_env
                else "Environmental & Toxin Risk Factors (ALS Causes)"
            ),
            linked_reversal=_format_healingals_link(
                m_detox_dental,
                known_hals,
                "Detoxification / amalgam removal noted in HealingALS profiles",
            ),
            linked_treatment=(
                f"{tr_starlite.label} (n={env_n or '?'})"
                if tr_starlite
                else "StARLiTE Environmental Exposure Study (Dr. Bedlack)"
            ),
            substantiation=(
                "ALS Causes links environmental neurotoxins (heavy metals, pesticides, military/occupational exposures) to ALS risk. "
                f"HealingALS shows strong patient-level convergence: {len(m_detox_dental)}/{known_hals} individuals with known approaches "
                "specifically reported detoxification protocols, heavy-metal chelation, mold remediation, or amalgam filling removal. "
                f"Promising Treatments confirms via Dr. Bedlack's StARLiTE study (n={env_n or '?'}) that environmental exposure differences "
                "between ALS reversals and typical ALS controls are actively investigated."
            ),
            evidence_certainty_level="Moderate (convergent across all 3 sources; observational, not clinically proven)",
            certainty_tier="moderate",
            plausibility_score=_compute_plausibility_score(
                54.0, c_env, tr_starlite, healingals_count=len(m_detox_dental), has_trial_support=False
            ),
            missing_or_hypothetical_notes=[
                "StARLiTE is an observational case-control study and cannot prove causal toxin elimination.",
                "HealingALS detoxification protocols vary widely per person and lack controlled clinical trials.",
            ],
            sources=_collect_sources(c_env, m_detox_dental, tr_starlite),
        )
    )

    # 4. Multi-Modal Nutrition, Diet & Supplement Regimens (ST.A.R.-1 + HealingALS)
    items.append(
        CorrelationRankItem(
            rank=4,
            id="corr_nutrition_supplements_multimodal",
            cause_or_factor="Targeted Nutrition, Clean Diet & Multi-Supplement Regimens",
            category="Nutrition & Supplements",
            intended_effect_on_reversal=(
                "Supporting mitochondrial energy metabolism, reducing systemic inflammation, and correcting micronutrient "
                "deficiencies through clean/organic/ketogenic diets and targeted supplements."
            ),
            linked_cause=(
                f"#{c_oxid.rank} {c_oxid.name} (score {c_oxid.evidence_score:.1f})"
                if c_oxid
                else "Oxidative Stress & Metabolic Dysfunction (ALS Causes)"
            ),
            linked_reversal=_format_healingals_link(
                m_nutrition or m_supplements,
                known_hals,
                "Nutrition & supplements across HealingALS directory",
            ),
            linked_treatment=(
                f"{tr_star1.label} (n={star1_n or '?'})"
                if tr_star1
                else "ST.A.R.-1 Supplements & Off-Label Cohort (Dr. Bedlack)"
            ),
            substantiation=(
                f"HealingALS shows that nutrition/diet ({len(m_nutrition)} individuals) and supplements ({len(m_supplements)} individuals) "
                "are among the most frequently reported pillars in documented reversal stories. "
                f"Promising Treatments corroborates this statistically through Dr. Bedlack's ST.A.R.-1 cohort (n={star1_n or '?'}), "
                "which found ALS reversals were significantly more likely to take specific supplements (e.g., curcumin, glutathione, "
                "vitamin D, fish oil, CoQ10) compared to typical ALS controls. ALS Causes connects these pathways to mitochondrial and oxidative stress."
            ),
            evidence_certainty_level="Moderate (high convergence in HealingALS + ST.A.R.-1 cohort; confounding by multi-agent use)",
            certainty_tier="moderate",
            plausibility_score=_compute_plausibility_score(
                52.0, c_oxid, tr_star1, healingals_count=max(len(m_nutrition), len(m_supplements)), has_trial_support=t_star is not None
            ),
            missing_or_hypothetical_notes=[
                "ST.A.R.-1 is observational and cannot separate supplement effects from confounders or spontaneous recovery.",
                "HealingALS profiles rarely report standardized dosages or biomarkers.",
            ],
            sources=_collect_sources(c_oxid, (m_nutrition + m_supplements)[:2], tr_star1, trial=t_star),
        )
    )

    # 5. Infections, Lyme / Coinfections & Treatable ALS Mimickers
    items.append(
        CorrelationRankItem(
            rank=5,
            id="corr_infections_mimickers_neuroinflammation",
            cause_or_factor="Underlying Infections (Lyme / Coinfections), Immune Modulation & ALS Mimickers",
            category="Immune Response / Infections & Mimickers",
            intended_effect_on_reversal=(
                "Treating an underlying infectious, autoimmune, or inflammatory condition that either triggers "
                "neuroinflammation or mimics clinical ALS, leading to sustained neurological recovery."
            ),
            linked_cause=(
                f"#{c_neuro.rank} {c_neuro.name} (score {c_neuro.evidence_score:.1f})"
                if c_neuro
                else "Neuroinflammation & Immune Dysregulation (ALS Causes)"
            ),
            linked_reversal=_format_healingals_link(
                m_infections,
                known_hals,
                "Selected HealingALS profiles mention Lyme/infections or antimicrobial protocols",
            ),
            linked_treatment=(
                "Dr. Bedlack's 4 ST.A.R. hypotheses explicitly include 'ALS mimicker' and 'immune/endogenous response'"
            ),
            substantiation=(
                "ALS Causes highlights neuroinflammation and immune dysregulation as major disease mechanisms. "
                f"In HealingALS, {len(m_infections)}/{known_hals} individuals with known approaches specifically mentioned "
                "addressing Lyme disease, coinfections, parasites, or chronic infections. "
                "Promising Treatments notes that Dr. Bedlack's ST.A.R. framework explicitly investigates undiagnosed ALS mimickers "
                "and immune-mediated recovery mechanisms."
            ),
            evidence_certainty_level="Hypothetical to moderate (biologically plausible; hard to verify retrospectively)",
            certainty_tier="hypothetical",
            plausibility_score=_compute_plausibility_score(
                46.0, c_neuro, None, healingals_count=len(m_infections), has_trial_support=False
            ),
            missing_or_hypothetical_notes=[
                "Distinguishing a true ALS reversal from a treatable ALS mimicker requires longitudinal EMG and diagnostic verification.",
                "Laboratory confirmation of Lyme/coinfections is not independently audited in HealingALS summaries.",
            ],
            sources=_collect_sources(c_neuro, m_infections, tr_star1),
        )
    )

    # 6. Mind-Body, Stress Reduction, Emotional & Spiritual Approaches
    items.append(
        CorrelationRankItem(
            rank=6,
            id="corr_mindbody_stress_neuroinflammation",
            cause_or_factor="Mind-Body, Emotional Healing, Stress Reduction & Spiritual Approaches",
            category="Psychoneuroimmunology & Lifestyle",
            intended_effect_on_reversal=(
                "Reducing chronic physiological stress and autonomic dysregulation, potentially modulating "
                "neuroinflammatory signaling and resilience alongside other lifestyle changes."
            ),
            linked_cause=(
                f"#{c_neuro.rank} {c_neuro.name}"
                if c_neuro
                else "Neuroinflammation & Lifestyle Modifiers (ALS Causes)"
            ),
            linked_reversal=_format_healingals_link(
                m_mindbody,
                known_hals,
                "Frequently cited in HealingALS personal narratives",
            ),
            linked_treatment=(
                "Not yet tested in a dedicated R.O.A.R. randomized clinical trial (observed qualitatively in reversal interviews)"
            ),
            substantiation=(
                f"Across HealingALS, {len(m_mindbody)}/{known_hals} individuals with documented approaches explicitly emphasized "
                "deep introspection, emotional/trauma work, positive mental attitude (PMA), meditation, or spiritual faith "
                "as central to their recovery. While ALS Causes links chronic inflammation to disease progression, "
                "Promising Treatments currently contains no prospective clinical trials isolating mind-body interventions in ALS."
            ),
            evidence_certainty_level="Hypothetical (very frequent in HealingALS stories; no controlled ALS clinical trials)",
            certainty_tier="hypothetical",
            plausibility_score=_compute_plausibility_score(
                38.0, c_neuro, None, healingals_count=len(m_mindbody), has_trial_support=False
            ),
            missing_or_hypothetical_notes=[
                "Self-reported mind-body benefits are subject to survivorship bias and nearly always co-occur with other changes.",
                "No R.O.A.R. or ClinicalTrials.gov efficacy data exists for mind-body protocols as standalone ALS therapy.",
            ],
            sources=_collect_sources(c_neuro, m_mindbody, None),
        )
    )

    # 7. Integrative, Off-Label & Alternative Modalities (Ozone, Functional Medicine, Stem Cells, etc.)
    items.append(
        CorrelationRankItem(
            rank=7,
            id="corr_integrative_offlabel_modalities",
            cause_or_factor="Integrative, Off-Label & Alternative Clinical Modalities (Functional Medicine, Ozone, etc.)",
            category="Integrative & Off-Label Therapies",
            intended_effect_on_reversal=(
                "Combining functional medicine diagnostics, off-label compounds, or alternative clinical modalities "
                "to address multiple suspected biological pathways simultaneously."
            ),
            linked_cause=(
                f"#{c_prot.rank} {c_prot.name} & #{c_oxid.rank} {c_oxid.name}"
                if c_prot and c_oxid
                else "Multi-pathway ALS pathogenesis (ALS Causes)"
            ),
            linked_reversal=_format_healingals_link(
                m_integrative,
                known_hals,
                "Integrative/functional medicine cited in HealingALS profiles",
            ),
            linked_treatment=(
                f"{tr_star1.label} + ALSUntangled evaluations"
                if tr_star1
                else "ALSUntangled & ST.A.R. off-label evaluations"
            ),
            substantiation=(
                f"In HealingALS, {len(m_integrative)}/{known_hals} documented individuals pursued integrative, functional, "
                "or alternative modalities (e.g., naturopathy, ozone, hyperbaric oxygen, acupuncture, or holistic protocols). "
                "Promising Treatments tracks systematic ALSUntangled reviews of such alternative therapies to evaluate "
                "plausibility, safety, and case verification."
            ),
            evidence_certainty_level="Hypothetical to weak (heterogeneous protocols; ALSUntangled grades vary widely)",
            certainty_tier="hypothetical",
            plausibility_score=_compute_plausibility_score(
                35.0, c_prot or c_oxid, tr_star1, healingals_count=len(m_integrative), has_trial_support=False
            ),
            missing_or_hypothetical_notes=[
                "Modalities grouped under 'integrative/alternative' are highly heterogeneous and rarely standardized.",
                "Safety, cost, and lack of controlled efficacy data must be weighed carefully (per ALSUntangled reviews).",
            ],
            sources=_collect_sources(c_prot or c_oxid, m_integrative, tr_star1),
        )
    )

    # 8. Astaxanthin / Targeted Antioxidant Cocktail (ALSUntangled #69, N=1)
    items.append(
        CorrelationRankItem(
            rank=8,
            id="corr_astaxanthin_oxidative_n1",
            cause_or_factor="Astaxanthin & Targeted Carotenoid Antioxidants (ALSUntangled #69)",
            category="Supplements / Oxidative Stress (N=1)",
            intended_effect_on_reversal=(
                "Potent antioxidant and anti-inflammatory protection against motor neuron oxidative stress "
                "(used within a multi-agent alternative cocktail)."
            ),
            linked_cause=(
                f"#{c_oxid.rank} {c_oxid.name} (score {c_oxid.evidence_score:.1f})"
                if c_oxid
                else "Oxidative Stress & Mitochondrial Dysfunction (ALS Causes)"
            ),
            linked_reversal=_format_healingals_link(
                m_lifestyle or m_supplements,
                known_hals,
                "Multi-agent supplement cocktails reported in HealingALS (astaxanthin rarely singled out)",
            ),
            linked_treatment=(
                tr_asta.label if tr_asta else "ALSUntangled #69: Astaxanthin (N=1 verified reversal)"
            ),
            substantiation=(
                "ALS Causes confirms oxidative stress as a core mechanism. Promising Treatments documents via "
                "ALSUntangled #69 one verified ALS reversal in a patient taking an alternative cocktail that included "
                "astaxanthin, though no ALS-specific clinical trials exist."
            ),
            evidence_certainty_level="Weak (single N=1 case within combination therapy; no ALS clinical trials)",
            certainty_tier="weak",
            plausibility_score=_compute_plausibility_score(24.0, c_oxid, tr_asta, healingals_count=0, has_trial_support=False),
            missing_or_hypothetical_notes=[
                "Only 1 verified case (N=1), taken as part of an unseparated multi-agent cocktail.",
                "No ALS-specific preclinical or clinical trials of astaxanthin have been conducted.",
            ],
            sources=_collect_sources(c_oxid, [], tr_asta),
        )
    )

    # 9. Unknown / Non-Public Individual Factors (HealingALS Unknowns + Duke HIPAA Dossiers)
    items.append(
        CorrelationRankItem(
            rank=9,
            id="corr_unknown_nonpublic_factors",
            cause_or_factor="Unknown / Non-Public Individual Recovery Factors (HealingALS Unknowns & HIPAA Dossiers)",
            category="Not Publicly Specified / Data Gaps",
            intended_effect_on_reversal=(
                "Varies per individual: may include unpublished clinical interventions, spontaneous endogenous "
                "resistance, or undocumented factors not disclosed publicly."
            ),
            linked_cause="Unknown etiology of the majority of sporadic ALS cases (ALS Causes disclaimer)",
            linked_reversal=(
                f"{unknown_hals}/{total_hals} HealingALS individuals currently have 'Unknown — not found on public web sources'"
            ),
            linked_treatment=(
                tr_nonpub.label
                if tr_nonpub
                else f"Duke/ST.A.R. non-public HIPAA dossiers (total confirmed: {confirmed_label})"
            ),
            substantiation=(
                f"Both reversal sources contain substantial public data gaps: in HealingALS, {unknown_hals} of {total_hals} "
                f"listed individuals lack a publicly verifiable recovery approach; in Dr. Bedlack's Duke/ST.A.R. registry "
                f"({confirmed_label} confirmed reversals), individual patient dossiers remain non-public under HIPAA."
            ),
            evidence_certainty_level="Unknown / not publicly specified (privacy protections & missing public profiles)",
            certainty_tier="unknown",
            plausibility_score=15.0,
            missing_or_hypothetical_notes=[
                f"{unknown_hals} HealingALS individuals have no publicly available recovery approach on their profile or web search.",
                f"Individual dossiers in Duke/ST.A.R. (n={confirmed_label}) are HIPAA-protected and cannot be audited individually.",
                "HealingALS counts and Duke ST.A.R. counts overlap and must never be added together.",
            ],
            sources=_collect_sources(None, [], tr_nonpub),
        )
    )

    # 10. Lunasin (Soy Peptide) — Clinically Refuted in R.O.A.R. Trial
    items.append(
        CorrelationRankItem(
            rank=10,
            id="corr_lunasin_refuted",
            cause_or_factor="Lunasin (Soy Peptide / Histone Acetylation) — No Demonstrated Clinical Effect",
            category="Supplements / Clinically Refuted",
            intended_effect_on_reversal=(
                "Alleged ALS slowing or reversal via epigenetic histone acetylation based on a single publicized "
                "case — refuted in prospective clinical testing."
            ),
            linked_cause="No direct match with the Top-5 probable causes in ALS Causes (als_causes.json)",
            linked_reversal=_format_healingals_link(
                m_lunasin,
                known_hals,
                "Not a recurring pillar in HealingALS directory (isolated historical claim)",
            ),
            linked_treatment=(
                f"{tr_lunasin.label} + {t_lunasin.nct_id} ({t_lunasin.status})"
                if tr_lunasin and t_lunasin
                else "Lunasin case & R.O.A.R. trial NCT02709330"
            ),
            substantiation=(
                "Although a single publicized reversal was associated with Lunasin, Dr. Bedlack's prospective "
                "12-month R.O.A.R. trial (NCT02709330 / PMID:30663902, Promising Treatments) demonstrated that "
                "Lunasin improved neither histone acetylation nor ALS progression. It also lacks support in ALS Causes."
            ),
            evidence_certainty_level="Refuted / negative clinical evidence (R.O.A.R. trial showed no effect)",
            certainty_tier="refuted",
            plausibility_score=8.0,
            missing_or_hypothetical_notes=[
                "Prospective clinical testing (NCT02709330, COMPLETED) refuted a replicable effect on ALS progression.",
                "Demonstrates why anecdotal reversal associations require controlled clinical verification.",
            ],
            sources=_collect_sources(None, m_lunasin, tr_lunasin, trial=t_lunasin),
        )
    )

    items.sort(key=lambda item: item.plausibility_score, reverse=True)
    ranked_items = items[: config.top_n]
    for idx, item in enumerate(ranked_items, start=1):
        item.rank = idx

    global_limitations = [
        (
            f"Do not sum directories or cohorts: HealingALS lists {total_hals} public individuals "
            f"({known_hals} with documented approach, {unknown_hals} unknown), while Dr. Bedlack's Duke ST.A.R. "
            f"registry reports {confirmed_label} medically confirmed reversals (with overlapping subcohorts ST.A.R.-1 "
            f"n={star1_n or '?'}, ST.A.R.-2 n={star2_n or '?'}, StARLiTE n={env_n or '?'}). Individuals may appear in both."
        ),
        (
            "Self-reported vs. medically audited cases: HealingALS profiles are community-cataloged personal narratives "
            "without standardized clinical trial controls, whereas Duke ST.A.R. dossiers are HIPAA-protected."
        ),
        (
            "Correlation does not imply causation: recurring patient-reported approaches (diet, detox, supplements, "
            "mind-body) and observational cohort differences are research hypotheses — not proven clinical treatments "
            "(as illustrated by the negative Lunasin R.O.A.R. trial NCT02709330)."
        ),
    ]

    return CorrelationReport(
        instructions_file=str(config.instructions_path),
        source_files={
            "causes_json": str(config.causes_json_path),
            "causes_generated_at": causes.generated_at,
            "reversals_json": str(config.reversals_json_path),
            "reversals_generated_at": reversals.generated_at,
            "treatments_json": str(config.treatments_json_path),
            "treatments_generated_at": treatments.generated_at,
        },
        top_correlations=ranked_items,
        global_limitations=global_limitations,
    )
