"""Zero-dependency local extractor for personal ALS timelines (ALSFRS-R, treatments, measurements) & contextual suggestions."""

from __future__ import annotations

import re
from dataclasses import asdict, dataclass, field
from typing import Any

DATE_RE = re.compile(
    r"\b("
    r"20[1-3]\d[-/.](?:0?[1-9]|1[0-2])[-/.](?:0?[1-9]|[12]\d|3[01])"
    r"|(?:0?[1-9]|[12]\d|3[01])[-/.](?:0?[1-9]|1[0-2])[-/.](?:20[1-3]\d|[1-3]\d)"
    r")\b"
)

MONTH_MAP: dict[str, int] = {
    "jan": 1, "januari": 1, "january": 1,
    "feb": 2, "februari": 2, "february": 2,
    "mrt": 3, "maa": 3, "maart": 3, "mar": 3, "march": 3,
    "apr": 4, "april": 4,
    "mei": 5, "may": 5,
    "jun": 6, "juni": 6, "june": 6,
    "jul": 7, "juli": 7, "july": 7,
    "aug": 8, "augustus": 8, "august": 8,
    "sep": 9, "sept": 9, "september": 9,
    "okt": 10, "oct": 10, "oktober": 10, "october": 10,
    "nov": 11, "november": 11,
    "dec": 12, "december": 12,
}

MONTH_NAME_DATE_RE = re.compile(
    r"\b(?:(?P<day>[0-3]?\d)[\s\-/.]+)?"
    r"(?P<month>januari|january|jan|februari|february|feb|maart|march|mrt|maa|mar|april|apr|mei|may|"
    r"juni|june|jun|juli|july|jul|augustus|august|aug|september|sept|sep|oktober|october|okt|oct|"
    r"november|nov|december|dec)\.?"
    r"[\s\-/.]+(?P<year>20[1-3]\d)\b",
    flags=re.IGNORECASE,
)

ALSFRS_RE = re.compile(
    r"(?:alsfrs[\s\-_]*r?|frs[\s\-_]*score)\s*[:=\-]?\s*(\d{1,2}(?:[.,]\d)?)\s*(?:/\s*48)?",
    flags=re.IGNORECASE,
)

ALSFRS_FILE_OR_TEXT_RE = re.compile(r"(?:alsfrs|frs[\s\-_]*r?\b|als[\s\-_]*verloop)", flags=re.IGNORECASE)
ALSFRS_COL_STRONG_RE = re.compile(r"(?:alsfrs|frs[\s\-_]*r?|frs[\s\-_]*score)", flags=re.IGNORECASE)
ALSFRS_COL_TOTAL_RE = re.compile(r"\b(?:totaal|total|eindscore|totaalscore|score|som|sum|punten)\b", flags=re.IGNORECASE)
DATE_COL_RE = re.compile(r"\b(?:datum|date|dag|meetdatum|maand|month|tijdstip)\b", flags=re.IGNORECASE)
START_DATE_COL_RE = re.compile(
    r"\b(?:from|start|since|van|vanaf|begin(?:datum)?|datum|date|jaar|year|periode|period|when|wanneer)\b",
    flags=re.IGNORECASE,
)
END_DATE_COL_RE = re.compile(r"\b(?:to|until|end(?:datum)?|tot|eind(?:datum)?)\b", flags=re.IGNORECASE)
COMMENT_COL_RE = re.compile(
    r"\b(?:comment(?:s)?|note(?:s)?|notitie(?:s)?|opmerking(?:en)?|toelichting|detail(?:s)?|"
    r"description|beschrijving|omschrijving|remark(?:s)?|bijzonderheden)\b",
    flags=re.IGNORECASE,
)
LABEL_COL_RE = re.compile(
    r"\b(?:event|factor|item|onderwerp|gebeurtenis|exposome|exposure|blootstelling|medicatie|"
    r"medication|treatment|behandeling|symptoom|symptom(?:s)?|milestone|categorie|category|naam|name)\b",
    flags=re.IGNORECASE,
)
YEAR_ONLY_RE = re.compile(r"^\s*((?:19[2-9]\d|20[0-3]\d))\s*$")
ISO_YEAR_MONTH_RE = re.compile(r"^\s*((?:19[2-9]\d|20[0-3]\d))[-/.](0?[1-9]|1[0-2])\s*$")
ONGOING_END_RE = re.compile(r"^\s*(?:now|heden|nu|present|ongoing|current|lopend|actueel)\s*$", flags=re.IGNORECASE)
NUMERIC_SCORE_RE = re.compile(r"^\s*(\d{1,2}(?:[.,]\d{1,2})?)\s*(?:/\s*48)?\s*$")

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
    track: str  # alsfrs | event | treatment | measurement
    label: str
    value: str
    numeric_value: float | None = None
    source_file: str = ""
    excerpt: str = ""
    display_date: str = ""
    end_date: str = ""  # Optional ISO end date (YYYY-MM-DD) or "ongoing" for period events

    def to_dict(self) -> dict[str, Any]:
        d = asdict(self)
        if not d["display_date"]:
            d["display_date"] = self.date
        return d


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
    year = int(parts[2])
    if year < 100:
        year += 2000
    return f"{year:04d}-{int(parts[1]):02d}-{int(parts[0]):02d}"


def _extract_date_from_text(text: str) -> str | None:
    m = DATE_RE.search(text)
    if m:
        return _normalize_date(m.group(1))
    mm = MONTH_NAME_DATE_RE.search(text)
    if mm:
        month = MONTH_MAP.get(mm.group("month").lower())
        if month:
            year = int(mm.group("year"))
            day = int(mm.group("day")) if mm.group("day") else 1
            if 1 <= day <= 31:
                return f"{year:04d}-{month:02d}-{day:02d}"
    return None


def _split_table_row(line: str) -> list[str]:
    if "\t" in line:
        return [c.strip() for c in line.split("\t")]
    if ";" in line:
        return [c.strip() for c in line.split(";")]
    if "," in line:
        return [c.strip() for c in line.split(",")]
    return [line.strip()]


def _parse_score_cell(cell: str) -> float | None:
    m = NUMERIC_SCORE_RE.match(cell)
    if not m:
        return None
    val = float(m.group(1).replace(",", "."))
    if 0.0 <= val <= 48.0:
        return round(val, 2)
    return None


def _extract_tabular_alsfrs_events(
    filename: str,
    text: str,
    seen_keys: set[tuple[str, str, str]],
) -> list[TimelineEvent]:
    """Extract ALSFRS-R points from structured spreadsheet/CSV tables (vertical or horizontal)."""
    lines = [ln for ln in text.splitlines() if ln.strip()]
    if len(lines) < 2:
        return []

    is_alsfrs_doc = bool(ALSFRS_FILE_OR_TEXT_RE.search(filename) or ALSFRS_FILE_OR_TEXT_RE.search(text[:4000]))
    rows = [_split_table_row(ln) for ln in lines]
    found: list[TimelineEvent] = []

    def _add_point(norm_date: str, val_f: float, excerpt: str) -> None:
        key = (norm_date, "alsfrs", f"{val_f:.1f}")
        if key in seen_keys:
            return
        seen_keys.add(key)
        found.append(
            TimelineEvent(
                date=norm_date,
                track="alsfrs",
                label="ALSFRS-R Score",
                value=f"{val_f:g} / 48",
                numeric_value=val_f,
                source_file=filename,
                excerpt=excerpt[:180],
            )
        )

    # Pass 1: Horizontal/transposed table (a row with >= 2 date columns, and a score/total row below)
    date_header_cols: dict[int, str] = {}
    for row in rows:
        row_dates: dict[int, str] = {}
        for idx, cell in enumerate(row):
            d = _extract_date_from_text(cell)
            if d:
                row_dates[idx] = d
        if len(row_dates) >= 2:
            date_header_cols = row_dates
            continue
        if date_header_cols:
            first_date_col = min(date_header_cols)
            label_text = " ".join(c for c in row[: max(1, first_date_col)] if c).strip()
            is_score_row = bool(ALSFRS_COL_STRONG_RE.search(label_text)) or (
                is_alsfrs_doc and bool(ALSFRS_COL_TOTAL_RE.search(label_text))
            )
            if is_score_row:
                for col_idx, norm_date in date_header_cols.items():
                    if col_idx < len(row):
                        val_f = _parse_score_cell(row[col_idx])
                        if val_f is not None:
                            _add_point(norm_date, val_f, f"{label_text}: {val_f:g} ({norm_date})")

    # Pass 2: Vertical table (header row with Date + ALSFRS/Total/Score columns, or ALSFRS-named file)
    date_col: int | None = None
    score_col: int | None = None
    header_row_idx: int | None = None

    for r_idx, row in enumerate(rows[:25]):
        if len(row) < 2:
            continue
        cand_date_col: int | None = None
        cand_strong_score_col: int | None = None
        cand_total_score_col: int | None = None
        for c_idx, cell in enumerate(row):
            if not cell:
                continue
            if cand_date_col is None and DATE_COL_RE.search(cell):
                cand_date_col = c_idx
            if ALSFRS_COL_STRONG_RE.search(cell):
                cand_strong_score_col = c_idx
            elif is_alsfrs_doc and ALSFRS_COL_TOTAL_RE.search(cell):
                cand_total_score_col = c_idx
        chosen_score = cand_strong_score_col if cand_strong_score_col is not None else cand_total_score_col
        if chosen_score is not None:
            date_col = cand_date_col
            score_col = chosen_score
            header_row_idx = r_idx
            break

    start_idx = (header_row_idx + 1) if header_row_idx is not None else 0
    if score_col is not None or is_alsfrs_doc:
        for row in rows[start_idx:]:
            if len(row) < 2:
                continue
            # Find date cell
            used_date_col: int | None = None
            norm_date: str | None = None
            if date_col is not None and date_col < len(row):
                norm_date = _extract_date_from_text(row[date_col])
                if norm_date:
                    used_date_col = date_col
            if norm_date is None:
                for c_idx, cell in enumerate(row):
                    if c_idx == score_col:
                        continue
                    d = _extract_date_from_text(cell)
                    if d:
                        norm_date = d
                        used_date_col = c_idx
                        break
            if not norm_date:
                continue

            # Find score cell
            val_f: float | None = None
            if score_col is not None and score_col < len(row):
                val_f = _parse_score_cell(row[score_col])
            elif is_alsfrs_doc:
                # Fallback for headerless 2+ column ALSFRS sheets: take the rightmost valid 0..48 numeric cell
                for c_idx in range(len(row) - 1, -1, -1):
                    if c_idx == used_date_col:
                        continue
                    cand = _parse_score_cell(row[c_idx])
                    if cand is not None:
                        val_f = cand
                        break

            if val_f is not None:
                _add_point(norm_date, val_f, " | ".join(c for c in row if c))

    return found


def _parse_flexible_date(cell: str) -> tuple[str, str] | None:
    """Parse a full date, month+year, or standalone 4-digit year into (sort_iso_date, display_label)."""
    cleaned = cell.strip()
    if not cleaned:
        return None
    m = DATE_RE.search(cleaned)
    if m:
        iso = _normalize_date(m.group(1))
        return iso, iso
    mm = MONTH_NAME_DATE_RE.search(cleaned)
    if mm:
        month = MONTH_MAP.get(mm.group("month").lower())
        if month:
            year = int(mm.group("year"))
            if mm.group("day"):
                day = int(mm.group("day"))
                if 1 <= day <= 31:
                    iso = f"{year:04d}-{month:02d}-{day:02d}"
                    return iso, iso
            else:
                return f"{year:04d}-{month:02d}-01", f"{year:04d}-{month:02d}"
    ym = ISO_YEAR_MONTH_RE.match(cleaned)
    if ym:
        year, month = int(ym.group(1)), int(ym.group(2))
        return f"{year:04d}-{month:02d}-01", f"{year:04d}-{month:02d}"
    y_only = YEAR_ONLY_RE.match(cleaned)
    if y_only:
        year = int(y_only.group(1))
        return f"{year:04d}-01-01", f"{year:04d}"
    return None


def _extract_tabular_event_rows(
    filename: str,
    text: str,
    seen_keys: set[tuple[str, str, str]],
) -> list[TimelineEvent]:
    """Generic extractor for dated event/history/exposome/remark tables (from .docx, .xlsx, .csv, or notes)."""
    lines = [ln for ln in text.splitlines() if ln.strip()]
    if len(lines) < 2:
        return []

    rows = [_split_table_row(ln) for ln in lines]
    found: list[TimelineEvent] = []

    # Scan for table header rows (a document may contain multiple tables)
    r_idx = 0
    while r_idx < len(rows):
        row = rows[r_idx]
        if len(row) < 2:
            r_idx += 1
            continue

        start_col: int | None = None
        end_col: int | None = None
        comment_cols: list[int] = []
        label_col: int | None = None
        score_cols: set[int] = set()

        for c_idx, cell in enumerate(row):
            if not cell:
                continue
            if start_col is None and START_DATE_COL_RE.search(cell):
                start_col = c_idx
            elif end_col is None and END_DATE_COL_RE.search(cell):
                end_col = c_idx
            elif COMMENT_COL_RE.search(cell):
                comment_cols.append(c_idx)
            elif ALSFRS_COL_STRONG_RE.search(cell) or ALSFRS_COL_TOTAL_RE.search(cell):
                score_cols.add(c_idx)
            elif label_col is None and LABEL_COL_RE.search(cell):
                label_col = c_idx

        # If start_col > 0 and no explicit label column was named, an unlabeled column to its left is commonly the item/factor name
        if start_col is not None and label_col is None and start_col > 0:
            for c_idx in range(start_col):
                if c_idx not in score_cols and c_idx not in comment_cols:
                    label_col = c_idx
                    break

        is_valid_event_header = start_col is not None and (
            label_col is not None or bool(comment_cols) or end_col is not None
        )
        if not is_valid_event_header:
            r_idx += 1
            continue

        # Parse data rows belonging to this table
        r_idx += 1
        while r_idx < len(rows):
            drow = rows[r_idx]
            if len(drow) < 2:
                break
            # Stop if we encounter a new header row
            if start_col < len(drow) and START_DATE_COL_RE.search(drow[start_col]) and not _parse_flexible_date(drow[start_col]):
                break

            start_parsed = _parse_flexible_date(drow[start_col]) if start_col < len(drow) else None
            if not start_parsed:
                r_idx += 1
                continue

            sort_iso, start_disp = start_parsed
            display_date = start_disp
            end_iso = ""
            if end_col is not None and end_col < len(drow) and drow[end_col]:
                end_raw = drow[end_col].strip()
                end_parsed = _parse_flexible_date(end_raw)
                if end_parsed:
                    display_date = f"{start_disp} – {end_parsed[1]}"
                    # If end_raw is a standalone year (e.g. "2019"), span through end of that year
                    if YEAR_ONLY_RE.match(end_raw):
                        end_iso = f"{end_parsed[0][:4]}-12-31"
                    else:
                        end_iso = end_parsed[0]
                elif ONGOING_END_RE.match(end_raw):
                    display_date = f"{start_disp} – {end_raw.lower()}"
                    end_iso = "ongoing"

            label_val = drow[label_col].strip() if (label_col is not None and label_col < len(drow)) else ""
            # Avoid treating a pure numeric score as an event label
            if label_val and _parse_score_cell(label_val) is not None:
                label_val = ""

            comment_parts = [
                drow[ci].strip()
                for ci in comment_cols
                if ci < len(drow) and drow[ci].strip()
            ]
            comment_val = " — ".join(comment_parts)

            if not label_val and not comment_val:
                r_idx += 1
                continue

            ev_label = label_val or "Remark / Note"
            ev_value = comment_val if label_val else label_val
            if not ev_value:
                ev_value = comment_val or ev_label

            key = (sort_iso, "event", f"{ev_label.lower()}:{ev_value.lower()[:60]}")
            if key not in seen_keys:
                seen_keys.add(key)
                found.append(
                    TimelineEvent(
                        date=sort_iso,
                        display_date=display_date,
                        end_date=end_iso,
                        track="event",
                        label=ev_label,
                        value=ev_value if ev_value != ev_label else "Logged",
                        source_file=filename,
                        excerpt=" | ".join(c for c in drow if c)[:180],
                    )
                )
            r_idx += 1

    return found


def extract_timeline_and_suggestions(
    documents: list[tuple[str, str]],
    correlations_report: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Extract dated ALSFRS-R, event, treatment, and measurement items plus conditional practical suggestions."""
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

        events.extend(_extract_tabular_alsfrs_events(filename, text, seen_keys))
        events.extend(_extract_tabular_event_rows(filename, text, seen_keys))

        for raw_line in text.splitlines():
            line = raw_line.strip()
            if not line:
                continue
            norm_date = _extract_date_from_text(line)
            if not norm_date:
                continue

            alsfrs_m = ALSFRS_RE.search(line)
            if alsfrs_m:
                val_f = float(alsfrs_m.group(1).replace(",", "."))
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
            "events": sum(1 for ev in events if ev.track == "event"),
            "treatments": sum(1 for ev in events if ev.track == "treatment"),
            "measurements": sum(1 for ev in events if ev.track == "measurement"),
        },
        "contextual_suggestions": [s.to_dict() for s in suggestions],
    }
