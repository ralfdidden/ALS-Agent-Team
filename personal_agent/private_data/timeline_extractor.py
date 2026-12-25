"""Zero-dependency local extractor for personal ALS timelines (ALSFRS-R, treatments, measurements) & contextual suggestions."""

from __future__ import annotations

import re
from dataclasses import asdict, dataclass, field
from typing import Any

DATE_RE = re.compile(
    r"\b("
    r"20[1-3]\d[-/.](?:0?[1-9]|1[0-2])[-/.](?:0?[1-9]|[12]\d|3[01])"
    r"|(?:0?[1-9]|[12]\d|3[01])[-/.](?:0?[1-9]|1[0-2])[-/.]20[1-3]\d"
    r")\b"
)

ALSFRS_RE = re.compile(
    r"(?:alsfrs[\s\-_]*r?|frs[\s\-_]*score)\s*[:=\-]?\s*(\d{1,2}(?:\.\d)?)\s*(?:/\s*48)?",
    flags=re.IGNORECASE,
)

TREATMENT_RE = re.compile(
    r"\b(riluzole|rilutek|edaravone|radicava|tofersen|qalsody|curcumin|theracurmin|lunasin|"
    r"glutathione|coq10|vitamin\s*d3?|vitamin\s*b12|methylcobalamin|hmb|astaxanthin|creatine|"
    r"tudca|sodium\s+phenylbutyrate|amx0035|relyvrio|omega[\s\-]?3|magnesium|nac|deanna\s+protocol|"
    r"niv|bipap|ozone|stem\s+cell|antibiotic|doxycycline)\b",
    flags=re.IGNORECASE,
)

MEASUREMENT_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    ("Lung function (FVC)", re.compile(r"\b(?:fvc|svc|vital\s+capacity)\s*[:=\-]?\s*(\d{2,3}(?:\.\d)?\s*%?)", re.IGNORECASE)),
    ("Body weight", re.compile(r"\b(?:weight|gewicht)\s*[:=\-]?\s*(\d{2,3}(?:[.,]\d)?\s*(?:kg|lbs?))", re.IGNORECASE)),
    ("Indoor humidity", re.compile(r"\b(?:humidity|luchtvochtigheid|rh)\s*[:=\-]?\s*(\d{2,3}(?:\.\d)?\s*%)", re.IGNORECASE)),
    ("CO2 / Indoor air", re.compile(r"\b(?:co2|pm2\.?5|voc)\s*[:=\-]?\s*(\d{1,5}(?:\.\d)?\s*(?:ppm|ug/m3|µg/m3)?)", re.IGNORECASE)),
    ("Temperature / Climate", re.compile(r"\b(?:temp(?:erature|eratuur)?)\s*[:=\-]?\s*(-?\d{1,2}(?:[.,]\d)?\s*°?[cf])", re.IGNORECASE)),
    ("Lab / Biomarker", re.compile(r"\b(?:nfl|neurofilament|vitamin\s*d|vit\s*d|b12|crp|ferritin|mercury|lead)\s*[:=\-]?\s*(\d{1,4}(?:[.,]\d+)?\s*[a-z/%µ]+)", re.IGNORECASE)),
]

CONTEXT_SIGNALS: dict[str, re.Pattern[str]] = {
    "climate_indoor": re.compile(r"\b(humidity|luchtvochtigheid|co2|pm2\.?5|mold|schimmel|damp|vocht|ventilation|ventilatie|indoor\s+air|temperatuur|climate|klimaat|mycotoxin)\b", re.IGNORECASE),
    "geographic_regional": re.compile(r"\b(pesticide|landbouw|agriculture|farm|cyanobacter|bmaa|lake|meer|well\s+water|putwater|industrial|mining|factory|postcode|zip\s*code|region|regio|rural|coastal|elevation|hoogte)\b", re.IGNORECASE),
    "medication_supplements": TREATMENT_RE,
    "nutrition_weight": re.compile(r"\b(weight|gewicht|calorie|kcal|diet|dieet|nutrition|voeding|ketogenic|keto|protein|eiwit|swallow|slikken|peg|feeding)\b", re.IGNORECASE),
    "sleep_breathing_stress": re.compile(r"\b(sleep|slaap|hrv|stress|breathing|ademhaling|fvc|svc|bipap|niv|oxygen|spo2|fatigue|vermoeidheid|meditation|mindfulness)\b", re.IGNORECASE),
    "labs_genetics_infections": re.compile(r"\b(sod1|c9orf72|tardbp|fus|igfbp7|genetic|genetisch|lyme|borrelia|bartonella|babesia|nfl|neurofilament|emg|heavy\s+metal|mercury|kwik|amalgam|amalgaam)\b", re.IGNORECASE),
}


@dataclass
class TimelineEvent:
    date: str
    track: str  # alsfrs | treatment | measurement
    label: str
    value: str
    numeric_value: float | None = None
    source_file: str = ""
    excerpt: str = ""

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class ContextualSuggestion:
    domain: str
    title: str
    detected_evidence: list[str]
    practical_pointer: str
    correlation_link: str
    caution: str
    sources: list[dict[str, str]] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def _normalize_date(raw: str) -> str:
    clean = raw.replace("/", "-").replace(".", "-")
    parts = clean.split("-")
    if len(parts) != 3:
        return raw
    if len(parts[0]) == 4:
        return f"{parts[0]}-{int(parts[1]):02d}-{int(parts[2]):02d}"
    return f"{parts[2]}-{int(parts[1]):02d}-{int(parts[0]):02d}"


def extract_timeline_and_suggestions(
    documents: list[tuple[str, str]],
    correlations_report: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Extract dated ALSFRS-R, treatment, and measurement events plus conditional practical suggestions."""
    events: list[TimelineEvent] = []
    seen_keys: set[tuple[str, str, str]] = set()
    detected_domains: dict[str, set[str]] = {}

    for filename, text in documents:
        if not text:
            continue
        for domain, pat in CONTEXT_SIGNALS.items():
            hits = {m.group(0).strip() for m in pat.finditer(text)}
            if hits:
                detected_domains.setdefault(domain, set()).update(list(hits)[:8])

        for raw_line in text.splitlines():
            line = raw_line.strip()
            if not line:
                continue
            date_m = DATE_RE.search(line)
            if not date_m:
                continue
            norm_date = _normalize_date(date_m.group(1))

            alsfrs_m = ALSFRS_RE.search(line)
            if alsfrs_m:
                val_f = float(alsfrs_m.group(1))
                if 0.0 <= val_f <= 48.0:
                    key = (norm_date, "alsfrs", f"{val_f:.1f}")
                    if key not in seen_keys:
                        seen_keys.add(key)
                        events.append(
                            TimelineEvent(
                                date=norm_date,
                                track="alsfrs",
                                label="ALSFRS-R Score",
                                value=f"{val_f:g} / 48",
                                numeric_value=val_f,
                                source_file=filename,
                                excerpt=line[:180],
                            )
                        )

            for tr_m in TREATMENT_RE.finditer(line):
                tr_name = tr_m.group(1).strip()
                key = (norm_date, "treatment", tr_name.lower())
                if key not in seen_keys:
                    seen_keys.add(key)
                    events.append(
                        TimelineEvent(
                            date=norm_date,
                            track="treatment",
                            label=tr_name,
                            value="Mentioned / Logged",
                            source_file=filename,
                            excerpt=line[:180],
                        )
                    )

            for m_label, m_pat in MEASUREMENT_PATTERNS:
                m_match = m_pat.search(line)
                if m_match:
                    val_str = m_match.group(1).strip()
                    key = (norm_date, "measurement", f"{m_label}:{val_str.lower()}")
                    if key not in seen_keys:
                        seen_keys.add(key)
                        events.append(
                            TimelineEvent(
                                date=norm_date,
                                track="measurement",
                                label=m_label,
                                value=val_str,
                                source_file=filename,
                                excerpt=line[:180],
                            )
                        )

    events.sort(key=lambda ev: (ev.date, ev.track))
    alsfrs_points = [ev.to_dict() for ev in events if ev.track == "alsfrs"]

    corr_items = (correlations_report or {}).get("top_correlations", [])

    def _find_corr_info(*keywords: str) -> tuple[str, list[dict[str, str]]]:
        for item in corr_items:
            hay = f"{item.get('id', '')} {item.get('cause_or_factor', '')}".lower()
            if any(k in hay for k in keywords):
                title = f"#{item.get('rank')} {item.get('cause_or_factor')} (score {item.get('plausibility_score')})"
                srcs = [
                    {"title": s.get("title", s.get("url", "")), "url": s.get("url", "")}
                    for s in item.get("sources", [])[:3]
                    if s.get("url")
                ]
                return title, srcs
        return "General correlation_analysis.json context", []

    suggestions: list[ContextualSuggestion] = []
    if "climate_indoor" in detected_domains:
        c_link, c_srcs = _find_corr_info("environmental", "detox")
        suggestions.append(
            ContextualSuggestion(
                domain="Climate & Indoor Environment",
                title="Check indoor climate patterns (humidity, mold, CO2, air quality) alongside symptoms",
                detected_evidence=sorted(detected_domains["climate_indoor"])[:6],
                practical_pointer=(
                    "Your files include indoor climate or air-quality measurements. Compare periods of elevated "
                    "humidity, mold/dampness, or high CO2 against sleep quality and symptom trends on your timeline."
                ),
                correlation_link=c_link,
                caution="Observational pattern only — improving ventilation and checking dampness is low-risk, but not a proven ALS therapy.",
                sources=c_srcs,
            )
        )
    if "geographic_regional" in detected_domains:
        c_link, c_srcs = _find_corr_info("environmental", "detox")
        suggestions.append(
            ContextualSuggestion(
                domain="Geographic & Regional Context",
                title="Explore regional & environmental exposure factors (water, agriculture, industrial proximity)",
                detected_evidence=sorted(detected_domains["geographic_regional"])[:6],
                practical_pointer=(
                    "Geographic or environmental terms appeared in your files. Research studies (including StARLiTE) "
                    "investigate whether regional exposures (pesticides, well water, cyanobacterial lakes, heavy metals) correlate with ALS."
                ),
                correlation_link=c_link,
                caution="Geographic proximity is a research risk factor, not proof of an individual cause.",
                sources=c_srcs,
            )
        )
    if "medication_supplements" in detected_domains:
        c_link, c_srcs = _find_corr_info("curcumin", "theracurmin", "nutrition")
        found_meds = sorted(detected_domains["medication_supplements"])[:8]
        has_lunasin = any("lunasin" in m.lower() for m in found_meds)
        caution = (
            "Note: Lunasin was detected in your files — Dr. Bedlack's prospective R.O.A.R. trial (NCT02709330) showed no clinical benefit in ALS. "
            if has_lunasin
            else ""
        ) + "Never start, stop, or combine medications or supplements without checking interactions and safety."
        suggestions.append(
            ContextualSuggestion(
                domain="Medication & Supplements",
                title="Cross-check logged medications & supplements against ST.A.R. / R.O.A.R. clinical evidence",
                detected_evidence=found_meds,
                practical_pointer=(
                    "Compare start/stop dates of your logged medications and supplements on the timeline against "
                    "your ALSFRS-R trend, and distinguish active pilot research (e.g., Theracurmin, HMB) from clinically refuted items."
                ),
                correlation_link=c_link,
                caution=caution,
                sources=c_srcs,
            )
        )
    if "nutrition_weight" in detected_domains:
        c_link, c_srcs = _find_corr_info("nutrition", "oxidative")
        suggestions.append(
            ContextualSuggestion(
                domain="Nutrition & Weight",
                title="Track weight stability and nutrient-dense, anti-inflammatory nutrition",
                detected_evidence=sorted(detected_domains["nutrition_weight"])[:6],
                practical_pointer=(
                    "Nutrition or weight data was found in your files. Maintaining stable weight and adequate calories "
                    "is widely emphasized alongside nutrient-dense eating."
                ),
                correlation_link=c_link,
                caution="Avoid overly restrictive diets if unintended weight loss occurs.",
                sources=c_srcs,
            )
        )
    if "sleep_breathing_stress" in detected_domains:
        c_link, c_srcs = _find_corr_info("mindbody", "mind-body")
        suggestions.append(
            ContextualSuggestion(
                domain="Sleep, Breathing & Stress",
                title="Monitor breathing (FVC), sleep quality, and daily stress load on your timeline",
                detected_evidence=sorted(detected_domains["sleep_breathing_stress"])[:6],
                practical_pointer=(
                    "Sleep, stress, or breathing metrics appeared in your files. Emotional well-being, restorative sleep, "
                    "and breathing support are the most frequently cited themes in HealingALS stories."
                ),
                correlation_link=c_link,
                caution="Helpful for quality of life; not clinically proven to reverse ALS on its own.",
                sources=c_srcs,
            )
        )
    if "labs_genetics_infections" in detected_domains:
        c_link, c_srcs = _find_corr_info("genetics", "igfbp7", "infections")
        suggestions.append(
            ContextualSuggestion(
                domain="Labs, Genetics & Look-Alike Conditions",
                title="Review genetic markers, lab trends, or infection tests against active trials",
                detected_evidence=sorted(detected_domains["labs_genetics_infections"])[:6],
                practical_pointer=(
                    "Genetic, biomarker, or infection terms appeared in your files. These connect directly to the "
                    "highest-ranked scientific correlations (genetic modifiers like IGFBP7/HMB and treatable ALS mimickers)."
                ),
                correlation_link=c_link,
                caution="Lab and genetic findings require qualified clinical interpretation.",
                sources=c_srcs,
            )
        )

    return {
        "has_timeline_data": len(events) > 0,
        "alsfrs_points": alsfrs_points,
        "events": [ev.to_dict() for ev in events],
        "counts": {
            "alsfrs": len(alsfrs_points),
            "treatments": sum(1 for ev in events if ev.track == "treatment"),
            "measurements": sum(1 for ev in events if ev.track == "measurement"),
        },
        "contextual_suggestions": [s.to_dict() for s in suggestions],
    }
