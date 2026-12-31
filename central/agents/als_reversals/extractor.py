"""Extracts structured individual ALS reversal records and recovery approaches from HealingALS and web snippets."""

from __future__ import annotations

import html
import re
from collections import Counter

from bs4 import BeautifulSoup

from .models import (
    ReversalIndividual,
    ReversalsSummaryStats,
    SourceReference,
    UNKNOWN_APPROACH_LABEL,
)
from .tools import WebSearchHit

CATEGORY_MAP: dict[str, tuple[int, str]] = {
    "alsreversals-category-full-als-reversals": (1, "Full ALS Reversal"),
    "alsreversals-category-partial-reversals-long-term-survivors": (
        2,
        "Long-Term Survivor / Partial Reversal",
    ),
    "alsreversals-category-als-reversals-in-progress": (3, "ALS Reversal in Progress"),
    "alsreversals-category-recent-als-reversals": (4, "Recent ALS Reversal"),
}

APPROACH_THEME_KEYWORDS: dict[str, tuple[str, ...]] = {
    "Nutrition & Diet": (
        "diet",
        "nutrition",
        "organic",
        "vegan",
        "plant-based",
        "keto",
        "ketogenic",
        "gluten",
        "dairy",
        "raw food",
        "juic",
        "fasting",
        "food",
        "eating clean",
        "clean eating",
        "alkaline",
        "sugar",
        "paleo",
        "coconut oil",
        "terry wahls",
    ),
    "Detoxification": (
        "detox",
        "chelat",
        "heavy metal",
        "mercury",
        "toxin",
        "sauna",
        "cleanse",
        "coffee enema",
        "enema",
        "purif",
        "mold",
        "mycotoxin",
        "lead",
        "pesticide",
    ),
    "Supplements & Nutraceuticals": (
        "supplement",
        "vitamin",
        "curcumin",
        "theracurmin",
        "lunasin",
        "glutathione",
        "coq10",
        "magnesium",
        "omega",
        "b12",
        "methylcobalamin",
        "herb",
        "deanna protocol",
        "aakg",
        "cbd",
        "cannabis",
        "probiotic",
        "zinc",
        "nac",
        "amino acid",
        "niacin",
        "mineral",
        "antioxidant",
    ),
    "Mind-Body / Emotional / Spiritual": (
        "mindset",
        "positive mental",
        "pma",
        "prayer",
        "pray",
        "faith",
        "god",
        "spiritual",
        "meditat",
        "emotional",
        "trauma",
        "stress",
        "forgiveness",
        "introspection",
        "self-awareness",
        "lourdes",
        "miracle",
        "belief",
        "mental attitude",
        "visualization",
        "gratitude",
        "hypno",
        "mind-body",
        "joy",
        "love",
        "affirmation",
        "healing code",
        "falun dafa",
    ),
    "Dental / Amalgam Removal": (
        "amalgam",
        "dental",
        "mercury filling",
        "root canal",
        "cavitation",
        "dentist",
        "filling",
    ),
    "Infections / Lyme & Coinfections": (
        "lyme",
        "borrelia",
        "bartonella",
        "babesia",
        "infection",
        "antibiotic",
        "antiviral",
        "parasite",
        "candida",
        "fungal",
        "pathogen",
        "viral",
        "tick",
    ),
    "Lifestyle / Physical & Breathing Therapy": (
        "exercise",
        "physical therapy",
        "yoga",
        "breathing",
        "breathwork",
        "sleep",
        "stretching",
        "massage",
        "acupuncture",
        "chiropractic",
        "osteopath",
        "walking",
        "movement",
        "rehab",
    ),
    "Integrative / Off-Label / Medical": (
        "integrative",
        "functional medicine",
        "naturopath",
        "homeopath",
        "stem cell",
        "ozone",
        "ewot",
        "hyperbaric",
        "hbot",
        "iv ",
        "intravenous",
        "peptide",
        "off-label",
        "medication",
        "protocol",
        "holistic",
        "alternative",
        "energy healing",
        "reiki",
        "sound healing",
        "rife",
        "pemf",
    ),
}

APPROACH_SIGNAL_REGEX = re.compile(
    r"\b("
    r"heal|healed|healing|recover|recovery|revers|approach|protocol|treatment|therap|"
    r"diet|nutrition|detox|supplement|vitamin|amalgam|mercury|dental|lyme|infection|"
    r"mindset|spiritual|prayer|faith|meditat|emotional|trauma|stress|introspection|"
    r"holistic|integrative|functional|naturopath|homeopath|acupuncture|ozone|stem cell|"
    r"cannabis|cbd|curcumin|deanna|lourdes|miracle|exercise|breathing|lifestyle|"
    r"attribute|credit|combin|method|regimen|program|change|changes"
    r")\w*\b",
    flags=re.IGNORECASE,
)

NOISE_LINE_REGEX = re.compile(
    r"^("
    r"diagnosed\b.{0,70}$|"
    r"https?://\S+$|"
    r"\(\d+\).{0,60}youtube$|"
    r"part\s+\d+\b.{0,120}$|"
    r"als\s+reversal\s+#\d+.*$"
    r")",
    flags=re.IGNORECASE,
)


def _clean_text(raw: str) -> str:
    text = html.unescape(raw or "")
    text = re.sub(r"\s+", " ", text).strip()
    return text


def _html_to_paragraphs(raw_html: str) -> list[str]:
    if not raw_html:
        return []
    soup = BeautifulSoup(raw_html, "html.parser")
    for tag in soup(["script", "style", "iframe"]):
        tag.decompose()

    paragraphs: list[str] = []
    for block in soup.find_all(["p", "li", "h2", "h3", "h4", "div"]):
        # Skip container divs that wrap other block elements
        if block.name == "div" and block.find(["p", "li", "div"]):
            continue
        text = _clean_text(block.get_text(" ", strip=True))
        if text and text not in paragraphs:
            paragraphs.append(text)
    if not paragraphs:
        fallback = _clean_text(soup.get_text(" ", strip=True))
        if fallback:
            paragraphs.append(fallback)
    return paragraphs


def detect_approach_themes(text: str) -> list[str]:
    """Detect canonical recovery-approach themes strictly from verified text."""
    lowered = f" {text.lower()} "
    matched: list[str] = []
    for theme, keywords in APPROACH_THEME_KEYWORDS.items():
        if any(kw in lowered for kw in keywords):
            matched.append(theme)
    return matched


def _extract_diagnosis_info(meta_box: dict | list | None, paragraphs: list[str]) -> str:
    if isinstance(meta_box, dict):
        excerpt_html = meta_box.get("als_reversal_cf_excerpt") or ""
        if excerpt_html:
            cleaned = _clean_text(BeautifulSoup(str(excerpt_html), "html.parser").get_text(" ", strip=True))
            if cleaned:
                return cleaned

    for p in paragraphs[:3]:
        match = re.search(
            r"(Diagnosed(?:\s+(?:with\s+)?ALS)?(?:\s+in|\s+on)?\s+[^.!;\n]{3,60})",
            p,
            flags=re.IGNORECASE,
        )
        if match:
            cand = match.group(1).strip(" ,;-–:")
            # Keep concise diagnosis snippet
            cand = re.split(r"\s{2,}|\s+(?:Passed away|Mark’s|Mark's|ALS Reversal #|http)", cand)[0].strip()
            if 8 <= len(cand) <= 75:
                return cand
    return "Not specified"


def _extract_bedlack_case_number(full_text: str) -> str | None:
    match = re.search(r"ALS\s+Reversal\s*#(\d{1,3})\b", full_text, flags=re.IGNORECASE)
    if match:
        return f"ST.A.R. / ALS Reversal #{match.group(1)}"
    return None


def _split_sentences(text: str) -> list[str]:
    # Split on sentence boundaries while avoiding URL splits
    protected = re.sub(r"https?://\S+", "", text)
    raw_sentences = re.split(r"(?<=[.!?])\s+", protected)
    out: list[str] = []
    for s in raw_sentences:
        s = _clean_text(s)
        if len(s) >= 25 and not NOISE_LINE_REGEX.match(s):
            out.append(s)
    return out


def _summarize_approach_from_text(full_text: str) -> tuple[str, bool, list[str]]:
    """Extract a concise, strictly source-backed summary of the individual's recovery approach."""
    if not full_text or len(full_text) < 35:
        return UNKNOWN_APPROACH_LABEL, False, []

    sentences = _split_sentences(full_text)
    if not sentences:
        # Check short non-sentence descriptions (e.g., Lourdes miracle headline)
        cleaned = _clean_text(re.sub(r"Diagnosed\s+(?:with\s+)?ALS\s+\d{4}", "", full_text, flags=re.IGNORECASE))
        cleaned = _clean_text(re.sub(r"\(\d+\)\s*[A-Za-z]+\s+\d+,\s+\d{4}\s*[–-]\s*YouTube", "", cleaned, flags=re.IGNORECASE))
        themes = detect_approach_themes(cleaned)
        if len(cleaned) >= 25 and themes:
            return cleaned[:380], True, themes
        return UNKNOWN_APPROACH_LABEL, False, []

    # Prioritize sentences that explicitly discuss healing/recovery approaches
    scored: list[tuple[int, int, str]] = []
    for idx, sent in enumerate(sentences):
        hits = len(APPROACH_SIGNAL_REGEX.findall(sent))
        theme_hits = len(detect_approach_themes(sent))
        score = hits * 2 + theme_hits * 3
        scored.append((score, idx, sent))

    relevant = [item for item in scored if item[0] > 0]
    if not relevant:
        return UNKNOWN_APPROACH_LABEL, False, []

    # Take top 3 most informative sentences, preserving original narrative order
    top_selected = sorted(relevant, key=lambda x: (-x[0], x[1]))[:3]
    top_selected.sort(key=lambda x: x[1])
    summary = " ".join(s for _, _, s in top_selected)
    if len(summary) > 420:
        summary = summary[:417].rsplit(" ", 1)[0].rstrip(" ,;:") + "..."

    themes = detect_approach_themes(" ".join(s for _, _, s in relevant))
    return summary, True, themes


def parse_healingals_individual(raw_item: dict) -> ReversalIndividual:
    """Convert a single HealingALS WordPress CPT JSON object into a ReversalIndividual."""
    wp_id = str(raw_item.get("id", ""))
    slug = str(raw_item.get("slug") or wp_id)
    name = _clean_text((raw_item.get("title") or {}).get("rendered") or slug)
    link = str(raw_item.get("link") or f"https://healingals.org/alsreversals/{slug}/")

    class_list = raw_item.get("class_list") or []
    matched_cats: list[tuple[int, str]] = []
    for cls in class_list:
        if cls in CATEGORY_MAP:
            matched_cats.append(CATEGORY_MAP[cls])
    matched_cats.sort(key=lambda x: x[0])

    if matched_cats:
        primary_category = matched_cats[0][1]
        all_categories = [label for _, label in matched_cats]
    else:
        primary_category = "ALS Reversal (Uncategorized)"
        all_categories = [primary_category]

    content_html = (raw_item.get("content") or {}).get("rendered") or ""
    paragraphs = _html_to_paragraphs(content_html)
    full_text = "\n".join(paragraphs)

    diagnosis_info = _extract_diagnosis_info(raw_item.get("meta_box"), paragraphs)
    bedlack_case = _extract_bedlack_case_number(full_text)
    approach_summary, approach_known, themes = _summarize_approach_from_text(full_text)
    if approach_known and not themes:
        approach_summary = UNKNOWN_APPROACH_LABEL
        approach_known = False

    return ReversalIndividual(
        id=slug,
        name=name,
        category=primary_category,
        categories=all_categories,
        diagnosis_info=diagnosis_info,
        recovery_approach=approach_summary,
        approach_known=approach_known,
        approach_themes=themes,
        bedlack_case_number=bedlack_case,
        source_origin="HealingALS profile" if approach_known else "Not found",
        source_url=link,
        additional_sources=[],
    )


def parse_alswinners_individual(raw_item: dict) -> ReversalIndividual:
    """Convert a parsed alswinners.com entry into a ReversalIndividual."""
    name = _clean_text(str(raw_item.get("name") or ""))
    slug = "alswinners-" + re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")
    url = str(raw_item.get("url") or "https://www.alswinners.com/others-success.html")
    category = str(raw_item.get("category") or "ALS Winners — Documented Recovery")
    full_text = str(raw_item.get("text") or "").strip()
    paragraphs = [ln.strip() for ln in full_text.splitlines() if ln.strip()]

    diagnosis_info = _extract_diagnosis_info(None, paragraphs)
    if diagnosis_info == "Not specified" and full_text:
        m_alt = re.search(
            r"(Diagnos(?:ed|es)\s+(?:with\s+)?(?:ALS\s+)?(?:in|on|about)?\s*[^.!;\n]{3,50}|"
            r"(?:battling|survived|had)\s+ALS\s+(?:since|for)\s+[^.!;\n]{3,40}|"
            r"(?:FALS|familial ALS)\s+started\s+in\s+[^.!;\n]{3,35})",
            full_text,
            flags=re.IGNORECASE,
        )
        if m_alt:
            diagnosis_info = _clean_text(m_alt.group(1)).strip(" ,;-–:")

    bedlack_case = _extract_bedlack_case_number(full_text)
    approach_summary, approach_known, themes = _summarize_approach_from_text(full_text)
    if approach_known and not themes:
        approach_summary = UNKNOWN_APPROACH_LABEL
        approach_known = False

    return ReversalIndividual(
        id=slug,
        name=name,
        category=category,
        categories=[category],
        diagnosis_info=diagnosis_info,
        recovery_approach=approach_summary,
        approach_known=approach_known,
        approach_themes=themes,
        bedlack_case_number=bedlack_case,
        source_origin="ALS Winners" if approach_known else "Not found",
        source_url=url,
        additional_sources=[],
    )


_FIRST_NAME_EQUIVALENTS: dict[str, str] = {
    "steve": "steven",
    "stephen": "steven",
    "bill": "william",
    "bob": "robert",
    "jim": "james",
    "mike": "michael",
    "dave": "david",
}
_NAME_TITLE_STOPWORDS = frozenset({"dr", "mr", "mrs", "ms", "rev", "jr", "sr", "phd", "nd", "md"})


def _normalize_person_name_tokens(name: str) -> list[str]:
    cleaned = re.sub(r"\([^)]*\)", " ", name or "")
    raw_tokens = re.findall(r"[A-Za-z]+", cleaned.lower())
    tokens = [t for t in raw_tokens if t not in _NAME_TITLE_STOPWORDS]
    if tokens:
        tokens[0] = _FIRST_NAME_EQUIVALENTS.get(tokens[0], tokens[0])
    return tokens


def merge_alswinners_individuals(
    existing: list[ReversalIndividual],
    alswinners_items: list[ReversalIndividual],
) -> tuple[list[ReversalIndividual], int, int]:
    """Deduplicate and merge alswinners.com individuals into the HealingALS directory list.

    Returns `(merged_individuals, matched_existing_count, added_new_count)`.
    """
    merged = list(existing)
    existing_tokens: list[list[str]] = [_normalize_person_name_tokens(p.name) for p in merged]
    matched_count = 0
    added_count = 0

    for aw in alswinners_items:
        aw_toks = _normalize_person_name_tokens(aw.name)
        if not aw_toks:
            continue

        match_idx: int | None = None
        # 1. Exact token match or first+last match
        for idx, ex_toks in enumerate(existing_tokens):
            if not ex_toks:
                continue
            if aw_toks == ex_toks:
                match_idx = idx
                break
            if len(aw_toks) >= 2 and len(ex_toks) >= 2 and aw_toks[0] == ex_toks[0] and aw_toks[-1] == ex_toks[-1]:
                match_idx = idx
                break

        # 2. Single-token surname match (e.g. "Dr. Wang" -> unique "Zhiyuan Wang")
        if match_idx is None and len(aw_toks) == 1:
            surname_hits = [idx for idx, ex_toks in enumerate(existing_tokens) if ex_toks and ex_toks[-1] == aw_toks[0]]
            if len(surname_hits) == 1:
                match_idx = surname_hits[0]

        if match_idx is not None:
            matched_count += 1
            cur = merged[match_idx]
            aw_ref = SourceReference(
                title=f"ALS Winners — {aw.name}",
                url=aw.source_url,
                source_type="alswinners_directory",
                domain="alswinners.com",
            )
            new_additional = list(cur.additional_sources)
            if not any(s.url == aw_ref.url for s in new_additional):
                new_additional.append(aw_ref)

            updates: dict = {"additional_sources": new_additional}
            if cur.diagnosis_info == "Not specified" and aw.diagnosis_info != "Not specified":
                updates["diagnosis_info"] = aw.diagnosis_info
            if not cur.bedlack_case_number and aw.bedlack_case_number:
                updates["bedlack_case_number"] = aw.bedlack_case_number

            if not cur.approach_known and aw.approach_known:
                updates["recovery_approach"] = aw.recovery_approach
                updates["approach_known"] = True
                updates["approach_themes"] = list(aw.approach_themes)
                updates["source_origin"] = "ALS Winners"
            elif cur.approach_known and aw.approach_known:
                combined_themes = list(cur.approach_themes)
                for th in aw.approach_themes:
                    if th not in combined_themes:
                        combined_themes.append(th)
                updates["approach_themes"] = combined_themes
                updates["source_origin"] = "HealingALS + ALS Winners"

            merged[match_idx] = cur.model_copy(update=updates)
        else:
            added_count += 1
            merged.append(aw)
            existing_tokens.append(aw_toks)

    return merged, matched_count, added_count


def enrich_from_web_hits(
    individual: ReversalIndividual,
    hits: list[WebSearchHit],
) -> ReversalIndividual:
    """Try to extract a verifiable recovery approach from supplementary web search snippets."""
    if individual.approach_known or not hits:
        return individual

    name_tokens = [
        tok.lower()
        for tok in re.findall(r"[A-Za-z]{2,}", individual.name)
        if tok.lower() not in {"dr", "rev", "jr", "sr"}
    ]
    if not name_tokens:
        return individual

    matching_snippets: list[str] = []
    matching_sources: list[SourceReference] = []
    for hit in hits:
        combined = f"{hit.title} {hit.snippet}".lower()
        # Require person's last name (or full single name) AND "als" to avoid false positives
        if "als" not in combined:
            continue
        if name_tokens[-1] not in combined:
            continue
        if len(name_tokens) >= 2 and name_tokens[0] not in combined:
            continue

        if APPROACH_SIGNAL_REGEX.search(hit.snippet) or detect_approach_themes(hit.snippet):
            matching_snippets.append(_clean_text(hit.snippet))
            matching_sources.append(
                SourceReference(
                    title=hit.title,
                    url=hit.url,
                    source_type="web",
                    domain=hit.domain,
                )
            )

    if not matching_snippets:
        return individual

    combined_text = " ".join(matching_snippets)
    themes = detect_approach_themes(combined_text)
    if not themes:
        return individual

    summary = matching_snippets[0]
    if len(matching_snippets) > 1 and len(summary) < 180:
        summary = f"{summary} {matching_snippets[1]}"
    if len(summary) > 400:
        summary = summary[:397].rsplit(" ", 1)[0].rstrip(" ,;:") + "..."

    bedlack_case = individual.bedlack_case_number or _extract_bedlack_case_number(combined_text)

    return individual.model_copy(
        update={
            "recovery_approach": summary,
            "approach_known": True,
            "approach_themes": themes,
            "bedlack_case_number": bedlack_case,
            "source_origin": "Public web search",
            "additional_sources": matching_sources[:3],
        }
    )


def compute_summary_stats(individuals: list[ReversalIndividual]) -> ReversalsSummaryStats:
    """Compute aggregate counts by category, approach availability, and approach themes."""
    by_cat: Counter[str] = Counter()
    theme_counts: Counter[str] = Counter()
    known = 0
    unknown = 0
    bedlack_linked = 0

    for person in individuals:
        by_cat[person.category] += 1
        if person.approach_known:
            known += 1
            for theme in person.approach_themes:
                theme_counts[theme] += 1
        else:
            unknown += 1
        if person.bedlack_case_number:
            bedlack_linked += 1

    return ReversalsSummaryStats(
        total_individuals=len(individuals),
        by_category=dict(by_cat),
        approach_known_count=known,
        approach_unknown_count=unknown,
        bedlack_cross_referenced_count=bedlack_linked,
        theme_counts=dict(theme_counts.most_common()),
    )
