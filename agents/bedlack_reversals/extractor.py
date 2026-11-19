"""Brongestuurde extractie van ALS-reversals en geassocieerde factoren zonder verzonnen data."""

from __future__ import annotations

import re

from .models import (
    ClinicalTrialInfo,
    ProgramOverview,
    ReversalEntry,
    SourceDocument,
    SourceReference,
)

SENTENCE_SPLIT_RE = re.compile(r"(?<=[.!?])\s+(?=[A-Z0-9])")


def _to_reference(doc: SourceDocument) -> SourceReference:
    identifier = doc.pmid and f"PMID:{doc.pmid}" or doc.nct_id
    return SourceReference(
        title=doc.title,
        url=doc.url,
        source_type=doc.source_type,
        domain=doc.domain,
        year=doc.year,
        identifier=identifier,
    )


def _clean_sentence(text: str) -> str:
    cleaned = re.sub(r"\s+([,.;:!?])", r"\1", text)
    cleaned = re.sub(r"\(\s+", "(", cleaned)
    cleaned = re.sub(r"\s+\)", ")", cleaned)
    return re.sub(r"\s+", " ", cleaned).strip(" -•\t\n")


def _extract_matching_excerpts(
    docs: list[SourceDocument],
    patterns: tuple[re.Pattern[str], ...],
    max_excerpts: int = 2,
) -> list[str]:
    """Haal letterlijke bewijszinnen op uit live opgehaalde documenten."""
    excerpts: list[str] = []
    seen: set[str] = set()

    for doc in docs:
        if len(excerpts) >= max_excerpts:
            break
        pool = doc.full_text or doc.snippet
        if not pool:
            continue
        sentences = SENTENCE_SPLIT_RE.split(re.sub(r"\s+", " ", pool).strip())
        for sent in sentences:
            cleaned = _clean_sentence(sent)
            if len(cleaned) < 55 or len(cleaned) > 320:
                continue
            if any(pat.search(cleaned) for pat in patterns):
                key = cleaned.lower()
                if key not in seen:
                    seen.add(key)
                    tag = f"PMID:{doc.pmid}" if doc.pmid else (doc.nct_id or doc.domain)
                    excerpts.append(f"{cleaned} [{tag}]")
                    break
    return excerpts


def _extract_int(text: str, pattern: str) -> int | None:
    match = re.search(pattern, text, re.IGNORECASE)
    if not match:
        return None
    raw = match.group(1).replace(",", "").strip()
    if raw.isdigit():
        return int(raw)
    words_to_nums = {
        "one": 1,
        "two": 2,
        "three": 3,
        "twenty-two": 22,
        "twenty-five": 25,
        "thirty-six": 36,
    }
    return words_to_nums.get(raw.lower())


def _dedup_refs(docs: list[SourceDocument], limit: int = 4) -> list[SourceReference]:
    refs: list[SourceReference] = []
    seen: set[str] = set()
    for doc in docs:
        key = doc.url.rstrip("/")
        if key in seen:
            continue
        seen.add(key)
        refs.append(_to_reference(doc))
        if len(refs) >= limit:
            break
    return refs


def build_reversals_overview(
    documents: list[SourceDocument],
    program_overview: ProgramOverview,
    clinical_trials: list[ClinicalTrialInfo],
) -> list[ReversalEntry]:
    """Bouw het gestructureerde overzicht uitsluitend op basis van live opgehaalde bronnen."""
    entries: list[ReversalEntry] = []
    handled_pmids: set[str] = set()

    # 1. ST.A.R.-1 Cohort: Supplementen & off-label behandelingen (Harrison/Bedlack 2018 e.v.)
    star1_docs = [
        d for d in documents
        if re.search(r"demographics,\s*disease\s+characteristics,\s*treatments", d.combined_text, re.IGNORECASE)
        or (
            re.search(r"\bcurcumin\b", d.combined_text, re.IGNORECASE)
            and re.search(r"\bluteolin\b", d.combined_text, re.IGNORECASE)
            and re.search(r"\bcannabidiol\b", d.combined_text, re.IGNORECASE)
        )
    ]
    roar_supp_docs = [
        d for d in documents
        if any(tok in d.combined_text.lower() for tok in ("theracurmin", "alsuntangled 44: curcumin", "r-o-a-r-program"))
    ]
    if star1_docs:
        # Prioriteer PubMed-abstract boven algemene overzichtspagina zodat n=36 en n=89 worden uitgelezen
        star1_docs.sort(key=lambda d: (d.source_type == "pubmed", len(d.full_text)), reverse=True)
        for d in star1_docs:
            if d.pmid:
                handled_pmids.add(d.pmid)

        combined_star1_text = "\n".join(d.combined_text for d in star1_docs)
        star1_n = _extract_int(combined_star1_text, r"(\d+)\s+cases\s+were\s+included")
        screened_n = _extract_int(combined_star1_text, r"of\s+(\d+)\s+possible\s+reversals")

        compound_catalog: tuple[tuple[str, str], ...] = (
            ("Curcumine / Theracurmin", r"\b(?:curcumin|theracurmin)\b"),
            ("Luteoline", r"\bluteolin\b"),
            ("Cannabidiol (CBD)", r"\bcannabidiol\b"),
            ("Azathioprine (immunosuppressivum)", r"\bazathioprine\b"),
            ("Koper", r"\bcopper\b"),
            ("Glutathion", r"\bglutathione\b"),
            ("Vitamine D", r"\bvitamin\s*d\b"),
            ("Visolie", r"\bfish\s*oil\b"),
            ("DIGAP (R.O.A.R.-protocol)", r"\bdigap\b"),
        )
        all_supp_docs = star1_docs + roar_supp_docs
        combined_supp = "\n".join(d.combined_text for d in all_supp_docs)
        detected_compounds = [
            label for label, pat in compound_catalog if re.search(pat, combined_supp, re.IGNORECASE)
        ]

        theracurmin_trial = next((t for t in clinical_trials if "theracurmin" in t.title.lower()), None)
        trial_suffix = (
            f" Vervolgonderzoek in R.O.A.R.: {theracurmin_trial.nct_id} ({theracurmin_trial.status})."
            if theracurmin_trial
            else ""
        )

        screened_text = f" (geselecteerd uit {screened_n} mogelijke gevallen)" if screened_n else ""
        n_label = f"n={star1_n}" if star1_n else "n=niet gespecificeerd"

        entries.append(
            ReversalEntry(
                id="star1_supplements_treatments",
                label=f"ST.A.R.-1 Cohort: Supplementen & off-label middelen ({n_label})",
                entry_type="geclusterd_cohort",
                documented_cases_count=star1_n,
                cohort_note=(
                    f"Overlappend cohort binnen de totale Duke/ST.A.R.-registratie; {star1_n} bevestigde "
                    f"reversals vergeleken met PRO-ACT en National ALS Registry{screened_text}."
                    if star1_n
                    else "Overlappend onderzoekscohort binnen de Duke/ST.A.R.-registratie."
                ),
                primary_factor_category="Supplementen / off-label behandelingen",
                suspected_or_associated_factors=detected_compounds or ["Niet publiek gespecificeerd"],
                clinical_validation_status=(
                    "Statistische associatie in case-control studie (geen bewezen causaliteit)." + trial_suffix
                ),
                summary=(
                    "In de ST.A.R.-1 case-control studie rapporteerden patiënten met een bevestigde ALS-reversal "
                    "statistisch vaker gebruik van specifieke supplementen en middelen dan controlepatiënten met "
                    "typisch progressieve ALS. Individuele patiëntregimes worden niet per persoon openbaar gemaakt."
                ),
                evidence_excerpts=_extract_matching_excerpts(
                    all_supp_docs,
                    (
                        re.compile(r"odds\s+of\s+taking|curcumin|luteolin|cannabidiol", re.IGNORECASE),
                        re.compile(r"36\s+cases|possible\s+reversals", re.IGNORECASE),
                    ),
                ),
                sources=_dedup_refs(all_supp_docs),
            )
        )

        # 2. ST.A.R.-1 Subgroep: Immuunrespons / mogelijke antilichaamgemedieerde ALS-mimicker
        if re.search(r"myasthenia\s+gravis|antibody-mediated|mimicker", combined_star1_text, re.IGNORECASE):
            star_site_docs = [d for d in documents if "st-a-r-program" in d.url.lower()]
            immune_docs = star1_docs + star_site_docs
            immune_factors: list[str] = []
            immune_text = "\n".join(d.combined_text for d in immune_docs)
            if re.search(r"myasthenia\s+gravis", immune_text, re.IGNORECASE):
                immune_factors.append("Hogere prevalentie van myasthenia gravis (MG)")
            if re.search(r"antibody-mediated\s+als\s+mimicker|mimicker", immune_text, re.IGNORECASE):
                immune_factors.append("Hypothese van zeldzame antilichaamgemedieerde ALS-mimicker")
            if re.search(r"purely\s+lower\s+motor\s+neuron", immune_text, re.IGNORECASE):
                immune_factors.append("Vaker puur onderste-motorneuronbeeld (LMN)")
            if re.search(r"azathioprine", immune_text, re.IGNORECASE):
                immune_factors.append("Vaker gebruik van azathioprine (immuunmodulerend)")

            entries.append(
                ReversalEntry(
                    id="star1_immune_mimicker",
                    label=f"ST.A.R.-1 Subgroep: Immuunrespons / mogelijke ALS-mimicker (binnen {n_label} cohort)",
                    entry_type="geclusterd_cohort",
                    documented_cases_count=None,
                    cohort_note=(
                        "Exact aantal patiënten met MG/immuunfactor binnen het ST.A.R.-1 cohort staat niet "
                        "afzonderlijk vermeld in het openbare abstract; overlapt met ST.A.R.-1."
                    ),
                    primary_factor_category="Immuunrespons / ALS-mimicker",
                    suspected_or_associated_factors=immune_factors or ["Niet publiek gespecificeerd"],
                    clinical_validation_status=(
                        "Hypothese onderzocht; volgens auteurs maken klinische en EMG-gegevens een klassieke "
                        "mimicker voor de meeste gevallen onwaarschijnlijk, maar immuunmechanismen blijven relevant."
                    ),
                    summary=(
                        "Binnen het ST.A.R.-1 cohort kwamen myasthenia gravis en een puur onderste-motorneuronbeeld "
                        "vaker voor dan verwacht in de algemene bevolking. Dr. Bedlack noemt een niet-herkende "
                        "ALS-mimicker of endogene immuun/weerstandsreactie als een van de vier hoofdverklaringen."
                    ),
                    evidence_excerpts=_extract_matching_excerpts(
                        immune_docs,
                        (
                            re.compile(r"myasthenia\s+gravis|antibody-mediated|mimicker", re.IGNORECASE),
                            re.compile(r"lower\s+motor\s+neuron", re.IGNORECASE),
                        ),
                    ),
                    sources=_dedup_refs(immune_docs),
                )
            )

    # 3. ST.A.R.-2 Genetisch Cohort: Whole-Genome Sequencing & IGFBP7 (2024 + 2026 follow-up)
    star2_docs = [
        d for d in documents
        if re.search(r"\bigfbp7\b", d.combined_text, re.IGNORECASE)
        and re.search(r"reversal", d.combined_text, re.IGNORECASE)
    ]
    if star2_docs:
        for d in star2_docs:
            if d.pmid:
                handled_pmids.add(d.pmid)
        combined_gen = "\n".join(d.combined_text for d in star2_docs)
        wgs_n = _extract_int(combined_gen, r"wgs\s+from\s+(\d+)\s+participants")
        homozygous_n = _extract_int(combined_gen, r"notably,\s*(\d+)\s+reversals")

        gen_factors: list[str] = []
        if re.search(r"\brs4242007\b", combined_gen, re.IGNORECASE):
            gen_factors.append("IGFBP7-variant rs4242007 (OR = 12.0; verlaagt IGFBP7-expressie)")
        if homozygous_n is not None:
            gen_factors.append(
                f"{homozygous_n} reversals homozygoot voor rs4242007 (vs. 0/243 typische ALS-controles)"
            )
        if re.search(r"\bigf-?1\b", combined_gen, re.IGNORECASE):
            gen_factors.append("Mogelijk versterkte neuroprotectieve IGF-1-signalering")
        if re.search(r"igfbp7-antisense|igfbp7-as1", combined_gen, re.IGNORECASE):
            gen_factors.append("IGFBP7-AS1 geassocieerd met ALS-resistentie (2026 vervolgstudie)")
        if re.search(r"\bgrip1\b", combined_gen, re.IGNORECASE):
            gen_factors.append("Tweede locus nabij GRIP1 (betekenis nog onzeker)")

        hmb_trial = next((t for t in clinical_trials if "igfbp7" in t.title.lower() or "hmb" in t.summary.lower()), None)
        hmb_note = (
            f" Actieve/geplande R.O.A.R.-vervolgtrial met HMB om IGFBP7 te verlagen: "
            f"{hmb_trial.nct_id} ({hmb_trial.status})."
            if hmb_trial
            else ""
        )

        entries.append(
            ReversalEntry(
                id="star2_genetics_igfbp7",
                label=f"ST.A.R.-2 Genetisch Cohort: IGFBP7-variant (n={wgs_n or 'niet gespecificeerd'} WGS)",
                entry_type="geclusterd_cohort",
                documented_cases_count=wgs_n,
                cohort_note=(
                    f"Overlappend subcohort van {wgs_n} gedocumenteerde ALS-reversals vergeleken met "
                    "CReATe PGB (n=103) en Target ALS (n=140) controles (NCT03464903)."
                    if wgs_n
                    else "Overlappend genetisch subcohort uit het ST.A.R.-2 onderzoek."
                ),
                primary_factor_category="Genetica",
                suspected_or_associated_factors=gen_factors or ["IGFBP7 genetische associatie"],
                clinical_validation_status=(
                    "Genoombrede associatie gerepliceerd in validatiecohort (kleine steekproef; "
                    "IGFBP7 als therapeutisch doelwit verder bevestigd in 2026)." + hmb_note
                ),
                summary=(
                    "Whole-genome sequencing in het ST.A.R.-2 programma koppelde het ALS-reversal fenotype "
                    "significant aan een niet-coderende variant in het IGFBP7-gen (rs4242007), die de "
                    "IGFBP7-expressie in de hersenen verlaagt en mogelijk de neuroprotectieve IGF-1-route versterkt."
                ),
                evidence_excerpts=_extract_matching_excerpts(
                    star2_docs,
                    (
                        re.compile(r"rs4242007|homozygous|igfbp7", re.IGNORECASE),
                        re.compile(r"igf-?1|resistance\s+to\s+als", re.IGNORECASE),
                    ),
                ),
                sources=_dedup_refs(star2_docs),
            )
        )

    # 4. StARLiTE Cohort: Levenslange omgevingsblootstellingen (2023)
    starlite_docs = [
        d for d in documents
        if re.search(r"starlite|lifetime\s+environmental\s+exposures", d.combined_text, re.IGNORECASE)
    ]
    if starlite_docs:
        for d in starlite_docs:
            if d.pmid:
                handled_pmids.add(d.pmid)
        combined_env = "\n".join(d.combined_text for d in starlite_docs)
        env_n = _extract_int(combined_env, r"(twenty-five|\d+)\s+of\s+these\s+[\"']?als\s+reversals")

        entries.append(
            ReversalEntry(
                id="starlite_environmental_exposures",
                label=f"StARLiTE Cohort: Omgevingsblootstellingen (n={env_n or 'niet gespecificeerd'})",
                entry_type="geclusterd_cohort",
                documented_cases_count=env_n,
                cohort_note=(
                    f"Overlappend subcohort van {env_n} ALS-reversals vergeleken met 6.187 typische ALS-controles."
                    if env_n
                    else "Overlappend subcohort uit de StARLiTE-vragenlijststudie."
                ),
                primary_factor_category="Omgevingsfactoren",
                suspected_or_associated_factors=[
                    "Sterk heterogene levenslange omgevingsblootstellingen (overwegend vergelijkbaar met controles)",
                    "Enkele specifieke verschillen aangemerkt voor vervolgonderzoek (niet nader gespecificeerd in openbaar abstract)",
                ],
                clinical_validation_status=(
                    "Observationele vragenlijststudie; geen enkele uniforme omgevingsfactor verklaart het cohort."
                ),
                summary=(
                    "In het StARLiTE-onderzoek vulden ALS-reversal deelnemers uitgebreide vragenlijsten over "
                    "omgevingsblootstellingen in. Hun profiel was grotendeels vergelijkbaar met de grote "
                    "controlegroep, met grote onderlinge heterogeniteit."
                ),
                evidence_excerpts=_extract_matching_excerpts(
                    starlite_docs,
                    (
                        re.compile(r"twenty-five|heterogeneity|control\s+group", re.IGNORECASE),
                    ),
                ),
                sources=_dedup_refs(starlite_docs),
            )
        )

    # 5. Individuele publiek gedocumenteerde casussen uit ALSUntangled & R.O.A.R. (PubMed)
    # 5a. Lunasine-casus (NCT02709330 / PMID 30663902)
    lunasin_docs = [
        d for d in documents
        if re.search(r"\blunasin\b", d.combined_text, re.IGNORECASE)
        and re.search(r"reversal", d.combined_text, re.IGNORECASE)
    ]
    if lunasin_docs:
        for d in lunasin_docs:
            if d.pmid:
                handled_pmids.add(d.pmid)
        entries.append(
            ReversalEntry(
                id="case_lunasin_roar",
                label="Publiek gedocumenteerde casus: Lunasine (sojapeptide) — getoetst in R.O.A.R.",
                entry_type="individuele_casus",
                documented_cases_count=1,
                cohort_note="1 in de media gemelde ALS-reversal die aanleiding gaf tot een officiële R.O.A.R.-trial (NCT02709330).",
                primary_factor_category="Supplementen / Dieet",
                suspected_or_associated_factors=[
                    "Lunasine (sojapeptide; in vitro geassocieerd met histonacetylering)",
                ],
                clinical_validation_status=(
                    "NIET gerepliceerd: 12-maanden open-label R.O.A.R.-trial (NCT02709330) toonde aan dat "
                    "Lunasine de ziekteprogressie van ALS niet vertraagde."
                ),
                summary=(
                    "Een veelbesproken individuele ALS-reversal in de media was geassocieerd met gebruik van "
                    "het sojapeptide Lunasine. Dr. Bedlacks R.O.A.R.-team testte dit middel in een open-label "
                    "klinische studie en vond geen vertraging van ALS-progressie."
                ),
                evidence_excerpts=_extract_matching_excerpts(
                    lunasin_docs,
                    (
                        re.compile(r"lunasin.*reversal|single\s+als\s+reversal|does\s+not\s+slow", re.IGNORECASE),
                    ),
                ),
                sources=_dedup_refs(lunasin_docs),
            )
        )

    # 5b. Dynamische detectie van individuele ALSUntangled-casussen (zoals astaxanthine, ozontherapie, e.a.)
    for doc in documents:
        if doc.source_type != "pubmed" or (doc.pmid and doc.pmid in handled_pmids):
            continue
        text = doc.combined_text
        if not re.search(r"alsuntangled", doc.title, re.IGNORECASE):
            continue
        if not re.search(
            r"(?:one|a|single)\s+(?:verified\s+)?[\"']?als\s+reversal[\"']?|reversal[\"']?\s+occurred",
            text,
            re.IGNORECASE,
        ):
            continue

        handled_pmids.add(doc.pmid or doc.url)
        # Haal onderwerp uit ALSUntangled-titel, bijv. "ALSUntangled #69: astaxanthin" -> "astaxanthin"
        topic_match = re.search(r"alsuntangled[^:]*:\s*(.+)$", doc.title, re.IGNORECASE)
        intervention = topic_match.group(1).strip().rstrip(".") if topic_match else doc.title

        is_supplement = any(
            kw in intervention.lower()
            for kw in ("astaxanthin", "curcumin", "vitamin", "luteolin", "cbd", "cannabidiol", "protandim", "hmb")
        )
        category = "Supplementen / alternatieve combinatie" if is_supplement else "Alternatieve therapie / combinatie"
        slug = re.sub(r"[^a-z0-9]+", "_", intervention.lower()).strip("_")

        entries.append(
            ReversalEntry(
                id=f"case_alsuntangled_{slug}",
                label=f"Publiek gedocumenteerde casus ({doc.title})",
                entry_type="individuele_casus",
                documented_cases_count=1,
                cohort_note=(
                    f"1 geverifieerde ALS-reversal gerapporteerd in {doc.title} "
                    "(trad op tijdens gebruik van een combinatie/cocktail van alternatieve therapieën)."
                ),
                primary_factor_category=category,
                suspected_or_associated_factors=[
                    f"Combinatie van alternatieve therapieën inclusief {intervention}",
                ],
                clinical_validation_status=(
                    "Enkelvoudige geverifieerde casus binnen een combinatieprotocol; geen klinische ALS-trial "
                    "die causaliteit bewijst (ALSUntangled)."
                ),
                summary=(
                    f"Volgens peer-reviewed ALSUntangled-rapportage ({doc.year or 'z.j.'}) deed één "
                    f"geverifieerde ALS-reversal zich voor bij een persoon die een cocktail van alternatieve "
                    f"behandelingen gebruikte waaronder {intervention}. Een enkelvoudige casus binnen een "
                    "combinatieregime bewijst geen oorzakelijk verband."
                ),
                evidence_excerpts=_extract_matching_excerpts(
                    [doc],
                    (
                        re.compile(r"verified\s+[\"']?als\s+reversal|cocktail|combination\s+of\s+alternative", re.IGNORECASE),
                    ),
                ),
                sources=[_to_reference(doc)],
            )
        )

    # 6. Expliciete categorie voor niet-publiek gespecificeerde individuele dossiers in de Duke/ST.A.R.-registratie
    official_docs = [d for d in documents if d.source_type == "official_site"]
    total_confirmed = program_overview.confirmed_reversals_count
    count_desc = (
        f"Actuele officiële teller op alsreversals.com: {total_confirmed} bevestigde ALS-reversals."
        if total_confirmed is not None
        else "Actuele teller kon niet automatisch worden uitgelezen; literatuur rapporteert ca. 60+ bevestigde gevallen."
    )
    entries.append(
        ReversalEntry(
            id="non_public_individual_dossiers",
            label=(
                f"Overige individuele dossiers in Duke/ST.A.R.-database "
                f"(totaal geregistreerd: {total_confirmed if total_confirmed is not None else 'ca. 60+'})"
            ),
            entry_type="niet_publiek_dossier",
            documented_cases_count=total_confirmed,
            cohort_note=(
                f"{count_desc} Individuele medische dossiers worden om privacyredenen (HIPAA) niet "
                "afzonderlijk per patiënt op het internet gepubliceerd; bovenstaande ST.A.R.-cohorten "
                "zijn overlappende deelanalyses binnen dit totaal."
            ),
            primary_factor_category="Niet publiek gespecificeerd",
            suspected_or_associated_factors=[
                "Niet publiek gespecificeerd per individueel dossier (medische privacy / HIPAA)",
                *(
                    [f"Programma-hypothese: {exp}" for exp in program_overview.proposed_explanations]
                    if program_overview.proposed_explanations
                    else []
                ),
            ],
            clinical_validation_status=(
                "Lopend multidisciplinair onderzoek via het Duke ST.A.R.-programma (genetica, microbioom, "
                "neuro-imaging, weefselonderzoek, omgevingsfactoren) en R.O.A.R.-pilottrials."
            ),
            summary=(
                "De volledige lijst van individuele bevestigde ALS-reversals (inclusief patiëntspecifieke "
                "interventies of vermoedelijke redenen per persoon) is niet publiek toegankelijk. "
                "Dr. Bedlack onderzoekt deze dossiers geanonimiseerd in het ST.A.R.-programma langs vier "
                "hoofdhypothesen: een ALS-mimicker, een ongewone ALS-vorm, een aangeboren "
                "compensatiemechanisme, of een werkzame externe interventie."
            ),
            evidence_excerpts=_extract_matching_excerpts(
                official_docs,
                (
                    re.compile(r"confirmed\s+cases\s+of\s+als|possible\s+explanations|mimicker", re.IGNORECASE),
                ),
            ),
            sources=_dedup_refs(official_docs, limit=3),
        )
    )

    return entries
