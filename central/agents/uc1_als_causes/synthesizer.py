"""Evidence-driven analysis and ranking of suspected causes of ALS based on live sources."""

from __future__ import annotations

import math
import re
from dataclasses import dataclass

from .models import SearchDocument, SourceReference, SuspectedCause
from .tools import is_authoritative_domain


@dataclass(frozen=True)
class CauseHypothesis:
    """Definition of a scientific hypothesis to evaluate against live sources."""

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
        name="Genetic Mutations and Hereditary Predisposition",
        category="Genetic",
        summary=(
            "Alterations in specific genes play a direct role in familial ALS (approximately 5-10% of "
            "cases) and likely also increase susceptibility in sporadic ALS through complex "
            "gene-environment interactions."
        ),
        mechanism=(
            "Mutations in genes such as C9orf72, SOD1, TARDBP, and FUS disrupt key cellular processes "
            "including protein folding, RNA processing, and motor neuron survival."
        ),
        patterns=(
            _compile(r"\b(?:c9orf72|sod1|tardbp|fus|tbk1|nek1|optn)\b"),
            _compile(r"\b(?:genetic|gene|genes|hereditary|familial|mutation|mutations)\b"),
        ),
        factor_patterns=(
            ("C9orf72 gene", _compile(r"\bc9orf72\b")),
            ("SOD1 gene", _compile(r"\bsod1\b")),
            ("TARDBP gene", _compile(r"\btardbp\b")),
            ("FUS gene", _compile(r"\bfus\b")),
            ("TBK1 / NEK1 / OPTN", _compile(r"\b(?:tbk1|nek1|optn)\b")),
            ("Familial inheritance", _compile(r"\b(?:familial|hereditary)\b")),
        ),
    ),
    CauseHypothesis(
        id="protein_aggregation",
        name="Protein Aggregation and Impaired Protein Clearance (e.g., TDP-43)",
        category="Cellular / Molecular",
        summary=(
            "Accumulation of misfolded proteins inside motor neurons—especially TDP-43, which is found "
            "in nearly all ALS patients—is considered a central disease mechanism."
        ),
        mechanism=(
            "Misfolded proteins clump together in the cytoplasm and overwhelm cellular clearance "
            "systems (autophagy and the proteasome), ultimately leading to motor neuron death."
        ),
        patterns=(
            _compile(r"\btdp-?43\b"),
            _compile(r"\b(?:protein\s+aggregat\w*|misfolded\s+protein\w*|protein\s+misfolding)\b"),
            _compile(r"\b(?:proteostasis|autophagy|ubiquitin|proteasome|inclusion\s+bodies)\b"),
        ),
        factor_patterns=(
            ("TDP-43 aggregation", _compile(r"\btdp-?43\b")),
            ("Misfolded proteins", _compile(r"\b(?:misfold\w*|protein\s+aggregat\w*)\b")),
            ("Autophagy impairment", _compile(r"\bautophag\w*\b")),
            ("Ubiquitin-proteasome system", _compile(r"\b(?:ubiquitin|proteasom\w*)\b")),
            ("Proteostasis failure", _compile(r"\bproteostasis\b")),
        ),
    ),
    CauseHypothesis(
        id="glutamate_excitotoxicity",
        name="Glutamate Excitotoxicity (Neuronal Overstimulation)",
        category="Neurochemical",
        summary=(
            "An excess of the neurotransmitter glutamate around motor neurons causes prolonged "
            "overstimulation and cellular injury; this pathway is also the target of the drug riluzole."
        ),
        mechanism=(
            "Reduced glutamate reuptake (including via the astrocytic EAAT2 transporter) triggers "
            "excessive calcium influx into motor neurons and ultimately cell death."
        ),
        patterns=(
            _compile(r"\bglutamat\w*\b"),
            _compile(r"\bexcitotox\w*\b"),
            _compile(r"\b(?:eaat2|glt-?1)\b"),
        ),
        factor_patterns=(
            ("Excess glutamate", _compile(r"\bglutamat\w*\b")),
            ("Excitotoxicity", _compile(r"\bexcitotox\w*\b")),
            ("EAAT2 / GLT-1 transporter", _compile(r"\b(?:eaat2|glt-?1)\b")),
            ("Calcium dysregulation", _compile(r"\bcalcium\b")),
            ("Riluzole mechanism", _compile(r"\briluzol\w*\b")),
        ),
    ),
    CauseHypothesis(
        id="oxidative_mitochondrial",
        name="Oxidative Stress and Mitochondrial Dysfunction",
        category="Metabolic / Cellular",
        summary=(
            "Damaged mitochondria (the cell's energy producers) and an excess of free radicals "
            "injure the DNA, proteins, and membranes of motor neurons."
        ),
        mechanism=(
            "Motor neurons have exceptionally high energy demands; defects in mitochondria and "
            "free-radical detoxification (such as via SOD1) cause energy depletion and oxidative injury."
        ),
        patterns=(
            _compile(r"\boxidative\s+stress\b"),
            _compile(r"\bmitochondri\w*\b"),
            _compile(r"\b(?:free\s+radical\w*|reactive\s+oxygen\s+species|\bros\b)\b"),
        ),
        factor_patterns=(
            ("Oxidative stress", _compile(r"\boxidative\s+stress\b")),
            ("Mitochondrial dysfunction", _compile(r"\bmitochondri\w*\b")),
            ("Free radicals / ROS", _compile(r"\b(?:free\s+radical\w*|reactive\s+oxygen\s+species)\b")),
            ("Energy metabolism", _compile(r"\b(?:energy\s+metabolism|atp)\b")),
        ),
    ),
    CauseHypothesis(
        id="environmental_toxins",
        name="Environmental Factors and Toxic Exposures",
        category="Environmental",
        summary=(
            "Prolonged exposure to harmful environmental or occupational agents—such as pesticides, "
            "heavy metals, solvents, smoking, or cyanotoxins (BMAA)—is strongly suspected as a "
            "trigger in genetically susceptible individuals."
        ),
        mechanism=(
            "Neurotoxins and lifestyle exposures can directly injure neurons, amplify oxidative "
            "stress, and promote protein aggregation or neuroinflammation."
        ),
        patterns=(
            _compile(r"\b(?:environmental\s+factor\w*|environmental\s+exposure\w*|environmental\s+toxin\w*)\b"),
            _compile(r"\b(?:pesticid\w*|herbicid\w*|heavy\s+metal\w*|lead\s+exposure|mercury|solvents?)\b"),
            _compile(r"\b(?:bmaa|cyanobacteria|smoking|cigarette\w*|military\s+service|veterans?)\b"),
        ),
        factor_patterns=(
            ("Pesticides / herbicides", _compile(r"\b(?:pesticid\w*|herbicid\w*)\b")),
            ("Heavy metals (e.g., lead/mercury)", _compile(r"\b(?:heavy\s+metal\w*|\blead\b|mercury)\b")),
            ("Smoking", _compile(r"\b(?:smoking|cigarette\w*)\b")),
            ("BMAA / cyanobacterial toxin", _compile(r"\b(?:bmaa|cyanobacteri\w*)\b")),
            ("Solvents / chemicals", _compile(r"\b(?:solvents?|chemical\w*|toxins?)\b")),
            ("Military service exposure", _compile(r"\b(?:military|veterans?)\b")),
        ),
    ),
    CauseHypothesis(
        id="neuroinflammation",
        name="Neuroinflammation and Immune System Dysregulation",
        category="Immunological",
        summary=(
            "Chronic inflammatory responses in the brain and spinal cord, driven by dysregulated "
            "support cells (microglia and astrocytes), accelerate motor neuron degeneration."
        ),
        mechanism=(
            "Overactive microglia and astrocytes release pro-inflammatory cytokines and lose their "
            "neuroprotective support functions, creating a toxic microenvironment for motor neurons."
        ),
        patterns=(
            _compile(r"\bneuroinflammat\w*\b"),
            _compile(r"\b(?:microglia\w*|astrocyt\w*)\b"),
            _compile(r"\b(?:immune\s+system|immune\s+response|autoimmun\w*|cytokin\w*)\b"),
        ),
        factor_patterns=(
            ("Neuroinflammation", _compile(r"\bneuroinflammat\w*\b")),
            ("Microglial activation", _compile(r"\bmicroglia\w*\b")),
            ("Astrocyte dysfunction", _compile(r"\bastrocyt\w*\b")),
            ("Immune / autoimmune response", _compile(r"\b(?:immune\s+system|immune\s+response|autoimmun\w*)\b")),
            ("Inflammatory cytokines", _compile(r"\bcytokin\w*\b")),
        ),
    ),
    CauseHypothesis(
        id="rna_metabolism",
        name="Disrupted RNA Metabolism and Nucleocytoplasmic Transport",
        category="Molecular / Genetic",
        summary=(
            "Defects in RNA processing, splicing, and transport inside neurons form a critical link "
            "between ALS-associated genes and motor neuron death."
        ),
        mechanism=(
            "RNA-binding proteins such as TDP-43 and FUS mislocalize from the nucleus and form "
            "abnormal stress granules, causing widespread errors in reading essential survival genes."
        ),
        patterns=(
            _compile(r"\brna\s+(?:metabolism|processing|splicing|dysregulation|binding)\b"),
            _compile(r"\b(?:stress\s+granules?|nucleocytoplasmic\s+transport)\b"),
        ),
        factor_patterns=(
            ("RNA metabolism & splicing", _compile(r"\brna\s+(?:metabolism|processing|splicing)\b")),
            ("RNA-binding proteins", _compile(r"\brna[- ]binding\b")),
            ("Stress granules", _compile(r"\bstress\s+granules?\b")),
            ("Nucleocytoplasmic transport", _compile(r"\bnucleocytoplasmic\b")),
        ),
    ),
    CauseHypothesis(
        id="axonal_transport",
        name="Impaired Axonal Transport and Cytoskeletal Defects",
        category="Cellular / Structural",
        summary=(
            "Motor neurons have extraordinarily long projections (axons); blockages in their internal "
            "transport machinery starve nerve terminals of vital organelles and building blocks."
        ),
        mechanism=(
            "Abnormalities in microtubules, neurofilaments, and motor proteins disrupt bidirectional "
            "transport of mitochondria and proteins along the axon toward the neuromuscular junction."
        ),
        patterns=(
            _compile(r"\baxonal\s+transport\b"),
            _compile(r"\b(?:cytoskelet\w*|neurofilament\w*|microtubul\w*|dynactin)\b"),
        ),
        factor_patterns=(
            ("Axonal transport", _compile(r"\baxonal\s+transport\b")),
            ("Neurofilaments", _compile(r"\bneurofilament\w*\b")),
            ("Cytoskeleton / microtubules", _compile(r"\b(?:cytoskelet\w*|microtubul\w*)\b")),
        ),
    ),
    CauseHypothesis(
        id="trauma_exertion",
        name="Repeated Head Trauma and Strenuous Physical Exertion",
        category="Lifestyle / Trauma",
        summary=(
            "Epidemiological studies suggest a potentially elevated risk associated with repeated "
            "concussions, head injury, or intense physical exertion, though causality remains under study."
        ),
        mechanism=(
            "Repetitive neurotrauma may trigger chronic micro-inflammation, protein accumulation "
            "(including TDP-43), and oxidative stress along motor pathways."
        ),
        patterns=(
            _compile(r"\b(?:head\s+trauma|head\s+injur\w*|traumatic\s+brain\s+injur\w*|concussion\w*)\b"),
            _compile(r"\b(?:physical\s+exertion|strenuous\s+exercise|athletes?|football\s+players?)\b"),
        ),
        factor_patterns=(
            ("Head trauma / concussions", _compile(r"\b(?:head\s+trauma|head\s+injur\w*|concussion\w*|traumatic\s+brain)\b")),
            ("Strenuous physical exertion", _compile(r"\b(?:physical\s+exertion|strenuous\s+exercise|athletes?)\b")),
        ),
    ),
    CauseHypothesis(
        id="viral_retroviral",
        name="Viral Infections and Endogenous Retroviruses (e.g., HERV-K)",
        category="Infectious / Viral",
        summary=(
            "A smaller but active line of research investigates whether reactivation of ancient viral "
            "sequences in human DNA (such as HERV-K) or persistent viral infections contribute to motor neuron loss."
        ),
        mechanism=(
            "Reactivation of endogenous retroviral proteins in neurons can exert direct neurotoxicity "
            "and provoke immune responses within the central nervous system."
        ),
        patterns=(
            _compile(r"\b(?:herv-?k|retrovirus\w*|enterovirus\w*)\b"),
            _compile(r"\b(?:viral\s+infection\w*|virus\w*\s+cause)\b"),
        ),
        factor_patterns=(
            ("HERV-K retrovirus", _compile(r"\bherv-?k\b")),
            ("Retroviruses / enteroviruses", _compile(r"\b(?:retrovirus\w*|enterovirus\w*)\b")),
        ),
    ),
)

SENTENCE_SPLIT_RE = re.compile(r"(?<=[.!?])\s+(?=[A-Z0-9])")


def _clean_excerpt(text: str) -> str:
    """Normalize spacing around punctuation for readable excerpts."""
    cleaned = re.sub(r"\s+([,.;:!?])", r"\1", text)
    cleaned = re.sub(r"\(\s+", "(", cleaned)
    cleaned = re.sub(r"\s+\)", ")", cleaned)
    return cleaned.strip(" -•\t\n")


def _extract_best_excerpt(
    doc: SearchDocument,
    patterns: tuple[re.Pattern[str], ...],
    excluded: set[str] | None = None,
) -> str | None:
    """Extract an informative, clean supporting sentence from a live document."""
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

    # Fallback: use the snippet if it matches directly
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
    """Determine qualitative evidence strength based on collected sources."""
    if score >= 28.0 and (scientific_mentions >= 4 or web_mentions >= 5):
        return "Strongly supported"
    if score >= 14.0 and (scientific_mentions >= 2 or (scientific_mentions + web_mentions) >= 3):
        return "Moderate to strong"
    return "Under investigation / exploratory"


def synthesize_top_causes(
    documents: list[SearchDocument],
    top_n: int = 5,
) -> list[SuspectedCause]:
    """Analyze the live-collected corpus and rank the top-N most suspected causes."""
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

        # Compute transparent composite score from unique sources and relevance weights
        evidence_score = round(
            len(sci_docs) * 3.0
            + len(web_docs) * 2.0
            + sum(min(w, 6.0) for w, _ in sci_docs) * 0.75
            + sum(min(w, 5.0) for w, _ in web_docs) * 0.55
            + math.log1p(total_term_hits) * 1.2,
            1,
        )

        # Select top 3 sources (mix of scientific literature and authoritative web sources)
        all_matched = sorted(sci_docs + web_docs, key=lambda pair: pair[0], reverse=True)
        selected_sources: list[SourceReference] = []
        seen_domains: set[str] = set()

        # Prefer diverse domains first so the source list is varied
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
        # Fill up to 3 sources if space remains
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

        # Key factors sorted by frequency across live sources
        sorted_factors = [
            label
            for label, _ in sorted(factor_counts.items(), key=lambda kv: kv[1], reverse=True)[:5]
        ]

        cause_obj = SuspectedCause(
            rank=1,  # assigned definitively after sorting below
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

        # Fallback if all candidate sentences were already used
        if not excerpts:
            for _, doc in all_matched[:5]:
                excerpt = _extract_best_excerpt(doc, hypothesis.patterns)
                if excerpt:
                    excerpts.append(f"{excerpt} [{doc.domain}]")
                    break

        cause.evidence_excerpts = excerpts
        top_causes.append(cause)

    return top_causes
