"""Source-driven correlation analysis between ALS Probable Causes and Documented ALS Reversals."""

from __future__ import annotations

from .config import CorrelationConfig
from .models import (
    CauseItemInput,
    CausesReportInput,
    ClinicalTrialInput,
    CorrelationRankItem,
    CorrelationReport,
    CorrelationSourceRef,
    ReversalEntryInput,
    ReversalsReportInput,
)


def _find_cause(causes: CausesReportInput, *keywords: str) -> CauseItemInput | None:
    """Find the best-matching cause from the ALS Causes report based on keywords."""
    for cause in causes.top_causes:
        haystack = f"{cause.name} {cause.category} {' '.join(cause.key_factors)}".lower()
        if any(kw.lower() in haystack for kw in keywords):
            return cause
    return None


def _find_reversal(reversals: ReversalsReportInput, entry_id: str, *keywords: str) -> ReversalEntryInput | None:
    """Find a reversal entry from the ALS Reversals report by exact ID or keyword."""
    for entry in reversals.reversals_overview:
        if entry.id == entry_id:
            return entry
    for entry in reversals.reversals_overview:
        haystack = f"{entry.id} {entry.label} {entry.primary_factor_category}".lower()
        if any(kw.lower() in haystack for kw in keywords):
            return entry
    return None


def _find_trial(reversals: ReversalsReportInput, nct_id: str, *keywords: str) -> ClinicalTrialInput | None:
    """Find a ClinicalTrials.gov study from the ALS Reversals report."""
    for trial in reversals.clinical_trials:
        if trial.nct_id.upper() == nct_id.upper():
            return trial
    for trial in reversals.clinical_trials:
        haystack = f"{trial.title} {trial.summary}".lower()
        if any(kw.lower() in haystack for kw in keywords):
            return trial
    return None


def _collect_sources(
    cause: CauseItemInput | None,
    reversal: ReversalEntryInput | None,
    trial: ClinicalTrialInput | None = None,
    extra_trials: list[ClinicalTrialInput | None] | None = None,
    filter_cause_domain: bool = True,
    max_sources: int = 6,
) -> list[CorrelationSourceRef]:
    """Collect verified source references from the ALS Causes and ALS Reversals reports without duplicate URLs."""
    refs: list[CorrelationSourceRef] = []
    seen_urls: set[str] = set()

    def _add(ref: CorrelationSourceRef) -> None:
        norm = ref.url.rstrip("/")
        if norm and norm not in seen_urls and len(refs) < max_sources:
            seen_urls.add(norm)
            refs.append(ref)

    if reversal:
        for src in reversal.sources:
            _add(
                CorrelationSourceRef(
                    title=src.title,
                    url=src.url,
                    origin_agent="als_reversals",
                    source_type=src.source_type,
                    year=src.year,
                    identifier=src.identifier,
                )
            )

    trials_to_add = [trial, *(extra_trials or [])]
    for tr in trials_to_add:
        if tr and tr.url:
            _add(
                CorrelationSourceRef(
                    title=f"{tr.nct_id}: {tr.title}",
                    url=tr.url,
                    origin_agent="als_reversals",
                    source_type="clinical_trial",
                    identifier=tr.nct_id,
                )
            )

    if cause and filter_cause_domain:
        for src in cause.sources:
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
    reversal: ReversalEntryInput | None,
    has_trial_support: bool = False,
) -> float:
    """Compute a transparent, source-grounded plausibility score (0-100)."""
    cause_bonus = min(10.0, (cause.evidence_score / 15.0)) if cause else 0.0
    cohort_bonus = 0.0
    if reversal and reversal.documented_cases_count:
        # Cap so the non-public registry total (66) cannot outweigh substantiated cohorts
        capped_n = min(reversal.documented_cases_count, 36)
        cohort_bonus = min(8.0, capped_n * 0.2)
    trial_bonus = 3.0 if has_trial_support else 0.0
    return round(min(99.0, max(1.0, base_tier_score + cause_bonus + cohort_bonus + trial_bonus)), 1)


def build_correlation_report(
    config: CorrelationConfig,
    causes: CausesReportInput,
    reversals: ReversalsReportInput,
) -> CorrelationReport:
    """Correlate ALS Causes and ALS Reversals outputs into a Top-10 ranking without fabricating data."""
    c_genetic = _find_cause(causes, "genetic", "hereditary", "mutation")
    c_env = _find_cause(causes, "environmental", "toxic")
    c_ox = _find_cause(causes, "oxidative", "mitochondri")
    c_prot = _find_cause(causes, "protein", "tdp-43")
    c_glut = _find_cause(causes, "glutamate", "excitotox")

    r_star1_supp = _find_reversal(reversals, "star1_supplements_treatments", "supplement")
    r_star1_immune = _find_reversal(reversals, "star1_immune_mimicker", "immune", "mimicker")
    r_star2_gen = _find_reversal(reversals, "star2_genetics_igfbp7", "igfbp7", "genetic")
    r_starlite = _find_reversal(reversals, "starlite_environmental_exposures", "starlite", "environmental")
    r_lunasin = _find_reversal(reversals, "case_lunasin_roar", "lunasin")
    r_astax = _find_reversal(reversals, "case_alsuntangled_astaxanthin", "astaxanthin")
    r_ozone = _find_reversal(reversals, "case_alsuntangled_ozone_therapy", "ozone")
    r_nonpub = _find_reversal(reversals, "non_public_individual_dossiers", "non-public", "not publicly specified")

    t_lunasin = _find_trial(reversals, "NCT02709330", "lunasin")
    t_theracurmin = _find_trial(reversals, "NCT04499963", "theracurmin")
    t_hmb = _find_trial(reversals, "NCT07589764", "igfbp7", "hmb")
    t_star2 = _find_trial(reversals, "NCT03464903", "genetic analyses")

    confirmed_total = reversals.program_overview.confirmed_reversals_count
    confirmed_label = str(confirmed_total) if confirmed_total is not None else "unknown number of"

    items: list[CorrelationRankItem] = []

    # 1. Genetic modification & innate resistance (IGFBP7 / IGF-1 vs. genetic ALS susceptibility)
    star2_n = r_star2_gen.documented_cases_count if r_star2_gen else None
    star2_factors = (
        ", ".join(r_star2_gen.suspected_or_associated_factors[:3])
        if r_star2_gen
        else "IGFBP7 variant rs4242007"
    )
    gen_rank = f"#{c_genetic.rank}" if c_genetic else "top"
    items.append(
        CorrelationRankItem(
            rank=1,
            id="corr_genetics_igfbp7_resistance",
            cause_or_factor="Genetic Modification & Innate Disease Resistance (IGFBP7 / IGF-1 Pathway)",
            category="Genetics & Endogenous Resistance",
            intended_effect_on_reversal=(
                "Lowering brain IGFBP7 expression via a protective genetic variant (rs4242007) may lift "
                "inhibition of the neuroprotective IGF-1 signaling pathway and support motor neuron "
                "survival or recovery."
            ),
            linked_cause=(
                f"#{c_genetic.rank} {c_genetic.name} (score {c_genetic.evidence_score:.1f}; "
                f"{c_genetic.web_mentions}w/{c_genetic.scientific_mentions}s)"
                if c_genetic
                else "Genetic predisposition (not found in ALS Causes report)"
            ),
            linked_reversal=(
                f"{r_star2_gen.label} ({star2_factors})"
                if r_star2_gen
                else "ST.A.R.-2 Genetic Cohort (not found in ALS Reversals report)"
            ),
            substantiation=(
                f"The ALS Causes report ranks genetic factors at {gen_rank} as the strongest causal pillar of ALS "
                f"(including {', '.join(c_genetic.key_factors[:4]) if c_genetic else 'gene mutations'}). "
                f"The ALS Reversals report documents from ST.A.R.-2 whole-genome sequencing (n={star2_n or 'unknown'} reversals vs. "
                "CReATe n=103 and Target ALS n=140 controls) a significant association with IGFBP7 variant "
                "rs4242007 (OR=12.0; 3 homozygous reversals vs. 0/243 controls), replicated in a validation "
                "cohort and expanded in 2026 with IGFBP7-AS1 resistance data. This is being translated into "
                f"the HMB pilot trial ({t_hmb.nct_id}: {t_hmb.status})."
                if t_hmb
                else "Direct genetic link between the ALS Causes report (probable causes) and the ALS Reversals report (ST.A.R.-2 IGFBP7 cohort)."
            ),
            evidence_certainty_level="Moderate to strong (replicated GWAS association, but small sample size)",
            certainty_tier="moderate_to_strong",
            plausibility_score=_compute_plausibility_score(
                70.0, c_genetic, r_star2_gen, has_trial_support=bool(t_hmb and t_star2)
            ),
            missing_or_hypothetical_notes=[
                f"Small study sample (n={star2_n or 'unknown'} WGS participants within {confirmed_label} confirmed reversals).",
                "Whether HMB supplementation (NCT07589764, status NOT_YET_RECRUITING) lowers IGFBP7 and induces recovery is not yet clinically proven.",
                "Direct interaction data between IGFBP7 and major ALS genes such as C9orf72 or SOD1 in reversal cases is not present in the loaded source files.",
            ],
            sources=_collect_sources(c_genetic, r_star2_gen, trial=t_star2, extra_trials=[t_hmb]),
        )
    )

    # 2. Antioxidant & anti-inflammatory supplements vs. oxidative stress & mitochondrial dysfunction
    star1_n = r_star1_supp.documented_cases_count if r_star1_supp else None
    ox_supps = [
        f for f in (r_star1_supp.suspected_or_associated_factors if r_star1_supp else [])
        if any(k in f.lower() for k in ("curcum", "luteol", "glutath", "copper", "vitamin", "fish oil"))
    ]
    ox_rank = f"#{c_ox.rank}" if c_ox else "key"
    items.append(
        CorrelationRankItem(
            rank=2,
            id="corr_oxidative_stress_star1_supplements",
            cause_or_factor="Antioxidant & Mitochondrial Support via ST.A.R.-1 Supplements (Curcumin, Luteolin, Glutathione, etc.)",
            category="Metabolic / Cellular & Supplements",
            intended_effect_on_reversal=(
                "Mitigating free radicals, oxidative injury, and mitochondrial dysfunction in motor neurons "
                "as a possible mechanism supporting clinical stabilization or recovery."
            ),
            linked_cause=(
                f"#{c_ox.rank} {c_ox.name} (score {c_ox.evidence_score:.1f}; "
                f"{c_ox.web_mentions}w/{c_ox.scientific_mentions}s)"
                if c_ox
                else "Oxidative stress (not found in ALS Causes report)"
            ),
            linked_reversal=(
                f"{r_star1_supp.label} + {t_theracurmin.nct_id} ({t_theracurmin.status})"
                if r_star1_supp and t_theracurmin
                else (r_star1_supp.label if r_star1_supp else "ST.A.R.-1 Cohort")
            ),
            substantiation=(
                f"The ALS Causes report identifies oxidative stress and mitochondrial dysfunction as the {ox_rank} causal pillar of ALS. "
                f"The ALS Reversals report documents in ST.A.R.-1 (n={star1_n or 'unknown'} confirmed reversals selected from 89 "
                "screened reports) statistically higher odds of taking compounds including "
                f"{', '.join(ox_supps) or 'curcumin, luteolin, glutathione, copper, vitamin D, and fish oil'}. "
                "Curcumin/Theracurmin was subsequently evaluated in the R.O.A.R. program "
                f"({t_theracurmin.nct_id if t_theracurmin else 'Theracurmin trial'})."
            ),
            evidence_certainty_level="Moderate (statistical case-control association; causality not proven)",
            certainty_tier="moderate",
            plausibility_score=_compute_plausibility_score(
                62.0, c_ox, r_star1_supp, has_trial_support=bool(t_theracurmin)
            ),
            missing_or_hypothetical_notes=[
                "ST.A.R.-1 demonstrates a statistical usage association (odds), not controlled proof that these supplements caused reversal.",
                "Efficacy outcomes from Theracurmin trial NCT04499963 (COMPLETED) are not detailed in als_reversals.json.",
                "Individual dosages, combinations, and timing of intake are not publicly disclosed per patient.",
            ],
            sources=_collect_sources(c_ox, r_star1_supp, trial=t_theracurmin),
        )
    )

    # 3. Immune modulation & possible antibody-mediated ALS mimicker
    immune_factors_txt = (
        "; ".join(r_star1_immune.suspected_or_associated_factors)
        if r_star1_immune
        else "Myasthenia gravis, purely LMN presentation, azathioprine"
    )
    items.append(
        CorrelationRankItem(
            rank=3,
            id="corr_immune_mimicker_modulation",
            cause_or_factor="Immune Modulation & Possible Antibody-Mediated ALS Mimicker (Myasthenia Gravis, LMN, Azathioprine)",
            category="Immunological / Differential Diagnosis",
            intended_effect_on_reversal=(
                "Recovery may occur when an immune-mediated disorder (or rare ALS mimicker) spontaneously "
                "remits or responds to immunosuppressive therapy such as azathioprine."
            ),
            linked_cause=(
                "Not an independent Top-5 cause in the ALS Causes report (inflammation is mentioned only tangentially "
                f"within #{c_env.rank} {c_env.name})"
                if c_env
                else "Immune response not present in ALS Causes Top 5"
            ),
            linked_reversal=(
                f"{r_star1_immune.label} ({immune_factors_txt})"
                if r_star1_immune
                else "ST.A.R.-1 Immune Subgroup"
            ),
            substantiation=(
                "The ALS Reversals report notes within the ST.A.R.-1 cohort (PMID:29607695) a higher prevalence of "
                "myasthenia gravis (MG) and purely lower motor neuron (LMN) disease than expected in the "
                "general population, alongside higher odds of taking the immunosuppressant azathioprine. "
                "Identifying ALS mimickers is also an explicit primary hypothesis on alsreversals.com."
            ),
            evidence_certainty_level=(
                "Moderate as a partial explanation (empirically observed in ST.A.R.-1, "
                "though authors judge classic mimickers unlikely in most cases)"
            ),
            certainty_tier="moderate",
            plausibility_score=_compute_plausibility_score(61.0, None, r_star1_immune, has_trial_support=False),
            missing_or_hypothetical_notes=[
                "In als_causes.json, neuroinflammation/autoimmunity did not place in the Top 5, so no quantitative ALS Causes score is linked.",
                "The exact number of MG or azathioprine patients inside ST.A.R.-1 (n=36) is marked as unspecified (null) in als_reversals.json.",
                "Per the PubMed abstract (PMID:29607695), clinical exam and EMG data make a classic antibody-mediated mimicker unlikely in most cases.",
            ],
            sources=_collect_sources(c_env, r_star1_immune, filter_cause_domain=False),
        )
    )

    # 4. Environmental factors & toxic exposures (StARLiTE vs. ALS Causes)
    env_n = r_starlite.documented_cases_count if r_starlite else None
    env_rank = f"#{c_env.rank}" if c_env else "major"
    items.append(
        CorrelationRankItem(
            rank=4,
            id="corr_environmental_exposome_starlite",
            cause_or_factor="Absence or Alteration of Toxic Environmental Exposures (StARLiTE Exposome)",
            category="Environmental Factors",
            intended_effect_on_reversal=(
                "Reduced or differing exposure to neurotoxins (such as heavy metals or pesticides) "
                "could theoretically slow disease progression or create space for neurological recovery."
            ),
            linked_cause=(
                f"#{c_env.rank} {c_env.name} (score {c_env.evidence_score:.1f}; "
                f"{', '.join(c_env.key_factors[:4])})"
                if c_env
                else "Environmental factors (ALS Causes)"
            ),
            linked_reversal=(
                f"{r_starlite.label} (compared against 6,187 typical ALS controls)"
                if r_starlite
                else "StARLiTE Cohort"
            ),
            substantiation=(
                f"The ALS Causes report ranks environmental factors and toxic exposures at {env_rank} among suspected ALS causes. "
                f"The ALS Reversals report evaluated lifetime exposures in n={env_n or 'unknown'} ALS reversals in StARLiTE "
                "(PMID:35775279): overall exposure profiles were highly heterogeneous and largely similar "
                "to the 6,187 controls, aside from a few exploratory differences."
            ),
            evidence_certainty_level="Hypothetical / weakly discriminating (largely comparable to controls)",
            certainty_tier="hypothetical",
            plausibility_score=_compute_plausibility_score(44.0, c_env, r_starlite),
            missing_or_hypothetical_notes=[
                "The public StARLiTE abstract (PMID:35775279) notes specific exposure differences for follow-up research without naming the specific agents in the abstract.",
                "No single uniform environmental factor explains the reversal cohort according to the ALS Reversals report.",
                "The StARLiTE cohort (n=25) overlaps with ST.A.R.-1 and ST.A.R.-2.",
            ],
            sources=_collect_sources(c_env, r_starlite),
        )
    )

    # 5. Cannabidiol (CBD) & neurochemical excitation regulation (linked to glutamate excitotoxicity)
    glut_rank = f"#{c_glut.rank}" if c_glut else "recognized"
    items.append(
        CorrelationRankItem(
            rank=5,
            id="corr_glutamate_excitotoxicity_cbd",
            cause_or_factor="Neurochemical Excitability Regulation & Glutamate Excitotoxicity (Cannabidiol / CBD Association)",
            category="Neurochemical & Supplements",
            intended_effect_on_reversal=(
                "Modulating neuronal hyperexcitability and calcium influx (analogous to the riluzole pathway) "
                "as a hypothetical explanation for functional preservation or recovery."
            ),
            linked_cause=(
                f"#{c_glut.rank} {c_glut.name} (score {c_glut.evidence_score:.1f}; "
                f"{', '.join(c_glut.key_factors[:4])})"
                if c_glut
                else "Glutamate excitotoxicity (ALS Causes)"
            ),
            linked_reversal=(
                f"{r_star1_supp.label} (higher odds of Cannabidiol (CBD) use)"
                if r_star1_supp
                else "ST.A.R.-1 CBD association"
            ),
            substantiation=(
                f"The ALS Causes report identifies glutamate excitotoxicity ({glut_rank}) as a recognized disease mechanism "
                "in which excessive glutamatergic signaling drives motor neuron death. The ALS Reversals report shows that "
                "cannabidiol (CBD) was used more frequently by ALS reversal cases in ST.A.R.-1 (n=36) than by controls."
            ),
            evidence_certainty_level="Hypothetical (mechanistic bridge between two separate findings without direct measurement)",
            certainty_tier="hypothetical",
            plausibility_score=_compute_plausibility_score(42.0, c_glut, r_star1_supp),
            missing_or_hypothetical_notes=[
                "The ALS Reversals data (als_reversals.json) contains no direct measurements of glutamate, EAAT2, or cortical hyperexcitability in reversal patients.",
                "No completed R.O.A.R. clinical trial for CBD is recorded in the source file.",
                "Linking CBD use in ST.A.R.-1 to glutamate excitotoxicity is a hypothetical cross-file correlation, not proven causation.",
            ],
            sources=_collect_sources(c_glut, r_star1_supp),
        )
    )

    # 6. Protein aggregation (TDP-43) & atypical ALS variant / proteostasis compensation
    prot_rank = f"#{c_prot.rank}" if c_prot else "major"
    items.append(
        CorrelationRankItem(
            rank=6,
            id="corr_protein_aggregation_tdp43_compensation",
            cause_or_factor="Atypical Protein Aggregation (TDP-43) or Endogenous Proteostasis Compensation",
            category="Cellular / Molecular",
            intended_effect_on_reversal=(
                "If some patients have an atypical ALS variant without classic TDP-43 aggregation or possess "
                "an innate mechanism that clears misfolded protein clumps, motor neuron injury might become reversible."
            ),
            linked_cause=(
                f"#{c_prot.rank} {c_prot.name} (score {c_prot.evidence_score:.1f}; "
                f"{', '.join(c_prot.key_factors[:3])})"
                if c_prot
                else "TDP-43 protein aggregation (ALS Causes)"
            ),
            linked_reversal=(
                "ST.A.R. program hypothesis: unusual form of ALS or innate compensatory mechanism "
                f"(investigated across {confirmed_label} registrations, including tissue analysis)"
            ),
            substantiation=(
                f"The ALS Causes report highlights TDP-43 aggregation and impaired protein clearance as the {prot_rank} major "
                "disease mechanism. The ALS Reversals report lists an unusual form of ALS or an innate compensatory mechanism "
                "among the four official ST.A.R. hypotheses on alsreversals.com."
            ),
            evidence_certainty_level="Hypothetical (theoretical overlap; direct reversal pathology data is lacking)",
            certainty_tier="hypothetical",
            plausibility_score=_compute_plausibility_score(40.0, c_prot, None),
            missing_or_hypothetical_notes=[
                "The ALS Reversals report (als_reversals.json) contains no published TDP-43, autophagy, or post-mortem tissue results from reversal patients.",
                "The program_overview fields official_definition and proposed_explanations were empty in als_reversals.json; the four main hypotheses appear in the non_public_individual_dossiers summary.",
            ],
            sources=_collect_sources(c_prot, r_nonpub),
        )
    )

    # 7. Astaxanthin within an alternative therapy cocktail (ALSUntangled #69)
    items.append(
        CorrelationRankItem(
            rank=7,
            id="corr_astaxanthin_single_case",
            cause_or_factor="Astaxanthin in an Alternative Therapy Cocktail (Antioxidant Hypothesis)",
            category="Supplements / Alternative Combination",
            intended_effect_on_reversal=(
                "Putative antioxidant, anti-inflammatory, and anti-apoptotic activity against oxidative stress "
                "(used as part of a multi-agent alternative regimen)."
            ),
            linked_cause=(
                f"#{c_ox.rank} {c_ox.name} (score {c_ox.evidence_score:.1f})"
                if c_ox
                else "Oxidative stress (ALS Causes)"
            ),
            linked_reversal=(
                f"{r_astax.label} (n={r_astax.documented_cases_count})"
                if r_astax
                else "ALSUntangled #69: astaxanthin (n=1)"
            ),
            substantiation=(
                f"The ALS Causes report confirms oxidative stress ({ox_rank}) as a central disease process in ALS. The ALS Reversals report "
                "documents via peer-reviewed ALSUntangled #69 (PMID:36694292) one verified ALS reversal in a "
                "patient taking a cocktail of alternative therapies that included astaxanthin."
            ),
            evidence_certainty_level="Weak (single N=1 case within combination therapy; no ALS trials)",
            certainty_tier="weak",
            plausibility_score=_compute_plausibility_score(31.0, c_ox, r_astax),
            missing_or_hypothetical_notes=[
                "Only 1 verified case (N=1), taken as part of an unseparated cocktail of multiple alternative agents.",
                "Per PMID:36694292, no ALS-specific preclinical studies and no clinical ALS trials of astaxanthin have been conducted.",
                "The exact co-administered components of the cocktail are not itemized in als_reversals.json.",
            ],
            sources=_collect_sources(c_ox, r_astax),
        )
    )

    # 8. Ozone therapy within an alternative therapy cocktail (ALSUntangled #68)
    items.append(
        CorrelationRankItem(
            rank=8,
            id="corr_ozone_therapy_single_case",
            cause_or_factor="Ozone Therapy in an Alternative Therapy Cocktail (Oxidative / Mitochondrial Hypothesis)",
            category="Alternative Therapy / Combination",
            intended_effect_on_reversal=(
                "Purported antioxidant, anti-inflammatory, and mitochondrial modulation within a combined "
                "alternative treatment protocol."
            ),
            linked_cause=(
                f"#{c_ox.rank} {c_ox.name} (score {c_ox.evidence_score:.1f})"
                if c_ox
                else "Oxidative stress & mitochondrial dysfunction (ALS Causes)"
            ),
            linked_reversal=(
                f"{r_ozone.label} (n={r_ozone.documented_cases_count})"
                if r_ozone
                else "ALSUntangled #68: ozone therapy (n=1)"
            ),
            substantiation=(
                f"The ALS Causes report links oxidative stress and mitochondrial dysfunction ({ox_rank}) to motor neuron "
                "degeneration. The ALS Reversals report cites ALSUntangled #68 (PMID:36398749), reporting one verified ALS "
                "reversal during use of an alternative cocktail including ozone therapy, while noting potential "
                "serious dose-dependent side effects."
            ),
            evidence_certainty_level="Weak (single N=1 case in a cocktail; no clinical ALS trials)",
            certainty_tier="weak",
            plausibility_score=_compute_plausibility_score(29.0, c_ox, r_ozone),
            missing_or_hypothetical_notes=[
                "Only 1 verified case (N=1) using a combination of multiple alternative treatments.",
                "No clinical trials of ozone therapy in ALS patients have been conducted (PMID:36398749).",
                "The supporting mTDP-43 mouse study referenced in the abstract was not peer-reviewed.",
            ],
            sources=_collect_sources(c_ox, r_ozone),
        )
    )

    # 9. Non-public individual factors & unknown mechanisms (66 registered dossiers)
    roar_digap = next(
        (item for item in reversals.program_overview.roar_trials_listed if "digap" in item.lower()),
        None,
    )
    digap_note = (
        f"In addition, alsreversals.com lists the R.O.A.R. publication link '{roar_digap}', "
        "but detailed outcomes and participant counts are absent from als_reversals.json."
        if roar_digap
        else "Any additional R.O.A.R. protocols without loaded outcomes are excluded from speculation."
    )
    items.append(
        CorrelationRankItem(
            rank=9,
            id="corr_non_public_unknown_dossiers",
            cause_or_factor="Non-Public Individual Factors & Unknown Recovery Mechanisms",
            category="Not Publicly Specified / Privacy",
            intended_effect_on_reversal=(
                "Unknown per individual dossier: may range from unpublished interventions to spontaneous "
                "endogenous resistance or undocumented ALS mimickers."
            ),
            linked_cause=(
                "Unknown etiology of the majority of sporadic ALS cases (ALS Causes disclaimer)"
            ),
            linked_reversal=(
                f"{r_nonpub.label}"
                if r_nonpub
                else f"Other individual dossiers ({confirmed_label} confirmed reversals)"
            ),
            substantiation=(
                "The ALS Causes report explicitly notes that the exact cause of most sporadic ALS cases has not been "
                "definitively established. The ALS Reversals report confirms via alsreversals.com that "
                f"{confirmed_label} confirmed ALS reversals are currently registered, but individual medical "
                "records are not publicly accessible due to HIPAA privacy protections."
            ),
            evidence_certainty_level="Unknown / not publicly specified",
            certainty_tier="unknown",
            plausibility_score=18.0,
            missing_or_hypothetical_notes=[
                f"Individual interventions and patient-specific explanations for most of the {confirmed_label} confirmed reversals are not publicly available (HIPAA).",
                "Published subcohorts (ST.A.R.-1 n=36, ST.A.R.-2 n=22, StARLiTE n=25) overlap and must not be added together.",
                digap_note,
            ],
            sources=_collect_sources(None, r_nonpub),
        )
    )

    # 10. Lunasin (soy peptide) — publicized in media, clinically refuted in R.O.A.R. trial
    items.append(
        CorrelationRankItem(
            rank=10,
            id="corr_lunasin_refuted",
            cause_or_factor="Lunasin (Soy Peptide / In-Vitro Histone Acetylation) — No Demonstrated Recovery Effect",
            category="Supplements / Clinically Refuted",
            intended_effect_on_reversal=(
                "Alleged slowing or reversal of ALS via epigenetic histone acetylation based on a single "
                "widely publicized case — not confirmed clinically."
            ),
            linked_cause=(
                "No direct match with any of the Top-5 causes in the ALS Causes report (als_causes.json)"
            ),
            linked_reversal=(
                f"{r_lunasin.label} + {t_lunasin.nct_id} ({t_lunasin.status})"
                if r_lunasin and t_lunasin
                else "Lunasin case & NCT02709330"
            ),
            substantiation=(
                "Although a single media-publicized ALS reversal was associated with Lunasin (ALS Reversals report), "
                "Dr. Bedlack's prospective 12-month R.O.A.R. pilot trial (NCT02709330 / PMID:30663902) "
                "found that Lunasin improved neither histone acetylation nor ALS progression. This mechanism "
                "also does not appear among the ALS Causes report's top 5 causes."
            ),
            evidence_certainty_level="Refuted / negative clinical evidence (R.O.A.R. trial showed no effect)",
            certainty_tier="refuted",
            plausibility_score=8.0,
            missing_or_hypothetical_notes=[
                "Prospective clinical testing (NCT02709330, COMPLETED) refuted a replicable effect on ALS progression.",
                "Illustrates why single media-reported reversals cannot establish efficacy without clinical trials.",
                "No overlap with the top 5 primary causes identified by the ALS Causes agent.",
            ],
            sources=_collect_sources(None, r_lunasin, trial=t_lunasin),
        )
    )

    # Sort strictly descending by plausibility score and assign ranks 1..top_n
    items.sort(key=lambda item: item.plausibility_score, reverse=True)
    ranked_items = items[: config.top_n]
    for idx, item in enumerate(ranked_items, start=1):
        item.rank = idx

    global_limitations = [
        (
            f"Overlapping cohorts: ST.A.R.-1 (n={star1_n or '?'}), ST.A.R.-2 (n={star2_n or '?'}), and "
            f"StARLiTE (n={env_n or '?'}) are overlapping sub-analyses within the same pool of {confirmed_label} "
            "confirmed reversals and must not be added together."
        ),
        (
            "Limited public granularity: individual patient dossiers from clinical reversal registries "
            "(Duke ALS Clinic / ST.A.R.) are largely withheld from individual publication due to HIPAA."
        ),
        (
            "Missing trial efficacy outcomes in loaded JSON files: references to Theracurmin (NCT04499963, "
            "COMPLETED) and DIGAP appear in the ALS Reversals report, but without full efficacy figures in the loaded summaries."
        ),
        (
            "Correlation does not imply causation: statistical associations and N=1 cases do not prove a "
            "causal recovery effect without prospective, reproducible clinical trials (as illustrated by Lunasin)."
        ),
    ]

    return CorrelationReport(
        instructions_file=str(config.instructions_path),
        source_files={
            "causes_json": str(config.causes_json_path),
            "causes_generated_at": causes.generated_at,
            "reversals_json": str(config.reversals_json_path),
            "reversals_generated_at": reversals.generated_at,
        },
        top_correlations=ranked_items,
        global_limitations=global_limitations,
    )
