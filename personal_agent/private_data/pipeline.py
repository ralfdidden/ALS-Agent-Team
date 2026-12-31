"""Three-stage local analysis pipeline for the Personal pALS Environment.

Stage 1 (`step1_documents/*.json`):
    Writes one inspectable JSON artifact per analyzed document containing its
    extracted dates, ALSFRS-R scores, quantified measurements, treatments,
    qualitative findings, and isolated general background mentions.

Stage 2 (`step2_timeline/virtual_timeline.json`):
    Reads all Stage-1 JSON files and merges every dated measurement, score,
    treatment, and observation onto one unified chronological virtual timeline,
    grouping repeated measurements of the same parameter across multiple studies.

Stage 3 (`step3_evaluation/timeline_evaluation.json`):
    Reads the Stage-2 virtual timeline and evaluates cross-study parameter
    trends, ALSFRS-R trajectory dynamics, and temporal co-occurrences
    (strictly caveated: correlation does not imply causation).

All intermediate JSON artifacts live strictly inside `personal_agent/data/pipeline/`
which is excluded from Git via `personal_agent/.gitignore`.
"""

from __future__ import annotations

import csv
import json
import re
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Any

from private_data.document_types import get_document_type_info
from private_data.timeline_extractor import (
    DATE_RE,
    MONTH_MAP,
    _normalize_date,
    extract_timeline_and_suggestions,
)

PRIVATE_DATA_DIR = Path(__file__).resolve().parent
PERSONAL_ROOT = PRIVATE_DATA_DIR.parent
DEFAULT_PIPELINE_DIR = PERSONAL_ROOT / "data" / "pipeline"

_NUMERIC_EXTRACT_RE = re.compile(r"(-?\d+(?:[.,]\d+)?)")
_PURE_NUM_RE = re.compile(r"^\s*(?P<cmp><=|>=|<|>|≤|≥)?\s*(?P<num>-?\d+(?:[.,]\d+)?)\s*$")
_FILENAME_YYYYMMDD_RE = re.compile(r"(?<!\d)(20[0-3]\d)(0[1-9]|1[0-2])(0[1-9]|[12]\d|3[01])(?!\d)")
_EN_MONTH_DAY_YEAR_RE = re.compile(
    r"\b(?P<month>januari|january|jan|februari|february|feb|maart|march|mrt|mar|april|apr|mei|may|"
    r"juni|june|jun|juli|july|jul|augustus|august|aug|september|sept|sep|oktober|october|okt|oct|"
    r"november|nov|december|dec)\.?\s+(?P<day>[0-3]?\d)(?:st|nd|rd|th)?,?\s+(?P<year>20[0-3]\d)\b",
    re.I,
)
_KV_LAB_ROW_RE = re.compile(
    r"^\s*(?P<param>[A-Za-z][A-Za-z0-9\s\(\)\-\/\+]{1,52}?)\s*:\s*"
    r"(?P<val>(?:<=|>=|<|>|≤|≥)?\s*-?\d+(?:[.,]\d+)?)"
    r"(?:\s*(?P<unit>µg/L|ug/L|mcg/L|µg/g|ug/g|µg/dL|ug/dL|ng/mL|ng/L|ng/g|mg/L|mg/dL|mg/kg|mmol/L|µmol/L|umol/L|nmol/L|pmol/L|pg/mL|pg/mg\*?|g/L|g/dL|fL|pg|U/L|U/l|U/mL|IU/L|mEq/L|ppb|ppm|%|μM|uM|µM|kPa|mmHg))?\s*$",
    re.I,
)
_NON_LAB_KEY_RE = re.compile(
    r"\b(?:tel|fax|phone|zip|post|page|pagina|report|requisition|account|client|patient|sample|date|time|age|dob|birth|address|suite|drive|park|street|no\.?|id|code|ref|print|total\s+pages|phlebotomist|accession|specimen|order|provider|physician|doctor|clinic|npi|clia\s*(?:id|no\.?|number|#|:)|normal\s+range|reference\s+range|(?:stadium|stage|grade|klasse|kategorie|category)\s+[0-9ivx]+)\b|^\s*clia\s*$",
    re.I,
)
_PROSE_KEY_RE = re.compile(
    r"(?:\b(?:have\s+been|has\s+been|seen\s+in|associated\s+with|may\s+be|can\s+be|shown\s+to|found\s+in|caused\s+by|lead\s+to|elevations\s+of|levels\s+of|result\s+in|due\s+to)\b|"
    r"associatedwith|maybeassociated|\b(?:in|with|of|to|by|for|from|and|or|the)\s*$)",
    re.I,
)
_SMASHED_OCR_WORD_RE = re.compile(r"[A-Za-z]{36,}")
_STRICT_ISO_DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
_NORMAL_RANGE_LINE_RE = re.compile(
    r"^\s*(?:normal|reference)\s+range\s*:\s*(?P<ref>.+)$",
    re.I,
)
_NUMBERED_METABOLITE_BEFORE_RE = re.compile(
    r"^\s*(?P<val>\d+(?:[.,]\d+)?)\s+\d{1,2}\)\s*(?P<param>[A-Za-z][A-Za-z0-9\-\(\)\s,]{2,60})\s*$"
)
_NUMBERED_METABOLITE_AFTER_RE = re.compile(
    r"^\s*\d{1,2}\)\s*(?P<param>[A-Za-z][A-Za-z0-9\-\(\)\s,]{2,60}?)\s+(?P<val>\d+(?:[.,]\d+)?)\s*$"
)
_MATRIX_SKIP_ROWS = frozenset(
    {
        "unit", "units", "test done by", "sober", "nuchter", "date", "datum",
        "lower range", "upper range", "note", "notes", "opmerking", "comment",
    }
)


def _format_clean_num(val: float) -> str:
    if abs(val - round(val)) < 1e-6:
        return str(int(round(val)))
    return f"{val:.2f}".rstrip("0").rstrip(".")


def _extract_document_dates(doc_name: str, doc_text: str) -> list[str]:
    """Extract ISO dates from filename (YYYYMMDD) and text (ISO, DD-MM-YYYY, Month DD, YYYY)."""
    found: list[str] = []
    seen: set[str] = set()

    def _add(d_iso: str | None) -> None:
        if d_iso and d_iso not in seen:
            seen.add(d_iso)
            found.append(d_iso)

    # 1. Filename YYYYMMDD (high confidence report date!)
    m_fn = _FILENAME_YYYYMMDD_RE.search(doc_name or "")
    if m_fn:
        _add(f"{m_fn.group(1)}-{m_fn.group(2)}-{m_fn.group(3)}")

    if not doc_text:
        return found

    # 2. English Month DD, YYYY (e.g. "Date Sampled: November 11, 2024")
    for m in _EN_MONTH_DAY_YEAR_RE.finditer(doc_text):
        mon = MONTH_MAP.get(m.group("month").lower())
        day = int(m.group("day"))
        year = int(m.group("year"))
        if mon and 1 <= day <= 31:
            _add(f"{year:04d}-{mon:02d}-{day:02d}")

    # 3. Standard numeric dates (YYYY-MM-DD, DD-MM-YYYY, MM/DD/YYYY)
    for dm in DATE_RE.finditer(doc_text):
        raw = dm.group(1)
        norm = _normalize_date(raw)
        if not norm and "/" in raw:
            # Handle US MM/DD/YYYY (e.g. 03/28/2022)
            parts = raw.split("/")
            if len(parts) == 3 and len(parts[2]) == 4:
                try:
                    mm, dd, yy = int(parts[0]), int(parts[1]), int(parts[2])
                    if 1 <= mm <= 12 and 1 <= dd <= 31 and 2000 <= yy <= 2039:
                        norm = f"{yy:04d}-{mm:02d}-{dd:02d}"
                except ValueError:
                    pass
        _add(norm)

    return found


def _extract_pivoted_matrix_measurements(doc_text: str) -> list[dict[str, Any]]:
    """Extract dated lab measurements from wide-format spreadsheets where dates are column headers."""
    lines = [ln for ln in doc_text.splitlines() if "\t" in ln]
    if len(lines) < 2:
        return []

    header_idx = -1
    date_col_map: dict[int, str] = {}
    unit_col = -1
    lower_range_col = -1
    upper_range_col = -1
    status_col = -1
    header_offset = 0

    for idx, ln in enumerate(lines[:10]):
        cells = ln.split("\t")
        found_dates: dict[int, str] = {}
        for ci, cell in enumerate(cells):
            raw_cell = cell.strip()
            if not raw_cell:
                continue
            d_iso = _normalize_date(raw_cell)
            if d_iso and _STRICT_ISO_DATE_RE.match(d_iso):
                found_dates[ci] = d_iso
        if len(found_dates) >= 2:
            header_idx = idx
            # Detect if cell 0 of header is "unit" (meaning Excel skipped empty A1 before unit!)
            if cells and cells[0].strip().lower() in ("unit", "units", "eenheid"):
                header_offset = 1
                unit_col = 1
            for ci, cell in enumerate(cells):
                low_c = cell.strip().lower()
                actual_ci = ci + header_offset
                if unit_col < 0 and low_c in ("unit", "units", "eenheid"):
                    unit_col = actual_ci
                elif lower_range_col < 0 and low_c in ("lower range", "ref min", "min", "normal low", "ondergrens"):
                    lower_range_col = actual_ci
                elif upper_range_col < 0 and low_c in ("upper range", "ref max", "max", "normal high", "bovengrens"):
                    upper_range_col = actual_ci
            date_col_map = {ci + header_offset: d_iso for ci, d_iso in found_dates.items()}
            break

    if header_idx < 0 or not date_col_map:
        return []

    first_date_col = min(date_col_map.keys())
    results: list[dict[str, Any]] = []

    for ln in lines[header_idx + 1 :]:
        cells = ln.split("\t")
        if len(cells) <= first_date_col:
            continue
        param = cells[0].strip()
        if not param or len(param) > 65 or param.lower() in _MATRIX_SKIP_ROWS:
            continue
        if _PURE_NUM_RE.match(param):
            continue
        unit = cells[unit_col].strip() if (0 <= unit_col < len(cells)) else ""
        ref_low = _parse_float(cells[lower_range_col]) if (0 <= lower_range_col < len(cells)) else None
        ref_high = _parse_float(cells[upper_range_col]) if (0 <= upper_range_col < len(cells)) else None
        # Check optional status text column just before first date column (e.g. "too high", "too low")
        row_status = ""
        for sc in range(max(1, first_date_col - 2), first_date_col):
            if sc < len(cells):
                cand = cells[sc].strip()
                if cand and not _PURE_NUM_RE.match(cand) and cand.lower() != unit.lower() and len(cand) <= 30:
                    row_status = cand

        for col_i, d_iso in date_col_map.items():
            if col_i >= len(cells):
                continue
            raw_cell = cells[col_i].strip()
            if not raw_cell:
                continue
            m_num = _PURE_NUM_RE.match(raw_cell)
            if not m_num:
                continue
            try:
                num_val = float(m_num.group("num").replace(",", "."))
            except ValueError:
                continue
            cmp_prefix = (m_num.group("cmp") or "").strip()
            clean_num = f"{cmp_prefix}{_format_clean_num(num_val)}"
            val_str = f"{clean_num} {unit}".strip() if unit else clean_num
            results.append(
                {
                    "date": d_iso,
                    "display_date": d_iso,
                    "parameter": param,
                    "value": val_str,
                    "numeric_value": round(num_val, 3),
                    "ref_low": ref_low,
                    "ref_high": ref_high,
                    "status_or_ref": row_status,
                    "theme": "bloodwork_matrix",
                    "snippet": f"{param}: {val_str} ({d_iso})",
                }
            )
    return results


_LAB_UNIT_TOKEN = (
    r"(?:Zellen/nl|zellen/nl|/nl|/pl|mL/min/1[.,]73\s*m(?:2|²)|mL/min|µg/L|ug/L|mcg/L|µg/g|ug/g|mcg/g|µg/dL|ug/dL|"
    r"ng/mL|ng/L|ng/g|mg/L|mg/l|mg/dL|mg/dl|mg/kg|mmol/L|mmol/l|µmol/L|umol/L|umol/l|µmol/l|"
    r"nmol/L|nmol/l|pmol/L|pmol/l|pg/mL|pg/mg\*?|g/L|g/l|g/dL|g/dl(?:\s+Ery\.?)?|"
    r"fL|fl|pg|U/L|U/l|U/mL|IU/L|mEq/L|ppb|ppm|%|μM|uM|µM|kPa|mmHg|Bq/m3|Bq/m³|Index|Ratio)"
)
_VAL_UNIT_LINE_RE = re.compile(
    r"^\s*(?P<val>(?:<=|>=|<|>|≤|≥)?\s*-?\d+(?:[.,]\d+)?)\s*(?:[VHL\+\-]\s+)?(?P<unit>"
    + _LAB_UNIT_TOKEN
    + r")\s*$",
    re.I,
)
_SPACE_LAB_ROW_RE = re.compile(
    r"^\s*(?P<param>[A-Za-zÄÖÜäöüß][A-Za-zÄÖÜäöüß0-9\s\(\)\-\/\+]{1,48}?)\s+"
    r"(?P<val>(?:<=|>=|<|>|≤|≥)?\s*-?\d+(?:[.,]\d+)?)\s*(?:[VHL]\s+)?"
    r"(?P<unit>" + _LAB_UNIT_TOKEN + r")"
    r"(?:\s+(?P<rest>.+))?$",
    re.I,
)
_REF_BOUNDS_RE = re.compile(
    r"(?:(?P<low>\d+(?:[.,]\d+)?)\s*[-–]\s*(?P<high>\d+(?:[.,]\d+)?)|"
    r"(?:<=|<|≤)\s*(?P<lt>\d+(?:[.,]\d+)?)|"
    r"(?:>=|>|≥)\s*(?P<gt>\d+(?:[.,]\d+)?))"
)


def _parse_ref_bounds(text: str) -> tuple[float | None, float | None]:
    m = _REF_BOUNDS_RE.search(str(text or ""))
    if not m:
        return None, None
    if m.group("low") and m.group("high"):
        return _parse_float(m.group("low")), _parse_float(m.group("high"))
    if m.group("lt"):
        return 0.0, _parse_float(m.group("lt"))
    if m.group("gt"):
        return _parse_float(m.group("gt")), None
    return None, None


def _extract_general_lab_pdf_measurements(doc_text: str, default_date: str) -> list[dict[str, Any]]:
    """Extract general key-value & structured lab measurements from PDF reports (ERMI, oxidative, toxic panels, EU/US labs)."""
    if not doc_text.strip() or not default_date:
        return []
    lines = [ln.strip() for ln in doc_text.splitlines() if ln.strip()]
    results: list[dict[str, Any]] = []
    seen: set[tuple[str, str]] = set()

    def _add(
        param: str,
        val_str: str,
        num_val: float | None,
        status_ref: str,
        snippet: str,
        ref_low: float | None = None,
        ref_high: float | None = None,
    ) -> None:
        p_clean = re.sub(r"\s+", " ", param).strip(" :|-")
        if not p_clean or len(p_clean) < 2 or len(p_clean) > 65:
            return
        if _NON_LAB_KEY_RE.search(p_clean):
            return
        if len(p_clean.split()) >= 8 or _PROSE_KEY_RE.search(p_clean) or _SMASHED_OCR_WORD_RE.search(p_clean):
            return
        if not any(ch.isalpha() for ch in p_clean):
            return
        key = (_normalize_param_key(p_clean), val_str.lower())
        if key in seen:
            return
        seen.add(key)
        results.append(
            {
                "date": default_date,
                "display_date": default_date,
                "parameter": p_clean,
                "value": val_str,
                "numeric_value": num_val,
                "ref_low": ref_low,
                "ref_high": ref_high,
                "status_or_ref": status_ref,
                "theme": "lab_report",
                "snippet": snippet[:140],
            }
        )

    for i, ln in enumerate(lines):
        # Pattern A: "ERMI (Group I - Group II): 13.90" or "Parameter: 12.4 mg/dL"
        m_kv = _KV_LAB_ROW_RE.match(ln)
        if m_kv:
            param = m_kv.group("param").strip()
            val = m_kv.group("val").strip()
            unit = (m_kv.group("unit") or "").strip()
            num_val = _parse_float(val)
            # Skip bare years or huge report IDs when no unit is present
            if not unit and num_val is not None and (1900 <= num_val <= 2039 or abs(num_val) > 10000):
                continue
            val_str = f"{val} {unit}".strip() if unit else val
            _add(param, val_str, num_val, "", ln)
            continue

        # Pattern B: Precision Point / multi-line lab block ("499.0" followed by "Normal Range: >613.9 μM")
        m_nr = _NORMAL_RANGE_LINE_RE.match(ln)
        if m_nr and i >= 2:
            prev_val_line = lines[i - 1]
            m_pv = _PURE_NUM_RE.match(prev_val_line)
            if m_pv:
                # Look 1..4 lines above the value for the biomarker heading
                param_cand = ""
                for back in range(2, min(6, i + 1)):
                    cand = lines[i - back]
                    if (
                        2 <= len(cand) <= 55
                        and not _PURE_NUM_RE.match(cand)
                        and not _NORMAL_RANGE_LINE_RE.match(cand)
                        and not _NON_LAB_KEY_RE.search(cand)
                        and any(ch.isalpha() for ch in cand)
                    ):
                        param_cand = cand
                        break
                if param_cand:
                    num_val = _parse_float(prev_val_line)
                    ref_txt = m_nr.group("ref").strip()
                    # Pull unit from ref_txt if present (e.g. "μM", "%", "pg/mg*")
                    unit_m = re.search(r"(μM|µM|uM|%|pg/mg\*?|mg/dL|µg/L|ug/L|ng/mL|U/L|mmol/L)\s*$", ref_txt)
                    unit = unit_m.group(1) if unit_m else ""
                    val_str = f"{prev_val_line} {unit}".strip() if unit else prev_val_line
                    _add(param_cand, val_str, num_val, f"Normal: {ref_txt}", f"{param_cand}: {val_str} (Normal: {ref_txt})")
            continue

        # Pattern C: Great Plains numbered metabolites ("0.34 5) N-acetyl phenyl cysteine (NAP)" or "6) Name 3.0")
        m_g1 = _NUMBERED_METABOLITE_BEFORE_RE.match(ln)
        if m_g1:
            val = m_g1.group("val")
            param = m_g1.group("param")
            _add(param, f"{val} µg/g", _parse_float(val), "", ln)
            continue
        m_g2 = _NUMBERED_METABOLITE_AFTER_RE.match(ln)
        if m_g2:
            val = m_g2.group("val")
            param = m_g2.group("param")
            _add(param, f"{val} µg/g", _parse_float(val), "", ln)
            continue

        # Pattern D: Multi-line European lab triplet (e.g. Ganzimmun: "Leukozyten" / "4,7 Zellen/nl" / "4,2 - 11,2")
        m_vu = _VAL_UNIT_LINE_RE.match(ln)
        if m_vu and i >= 1:
            prev_ln = lines[i - 1]
            # Handle wrapped two-line parameter names where the second line is a parenthetical qualifier (e.g. "(CAPA)**")
            if (
                i >= 2
                and prev_ln.startswith("(")
                and len(prev_ln) <= 25
                and 2 <= len(lines[i - 2]) <= 55
                and not _PURE_NUM_RE.match(lines[i - 2])
                and not _VAL_UNIT_LINE_RE.match(lines[i - 2])
                and not _REF_BOUNDS_RE.match(lines[i - 2])
                and not lines[i - 2].endswith(":")
                and any(ch.isalpha() for ch in lines[i - 2])
            ):
                prev_ln = f"{lines[i - 2]} {prev_ln}"
            if (
                2 <= len(prev_ln) <= 65
                and not _PURE_NUM_RE.match(prev_ln)
                and not _VAL_UNIT_LINE_RE.match(prev_ln)
                and not _REF_BOUNDS_RE.match(prev_ln)
                and not prev_ln.endswith(":")
                and any(ch.isalpha() for ch in prev_ln)
            ):
                raw_val = m_vu.group("val").strip()
                raw_unit = re.sub(r"\s+Ery\.?$", "", m_vu.group("unit").strip(), flags=re.I)
                num_val = _parse_float(raw_val)
                ref_low: float | None = None
                ref_high: float | None = None
                ref_status = ""
                if i + 1 < len(lines) and _REF_BOUNDS_RE.match(lines[i + 1]):
                    ref_low, ref_high = _parse_ref_bounds(lines[i + 1])
                    ref_status = f"Ref: {lines[i + 1]}"
                val_str = f"{raw_val.replace(',', '.')} {raw_unit}".strip()
                _add(prev_ln, val_str, num_val, ref_status, f"{prev_ln}: {val_str}", ref_low=ref_low, ref_high=ref_high)
                continue

        # Pattern E: Single-line space-separated lab row (e.g. Biovis: "Aluminium 16,5 ppm < 25 HA *ICP-MS")
        m_sp = _SPACE_LAB_ROW_RE.match(ln)
        if m_sp:
            param = m_sp.group("param").strip()
            raw_val = m_sp.group("val").strip()
            raw_unit = re.sub(r"\s+Ery\.?$", "", m_sp.group("unit").strip(), flags=re.I)
            rest = (m_sp.group("rest") or "").strip()
            # Skip reference-range legend lines misread as a measurement (e.g. "Moderate decline 60 - 89 ml/min")
            if re.search(r"\d\s*[-–]\s*$", param) or (re.search(r"\d$", param) and raw_val.startswith("-")):
                continue
            has_ref_in_rest = bool(_REF_BOUNDS_RE.search(rest))
            # Avoid matching narrative sentences that happen to contain a measurement ("Bei 65% der Patienten...", "Ferritin-Werten < 70 ng/ml können...")
            if not has_ref_in_rest:
                if raw_unit.lower() in ("index", "ratio"):
                    continue
                if raw_unit == "%" and len(rest.split()) >= 3:
                    continue
                if len(rest.split()) >= 4:
                    continue
            num_val = _parse_float(raw_val)
            ref_low, ref_high = _parse_ref_bounds(rest)
            ref_status = f"Ref: {rest[:35]}" if (ref_low is not None or ref_high is not None) else ""
            val_str = f"{raw_val.replace(',', '.')} {raw_unit}".strip()
            _add(param, val_str, num_val, ref_status, ln, ref_low=ref_low, ref_high=ref_high)
            continue

    return results


def _safe_filename(name: str, index: int) -> str:
    stem = Path(name).stem or f"document_{index}"
    cleaned = re.sub(r"[^A-Za-z0-9._-]+", "_", stem).strip("._-")
    if not cleaned:
        cleaned = f"document_{index}"
    return f"{index:02d}_{cleaned[:64]}.json"


def _parse_float(raw: str | float | int | None) -> float | None:
    if isinstance(raw, (int, float)):
        return float(raw)
    if not raw:
        return None
    m = _NUMERIC_EXTRACT_RE.search(str(raw))
    if not m:
        return None
    try:
        return float(m.group(1).replace(",", "."))
    except ValueError:
        return None


_MULTILINGUAL_PARAM_ALIASES: dict[str, str] = {
    "kwik": "mercury",
    "hg": "mercury",
    "mercury": "mercury",
    "quecksilber": "mercury",
    "lood": "lead",
    "pb": "lead",
    "lead": "lead",
    "blei": "lead",
    "gewicht": "body weight",
    "weight": "body weight",
    "body weight": "body weight",
    "körpergewicht": "body weight",
    "vit d": "vitamin d",
    "vitamine d": "vitamin d",
    "vitamin d": "vitamin d",
    "25 oh vitamin d": "vitamin d",
    "25-oh-vitamin d": "vitamin d",
    "25-oh vitamin d": "vitamin d",
    "25(oh)d": "vitamin d",
    "calcidiol": "vitamin d",
    "vit b12": "vitamin b12",
    "vitamine b12": "vitamin b12",
    "vitamin b12": "vitamin b12",
    "b12": "vitamin b12",
    "cobalamine": "vitamin b12",
    "cobalamin": "vitamin b12",
    "kreatinine": "creatinine",
    "kreatinin": "creatinine",
    "creatinine": "creatinine",
    "crea": "creatinine",
    "krea": "creatinine",
    "ast": "ast",
    "asat": "ast",
    "got": "ast",
    "sgot": "ast",
    "alt": "alt",
    "alat": "alt",
    "gpt": "alt",
    "sgpt": "alt",
    "ggt": "ggt",
    "gamma-gt": "ggt",
    "γ-gt": "ggt",
    "?gt": "ggt",
    "alkaline phosphatase": "alkaline phosphatase",
    "alkalische fosfatase": "alkaline phosphatase",
    "alp": "alkaline phosphatase",
    "leukocytes": "leukocytes",
    "leukocyten": "leukocytes",
    "leukozyten": "leukocytes",
    "wbc": "leukocytes",
    "white blood cells": "leukocytes",
    "erythrocytes": "erythrocytes",
    "erytrocytes": "erythrocytes",
    "erytrocyten": "erythrocytes",
    "erythrozyten": "erythrocytes",
    "rbc": "erythrocytes",
    "red blood cells": "erythrocytes",
    "hematocrit": "hematocrit",
    "hematocriet": "hematocrit",
    "hematrocryt": "hematocrit",
    "hämatokrit": "hematocrit",
    "hct": "hematocrit",
    "hemoglobin": "hemoglobin",
    "hemoglobine": "hemoglobin",
    "hämoglobin": "hemoglobin",
    "hgb": "hemoglobin",
    "hb": "hemoglobin",
    "thrombocytes": "thrombocytes",
    "trombocytes": "thrombocytes",
    "trombocyten": "thrombocytes",
    "thrombozyten": "thrombocytes",
    "platelets": "thrombocytes",
    "plt": "thrombocytes",
    "lymphocytes": "lymphocytes",
    "lymfocytes": "lymphocytes",
    "lymfocyten": "lymphocytes",
    "lymphozyten": "lymphocytes",
    "monocytes": "monocytes",
    "monocyten": "monocytes",
    "monozyten": "monocytes",
    "neutrofile granulocytes abs": "neutrophils (abs)",
    "neutrophile": "neutrophils",
    "neutrophils": "neutrophils",
    "neutrophile (absolut)": "neutrophils (abs)",
    "basofile granulocytes abs": "basophils (abs)",
    "basophile (absolut)": "basophils (abs)",
    "eosinophile (absolut)": "eosinophils (abs)",
    "ferritin": "ferritin",
    "ferritine": "ferritin",
    "homocysteine": "homocysteine",
    "homocysteïne": "homocysteine",
    "homocystein": "homocysteine",
    "glucose": "glucose",
    "bloedsuiker": "glucose",
    "blutzucker": "glucose",
    "cholesterol": "cholesterol",
    "totaal cholesterol": "cholesterol",
    "cholesterin": "cholesterol",
    "triglycerides": "triglycerides",
    "triglyceriden": "triglycerides",
    "triglyzeride": "triglycerides",
    "ureum": "urea",
    "urea": "urea",
    "harnstoff": "urea",
    "bun": "urea",
    "folic acid": "folate",
    "foliumzuur": "folate",
    "folaat": "folate",
    "folate": "folate",
    "folsäure": "folate",
    "bse": "esr",
    "esr": "esr",
    "bezinking": "esr",
    "bsg": "esr",
    "testosteron": "testosterone",
    "testosterone": "testosterone",
    "copper": "copper",
    "koper": "copper",
    "kupfer": "copper",
    "magnesium": "magnesium",
    "fvc": "lung function (fvc)",
    "svc": "lung function (fvc)",
    "lung function": "lung function (fvc)",
    "longfunctie": "lung function (fvc)",
    "luchtvochtigheid": "indoor humidity",
    "humidity": "indoor humidity",
    "alsfrs-r": "alsfrs-r",
    "alsfrs": "alsfrs-r",
}

_CANONICAL_DISPLAY_LABELS: dict[str, str] = {
    "creatinine": "Creatinine",
    "vitamin b12": "Vitamin B12",
    "vitamin d": "Vitamin D (25-OH)",
    "ast": "AST (ASAT)",
    "alt": "ALT (ALAT)",
    "ggt": "GGT",
    "alkaline phosphatase": "Alkaline Phosphatase (ALP)",
    "leukocytes": "Leukocytes (WBC)",
    "erythrocytes": "Erythrocytes (RBC)",
    "hematocrit": "Hematocrit",
    "hemoglobin": "Hemoglobin",
    "thrombocytes": "Thrombocytes (Platelets)",
    "lymphocytes": "Lymphocytes",
    "monocytes": "Monocytes",
    "ferritin": "Ferritin",
    "homocysteine": "Homocysteine",
    "glucose": "Glucose",
    "cholesterol": "Cholesterol",
    "triglycerides": "Triglycerides",
    "urea": "Urea",
    "folate": "Folate (Folic Acid)",
    "esr": "ESR / BSE",
    "testosterone": "Testosterone",
    "copper": "Copper",
    "magnesium": "Magnesium",
    "mercury": "Mercury",
    "lead": "Lead",
    "alsfrs-r": "ALSFRS-R",
}

# Standard SI/conventional clinical unit conversions: canonical_key -> (target_unit, {normalized_unit: multiplier})
_UNIT_CONVERSIONS: dict[str, tuple[str, dict[str, float]]] = {
    "creatinine": ("µmol/L", {"umol/l": 1.0, "µmol/l": 1.0, "μmol/l": 1.0, "mg/dl": 88.4}),
    "glucose": ("mmol/L", {"mmol/l": 1.0, "mg/dl": 0.0555}),
    "cholesterol": ("mmol/L", {"mmol/l": 1.0, "mg/dl": 0.02586}),
    "ldl": ("mmol/L", {"mmol/l": 1.0, "mg/dl": 0.02586}),
    "hdl": ("mmol/L", {"mmol/l": 1.0, "mg/dl": 0.02586}),
    "triglycerides": ("mmol/L", {"mmol/l": 1.0, "mg/dl": 0.01129}),
    "vitamin b12": ("pmol/L", {"pmol/l": 1.0, "ng/l": 0.7378, "pg/ml": 0.7378}),
    "vitamin d": ("nmol/L", {"nmol/l": 1.0, "ng/ml": 2.496, "ug/l": 2.496, "µg/l": 2.496}),
    "folate": ("nmol/L", {"nmol/l": 1.0, "ng/ml": 2.266, "ug/l": 2.266, "µg/l": 2.266}),
    "ferritin": ("µg/L", {"ug/l": 1.0, "µg/l": 1.0, "ng/ml": 1.0}),
    "hemoglobin": ("mmol/L", {"mmol/l": 1.0, "g/dl": 0.6206, "g/l": 0.06206}),
    "hematocrit": ("%", {"%": 1.0, "l/l": 100.0}),
    "leukocytes": ("×10⁹/L", {"x10e9/l": 1.0, "10^9/l": 1.0, "×10⁹/l": 1.0, "zellen/nl": 1.0, "/nl": 1.0, "/mm3": 0.001, "/ul": 0.001, "/µl": 0.001}),
    "erythrocytes": ("×10¹²/L", {"x10e12/l": 1.0, "10^12/l": 1.0, "×10¹²/l": 1.0, "/pl": 1.0}),
    "thrombocytes": ("×10⁹/L", {"x10e9/l": 1.0, "10^9/l": 1.0, "×10⁹/l": 1.0, "/nl": 1.0, "zellen/nl": 1.0}),
    "neutrophils (abs)": ("×10⁹/L", {"x10e9/l": 1.0, "×10⁹/l": 1.0, "zellen/nl": 1.0, "/nl": 1.0}),
    "monocytes": ("×10⁹/L", {"x10e9/l": 1.0, "×10⁹/l": 1.0, "zellen/nl": 1.0, "/nl": 1.0}),
    "urea": ("mmol/L", {"mmol/l": 1.0, "mg/dl": 0.357}),
    "homocysteine": ("µmol/L", {"umol/l": 1.0, "µmol/l": 1.0, "μmol/l": 1.0, "mg/l": 7.397}),
    "copper": ("µmol/L", {"umol/l": 1.0, "µmol/l": 1.0, "ug/dl": 0.1574, "µg/dl": 0.1574}),
    "magnesium": ("mmol/L", {"mmol/l": 1.0, "mg/dl": 0.4114}),
}

_UNIT_EXTRACT_RE = re.compile(
    r"(?:<=|>=|<|>|≤|≥)?\s*-?\d+(?:[.,]\d+)?\s*(?P<unit>[A-Za-zµμ%×⁹/\^0-9\*]+(?:/[A-Za-zµμ0-9\^]+)?)\s*$"
)


def _extract_unit_from_value(val_str: str) -> str:
    m = _UNIT_EXTRACT_RE.search(str(val_str or "").strip())
    if not m:
        return ""
    u = m.group("unit").strip()
    if u in ("/48", "48") or not any(ch.isalpha() or ch in "%µμ" for ch in u):
        return ""
    return u


def _normalize_unit_key(unit: str) -> str:
    return re.sub(r"\s+", "", (unit or "").strip().lower()).replace("μ", "µ")


def _convert_to_canonical_unit(
    canon_key: str,
    numeric_value: float | None,
    raw_value: str,
) -> tuple[float | None, str, bool]:
    """Return `(converted_value, canonical_unit, was_converted)` when a verified unit conversion exists."""
    raw_unit = _extract_unit_from_value(raw_value)
    if numeric_value is None or not raw_unit:
        return numeric_value, raw_unit, False
    conv_spec = _UNIT_CONVERSIONS.get(canon_key)
    if not conv_spec:
        return numeric_value, raw_unit, False
    target_unit, factor_map = conv_spec
    norm_u = _normalize_unit_key(raw_unit)
    factor = factor_map.get(norm_u)
    if factor is None:
        return numeric_value, raw_unit, False
    converted = round(float(numeric_value) * factor, 4)
    return converted, target_unit, abs(factor - 1.0) > 1e-9


def _normalize_param_key(name: str, ai_alias_map: dict[str, str] | None = None) -> str:
    raw_clean = re.sub(r"\s+", " ", (name or "").strip())
    if ai_alias_map and raw_clean in ai_alias_map:
        mapped = str(ai_alias_map[raw_clean]).strip().lower()
        if mapped:
            return _MULTILINGUAL_PARAM_ALIASES.get(mapped, mapped)
    is_abs = bool(re.search(r"\b(?:abs|absolut|absolute)\b", raw_clean, re.I))
    low = re.sub(r"\([^)]*\)", "", raw_clean).strip().lower()
    low = re.sub(r"\s+", " ", low)
    if low in _MULTILINGUAL_PARAM_ALIASES:
        canon = _MULTILINGUAL_PARAM_ALIASES[low]
        if is_abs and not canon.endswith("(abs)"):
            return f"{canon} (abs)"
        return canon
    for alias, canon in _MULTILINGUAL_PARAM_ALIASES.items():
        if len(alias) >= 4 and low.startswith(alias + " "):
            if is_abs and not canon.endswith("(abs)"):
                return f"{canon} (abs)"
            return canon
    base = low or "unnamed parameter"
    return f"{base} (abs)" if (is_abs and not base.endswith("(abs)")) else base


def _canonicalize_parameter_names_with_ai(
    raw_names: list[str],
    *,
    gemini_client: Any = None,
    use_ai: bool = True,
    api_key_override: str | None = None,
    model_override: str | None = None,
) -> dict[str, str]:
    """Optionally use one bounded Gemini call to map multilingual / typo biomarker synonyms to canonical names.

    Sends ONLY short biomarker parameter names (zero patient PII or values). Falls back silently to `{}`.
    """
    if not use_ai or gemini_client is None:
        return {}
    unique_names = sorted({re.sub(r"\s+", " ", n.strip()) for n in raw_names if n and len(n.strip()) >= 2})
    if len(unique_names) < 2:
        return {}
    try:
        cfg = gemini_client.get_config(
            api_key_override=api_key_override,
            model_override=model_override,
        )
        if not cfg.configured:
            return {}
        system_instruction = (
            "You harmonize clinical laboratory biomarker names across languages (Dutch, English, German, French, Spanish, etc.) and OCR typos.\n"
            "Given a list of biomarker names, return a JSON object mapping ONLY names that are synonyms, translations, or typos of another biomarker to one canonical English clinical name (lowercase).\n"
            "Do NOT merge genuinely distinct biomarkers (e.g. keep AST separate from ALT, keep Vitamin B12 separate from Vitamin D, keep MCV separate from MCHC).\n"
            "Return ONLY valid JSON: {\"aliases\": {\"Original Name\": \"canonical english name\"}}"
        )
        user_prompt = json.dumps({"names": unique_names[:60]}, ensure_ascii=False)
        res = gemini_client.generate(
            system_instruction=system_instruction,
            user_prompt=user_prompt,
            api_key_override=api_key_override,
            model_override=model_override,
            temperature=0.0,
            max_output_tokens=500,
        )
        raw = res.text.strip()
        if raw.startswith("```"):
            raw = re.sub(r"^```(?:json)?\s*", "", raw)
            raw = re.sub(r"\s*```$", "", raw)
        parsed = json.loads(raw)
        aliases = parsed.get("aliases") if isinstance(parsed, dict) else None
        if isinstance(aliases, dict):
            return {
                str(k).strip(): str(v).strip().lower()
                for k, v in aliases.items()
                if str(k).strip() and str(v).strip()
            }
    except Exception:  # noqa: BLE001
        return {}
    return {}


def _spearman_rank_correlation(xs: list[float], ys: list[float]) -> float | None:
    """Compute Spearman rank correlation coefficient rho with average-rank tie handling (zero dependencies)."""
    n = len(xs)
    if n < 4 or len(ys) != n:
        return None

    def _ranks(vals: list[float]) -> list[float]:
        indexed = sorted(enumerate(vals), key=lambda t: t[1])
        ranks = [0.0] * n
        i = 0
        while i < n:
            j = i
            while j + 1 < n and indexed[j + 1][1] == indexed[i][1]:
                j += 1
            avg_rank = (i + j) / 2.0 + 1.0
            for k in range(i, j + 1):
                ranks[indexed[k][0]] = avg_rank
            i = j + 1
        return ranks

    rx = _ranks(xs)
    ry = _ranks(ys)
    mean_x = sum(rx) / n
    mean_y = sum(ry) / n
    num = sum((a - mean_x) * (b - mean_y) for a, b in zip(rx, ry))
    den_x = sum((a - mean_x) ** 2 for a in rx) ** 0.5
    den_y = sum((b - mean_y) ** 2 for b in ry) ** 0.5
    if den_x <= 1e-12 or den_y <= 1e-12:
        return None
    return round(max(-1.0, min(1.0, num / (den_x * den_y))), 3)


def _parse_iso_date(raw: str | None) -> date | None:
    if not raw:
        return None
    try:
        return date.fromisoformat(str(raw)[:10])
    except ValueError:
        return None


def run_step1_document_extraction(
    *,
    docs: list[Any],
    signal_catalog: dict[str, tuple[tuple[str, re.Pattern[str]], ...]],
    evidence_extractor: Any,
    pipeline_dir: Path = DEFAULT_PIPELINE_DIR,
) -> list[Path]:
    """Stage 1: Extract structured findings per document and save one JSON per document."""
    step1_dir = pipeline_dir / "step1_documents"
    step1_dir.mkdir(parents=True, exist_ok=True)
    for old_file in step1_dir.glob("*.json"):
        try:
            old_file.unlink()
        except OSError:
            pass

    extracted_at = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")
    written_paths: list[Path] = []

    for idx, doc in enumerate(docs, start=1):
        doc_text = getattr(doc, "text", "") or ""
        doc_name = getattr(doc, "name", f"document_{idx}")

        # 1a. Per-document timeline extraction (ALSFRS-R, treatments, dated measurements, events)
        tl_bundle = extract_timeline_and_suggestions([(doc_name, doc_text)]) if doc_text.strip() else {}
        tl_events = tl_bundle.get("events") or []

        alsfrs_scores: list[dict[str, Any]] = []
        treatments: list[dict[str, Any]] = []
        dated_events: list[dict[str, Any]] = []
        measurements: list[dict[str, Any]] = []
        seen_meas: set[tuple[str, str, str]] = set()
        dates_found: set[str] = set()

        for ev in tl_events:
            ev_date = str(ev.get("date") or "").strip()
            if ev_date:
                dates_found.add(ev_date)
            track = ev.get("track")
            if track == "alsfrs":
                alsfrs_scores.append(
                    {
                        "date": ev_date,
                        "display_date": ev.get("display_date") or ev_date,
                        "score": ev.get("numeric_value"),
                        "value": ev.get("value") or "",
                        "excerpt": ev.get("excerpt") or "",
                    }
                )
            elif track == "treatment":
                treatments.append(
                    {
                        "date": ev_date,
                        "display_date": ev.get("display_date") or ev_date,
                        "end_date": ev.get("end_date") or "",
                        "label": ev.get("label") or "",
                        "value": ev.get("value") or "",
                        "excerpt": ev.get("excerpt") or "",
                    }
                )
            elif track == "measurement":
                param = str(ev.get("label") or "").strip()
                val = str(ev.get("value") or "").strip()
                key = (ev_date, _normalize_param_key(param), val.lower())
                if key not in seen_meas:
                    seen_meas.add(key)
                    measurements.append(
                        {
                            "date": ev_date,
                            "display_date": ev.get("display_date") or ev_date,
                            "parameter": param,
                            "value": val,
                            "numeric_value": ev.get("numeric_value") if ev.get("numeric_value") is not None else _parse_float(val),
                            "status_or_ref": "",
                            "theme": "timeline_measurement",
                            "snippet": ev.get("excerpt") or "",
                        }
                    )
            else:
                dated_events.append(
                    {
                        "date": ev_date,
                        "display_date": ev.get("display_date") or ev_date,
                        "end_date": ev.get("end_date") or "",
                        "label": ev.get("label") or "",
                        "value": ev.get("value") or "",
                        "excerpt": ev.get("excerpt") or "",
                    }
                )

        # Also scan filename (YYYYMMDD) and raw document text for explicit dates (incl. English Month DD, YYYY)
        extracted_dates = _extract_document_dates(doc_name, doc_text)
        for d_iso in extracted_dates:
            dates_found.add(d_iso)

        # Preferred report date: filename date first (most reliable for lab PDFs), else earliest dated header
        inferred_doc_date = extracted_dates[0] if extracted_dates else (sorted(dates_found)[0] if dates_found else "")

        # 1a-extra. Pivoted date-column bloodwork spreadsheets (e.g. Bloodwork.xlsx)
        if doc_text.strip():
            for mm in _extract_pivoted_matrix_measurements(doc_text):
                key = (mm["date"], _normalize_param_key(mm["parameter"]), mm["value"].lower())
                if key not in seen_meas:
                    seen_meas.add(key)
                    measurements.append(mm)
                    if mm["date"]:
                        dates_found.add(mm["date"])

            # 1a-extra2. General lab PDF key-value / structured result rows (ERMI, oxidative, toxic panels)
            for lm in _extract_general_lab_pdf_measurements(doc_text, inferred_doc_date):
                key = (lm["date"], _normalize_param_key(lm["parameter"]), lm["value"].lower())
                if key not in seen_meas:
                    seen_meas.add(key)
                    measurements.append(lm)

        # 1b. Per-document theme & parameter-level evidence extraction (separating measurements vs qualitative vs general)
        detected_themes: dict[str, list[str]] = {}
        qualitative_findings: list[dict[str, Any]] = []
        general_mentions: list[dict[str, Any]] = []

        if doc_text.strip():
            for theme, patterns in signal_catalog.items():
                matched = [label for label, pat in patterns if pat.search(doc_text)]
                if not matched:
                    continue
                ev_list = evidence_extractor(theme, [doc])
                personal_ev = [e for e in ev_list if e.get("evidence_type") in ("measurement", "qualitative_finding")]
                if personal_ev:
                    personal_blob = " ".join(
                        f"{e.get('parameter', '')} {e.get('snippet', '')}" for e in personal_ev
                    )
                    filtered = [
                        lbl for lbl in matched
                        if any((e.get("matched_label") or "") == lbl for e in personal_ev)
                        or any(pat.search(personal_blob) for l2, pat in patterns if l2 == lbl)
                    ]
                    if filtered:
                        detected_themes[theme] = filtered
                for ev in ev_list:
                    etype = ev.get("evidence_type")
                    param = ev.get("parameter") or ""
                    val = ev.get("measured_value") or ""
                    status_ref = ev.get("status_or_ref") or ""
                    snippet = ev.get("snippet") or ""
                    if etype == "measurement":
                        key = (inferred_doc_date, _normalize_param_key(param), val.lower())
                        if key not in seen_meas:
                            seen_meas.add(key)
                            measurements.append(
                                {
                                    "date": inferred_doc_date,
                                    "display_date": inferred_doc_date or "undated",
                                    "parameter": param,
                                    "value": val,
                                    "numeric_value": _parse_float(val),
                                    "status_or_ref": status_ref,
                                    "theme": theme,
                                    "snippet": snippet,
                                }
                            )
                    elif etype == "qualitative_finding":
                        qualitative_findings.append(
                            {
                                "date": inferred_doc_date,
                                "parameter": param,
                                "status_or_ref": status_ref,
                                "theme": theme,
                                "snippet": snippet,
                            }
                        )
                    else:
                        general_mentions.append(
                            {
                                "parameter": param,
                                "theme": theme,
                                "snippet": snippet,
                            }
                        )

        dt_info = get_document_type_info(getattr(doc, "document_type", None))
        payload = {
            "schema_version": "1.0",
            "stage": "step1_document_extraction",
            "extracted_at": extracted_at,
            "document_name": doc_name,
            "file_format": getattr(doc, "file_format", ""),
            "origin": getattr(doc, "origin", ""),
            "source_url": getattr(doc, "source_url", ""),
            "status": getattr(doc, "status", ""),
            "document_type": dt_info["id"],
            "document_type_label": dt_info["label"],
            "document_type_source": getattr(doc, "document_type_source", "default"),
            "priority_rank": int(getattr(doc, "priority_rank", 10) or 10),
            "from_cache": bool(getattr(doc, "from_cache", False)),
            "ignored_quotes_applied": list(getattr(doc, "ignored_quotes_applied", []) or []),
            "ignored_sections_applied": list(getattr(doc, "ignored_sections_applied", []) or []),
            "ignored_pages_applied": list(getattr(doc, "ignored_pages_applied", []) or []),
            "dates_found": sorted(dates_found),
            "alsfrs_scores": alsfrs_scores,
            "measurements": measurements,
            "treatments": treatments,
            "events": dated_events,
            "qualitative_findings": qualitative_findings,
            "general_mentions": general_mentions,
            "detected_themes": detected_themes,
            "content_summary": list(getattr(doc, "content_summary", []) or []),
        }

        out_path = step1_dir / _safe_filename(doc_name, idx)
        out_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
        written_paths.append(out_path)

    return written_paths


def run_step2_build_virtual_timeline(
    *,
    pipeline_dir: Path = DEFAULT_PIPELINE_DIR,
    gemini_client: Any = None,
    use_ai: bool = False,
    api_key_override: str | None = None,
    model_override: str | None = None,
) -> tuple[dict[str, Any], Path]:
    """Stage 2: Read all Stage-1 document JSONs and merge them onto one virtual chronological timeline."""
    step1_dir = pipeline_dir / "step1_documents"
    step2_dir = pipeline_dir / "step2_timeline"
    step2_dir.mkdir(parents=True, exist_ok=True)

    timeline_entries: list[dict[str, Any]] = []
    undated_findings: list[dict[str, Any]] = []
    series_buckets: dict[str, dict[str, Any]] = {}
    source_docs: list[str] = []

    # Pre-read Stage-1 JSONs so optional AI canonicalizer can harmonize multilingual synonyms in one call
    loaded_docs: list[tuple[str, dict[str, Any]]] = []
    raw_param_names: list[str] = []
    for json_path in sorted(step1_dir.glob("*.json")):
        try:
            doc_data = json.loads(json_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            continue
        doc_name = str(doc_data.get("document_name") or json_path.name)
        loaded_docs.append((doc_name, doc_data))
        for meas in doc_data.get("measurements") or []:
            p_nm = str(meas.get("parameter") or "").strip()
            if p_nm:
                raw_param_names.append(p_nm)

    ai_alias_map = _canonicalize_parameter_names_with_ai(
        raw_param_names,
        gemini_client=gemini_client,
        use_ai=use_ai,
        api_key_override=api_key_override,
        model_override=model_override,
    )

    def _add_to_series(
        *,
        param_display: str,
        entry_date: str,
        value: str,
        numeric_value: float | None,
        status_or_ref: str,
        source_doc: str,
        snippet: str,
        ref_low: float | None = None,
        ref_high: float | None = None,
        document_type: str = "background_reference",
        document_type_label: str = "Background / Reference / Other",
        priority_rank: int = 10,
    ) -> None:
        canon = _normalize_param_key(param_display, ai_alias_map=ai_alias_map)
        conv_num, canon_unit, was_converted = _convert_to_canonical_unit(canon, numeric_value, value)
        # Apply the exact same unit conversion factor to reference bounds if present
        conv_ref_low = ref_low
        conv_ref_high = ref_high
        if ref_low is not None:
            rl_c, _, _ = _convert_to_canonical_unit(canon, ref_low, value)
            if rl_c is not None:
                conv_ref_low = rl_c
        if ref_high is not None:
            rh_c, _, _ = _convert_to_canonical_unit(canon, ref_high, value)
            if rh_c is not None:
                conv_ref_high = rh_c
        display_label = _CANONICAL_DISPLAY_LABELS.get(canon, param_display)
        if canon not in series_buckets:
            series_buckets[canon] = {
                "parameter_key": canon,
                "parameter_label": display_label,
                "points": [],
                "source_documents": [],
                "original_names": [],
                "ref_low": None,
                "ref_high": None,
                "ref_unit": "",
            }
        bucket = series_buckets[canon]
        if conv_ref_low is not None and bucket["ref_low"] is None:
            bucket["ref_low"] = conv_ref_low
            bucket["ref_unit"] = canon_unit
        if conv_ref_high is not None and bucket["ref_high"] is None:
            bucket["ref_high"] = conv_ref_high
            if not bucket["ref_unit"]:
                bucket["ref_unit"] = canon_unit
        if param_display and param_display not in bucket["original_names"]:
            bucket["original_names"].append(param_display)
        if source_doc and source_doc not in bucket["source_documents"]:
            bucket["source_documents"].append(source_doc)
        display_val = (
            f"{_format_clean_num(conv_num)} {canon_unit} (orig: {value})"
            if was_converted and conv_num is not None and canon_unit
            else value
        )
        bucket["points"].append(
            {
                "date": entry_date,
                "value": display_val,
                "raw_value": value,
                "numeric_value": conv_num,
                "unit": canon_unit,
                "unit_converted": was_converted,
                "status_or_ref": status_or_ref,
                "source_document": source_doc,
                "document_type": document_type,
                "document_type_label": document_type_label,
                "priority_rank": int(priority_rank),
                "snippet": snippet,
            }
        )

    for doc_name, doc_data in loaded_docs:
        source_docs.append(doc_name)
        dt_info = get_document_type_info(doc_data.get("document_type"))
        doc_type_id = dt_info["id"]
        doc_type_label = dt_info["label"]
        doc_priority_rank = int(doc_data.get("priority_rank") or 10)

        for sc in doc_data.get("alsfrs_scores") or []:
            d_str = str(sc.get("date") or "")
            val_str = str(sc.get("value") or (f"{sc.get('score')}/48" if sc.get("score") is not None else ""))
            num_val = _parse_float(sc.get("score"))
            entry = {
                "date": d_str,
                "display_date": sc.get("display_date") or d_str,
                "kind": "alsfrs",
                "parameter": "ALSFRS-R",
                "value": val_str,
                "numeric_value": num_val,
                "status_or_ref": "",
                "source_document": doc_name,
                "document_type": doc_type_id,
                "document_type_label": doc_type_label,
                "priority_rank": doc_priority_rank,
                "snippet": sc.get("excerpt") or "",
            }
            if d_str:
                timeline_entries.append(entry)
            else:
                undated_findings.append(entry)
            _add_to_series(
                param_display="ALSFRS-R",
                entry_date=d_str,
                value=val_str,
                numeric_value=num_val,
                status_or_ref="",
                source_doc=doc_name,
                snippet=sc.get("excerpt") or "",
                ref_low=0.0,
                ref_high=48.0,
                document_type=doc_type_id,
                document_type_label=doc_type_label,
                priority_rank=doc_priority_rank,
            )

        for meas in doc_data.get("measurements") or []:
            d_str = str(meas.get("date") or "")
            param = str(meas.get("parameter") or "")
            val_str = str(meas.get("value") or "")
            num_val = meas.get("numeric_value") if meas.get("numeric_value") is not None else _parse_float(val_str)
            status_ref = str(meas.get("status_or_ref") or "")
            entry = {
                "date": d_str,
                "display_date": meas.get("display_date") or d_str or "undated",
                "kind": "measurement",
                "parameter": param,
                "value": val_str,
                "numeric_value": num_val,
                "status_or_ref": status_ref,
                "theme": meas.get("theme") or "",
                "source_document": doc_name,
                "document_type": doc_type_id,
                "document_type_label": doc_type_label,
                "priority_rank": doc_priority_rank,
                "snippet": meas.get("snippet") or "",
            }
            if d_str:
                timeline_entries.append(entry)
            else:
                undated_findings.append(entry)
            _add_to_series(
                param_display=param,
                entry_date=d_str,
                value=val_str,
                numeric_value=num_val,
                status_or_ref=status_ref,
                source_doc=doc_name,
                snippet=meas.get("snippet") or "",
                ref_low=meas.get("ref_low"),
                ref_high=meas.get("ref_high"),
                document_type=doc_type_id,
                document_type_label=doc_type_label,
                priority_rank=doc_priority_rank,
            )

        for tr in doc_data.get("treatments") or []:
            d_str = str(tr.get("date") or "")
            entry = {
                "date": d_str,
                "display_date": tr.get("display_date") or d_str,
                "end_date": tr.get("end_date") or "",
                "kind": "treatment",
                "parameter": tr.get("label") or "",
                "value": tr.get("value") or "",
                "numeric_value": None,
                "status_or_ref": "",
                "source_document": doc_name,
                "snippet": tr.get("excerpt") or "",
            }
            if d_str:
                timeline_entries.append(entry)
            else:
                undated_findings.append(entry)

        for ev in doc_data.get("events") or []:
            d_str = str(ev.get("date") or "")
            entry = {
                "date": d_str,
                "display_date": ev.get("display_date") or d_str,
                "end_date": ev.get("end_date") or "",
                "kind": "event",
                "parameter": ev.get("label") or "",
                "value": ev.get("value") or "",
                "numeric_value": None,
                "status_or_ref": "",
                "source_document": doc_name,
                "snippet": ev.get("excerpt") or "",
            }
            if d_str:
                timeline_entries.append(entry)
            else:
                undated_findings.append(entry)

        for qf in doc_data.get("qualitative_findings") or []:
            d_str = str(qf.get("date") or "")
            entry = {
                "date": d_str,
                "display_date": d_str or "undated",
                "kind": "qualitative_finding",
                "parameter": qf.get("parameter") or "",
                "value": "",
                "numeric_value": None,
                "status_or_ref": qf.get("status_or_ref") or "",
                "theme": qf.get("theme") or "",
                "source_document": doc_name,
                "snippet": qf.get("snippet") or "",
            }
            if d_str:
                timeline_entries.append(entry)
            else:
                undated_findings.append(entry)

    # Resolve same-date conflicts for ALSFRS-R and measurements by keeping only the highest-priority document type
    best_rank_by_date_param: dict[tuple[str, str, str], int] = {}
    for entry in timeline_entries:
        kind = str(entry.get("kind") or "")
        d_str = str(entry.get("date") or "")
        if kind in ("alsfrs", "measurement") and d_str:
            canon_p = "alsfrs_r" if kind == "alsfrs" else _normalize_param_key(str(entry.get("parameter") or ""), ai_alias_map=ai_alias_map)
            rk = int(entry.get("priority_rank") or 10)
            key = (kind, canon_p, d_str)
            if key not in best_rank_by_date_param or rk < best_rank_by_date_param[key]:
                best_rank_by_date_param[key] = rk

    resolved_timeline_entries: list[dict[str, Any]] = []
    priority_conflicts_resolved = 0
    for entry in timeline_entries:
        kind = str(entry.get("kind") or "")
        d_str = str(entry.get("date") or "")
        if kind in ("alsfrs", "measurement") and d_str:
            canon_p = "alsfrs_r" if kind == "alsfrs" else _normalize_param_key(str(entry.get("parameter") or ""), ai_alias_map=ai_alias_map)
            rk = int(entry.get("priority_rank") or 10)
            if rk > best_rank_by_date_param[(kind, canon_p, d_str)]:
                priority_conflicts_resolved += 1
                continue
        resolved_timeline_entries.append(entry)
    timeline_entries = resolved_timeline_entries
    timeline_entries.sort(key=lambda e: (e.get("date") or "9999-99-99", int(e.get("priority_rank") or 10), e.get("kind") or "", e.get("parameter") or ""))

    # Build finalized parameter_series with priority-based conflict resolution and trend calculation
    parameter_series: list[dict[str, Any]] = []
    for bucket in series_buckets.values():
        pts = sorted(bucket["points"], key=lambda p: (p.get("date") or "9999-99-99", int(p.get("priority_rank") or 10)))
        # Same-date conflict resolution: keep only points from the highest-priority document type per date
        best_rank_per_date: dict[str, int] = {}
        for p in pts:
            d_str = str(p.get("date") or "")
            if d_str:
                rk = int(p.get("priority_rank") or 10)
                if d_str not in best_rank_per_date or rk < best_rank_per_date[d_str]:
                    best_rank_per_date[d_str] = rk

        dedup_pts: list[dict[str, Any]] = []
        seen_p: set[tuple[str, str, str]] = set()
        for p in pts:
            d_str = str(p.get("date") or "")
            if d_str and int(p.get("priority_rank") or 10) > best_rank_per_date[d_str]:
                continue
            pk = (d_str, str(p.get("value") or "").lower(), str(p.get("source_document") or ""))
            if pk not in seen_p:
                seen_p.add(pk)
                dedup_pts.append(p)

        numeric_pts = [p for p in dedup_pts if isinstance(p.get("numeric_value"), (int, float))]
        distinct_units = sorted({
            _normalize_unit_key(str(p.get("unit") or ""))
            for p in numeric_pts
            if str(p.get("unit") or "").strip()
        })
        any_converted = any(bool(p.get("unit_converted")) for p in numeric_pts)
        unit_warning = ""
        if len(distinct_units) > 1:
            unit_warning = f"Mixed incompatible units ({', '.join(distinct_units)}) — values not directly comparable"

        trend = "single_point"
        delta: float | None = None
        if unit_warning:
            trend = "mixed_units"
        elif len(numeric_pts) >= 2:
            first_v = float(numeric_pts[0]["numeric_value"])
            last_v = float(numeric_pts[-1]["numeric_value"])
            delta = round(last_v - first_v, 3)
            if delta > 0:
                trend = "increasing"
            elif delta < 0:
                trend = "decreasing"
            else:
                trend = "stable"
        elif not numeric_pts:
            trend = "non_numeric"

        ref_low = bucket.get("ref_low")
        ref_high = bucket.get("ref_high")
        if ref_low is None and isinstance(ref_high, (int, float)) and ref_high > 0:
            ref_low = 0.0

        parameter_series.append(
            {
                "parameter_key": bucket["parameter_key"],
                "parameter_label": bucket["parameter_label"],
                "original_names": bucket.get("original_names") or [bucket["parameter_label"]],
                "measurement_count": len(dedup_pts),
                "cross_study": len(bucket["source_documents"]) > 1,
                "source_documents": bucket["source_documents"],
                "unit_converted": any_converted,
                "unit_warning": unit_warning,
                "ref_low": ref_low,
                "ref_high": ref_high,
                "ref_unit": bucket.get("ref_unit") or "",
                "trend": trend,
                "delta": delta,
                "points": dedup_pts,
            }
        )

    parameter_series.sort(
        key=lambda s: (s["measurement_count"] >= 2, s["cross_study"], s["measurement_count"]),
        reverse=True,
    )

    virtual_timeline = {
        "schema_version": "1.0",
        "stage": "step2_virtual_timeline",
        "generated_at": datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC"),
        "source_documents": source_docs,
        "priority_conflicts_resolved": priority_conflicts_resolved,
        "dated_entry_count": len(timeline_entries),
        "undated_finding_count": len(undated_findings),
        "parameter_series": parameter_series,
        "timeline_entries": timeline_entries,
        "undated_findings": undated_findings,
    }

    out_path = step2_dir / "virtual_timeline.json"
    out_path.write_text(json.dumps(virtual_timeline, ensure_ascii=False, indent=2), encoding="utf-8")
    return virtual_timeline, out_path


def run_step3_evaluate_timeline(
    *,
    pipeline_dir: Path = DEFAULT_PIPELINE_DIR,
) -> tuple[dict[str, Any], Path]:
    """Stage 3: Read Stage-2 virtual timeline and evaluate cross-study evolutions & temporal correlations."""
    step2_path = pipeline_dir / "step2_timeline" / "virtual_timeline.json"
    step3_dir = pipeline_dir / "step3_evaluation"
    step3_dir.mkdir(parents=True, exist_ok=True)

    virtual_timeline = json.loads(step2_path.read_text(encoding="utf-8"))
    entries = virtual_timeline.get("timeline_entries") or []
    series_list = virtual_timeline.get("parameter_series") or []

    # 1. Cross-study & multi-point parameter evolutions + chart series
    parameter_evolutions: list[dict[str, Any]] = []
    chart_series: list[dict[str, Any]] = []
    for s in series_list:
        pts = s.get("points") or []
        if not pts:
            continue
        first_p, last_p = pts[0], pts[-1]
        abnormal_flags = [
            str(p.get("status_or_ref"))
            for p in pts
            if p.get("status_or_ref")
        ]
        param_label = str(s.get("parameter_label") or "")
        parameter_evolutions.append(
            {
                "parameter": param_label,
                "measurement_count": s.get("measurement_count", len(pts)),
                "cross_study": bool(s.get("cross_study")),
                "trend": s.get("trend", "single_point"),
                "delta": s.get("delta"),
                "unit_converted": bool(s.get("unit_converted")),
                "unit_warning": str(s.get("unit_warning") or ""),
                "first_date": first_p.get("date") or "undated",
                "first_value": first_p.get("value") or "",
                "latest_date": last_p.get("date") or "undated",
                "latest_value": last_p.get("value") or "",
                "status_flags": list(dict.fromkeys(abnormal_flags))[:4],
                "source_documents": s.get("source_documents") or [],
            }
        )

        # Build clean chronological numeric series for interactive multi-parameter comparison chart
        if s.get("trend") == "mixed_units":
            continue
        by_date: dict[str, dict[str, Any]] = {}
        for p in pts:
            d_str = str(p.get("date") or "")
            num_v = p.get("numeric_value")
            if _parse_iso_date(d_str) and isinstance(num_v, (int, float)):
                by_date[d_str] = {
                    "date": d_str,
                    "value": str(p.get("value") or num_v),
                    "numeric_value": round(float(num_v), 4),
                    "source_document": str(p.get("source_document") or ""),
                }
        if len(by_date) >= 2:
            clean_pts = [by_date[d] for d in sorted(by_date.keys())]
            chart_series.append(
                {
                    "parameter": param_label,
                    "is_alsfrs": param_label.strip().upper().startswith("ALSFRS"),
                    "cross_study": bool(s.get("cross_study")),
                    "trend": str(s.get("trend") or ""),
                    "ref_low": s.get("ref_low"),
                    "ref_high": s.get("ref_high"),
                    "ref_unit": str(s.get("ref_unit") or ""),
                    "points": clean_pts,
                }
            )

    # 2. Separate constant / ongoing background treatments from period-specific changes
    alsfrs_entries = [
        e for e in entries
        if e.get("kind") == "alsfrs" and isinstance(e.get("numeric_value"), (int, float)) and _parse_iso_date(e.get("date"))
    ]
    non_alsfrs = [
        e for e in entries
        if e.get("kind") != "alsfrs" and _parse_iso_date(e.get("date"))
    ]

    background_treatments: list[dict[str, str]] = []
    seen_bg: set[str] = set()
    for other in non_alsfrs:
        end_raw = str(other.get("end_date") or "").strip()
        is_ongoing = end_raw.lower() == "ongoing"
        d_start = _parse_iso_date(other.get("date"))
        d_end = _parse_iso_date(end_raw) if end_raw and not is_ongoing else None
        is_long_standing = is_ongoing or (d_start and d_end and (d_end - d_start).days > 180)
        if is_long_standing:
            lbl = str(other.get("parameter") or "").strip()
            val = str(other.get("value") or "").strip()
            tag = f"{lbl} ({val})" if val and val.lower() not in lbl.lower() else lbl
            if tag and tag.lower() not in seen_bg:
                seen_bg.add(tag.lower())
                background_treatments.append(
                    {
                        "label": tag,
                        "started": str(other.get("date") or ""),
                        "end_date": "ongoing" if is_ongoing else end_raw,
                    }
                )

    # 3. Temporal co-occurrences between ALSFRS-R changes and concurrent changes/events
    temporal_correlations: list[dict[str, Any]] = []
    for idx in range(1, len(alsfrs_entries)):
        prev_e, curr_e = alsfrs_entries[idx - 1], alsfrs_entries[idx]
        step = round(float(curr_e["numeric_value"]) - float(prev_e["numeric_value"]), 1)
        if step <= 0 and step > -2.0:
            continue  # focus on upward steps (>0) or notable drops (<=-2)
        d_prev = _parse_iso_date(prev_e["date"])
        d_curr = _parse_iso_date(curr_e["date"])
        if not d_prev or not d_curr:
            continue

        co_items: list[str] = []
        for other in non_alsfrs:
            d_other = _parse_iso_date(other.get("date"))
            if not d_other:
                continue
            end_raw = str(other.get("end_date") or "").strip()
            is_ongoing = end_raw.lower() == "ongoing"
            d_end = _parse_iso_date(end_raw) if end_raw and not is_ongoing else None
            is_long_standing = is_ongoing or (d_end is not None and (d_end - d_other).days > 180)

            lbl = str(other.get("parameter") or "").strip()
            val = str(other.get("value") or "").strip()
            base_tag = f"{lbl} ({val})" if val and val.lower() not in lbl.lower() else lbl
            if not base_tag:
                continue

            matched_tag = ""
            if is_long_standing:
                # Constant/ongoing background factors are only relevant to a specific ALSFRS-R change
                # when they actually STARTED or STOPPED around that period (not repeated on every later step).
                started_near = (d_prev <= d_other <= d_curr) or (0 <= (d_curr - d_other).days <= 60)
                stopped_near = d_end is not None and ((d_prev <= d_end <= d_curr) or (0 <= (d_curr - d_end).days <= 60))
                if started_near:
                    matched_tag = f"Started: {base_tag}"
                elif stopped_near:
                    matched_tag = f"Stopped: {base_tag}"
            elif d_end is not None:
                if d_other <= d_curr and d_end >= d_prev:
                    matched_tag = base_tag
            else:
                if (d_prev <= d_other <= d_curr) or abs((d_curr - d_other).days) <= 45:
                    matched_tag = base_tag

            if matched_tag and matched_tag not in co_items:
                co_items.append(matched_tag)
            if len(co_items) >= 5:
                break

        direction = "upward_step" if step > 0 else "notable_drop"
        temporal_correlations.append(
            {
                "direction": direction,
                "start_date": prev_e["date"],
                "end_date": curr_e["date"],
                "period": f"{prev_e['date']} → {curr_e['date']}",
                "alsfrs_change": f"{prev_e['numeric_value']:g} → {curr_e['numeric_value']:g} ({step:+g})",
                "concurrent_factors": co_items,
                "caveat": "Temporal co-occurrence on the timeline does not prove causation; review with your ALS care team.",
            }
        )

    dated_entry_counts = {
        "alsfrs": sum(1 for e in entries if e.get("kind") == "alsfrs"),
        "measurements": sum(1 for e in entries if e.get("kind") == "measurement"),
        "events": sum(1 for e in entries if e.get("kind") == "event"),
        "treatments": sum(1 for e in entries if e.get("kind") == "treatment"),
    }

    # 4. Statistical Spearman rank correlations between multi-point biomarkers and interpolated ALSFRS-R
    alsfrs_known_pts: list[tuple[date, float]] = []
    alsfrs_by_d: dict[date, float] = {}
    for ae in alsfrs_entries:
        ad = _parse_iso_date(ae.get("date"))
        if ad is not None:
            alsfrs_by_d[ad] = float(ae["numeric_value"])
    alsfrs_known_pts = sorted(alsfrs_by_d.items(), key=lambda t: t[0])

    parameter_alsfrs_correlations: list[dict[str, Any]] = []
    all_corr_by_param: dict[str, float] = {}
    if len(alsfrs_known_pts) >= 4:
        first_als_d = alsfrs_known_pts[0][0]
        last_als_d = alsfrs_known_pts[-1][0]
        for s in series_list:
            param_label = str(s.get("parameter_label") or "")
            if param_label.strip().upper().startswith("ALSFRS") or s.get("trend") == "mixed_units":
                continue
            by_d: dict[date, float] = {}
            for p in s.get("points") or []:
                pd_obj = _parse_iso_date(p.get("date"))
                num_v = p.get("numeric_value")
                if pd_obj is not None and isinstance(num_v, (int, float)):
                    # Only pair measurements within the ALSFRS-R observation window (+-30 days)
                    if (first_als_d - pd_obj).days <= 30 and (pd_obj - last_als_d).days <= 30:
                        by_d[pd_obj] = float(num_v)
            if len(by_d) < 4:
                continue
            paired_dates = sorted(by_d.keys())
            xs: list[float] = []
            ys: list[float] = []
            for pd_obj in paired_dates:
                interp = _interpolate_alsfrs_integer(pd_obj, alsfrs_known_pts)
                if interp is not None:
                    xs.append(by_d[pd_obj])
                    ys.append(float(interp))
            rho = _spearman_rank_correlation(xs, ys)
            if rho is None:
                continue
            all_corr_by_param[param_label.lower()] = rho
            if abs(rho) < 0.40:
                continue
            strength = "strong" if abs(rho) >= 0.65 else "moderate"
            direction = "positive" if rho > 0 else "negative"
            parameter_alsfrs_correlations.append(
                {
                    "parameter": param_label,
                    "rho": rho,
                    "n_points": len(xs),
                    "strength": strength,
                    "direction": direction,
                    "period": f"{paired_dates[0].isoformat()} → {paired_dates[-1].isoformat()}",
                    "unit_converted": bool(s.get("unit_converted")),
                    "caveat": "Exploratory rank correlation only — correlation does not imply causation.",
                }
            )
        parameter_alsfrs_correlations.sort(key=lambda c: (-abs(c["rho"]), -c["n_points"]))

    # Finalize chart_series order strictly by |rho| (strongest positive or negative correlation first,
    # right after ALSFRS-R), attaching rho to each series for display in the interactive legend index.
    for cs in chart_series:
        rho_val = all_corr_by_param.get(cs["parameter"].lower())
        cs["rho"] = rho_val
    chart_series.sort(
        key=lambda cs: (
            0 if cs["is_alsfrs"] else 1,
            0 if cs["rho"] is not None else 1,
            -abs(float(cs["rho"])) if cs["rho"] is not None else 0.0,
            0 if cs["cross_study"] else 1,
            -len(cs["points"]),
            cs["parameter"].lower(),
        )
    )

    evaluation = {
        "schema_version": "1.0",
        "stage": "step3_timeline_evaluation",
        "generated_at": datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC"),
        "parameter_evolutions": parameter_evolutions[:15],
        "chart_series": chart_series,
        "dated_entry_counts": dated_entry_counts,
        "multi_point_parameter_count": sum(1 for p in parameter_evolutions if p["measurement_count"] >= 2),
        "cross_study_parameter_count": sum(1 for p in parameter_evolutions if p["cross_study"]),
        "background_treatments": background_treatments[:10],
        "temporal_correlations": temporal_correlations,
        "parameter_alsfrs_correlations": parameter_alsfrs_correlations[:10],
    }

    out_path = step3_dir / "timeline_evaluation.json"
    out_path.write_text(json.dumps(evaluation, ensure_ascii=False, indent=2), encoding="utf-8")

    # Also export unified Google Sheets-compatible CSV (comma-separated, UTF-8 with BOM)
    csv_path = export_timeline_csv(virtual_timeline=virtual_timeline, step3_dir=step3_dir)
    evaluation["csv_export_path"] = str(csv_path)
    out_path.write_text(json.dumps(evaluation, ensure_ascii=False, indent=2), encoding="utf-8")
    return evaluation, out_path


def _interpolate_alsfrs_integer(
    target_date: date,
    known_points: list[tuple[date, float]],
) -> int | None:
    """Return rounded integer ALSFRS-R for `target_date` via exact match or linear interpolation between known scores."""
    if not known_points:
        return None
    for d, val in known_points:
        if d == target_date:
            return int(round(val))
    # Find nearest surrounding known points (d0 < target_date < d1)
    prev_pt: tuple[date, float] | None = None
    next_pt: tuple[date, float] | None = None
    for d, val in known_points:
        if d < target_date:
            prev_pt = (d, val)
        elif d > target_date and next_pt is None:
            next_pt = (d, val)
            break
    if prev_pt is None or next_pt is None:
        return None
    d0, v0 = prev_pt
    d1, v1 = next_pt
    span_days = (d1 - d0).days
    if span_days <= 0:
        return int(round(v0))
    ratio = (target_date - d0).days / span_days
    interp = v0 + (v1 - v0) * ratio
    return int(round(interp))


def export_timeline_csv(
    *,
    virtual_timeline: dict[str, Any],
    step3_dir: Path,
) -> Path:
    """Export unified virtual timeline to a Google Sheets-ready CSV (comma-separated, UTF-8-SIG).

    Columns:
    1. Datum (YYYY-MM-DD)
    2. Bron (filename only, without directory path)
    3. ALSFRS-R (integer; linearly interpolated & rounded to whole integer when other columns are filled)
    4. Tekstuele zaken (non-quantifiable items / short notes)
    5..N: Quantified measurements (blood values, pALS metrics, environmental measurements)
    N+1..M: Period-based columns (treatments / ongoing periods populated with the active value on each day)
    """
    entries = virtual_timeline.get("timeline_entries") or []

    # 1. Collect known dated ALSFRS-R scores (sorted by date, averaging multiple on same day if any)
    alsfrs_by_day: dict[date, list[float]] = {}
    for e in entries:
        if e.get("kind") == "alsfrs" and isinstance(e.get("numeric_value"), (int, float)):
            d = _parse_iso_date(e.get("date"))
            if d:
                alsfrs_by_day.setdefault(d, []).append(float(e["numeric_value"]))
    known_alsfrs: list[tuple[date, float]] = sorted(
        (d, sum(vals) / len(vals)) for d, vals in alsfrs_by_day.items()
    )

    # 2. Identify all unique dated rows, measurement columns, and period columns
    row_dates: set[date] = set()
    sources_by_day: dict[date, list[str]] = {}
    text_by_day: dict[date, list[str]] = {}
    meas_by_day: dict[date, dict[str, str]] = {}
    measurement_cols: list[str] = []
    measurement_col_set: set[str] = set()

    # Period records: list of (col_name, start_date, end_date_or_None_if_ongoing, active_value, source_basename)
    period_records: list[tuple[str, date, date | None, str, str]] = []
    period_cols: list[str] = []
    period_col_set: set[str] = set()

    for e in entries:
        d = _parse_iso_date(e.get("date"))
        if not d:
            continue
        row_dates.add(d)
        raw_src = str(e.get("source_document") or "").strip()
        src_basename = Path(raw_src.replace("\\", "/")).name if raw_src else ""
        if src_basename:
            src_list = sources_by_day.setdefault(d, [])
            if src_basename not in src_list:
                src_list.append(src_basename)

        kind = str(e.get("kind") or "")
        param = str(e.get("parameter") or "").strip()
        val = str(e.get("value") or "").strip()
        status_ref = str(e.get("status_or_ref") or "").strip()
        end_raw = str(e.get("end_date") or "").strip()

        if kind == "alsfrs":
            continue

        # Period-driven item (has end_date / ongoing, or is a treatment with duration)
        if end_raw:
            is_ongoing = end_raw.lower() in ("ongoing", "now", "heden", "nu", "present", "current")
            d_end = None if is_ongoing else _parse_iso_date(end_raw)
            col_name = param or "Periode"
            if col_name not in period_col_set:
                period_col_set.add(col_name)
                period_cols.append(col_name)
            active_val = val if (val and val.lower() not in ("mentioned / logged", "period")) else "Actief"
            period_records.append((col_name, d, d_end, active_val, src_basename))
            if d_end:
                row_dates.add(d_end)
            continue

        # Quantified measurement (blood values, pALS metrics, environmental measurements)
        if kind == "measurement" and param:
            if _normalize_param_key(param) == "alsfrs-r":
                continue
            if param not in measurement_col_set:
                measurement_col_set.add(param)
                measurement_cols.append(param)
            cell_val = val
            if status_ref and status_ref.lower() not in cell_val.lower():
                cell_val = f"{cell_val} ({status_ref})" if cell_val else status_ref
            meas_by_day.setdefault(d, {})[param] = cell_val
            continue

        # Non-quantifiable textual items (qualitative findings, point events, single-day treatment notes)
        note_parts = [param] if param else []
        if val and val.lower() not in ("mentioned / logged", (param or "").lower()):
            note_parts.append(val)
        if status_ref and status_ref.lower() not in " ".join(note_parts).lower():
            note_parts.append(f"({status_ref})")
        note_text = " ".join(note_parts).strip()
        if note_text:
            tlist = text_by_day.setdefault(d, [])
            if note_text not in tlist:
                tlist.append(note_text)

    # Deduplicate column names if a period column shares a name with a measurement column
    final_period_cols: list[tuple[str, str]] = []  # (orig_name, header_name)
    for pc in period_cols:
        header = f"{pc} (periode)" if pc in measurement_col_set else pc
        final_period_cols.append((pc, header))

    headers = ["Datum", "ALSFRS-R", "Tekstuele zaken", *measurement_cols, *[h for _, h in final_period_cols], "Bron"]

    csv_path = step3_dir / "als_timeline_export.csv"
    with csv_path.open("w", encoding="utf-8-sig", newline="") as fh:
        writer = csv.writer(fh, delimiter=",", quoting=csv.QUOTE_MINIMAL)
        writer.writerow(headers)

        for d in sorted(row_dates):
            day_sources = list(sources_by_day.get(d, []))
            day_text = " | ".join(text_by_day.get(d, []))
            day_meas = meas_by_day.get(d, {})

            # Evaluate active period values for this day
            day_periods: dict[str, str] = {}
            for col_name, p_start, p_end, active_val, p_src in period_records:
                if p_start <= d and (p_end is None or d <= p_end):
                    day_periods[col_name] = active_val
                    if p_src and p_src not in day_sources:
                        day_sources.append(p_src)

            has_other_data = bool(day_text or day_meas or day_periods)
            exact_alsfrs = d in alsfrs_by_day
            alsfrs_int: int | None = None
            if exact_alsfrs or has_other_data:
                alsfrs_int = _interpolate_alsfrs_integer(d, known_alsfrs)

            row = [
                d.isoformat(),
                "" if alsfrs_int is None else str(alsfrs_int),
                day_text,
                *[day_meas.get(mc, "") for mc in measurement_cols],
                *[day_periods.get(orig_pc, "") for orig_pc, _ in final_period_cols],
                "; ".join(day_sources),
            ]
            writer.writerow(row)

    return csv_path
