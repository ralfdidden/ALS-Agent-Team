"""Bewijsgestuurde analyse en rangschikking van mogelijke oorzaken van ALS op basis van live bronnen."""

from __future__ import annotations

import math
import re
from dataclasses import dataclass

from .models import SearchDocument, SourceReference, SuspectedCause
from .tools import is_authoritative_domain


@dataclass(frozen=True)
class CauseHypothesis:
    """Definitie van een wetenschappelijke hypothese om te toetsen aan live bronnen."""

    id: str
    name: str
    category: str
    summary: str
    mechanism: str
    patterns: tuple[re.Pattern[str], ...]
    factor_patterns: tuple[tuple[str, re.Pattern[str]], ...]


def _compile(pattern: str) -> re.Pattern[str]:
    return re.compile(pattern, re.IGNORECASE)


CAUSE_HYPOTHESES: tuple[CauseHypothesis, ...] = (
    CauseHypothesis(
        id="genetic_mutations",
        name="Genetische mutaties en erfelijke aanleg",
        category="Genetisch",
        summary=(
            "Afwijkingen in specifieke genen spelen een directe rol bij familiaire ALS (ca. 5-10% van de "
            "gevallen) en verhogen waarschijnlijk ook de kwetsbaarheid bij sporadische ALS via complexe "
            "gen-omgevingsinteracties."
        ),
        mechanism=(
            "Mutaties in onder meer C9orf72, SOD1, TARDBP en FUS verstoren celprocessen zoals "
            "eiwitvouwing, RNA-verwerking en overleving van motorische zenuwcellen."
        ),
        patterns=(
            _compile(r"\b(?:c9orf72|sod1|tardbp|fus|tbk1|nek1|optn)\b"),
            _compile(r"\b(?:genetic|gene|genes|hereditary|familial|mutation|mutations)\b"),
            _compile(r"\b(?:genetisch\w*|erfelijk\w*|mutatie\w*)\b"),
        ),
        factor_patterns=(
            ("C9orf72-gen", _compile(r"\bc9orf72\b")),
            ("SOD1-gen", _compile(r"\bsod1\b")),
            ("TARDBP-gen", _compile(r"\btardbp\b")),
            ("FUS-gen", _compile(r"\bfus\b")),
            ("TBK1 / NEK1 / OPTN", _compile(r"\b(?:tbk1|nek1|optn)\b")),
            ("Familiaire erfelijkheid", _compile(r"\b(?:familial|familiair\w*|hereditary|erfelijk\w*)\b")),
        ),
    ),
    CauseHypothesis(
        id="protein_aggregation",
        name="Eiwitaggregatie en verstoorde eiwitafbraak (o.a. TDP-43)",
        category="Cellulair / Moleculair",
        summary=(
            "Ophoping van verkeerd gevouwen eiwitten in motorische zenuwcellen — vooral TDP-43, dat bij "
            "vrijwel alle ALS-patiënten wordt aangetroffen — geldt als een centraal ziektemechanisme."
        ),
        mechanism=(
            "Verkeerd gevouwen eiwitten klonteren samen in het cytoplasma en verstoppen de cellulaire "
            "opruimsystemen (autofagie en proteasoom), waardoor zenuwcellen afsterven."
        ),
        patterns=(
            _compile(r"\btdp-?43\b"),
            _compile(r"\b(?:protein\s+aggregat\w*|misfolded\s+protein\w*|protein\s+misfolding)\b"),
            _compile(r"\b(?:proteostasis|autophagy|ubiquitin|proteasome|inclusion\s+bodies)\b"),
            _compile(r"\b(?:eiwitklonter\w*|eiwitaggregat\w*|eiwitophoping\w*)\b"),
        ),
        factor_patterns=(
            ("TDP-43-ophoping", _compile(r"\btdp-?43\b")),
            ("Verkeerd gevouwen eiwitten", _compile(r"\b(?:misfold\w*|protein\s+aggregat\w*|eiwitklonter\w*)\b")),
            ("Autofagie-verstoring", _compile(r"\bautophag\w*\b")),
            ("Ubiquitine-proteasoomsysteem", _compile(r"\b(?:ubiquitin|proteasom\w*)\b")),
            ("Proteostase-falen", _compile(r"\bproteostasis\b")),
        ),
    ),
    CauseHypothesis(
        id="glutamate_excitotoxicity",
        name="Glutamaat-excitotoxiciteit (overprikkeling van zenuwcellen)",
        category="Neurochemisch",
        summary=(
            "Een overschot aan de neurotransmitter glutamaat rond motorische neuronen veroorzaakt "
            "langdurige overstimulatie en celschade; dit is ook het aangrijpingspunt van het medicijn riluzol."
        ),
        mechanism=(
            "Verminderde heropname van glutamaat (o.a. via de EAAT2-transporter op astrocyten) leidt tot "
            "overmatige calciuminstroom in neuronen en uiteindelijk tot celdood."
        ),
        patterns=(
            _compile(r"\bglutamat\w*\b"),
            _compile(r"\bexcitotox\w*\b"),
            _compile(r"\b(?:eaat2|glt-?1)\b"),
            _compile(r"\boverprikkeling\b"),
        ),
        factor_patterns=(
            ("Glutamaatoverschot", _compile(r"\bglutamat\w*\b")),
            ("Excitotoxiciteit", _compile(r"\bexcitotox\w*\b")),
            ("EAAT2 / GLT-1 transporter", _compile(r"\b(?:eaat2|glt-?1)\b")),
            ("Calcium-ontregeling", _compile(r"\bcalcium\b")),
            ("Riluzol-mechanisme", _compile(r"\briluzol\w*\b")),
        ),
    ),
    CauseHypothesis(
        id="oxidative_mitochondrial",
        name="Oxidatieve stress en mitochondriale disfunctie",
        category="Metabool / Cellulair",
        summary=(
            "Beschadigde mitochondriën (de energiefabrieken van de cel) en een overmaat aan vrije "
            "radicalen tasten het DNA, eiwitten en membranen van motorische zenuwcellen aan."
        ),
        mechanism=(
            "Motorische neuronen hebben een zeer hoge energiebehoefte; defecten in mitochondriën en "
            "vrije-radicaalontgifting (zoals via SOD1) veroorzaken energietekort en oxidatieve schade."
        ),
        patterns=(
            _compile(r"\boxidative\s+stress\b"),
            _compile(r"\bmitochondri\w*\b"),
            _compile(r"\b(?:free\s+radical\w*|reactive\s+oxygen\s+species|\bros\b)\b"),
            _compile(r"\boxidatieve\s+stress\b"),
        ),
        factor_patterns=(
            ("Oxidatieve stress", _compile(r"\boxidative\s+stress|oxidatieve\s+stress\b")),
            ("Mitochondriale disfunctie", _compile(r"\bmitochondri\w*\b")),
            ("Vrije radicalen / ROS", _compile(r"\b(?:free\s+radical\w*|reactive\s+oxygen\s+species)\b")),
            ("Energiestofwisseling", _compile(r"\b(?:energy\s+metabolism|atp)\b")),
        ),
    ),
    CauseHypothesis(
        id="environmental_toxins",
        name="Omgevingsfactoren en toxische blootstelling",
        category="Omgevingsfactoren",
        summary=(
            "Langdurige blootstelling aan schadelijke stoffen uit de omgeving of werkomgeving — zoals "
            "pesticiden, zware metalen, oplosmiddelen, roken of cyanotoxinen (BMAA) — wordt sterk "
            "verdacht als trigger bij genetisch gevoelige personen."
        ),
        mechanism=(
            "Neurotoxinen en leefstijlfactoren kunnen zenuwcellen direct beschadigen, oxidatieve stress "
            "versterken en eiwitophoping of ontsteking in het zenuwstelsel uitlokken."
        ),
        patterns=(
            _compile(r"\b(?:environmental\s+factor\w*|environmental\s+exposure\w*|environmental\s+toxin\w*)\b"),
            _compile(r"\b(?:pesticid\w*|herbicid\w*|heavy\s+metal\w*|lead\s+exposure|mercury|solvents?)\b"),
            _compile(r"\b(?:bmaa|cyanobacteria|smoking|cigarette\w*|military\s+service|veterans?)\b"),
            _compile(r"\b(?:omgevingsfactor\w*|zware\s+metalen|landbouwgif|roken|toxische\s+stoffen)\b"),
        ),
        factor_patterns=(
            ("Pesticiden / landbouwgif", _compile(r"\b(?:pesticid\w*|herbicid\w*|landbouwgif)\b")),
            ("Zware metalen (o.a. lood/kwik)", _compile(r"\b(?:heavy\s+metal\w*|zware\s+metalen|\blead\b|mercury)\b")),
            ("Roken", _compile(r"\b(?:smoking|cigarette\w*|roken)\b")),
            ("BMAA / blauwalg-toxine", _compile(r"\b(?:bmaa|cyanobacteri\w*)\b")),
            ("Oplosmiddelen / chemicaliën", _compile(r"\b(?:solvents?|chemical\w*|toxins?)\b")),
            ("Militaire blootstelling", _compile(r"\b(?:military|veterans?)\b")),
        ),
    ),
    CauseHypothesis(
        id="neuroinflammation",
        name="Neuro-inflammatie en ontregeling van het immuunsysteem",
        category="Immunologisch",
        summary=(
            "Chronische ontstekingsreacties in hersenen en ruggenmerg, waarbij steuncellen (microglia en "
            "astrocyten) ontregeld raken, versnellen de afbraak van motorische neuronen."
        ),
        mechanism=(
            "Overactieve microglia en astrocyten geven ontstekingsstoffen (cytokinen) af en verliezen "
            "hun beschermende functie, wat leidt tot een schadelijke omgeving voor zenuwcellen."
        ),
        patterns=(
            _compile(r"\bneuroinflammat\w*\b"),
            _compile(r"\b(?:microglia\w*|astrocyt\w*)\b"),
            _compile(r"\b(?:immune\s+system|immune\s+response|autoimmun\w*|cytokin\w*)\b"),
            _compile(r"\b(?:immuunsysteem|ontstekingsreactie\w*|auto-?immuun\w*)\b"),
        ),
        factor_patterns=(
            ("Neuro-inflammatie", _compile(r"\bneuroinflammat\w*\b")),
            ("Microglia-activatie", _compile(r"\bmicroglia\w*\b")),
            ("Astrocyten-disfunctie", _compile(r"\bastrocyt\w*\b")),
            ("Immuun- / auto-immuunrespons", _compile(r"\b(?:immune\s+system|immune\s+response|autoimmun\w*|immuunsysteem)\b")),
            ("Ontstekingscytokinen", _compile(r"\bcytokin\w*\b")),
        ),
    ),
    CauseHypothesis(
        id="rna_metabolism",
        name="Verstoord RNA-metabolisme en kern-cytoplasmatransport",
        category="Moleculair / Genetisch",
        summary=(
            "Fouten in het verwerken, knippen (splicing) en transporteren van RNA in de zenuwcel vormen "
            "een belangrijke schakel tussen ALS-genen en celsterfte."
        ),
        mechanism=(
            "RNA-bindende eiwitten zoals TDP-43 en FUS verlaten de celkern en vormen abnormale "
            "stresskorrels, waardoor essentiële genen voor neuronale overleving verkeerd worden afgelezen."
        ),
        patterns=(
            _compile(r"\brna\s+(?:metabolism|processing|splicing|dysregulation|binding)\b"),
            _compile(r"\b(?:stress\s+granules?|nucleocytoplasmic\s+transport)\b"),
            _compile(r"\brna-?(?:metabolisme|verwerking|splicing)\b"),
        ),
        factor_patterns=(
            ("RNA-metabolisme & splicing", _compile(r"\brna\s+(?:metabolism|processing|splicing)\b")),
            ("RNA-bindende eiwitten", _compile(r"\brna[- ]binding\b")),
            ("Stresskorrels (stress granules)", _compile(r"\bstress\s+granules?\b")),
            ("Nucleocytoplasmatisch transport", _compile(r"\bnucleocytoplasmic\b")),
        ),
    ),
    CauseHypothesis(
        id="axonal_transport",
        name="Verstoring van axonaal transport en het cytoskelet",
        category="Cellulair / Structureel",
        summary=(
            "Motorische zenuwcellen hebben extreem lange uitlopers (axonen); blokkades in het interne "
            "transportsysteem snijden de zenuwuiteinden af van essentiële bouwstoffen."
        ),
        mechanism=(
            "Afwijkingen in microtubuli, neurofilamenten en motoreiwitten verstoren het aan- en "
            "afvoeren van mitochondriën en eiwitten langs het axon naar de spieraanhechting."
        ),
        patterns=(
            _compile(r"\baxonal\s+transport\b"),
            _compile(r"\b(?:cytoskelet\w*|neurofilament\w*|microtubul\w*|dynactin)\b"),
            _compile(r"\baxonaal\s+transport\b"),
        ),
        factor_patterns=(
            ("Axonaal transport", _compile(r"\baxonal\s+transport|axonaal\s+transport\b")),
            ("Neurofilamenten", _compile(r"\bneurofilament\w*\b")),
            ("Cytoskelet / microtubuli", _compile(r"\b(?:cytoskelet\w*|microtubul\w*)\b")),
        ),
    ),
    CauseHypothesis(
        id="trauma_exertion",
        name="Herhaald hoofdtrauma en extreme fysieke belasting",
        category="Leefstijl / Trauma",
        summary=(
            "Epidemiologische studies suggereren een mogelijk verhoogd risico bij herhaalde "
            "hersenschuddingen, hoofdletsel of langdurige intensieve fysieke belasting, al blijft het "
            "oorzakelijke verband onderwerp van onderzoek."
        ),
        mechanism=(
            "Herhaald neurotrauma kan chronische micro-ontsteking, eiwitophoping (waaronder TDP-43) en "
            "oxidatieve stress in motorische banen uitlokken."
        ),
        patterns=(
            _compile(r"\b(?:head\s+trauma|head\s+injur\w*|traumatic\s+brain\s+injur\w*|concussion\w*)\b"),
            _compile(r"\b(?:physical\s+exertion|strenuous\s+exercise|athletes?|football\s+players?)\b"),
            _compile(r"\b(?:hoofdtrauma|hoofdletsel|hersenschudding\w*|fysieke\s+belasting)\b"),
        ),
        factor_patterns=(
            ("Hoofdtrauma / hersenschudding", _compile(r"\b(?:head\s+trauma|head\s+injur\w*|concussion\w*|traumatic\s+brain)\b")),
            ("Intensieve fysieke belasting", _compile(r"\b(?:physical\s+exertion|strenuous\s+exercise|athletes?)\b")),
        ),
    ),
    CauseHypothesis(
        id="viral_retroviral",
        name="Virale infecties en endogene retrovirussen (o.a. HERV-K)",
        category="Infectieus / Viraal",
        summary=(
            "Een kleine maar actieve onderzoekslijn bekijkt of heractivatie van oude virale sequenties "
            "in ons DNA (zoals HERV-K) of persistente virusinfecties bijdragen aan zenuwcelafbraak."
        ),
        mechanism=(
            "Reactivatie van endogene retrovirale eiwitten in neuronen kan toxisch werken en "
            "immuunreacties in het centrale zenuwstelsel opwekken."
        ),
        patterns=(
            _compile(r"\b(?:herv-?k|retrovirus\w*|enterovirus\w*)\b"),
            _compile(r"\b(?:viral\s+infection\w*|virus\w*\s+cause)\b"),
        ),
        factor_patterns=(
            ("HERV-K retrovirus", _compile(r"\bherv-?k\b")),
            ("Retrovirussen / enterovirussen", _compile(r"\b(?:retrovirus\w*|enterovirus\w*)\b")),
        ),
    ),
)

SENTENCE_SPLIT_RE = re.compile(r"(?<=[.!?])\s+(?=[A-Z0-9])")


def _clean_excerpt(text: str) -> str:
    """Maak spaties rond leestekens schoon voor leesbare citaten."""
    cleaned = re.sub(r"\s+([,.;:!?])", r"\1", text)
    cleaned = re.sub(r"\(\s+", "(", cleaned)
    cleaned = re.sub(r"\s+\)", ")", cleaned)
    return cleaned.strip(" -•\t\n")


def _extract_best_excerpt(
    doc: SearchDocument,
    patterns: tuple[re.Pattern[str], ...],
    excluded: set[str] | None = None,
) -> str | None:
    """Haal een informatieve, schone bewijzin op uit een live document."""
    text_pool = doc.full_text or doc.snippet
    if not text_pool:
        return None

    excluded_set = excluded or set()
    normalized = re.sub(r"\s+", " ", text_pool).strip()
    sentences = SENTENCE_SPLIT_RE.split(normalized)

    best_sentence: str | None = None
    best_hits = 0
    for sentence in sentences:
        cleaned = _clean_excerpt(sentence)
        if len(cleaned) < 65 or len(cleaned) > 280:
            continue
        if cleaned.count("|") > 1 or "http" in cleaned.lower():
            continue
        if cleaned.lower() in excluded_set:
            continue
        hits = sum(1 for pat in patterns if pat.search(cleaned))
        if hits > best_hits:
            best_hits = hits
            best_sentence = cleaned
            if hits >= 2:
                break

    if best_sentence:
        return best_sentence

    # Fallback: gebruik het snippet als het direct matcht
    snippet_clean = _clean_excerpt(re.sub(r"\s+", " ", doc.snippet).strip())
    if (
        50 <= len(snippet_clean) <= 280
        and snippet_clean.lower() not in excluded_set
        and any(pat.search(snippet_clean) for pat in patterns)
    ):
        return snippet_clean
    return None


def _classify_evidence_strength(
    score: float,
    scientific_mentions: int,
    web_mentions: int,
) -> str:
    """Bepaal het kwalitatieve bewijsniveau op basis van de gevonden bronnen."""
    if score >= 28.0 and (scientific_mentions >= 4 or web_mentions >= 5):
        return "Sterk onderbouwd"
    if score >= 14.0 and (scientific_mentions >= 2 or (scientific_mentions + web_mentions) >= 3):
        return "Matig tot sterk"
    return "In onderzoek / verkennend"


def synthesize_top_causes(
    documents: list[SearchDocument],
    top_n: int = 5,
) -> list[SuspectedCause]:
    """Analyseer het live verzamelde corpus en rangschik de top-N meest verdachte oorzaken."""
    scored_results: list[tuple[SuspectedCause, list[tuple[float, SearchDocument]], CauseHypothesis]] = []

    for hypothesis in CAUSE_HYPOTHESES:
        web_docs: list[tuple[float, SearchDocument]] = []
        sci_docs: list[tuple[float, SearchDocument]] = []
        total_term_hits = 0
        factor_counts: dict[str, int] = {}

        for doc in documents:
            text = doc.combined_text
            if not text:
                continue

            doc_hits = 0
            distinct_pattern_hits = 0
            for pat in hypothesis.patterns:
                matches = pat.findall(text)
                if matches:
                    distinct_pattern_hits += 1
                    doc_hits += len(matches)

            if doc_hits == 0:
                continue

            total_term_hits += doc_hits
            title_boost = 1.5 if any(pat.search(doc.title) for pat in hypothesis.patterns) else 1.0
            authority_boost = 1.35 if is_authoritative_domain(doc.domain) else 1.0
            doc_weight = (
                (1.0 + math.log1p(doc_hits))
                * (1.0 + 0.25 * (distinct_pattern_hits - 1))
                * title_boost
                * authority_boost
            )

            if doc.source_type == "scientific":
                sci_docs.append((doc_weight * 1.4, doc))
            else:
                web_docs.append((doc_weight, doc))

            for label, fpat in hypothesis.factor_patterns:
                if fpat.search(text):
                    factor_counts[label] = factor_counts.get(label, 0) + 1

        if not web_docs and not sci_docs:
            continue

        # Bereken transparante totaalscore uit aantal unieke bronnen + relevantiegewicht
        evidence_score = round(
            len(sci_docs) * 3.0
            + len(web_docs) * 2.0
            + sum(min(w, 6.0) for w, _ in sci_docs) * 0.75
            + sum(min(w, 5.0) for w, _ in web_docs) * 0.55
            + math.log1p(total_term_hits) * 1.2,
            1,
        )

        # Selecteer top 3 bronnen (mix van wetenschappelijk en gezaghebbend web)
        all_matched = sorted(sci_docs + web_docs, key=lambda pair: pair[0], reverse=True)
        selected_sources: list[SourceReference] = []
        seen_domains: set[str] = set()

        # Eerst diverse domeinen kiezen zodat bronnenlijst gevarieerd is
        for _, doc in all_matched:
            if len(selected_sources) >= 3:
                break
            if doc.domain in seen_domains and len(all_matched) > 3:
                continue
            seen_domains.add(doc.domain)
            selected_sources.append(
                SourceReference(
                    title=doc.title,
                    url=doc.url,
                    source_type=doc.source_type,
                    domain=doc.domain,
                    year=doc.year,
                )
            )
        # Vul aan tot max 3 indien nog ruimte
        if len(selected_sources) < 3:
            seen_urls = {src.url for src in selected_sources}
            for _, doc in all_matched:
                if len(selected_sources) >= 3:
                    break
                if doc.url in seen_urls:
                    continue
                seen_urls.add(doc.url)
                selected_sources.append(
                    SourceReference(
                        title=doc.title,
                        url=doc.url,
                        source_type=doc.source_type,
                        domain=doc.domain,
                        year=doc.year,
                    )
                )

        # Sleutelfactoren gesorteerd op frequentie in de live bronnen
        sorted_factors = [
            label
            for label, _ in sorted(factor_counts.items(), key=lambda kv: kv[1], reverse=True)[:5]
        ]

        cause_obj = SuspectedCause(
            rank=1,  # wordt hieronder na sortering definitief toegekend
            name=hypothesis.name,
            category=hypothesis.category,
            evidence_strength=_classify_evidence_strength(
                evidence_score, len(sci_docs), len(web_docs)
            ),
            evidence_score=evidence_score,
            web_mentions=len(web_docs),
            scientific_mentions=len(sci_docs),
            summary=hypothesis.summary,
            mechanism=hypothesis.mechanism,
            key_factors=sorted_factors,
            evidence_excerpts=[],
            sources=selected_sources,
        )
        scored_results.append((cause_obj, all_matched, hypothesis))

    scored_results.sort(
        key=lambda item: (item[0].evidence_score, item[0].scientific_mentions, item[0].web_mentions),
        reverse=True,
    )

    global_used_excerpts: set[str] = set()
    top_causes: list[SuspectedCause] = []
    for idx, (cause, all_matched, hypothesis) in enumerate(scored_results[:top_n], start=1):
        cause.rank = idx
        excerpts: list[str] = []
        for _, doc in all_matched[:12]:
            if len(excerpts) >= 2:
                break
            excerpt = _extract_best_excerpt(doc, hypothesis.patterns, excluded=global_used_excerpts)
            if excerpt:
                global_used_excerpts.add(excerpt.lower())
                excerpts.append(f"{excerpt} [{doc.domain}]")

        # Fallback als alle zinnen al eerder gebruikt zijn
        if not excerpts:
            for _, doc in all_matched[:5]:
                excerpt = _extract_best_excerpt(doc, hypothesis.patterns)
                if excerpt:
                    excerpts.append(f"{excerpt} [{doc.domain}]")
                    break

        cause.evidence_excerpts = excerpts
        top_causes.append(cause)

    return top_causes
