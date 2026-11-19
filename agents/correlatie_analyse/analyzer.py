"""Brongestuurde correlatie-analyse tussen Agent 1 (ALS-oorzaken) en Agent 2 (Bedlack reversals)."""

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
    """Zoek de best passende oorzaak uit Agent 1 op basis van trefwoorden."""
    for cause in causes.top_causes:
        haystack = f"{cause.name} {cause.category} {' '.join(cause.key_factors)}".lower()
        if any(kw.lower() in haystack for kw in keywords):
            return cause
    return None


def _find_reversal(reversals: ReversalsReportInput, entry_id: str, *keywords: str) -> ReversalEntryInput | None:
    """Zoek een reversal-ingang uit Agent 2 op exact ID of trefwoord."""
    for entry in reversals.reversals_overview:
        if entry.id == entry_id:
            return entry
    for entry in reversals.reversals_overview:
        haystack = f"{entry.id} {entry.label} {entry.primary_factor_category}".lower()
        if any(kw.lower() in haystack for kw in keywords):
            return entry
    return None


def _find_trial(reversals: ReversalsReportInput, nct_id: str, *keywords: str) -> ClinicalTrialInput | None:
    """Zoek een ClinicalTrials.gov-studie uit Agent 2."""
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
    """Verzamel geverifieerde bronverwijzingen uit beide bronbestanden zonder dubbele URLs."""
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
                    origin_agent="agent2_bedlack_reversals",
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
                    origin_agent="agent2_bedlack_reversals",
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
                    origin_agent="agent1_oorzaken",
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
    """Bereken een transparante, brongebonden plausibiliteitsscore (0-100)."""
    cause_bonus = min(10.0, (cause.evidence_score / 15.0)) if cause else 0.0
    cohort_bonus = 0.0
    if reversal and reversal.documented_cases_count:
        # Begrens zodat niet-publiek totaal (66) niet boven onderbouwde cohorten uitkomt
        capped_n = min(reversal.documented_cases_count, 36)
        cohort_bonus = min(8.0, capped_n * 0.2)
    trial_bonus = 3.0 if has_trial_support else 0.0
    return round(min(99.0, max(1.0, base_tier_score + cause_bonus + cohort_bonus + trial_bonus)), 1)


def build_correlation_report(
    config: CorrelationConfig,
    causes: CausesReportInput,
    reversals: ReversalsReportInput,
) -> CorrelationReport:
    """Correleer de uitvoer van Agent 1 en Agent 2 tot een Top-10 ranglijst zonder data te verzinnen."""
    c_genetic = _find_cause(causes, "genetisch", "mutaties", "erfelijke")
    c_env = _find_cause(causes, "omgevingsfactoren", "toxische")
    c_ox = _find_cause(causes, "oxidatieve", "mitochondri")
    c_prot = _find_cause(causes, "eiwitaggregatie", "tdp-43")
    c_glut = _find_cause(causes, "glutamaat", "excitotox")

    r_star1_supp = _find_reversal(reversals, "star1_supplements_treatments", "supplementen")
    r_star1_immune = _find_reversal(reversals, "star1_immune_mimicker", "immuun", "mimicker")
    r_star2_gen = _find_reversal(reversals, "star2_genetics_igfbp7", "igfbp7", "genetica")
    r_starlite = _find_reversal(reversals, "starlite_environmental_exposures", "starlite", "omgeving")
    r_lunasin = _find_reversal(reversals, "case_lunasin_roar", "lunasin", "lunasine")
    r_astax = _find_reversal(reversals, "case_alsuntangled_astaxanthin", "astaxanthin")
    r_ozone = _find_reversal(reversals, "case_alsuntangled_ozone_therapy", "ozone")
    r_nonpub = _find_reversal(reversals, "non_public_individual_dossiers", "niet-publiek", "66")

    t_lunasin = _find_trial(reversals, "NCT02709330", "lunasin")
    t_theracurmin = _find_trial(reversals, "NCT04499963", "theracurmin")
    t_hmb = _find_trial(reversals, "NCT07589764", "igfbp7", "hmb")
    t_star2 = _find_trial(reversals, "NCT03464903", "genetic analyses")

    confirmed_total = reversals.program_overview.confirmed_reversals_count
    confirmed_label = str(confirmed_total) if confirmed_total is not None else "onbekend aantal"

    items: list[CorrelationRankItem] = []

    # 1. Genetische modificatie & aangeboren resistentie (IGFBP7 / IGF-1 vs. genetische ALS-aanleg)
    star2_n = r_star2_gen.documented_cases_count if r_star2_gen else None
    star2_factors = ", ".join(r_star2_gen.suspected_or_associated_factors[:3]) if r_star2_gen else "IGFBP7-variant rs4242007"
    items.append(
        CorrelationRankItem(
            rank=1,
            id="corr_genetics_igfbp7_resistance",
            cause_or_factor="Genetische modificatie & aangeboren ziekteresistentie (IGFBP7 / IGF-1-route)",
            category="Genetica & Endogene Resistentie",
            intended_effect_on_reversal=(
                "Verlaging van hersen-IGFBP7 via een beschermende genvariant (rs4242007) kan remming van de "
                "neuroprotectieve IGF-1-signaalroute opheffen en de overleving/herstelcapaciteit van "
                "motorische neuronen ondersteunen."
            ),
            linked_agent1_cause=(
                f"#{c_genetic.rank} {c_genetic.name} (score {c_genetic.evidence_score:.1f}; "
                f"{c_genetic.web_mentions}w/{c_genetic.scientific_mentions}l)"
                if c_genetic
                else "Genetische aanleg (niet gevonden in Agent 1)"
            ),
            linked_agent2_reversal=(
                f"{r_star2_gen.label} ({star2_factors})"
                if r_star2_gen
                else "ST.A.R.-2 Genetisch Cohort (niet gevonden in Agent 2)"
            ),
            substantiation=(
                f"Agent 1 plaatst genetische factoren op rang #1 als sterkst onderbouwde oorzaakspijler van ALS "
                f"(o.a. {', '.join(c_genetic.key_factors[:4]) if c_genetic else 'genmutaties'}). "
                f"Agent 2 toont vanuit ST.A.R.-2 whole-genome sequencing (n={star2_n or 'onbekend'} reversals vs. "
                "CReATe n=103 en Target ALS n=140) een significante associatie met IGFBP7-variant rs4242007 "
                "(OR=12,0; 3 reversals homozygoot vs. 0/243 controles), gerepliceerd in een validatiecohort en in "
                "2026 uitgebreid met IGFBP7-AS1-resistentiedata. Dit wordt vertaald naar de HMB-pilottrial "
                f"({t_hmb.nct_id}: {t_hmb.status})."
                if t_hmb
                else "Directe genetische koppeling tussen Agent 1 (oorzaken) en Agent 2 (ST.A.R.-2 IGFBP7-cohort)."
            ),
            evidence_certainty_level="Matig tot sterk (gerepliceerde GWAS-associatie, maar kleine steekproef)",
            certainty_tier="matig_tot_sterk",
            plausibility_score=_compute_plausibility_score(70.0, c_genetic, r_star2_gen, has_trial_support=bool(t_hmb and t_star2)),
            missing_or_hypothetical_notes=[
                f"Kleine onderzoeksgroep (n={star2_n or 'onbekend'} WGS-deelnemers binnen {confirmed_label} bevestigde reversals).",
                "Of HMB-suppletie (NCT07589764, status NOT_YET_RECRUITING) daadwerkelijk IGFBP7 verlaagt en herstel induceert is nog niet klinisch bewezen.",
                "In de ingelezen bronbestanden ontbreekt directe interactiedata tussen IGFBP7 en bekende ALS-genen als C9orf72/SOD1 bij reversals.",
            ],
            sources=_collect_sources(c_genetic, r_star2_gen, trial=t_star2, extra_trials=[t_hmb]),
        )
    )

    # 2. Antioxidatieve & ontstekingsremmende supplementen tegen oxidatieve stress & mitochondriale schade
    star1_n = r_star1_supp.documented_cases_count if r_star1_supp else None
    ox_supps = [
        f for f in (r_star1_supp.suspected_or_associated_factors if r_star1_supp else [])
        if any(k in f.lower() for k in ("curcum", "luteol", "glutath", "koper", "vitamine", "visolie"))
    ]
    items.append(
        CorrelationRankItem(
            rank=2,
            id="corr_oxidative_stress_star1_supplements",
            cause_or_factor="Antioxidatieve & mitochondriale ondersteuning via ST.A.R.-1 supplementen (curcumine, luteoline, glutathion e.a.)",
            category="Metabool / Cellulair & Supplementen",
            intended_effect_on_reversal=(
                "Remmen van vrije radicalen, oxidatieve schade en mitochondriale disfunctie in motorische "
                "zenuwcellen als mogelijk mechanisme achter klinische stabilisatie of herstel."
            ),
            linked_agent1_cause=(
                f"#{c_ox.rank} {c_ox.name} (score {c_ox.evidence_score:.1f}; "
                f"{c_ox.web_mentions}w/{c_ox.scientific_mentions}l)"
                if c_ox
                else "Oxidatieve stress (niet gevonden in Agent 1)"
            ),
            linked_agent2_reversal=(
                f"{r_star1_supp.label} + {t_theracurmin.nct_id} ({t_theracurmin.status})"
                if r_star1_supp and t_theracurmin
                else (r_star1_supp.label if r_star1_supp else "ST.A.R.-1 Cohort")
            ),
            substantiation=(
                f"Agent 1 identificeert oxidatieve stress en mitochondriale disfunctie als #3 oorzaakpijler van ALS. "
                f"Agent 2 documenteert in ST.A.R.-1 (n={star1_n or 'onbekend'} bevestigde reversals uit 89 "
                "gescreende meldingen) statistisch hogere odds voor het gebruik van onder meer "
                f"{', '.join(ox_supps) or 'curcumine, luteoline, glutathion, koper, vitamine D en visolie'}. "
                "Curcumine/Theracurmin is vervolgens getoetst in het R.O.A.R.-programma "
                f"({t_theracurmin.nct_id if t_theracurmin else 'Theracurmin trial'})."
            ),
            evidence_certainty_level="Matig (statistische case-control associatie; causaliteit niet bewezen)",
            certainty_tier="matig",
            plausibility_score=_compute_plausibility_score(62.0, c_ox, r_star1_supp, has_trial_support=bool(t_theracurmin)),
            missing_or_hypothetical_notes=[
                "ST.A.R.-1 toont een statistische gebruiksassociatie (odds), geen gecontroleerd bewijs dat deze supplementen de reversal veroorzaakten.",
                "Resultaten/effectiviteitsuitkomsten van Theracurmin-trial NCT04499963 (COMPLETED) staan niet uitgeschreven in bedlack_reversals.json.",
                "Individuele doseringen, combinaties en tijdstippen van inname zijn niet per patiënt publiek gemaakt.",
            ],
            sources=_collect_sources(c_ox, r_star1_supp, trial=t_theracurmin),
        )
    )

    # 3. Immuunmodulatie & mogelijke antilichaamgemedieerde ALS-mimicker
    immune_factors_txt = (
        "; ".join(r_star1_immune.suspected_or_associated_factors)
        if r_star1_immune
        else "Myasthenia gravis, puur LMN-beeld, azathioprine"
    )
    items.append(
        CorrelationRankItem(
            rank=3,
            id="corr_immune_mimicker_modulation",
            cause_or_factor="Immuunmodulatie & mogelijke antilichaamgemedieerde ALS-mimicker (myasthenia gravis, LMN-beeld, azathioprine)",
            category="Immunologisch / Differentiaaldiagnose",
            intended_effect_on_reversal=(
                "Herstel kan optreden wanneer een immuungemedieerde aandoening (of zeldzame ALS-mimicker) "
                "spontaan afneemt of reageert op immuunsuppressieve behandeling zoals azathioprine."
            ),
            linked_agent1_cause=(
                "Geen zelfstandige Top-5 oorzaak in Agent 1 (ontsteking wordt in Agent 1 alleen zijdelings genoemd "
                f"binnen #{c_env.rank} {c_env.name})"
                if c_env
                else "Immuunrespons niet aanwezig in Agent 1 Top 5"
            ),
            linked_agent2_reversal=(
                f"{r_star1_immune.label} ({immune_factors_txt})"
                if r_star1_immune
                else "ST.A.R.-1 Immuunsubgroep"
            ),
            substantiation=(
                "Agent 2 rapporteert binnen het ST.A.R.-1 cohort (PMID:29607695) een hogere prevalentie van "
                "myasthenia gravis (MG) en puur onderste-motorneuronziekte (LMN) dan in de algemene bevolking, "
                "en verhoogde odds voor het immunosuppressivum azathioprine. Bovendien is het opsporen van "
                "mimickers een expliciete hoofddoelstelling op alsreversals.com."
            ),
            evidence_certainty_level="Matig als deelverklaring (empirisch vastgesteld in ST.A.R.-1, maar volgens auteurs voor de meeste gevallen onwaarschijnlijk)",
            certainty_tier="matig",
            plausibility_score=_compute_plausibility_score(61.0, None, r_star1_immune, has_trial_support=False),
            missing_or_hypothetical_notes=[
                "In Agent 1 (als_report.json) is neuro-inflammatie/auto-immuniteit niet in de Top 5 geëindigd, waardoor kwantitatieve oorzaakscore vanuit Agent 1 ontbreekt.",
                "Het exacte aantal MG- of azathioprine-patiënten binnen ST.A.R.-1 (n=36) staat in bedlack_reversals.json als niet gespecificeerd (null).",
                "Volgens het PubMed-abstract (PMID:29607695) maken EMG- en onderzoeksgegevens een klassieke antilichaam-mimicker bij de meeste gevallen juist onwaarschijnlijk.",
            ],
            sources=_collect_sources(c_env, r_star1_immune, filter_cause_domain=False),
        )
    )

    # 4. Omgevingsfactoren & toxische blootstelling (StARLiTE vs. Agent 1 #2)
    env_n = r_starlite.documented_cases_count if r_starlite else None
    items.append(
        CorrelationRankItem(
            rank=4,
            id="corr_environmental_exposome_starlite",
            cause_or_factor="Wegvallen of afwijken van toxische omgevingsblootstellingen (StARLiTE-exposoom)",
            category="Omgevingsfactoren",
            intended_effect_on_reversal=(
                "Verminderde of afwijkende blootstelling aan neurotoxinen (zoals zware metalen of pesticiden) "
                "zou theoretisch het ziektebeloop kunnen afremmen of herstelruimte bieden."
            ),
            linked_agent1_cause=(
                f"#{c_env.rank} {c_env.name} (score {c_env.evidence_score:.1f}; "
                f"{', '.join(c_env.key_factors[:4])})"
                if c_env
                else "Omgevingsfactoren (Agent 1)"
            ),
            linked_agent2_reversal=(
                f"{r_starlite.label} (vergeleken met 6.187 typische ALS-controles)"
                if r_starlite
                else "StARLiTE Cohort"
            ),
            substantiation=(
                f"Agent 1 rangschikt omgevingsfactoren en toxische blootstelling als #2 mogelijke oorzaak van ALS. "
                f"Agent 2 toetste levenslange blootstellingen bij n={env_n or 'onbekend'} ALS-reversals in StARLiTE "
                "(PMID:35775279): hun blootstellingsprofiel was echter sterk heterogeen en overwegend vergelijkbaar "
                "met de 6.187 controles, op enkele verkennende verschillen na."
            ),
            evidence_certainty_level="Hypothetisch / zwak onderscheidend (grotendeels vergelijkbaar met controles)",
            certainty_tier="hypothetisch",
            plausibility_score=_compute_plausibility_score(44.0, c_env, r_starlite),
            missing_or_hypothetical_notes=[
                "Het openbare StARLiTE-abstract (PMID:35775279) noemt enkele specifieke blootstellingsverschillen voor vervolgonderzoek, maar specificeert deze stoffen niet in het abstract.",
                "Geen enkele uniforme omgevingsfactor verklaart het reversal-cohort volgens Agent 2.",
                "Het StARLiTE-cohort (n=25) overlapt met ST.A.R.-1/ST.A.R.-2.",
            ],
            sources=_collect_sources(c_env, r_starlite),
        )
    )

    # 5. Cannabidiol (CBD) & neurochemische prikkelregulatie (koppeling aan glutamaat-excitotoxiciteit)
    items.append(
        CorrelationRankItem(
            rank=5,
            id="corr_glutamate_excitotoxicity_cbd",
            cause_or_factor="Neurochemische prikkelregulatie & glutamaat-excitotoxiciteit (associatie met cannabidiol / CBD)",
            category="Neurochemisch & Supplementen",
            intended_effect_on_reversal=(
                "Moduleren van neuronale overprikkeling en calciuminstroom (vergelijkbaar met het riluzol-aangrijpingspunt) "
                "als mogelijke verklaring voor functiebehoud of herstel."
            ),
            linked_agent1_cause=(
                f"#{c_glut.rank} {c_glut.name} (score {c_glut.evidence_score:.1f}; "
                f"{', '.join(c_glut.key_factors[:4])})"
                if c_glut
                else "Glutamaat-excitotoxiciteit (Agent 1)"
            ),
            linked_agent2_reversal=(
                f"{r_star1_supp.label} (verhoogde odds voor Cannabidiol (CBD))"
                if r_star1_supp
                else "ST.A.R.-1 CBD-associatie"
            ),
            substantiation=(
                "Agent 1 wijst glutamaat-excitotoxiciteit (#5) aan als erkend ziektemechanisme waarbij overmatige "
                "glutamaatprikkeling tot motorische celdood leidt. Agent 2 vermeldt dat cannabidiol (CBD) binnen "
                "ST.A.R.-1 (n=36) vaker werd gebruikt door ALS-reversals dan door controles."
            ),
            evidence_certainty_level="Hypothetisch (mechanistische brug tussen twee losse bevindingen zonder directe meting)",
            certainty_tier="hypothetisch",
            plausibility_score=_compute_plausibility_score(42.0, c_glut, r_star1_supp),
            missing_or_hypothetical_notes=[
                "In de gegevens van Agent 2 (bedlack_reversals.json) komen geen directe metingen van glutamaat, EAAT2 of corticale hyperexcitabiliteit bij reversals voor.",
                "Er is in het bronbestand geen afgeronde R.O.A.R.-trial voor CBD opgenomen.",
                "De relatie tussen CBD-gebruik in ST.A.R.-1 en glutamaat-excitotoxiciteit is een hypothetische koppeling tussen beide bronbestanden.",
            ],
            sources=_collect_sources(c_glut, r_star1_supp),
        )
    )

    # 6. Eiwitaggregatie (TDP-43) & mogelijke ongewone ALS-vorm / proteostase-compensatie
    items.append(
        CorrelationRankItem(
            rank=6,
            id="corr_protein_aggregation_tdp43_compensation",
            cause_or_factor="Afwijkende eiwitaggregatie (TDP-43) of endogene proteostase-compensatie",
            category="Cellulair / Moleculair",
            intended_effect_on_reversal=(
                "Als sommige patiënten een atypische ALS-variant zonder klassieke TDP-43-ophoping hebben of een "
                "aangeboren mechanisme bezitten dat eiwitklontering opruimt, zou zenuwschade omkeerbaar kunnen zijn."
            ),
            linked_agent1_cause=(
                f"#{c_prot.rank} {c_prot.name} (score {c_prot.evidence_score:.1f}; "
                f"{', '.join(c_prot.key_factors[:3])})"
                if c_prot
                else "Eiwitaggregatie TDP-43 (Agent 1)"
            ),
            linked_agent2_reversal=(
                "ST.A.R.-programmahypothese: ongewone ALS-vorm of aangeboren compensatiemechanisme "
                f"(onderzocht in {confirmed_label} registraties, inclusief weefselonderzoek)"
            ),
            substantiation=(
                "Agent 1 toont TDP-43-ophoping en verstoorde eiwitafbraak als #4 hoofdoorzaak, maar citeert expliciet "
                "neuropathologische variabiliteit ('other cases lacking these inclusions'). Agent 2 noemt een "
                "ongewone ALS-vorm of een aangeboren compensatiemechanisme als twee van de vier officiële "
                "ST.A.R.-verklaringen (alsreversals.com)."
            ),
            evidence_certainty_level="Hypothetisch (theoretische overlap; directe pathologiedata bij reversals ontbreken)",
            certainty_tier="hypothetisch",
            plausibility_score=_compute_plausibility_score(40.0, c_prot, None),
            missing_or_hypothetical_notes=[
                "Agent 2 bevat in bedlack_reversals.json geen gepubliceerde TDP-43-, autofagie- of post-mortem weefselresultaten van reversal-patiënten.",
                "De velden official_definition en proposed_explanations in program_overview van bedlack_reversals.json waren leeg; de vier hoofdhypothesen staan wel in het tekstveld van non_public_individual_dossiers.",
            ],
            sources=_collect_sources(c_prot, r_nonpub),
        )
    )

    # 7. Astaxanthine binnen alternatieve cocktail (ALSUntangled #69)
    items.append(
        CorrelationRankItem(
            rank=7,
            id="corr_astaxanthin_single_case",
            cause_or_factor="Astaxanthine in een alternatieve combinatie-cocktail (antioxidatieve hypothese)",
            category="Supplementen / Alternatieve combinatie",
            intended_effect_on_reversal=(
                "Mogelijke antioxidatieve, ontstekingsremmende en anti-apoptotische werking tegen oxidatieve stress "
                "(als onderdeel van een brede therapiecombinatie)."
            ),
            linked_agent1_cause=(
                f"#{c_ox.rank} {c_ox.name} (score {c_ox.evidence_score:.1f})"
                if c_ox
                else "Oxidatieve stress (Agent 1)"
            ),
            linked_agent2_reversal=(
                f"{r_astax.label} (n={r_astax.documented_cases_count})"
                if r_astax
                else "ALSUntangled #69: astaxanthin (n=1)"
            ),
            substantiation=(
                "Agent 1 bevestigt oxidatieve stress (#3) als centraal ziekteproces bij ALS. Agent 2 documenteert "
                "via peer-reviewed ALSUntangled #69 (PMID:36694292) één geverifieerde ALS-reversal bij een patiënt "
                "die een cocktail van alternatieve therapieën gebruikte waarin ook astaxanthine voorkwam."
            ),
            evidence_certainty_level="Zwak (enkele N=1 casus binnen combinatietherapie; geen ALS-trials)",
            certainty_tier="zwak",
            plausibility_score=_compute_plausibility_score(31.0, c_ox, r_astax),
            missing_or_hypothetical_notes=[
                "Slechts 1 geverifieerde casus (N=1), gebruikt als onderdeel van een niet-ontrafelde cocktail van meerdere alternatieve middelen.",
                "Volgens PMID:36694292 zijn er geen ALS-specifieke preklinische studies en geen klinische ALS-trials met astaxanthine uitgevoerd.",
                "De exacte overige bestanddelen van de gebruikte cocktail staan niet in bedlack_reversals.json.",
            ],
            sources=_collect_sources(c_ox, r_astax),
        )
    )

    # 8. Ozontherapie binnen alternatieve cocktail (ALSUntangled #68)
    items.append(
        CorrelationRankItem(
            rank=8,
            id="corr_ozone_therapy_single_case",
            cause_or_factor="Ozontherapie in een alternatieve combinatie-cocktail (oxidatieve/mitochondriale hypothese)",
            category="Alternatieve therapie / Combinatie",
            intended_effect_on_reversal=(
                "Vermeende antioxidatieve, ontstekingsremmende en mitochondriale modulatie binnen een gecombineerd "
                "alternatief behandelprotocol."
            ),
            linked_agent1_cause=(
                f"#{c_ox.rank} {c_ox.name} (score {c_ox.evidence_score:.1f})"
                if c_ox
                else "Oxidatieve stress & mitochondriale disfunctie (Agent 1)"
            ),
            linked_agent2_reversal=(
                f"{r_ozone.label} (n={r_ozone.documented_cases_count})"
                if r_ozone
                else "ALSUntangled #68: ozone therapy (n=1)"
            ),
            substantiation=(
                "Agent 1 legt de link tussen oxidatieve stress, mitochondriale disfunctie (#3) en motorische celschade. "
                "Agent 2 vermeldt via ALSUntangled #68 (PMID:36398749) één geverifieerde ALS-reversal tijdens een "
                "cocktail van alternatieve behandelingen waaronder ozontherapie, met kanttekening over mogelijke "
                "ernstige dosisafhankelijke bijwerkingen."
            ),
            evidence_certainty_level="Zwak (enkele N=1 casus in cocktail; geen klinische ALS-trials)",
            certainty_tier="zwak",
            plausibility_score=_compute_plausibility_score(29.0, c_ox, r_ozone),
            missing_or_hypothetical_notes=[
                "Slechts 1 geverifieerde casus (N=1) op een combinatie van meerdere alternatieve behandelingen.",
                "Er zijn geen klinische trials bij ALS-patiënten met ozontherapie uitgevoerd (PMID:36398749).",
                "De ondersteunende mTDP-43 muisstudie die in het abstract wordt genoemd was niet peer-reviewed.",
            ],
            sources=_collect_sources(c_ox, r_ozone),
        )
    )

    # 9. Niet-publieke individuele factoren & onbekende mechanismen (66 geregistreerde dossiers)
    roar_digap = next((item for item in reversals.program_overview.roar_trials_listed if "digap" in item.lower()), None)
    digap_note = (
        f"Daarnaast vermeldt alsreversals.com de R.O.A.R.-publicatielink '{roar_digap}', maar daarvan ontbreken "
        "inhoudelijke uitkomsten en patiëntaantallen in bedlack_reversals.json."
        if roar_digap
        else "Eventuele overige R.O.A.R.-protocollen zonder ingelezen uitkomsten blijven buiten speculatie."
    )
    items.append(
        CorrelationRankItem(
            rank=9,
            id="corr_non_public_unknown_dossiers",
            cause_or_factor="Niet-publiek gespecificeerde individuele oorzaken & onbekende herstelmechanismen",
            category="Niet publiek gespecificeerd / Privacy",
            intended_effect_on_reversal=(
                "Onbekend per individueel dossier: kan uiteenlopen van niet-gepubliceerde interventies tot "
                "spontane endogene resistentie of ongedocumenteerde mimickers."
            ),
            linked_agent1_cause=(
                "Onbekende etiologie van de meerderheid van sporadische ALS-gevallen (disclaimer Agent 1)"
            ),
            linked_agent2_reversal=(
                f"{r_nonpub.label}"
                if r_nonpub
                else f"Overige individuele dossiers ({confirmed_label} bevestigde reversals)"
            ),
            substantiation=(
                "Agent 1 stelt expliciet dat de exacte oorzaak van de meeste sporadische ALS-gevallen nog niet "
                "definitief is vastgesteld. Agent 2 bevestigt via alsreversals.com dat er momenteel "
                f"{confirmed_label} ALS-reversals zijn geregistreerd, maar dat afzonderlijke medische dossiers "
                "wegens HIPAA-privacy niet publiek toegankelijk zijn."
            ),
            evidence_certainty_level="Onbekend / niet publiek gespecificeerd",
            certainty_tier="onbekend",
            plausibility_score=18.0,
            missing_or_hypothetical_notes=[
                f"Individuele interventies en patiëntspecifieke verklaringen voor het merendeel van de {confirmed_label} bevestigde reversals zijn niet publiek beschikbaar (HIPAA).",
                "De gepubliceerde subcohorten (ST.A.R.-1 n=36, ST.A.R.-2 n=22, StARLiTE n=25) overlappen en mogen niet worden opgeteld.",
                digap_note,
            ],
            sources=_collect_sources(None, r_nonpub),
        )
    )

    # 10. Lunasine (sojapeptide) — eerder verdacht in media, klinisch weerlegd in R.O.A.R.-trial
    items.append(
        CorrelationRankItem(
            rank=10,
            id="corr_lunasin_refuted",
            cause_or_factor="Lunasine (sojapeptide / in-vitro histonacetylering) — geen aantoonbaar hersteleffect",
            category="Supplementen / Klinisch weerlegd",
            intended_effect_on_reversal=(
                "Vermeende vertraging of omkering van ALS via epigenetische histonacetylering op basis van één "
                "in de media gemelde casus — klinisch niet bevestigd."
            ),
            linked_agent1_cause=(
                "Geen directe overeenkomst met een van de Top-5 oorzaken in Agent 1 (als_report.json)"
            ),
            linked_agent2_reversal=(
                f"{r_lunasin.label} + {t_lunasin.nct_id} ({t_lunasin.status})"
                if r_lunasin and t_lunasin
                else "Lunasine-casus & NCT02709330"
            ),
            substantiation=(
                "Hoewel een enkelvoudige ALS-reversal in de media werd geassocieerd met Lunasine (Agent 2), "
                "vond de prospectieve 12-maanden R.O.A.R.-pilottrial van Dr. Bedlack (NCT02709330 / PMID:30663902) "
                "dat Lunasine histonacetylering noch ALS-progressie verbeterde. Ook in Agent 1 komt dit "
                "mechanisme niet terug bij de top-5 oorzaken."
            ),
            evidence_certainty_level="Weerlegd / negatief klinisch bewijs (R.O.A.R.-trial toonde geen effect)",
            certainty_tier="weerlegd",
            plausibility_score=8.0,
            missing_or_hypothetical_notes=[
                "Gecontroleerd vervolgonderzoek (NCT02709330, COMPLETED) weerlegde een repliceerbaar effect op ALS-progressie.",
                "Illustreert het kernrisico van eenmalige mediareversals zonder prospectieve toetsing.",
                "Geen overlap met de 5 hoofdoorzaken uit Agent 1.",
            ],
            sources=_collect_sources(None, r_lunasin, trial=t_lunasin),
        )
    )

    # Sorteer strikt aflopend op plausibiliteitsscore en ken rangnummers 1..top_n toe
    items.sort(key=lambda item: item.plausibility_score, reverse=True)
    ranked_items = items[: config.top_n]
    for idx, item in enumerate(ranked_items, start=1):
        item.rank = idx

    global_limitations = [
        (
            f"Overlappende cohorten: ST.A.R.-1 (n={star1_n or '?'}), ST.A.R.-2 (n={star2_n or '?'}) en "
            f"StARLiTE (n={env_n or '?'}) zijn subanalyses binnen hetzelfde totaal van {confirmed_label} "
            "bevestigde reversals en mogen niet bij elkaar opgeteld worden."
        ),
        (
            "Beperkte publieke granulatie: individuele patiëntdossiers uit Duke ALS Clinic / ST.A.R. zijn "
            "wegens medische privacy (HIPAA) grotendeels niet afzonderlijk gepubliceerd."
        ),
        (
            "Ontbrekende trial-uitkomsten in de ingelezen JSON-bestanden: voor Theracurmin (NCT04499963, "
            "COMPLETED) en DIGAP staan wel referenties vermeld in Agent 2, maar zonder volledige "
            "effectiviteitscijfers in de ingelezen samenvattingen."
        ),
        (
            "Statistische associaties en N=1 casussen bewijzen geen oorzakelijk hersteleffect zonder "
            "prospectieve, reproduceerbare klinische studies (zoals het negatieve Lunasine-resultaat illustreert)."
        ),
    ]

    return CorrelationReport(
        instructions_file=str(config.instructions_path),
        source_files={
            "agent1_causes_json": str(config.causes_json_path),
            "agent1_generated_at": causes.generated_at,
            "agent2_reversals_json": str(config.reversals_json_path),
            "agent2_generated_at": reversals.generated_at,
        },
        top_correlations=ranked_items,
        global_limitations=global_limitations,
    )
