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

import json
import re
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Any

from private_data.timeline_extractor import (
    DATE_RE,
    _normalize_date,
    extract_timeline_and_suggestions,
)

PRIVATE_DATA_DIR = Path(__file__).resolve().parent
PERSONAL_ROOT = PRIVATE_DATA_DIR.parent
DEFAULT_PIPELINE_DIR = PERSONAL_ROOT / "data" / "pipeline"

_NUMERIC_EXTRACT_RE = re.compile(r"(-?\d+(?:[.,]\d+)?)")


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


def _normalize_param_key(name: str) -> str:
    low = re.sub(r"\([^)]*\)", "", name or "").strip().lower()
    low = re.sub(r"\s+", " ", low)
    aliases = {
        "kwik": "mercury",
        "hg": "mercury",
        "mercury": "mercury",
        "lood": "lead",
        "pb": "lead",
        "gewicht": "body weight",
        "weight": "body weight",
        "body weight": "body weight",
        "vit d": "vitamin d",
        "vitamine d": "vitamin d",
        "vitamin d": "vitamin d",
        "fvc": "lung function (fvc)",
        "svc": "lung function (fvc)",
        "lung function": "lung function (fvc)",
        "luchtvochtigheid": "indoor humidity",
        "humidity": "indoor humidity",
        "alsfrs-r": "alsfrs-r",
        "alsfrs": "alsfrs-r",
    }
    for alias, canon in aliases.items():
        if low == alias or low.startswith(alias + " "):
            return canon
    return low or "unnamed parameter"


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

        # Also scan raw document text for explicit dates (e.g. lab report header date)
        if doc_text.strip():
            for dm in DATE_RE.finditer(doc_text):
                norm_d = _normalize_date(dm.group(1))
                if norm_d:
                    dates_found.add(norm_d)

        # Infer a fallback document date if the document has a single clear date (e.g. a lab report date)
        inferred_doc_date = sorted(dates_found)[0] if len(dates_found) == 1 else ""

        # 1b. Per-document theme & parameter-level evidence extraction (separating measurements vs qualitative vs general)
        detected_themes: dict[str, list[str]] = {}
        qualitative_findings: list[dict[str, Any]] = []
        general_mentions: list[dict[str, Any]] = []

        if doc_text.strip():
            for theme, patterns in signal_catalog.items():
                matched = [label for label, pat in patterns if pat.search(doc_text)]
                if not matched:
                    continue
                detected_themes[theme] = matched
                ev_list = evidence_extractor(theme, [doc])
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

        payload = {
            "schema_version": "1.0",
            "stage": "step1_document_extraction",
            "extracted_at": extracted_at,
            "document_name": doc_name,
            "file_format": getattr(doc, "file_format", ""),
            "origin": getattr(doc, "origin", ""),
            "source_url": getattr(doc, "source_url", ""),
            "status": getattr(doc, "status", ""),
            "from_cache": bool(getattr(doc, "from_cache", False)),
            "ignored_quotes_applied": list(getattr(doc, "ignored_quotes_applied", []) or []),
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
) -> tuple[dict[str, Any], Path]:
    """Stage 2: Read all Stage-1 document JSONs and merge them onto one virtual chronological timeline."""
    step1_dir = pipeline_dir / "step1_documents"
    step2_dir = pipeline_dir / "step2_timeline"
    step2_dir.mkdir(parents=True, exist_ok=True)

    timeline_entries: list[dict[str, Any]] = []
    undated_findings: list[dict[str, Any]] = []
    series_buckets: dict[str, dict[str, Any]] = {}
    source_docs: list[str] = []

    def _add_to_series(
        *,
        param_display: str,
        entry_date: str,
        value: str,
        numeric_value: float | None,
        status_or_ref: str,
        source_doc: str,
        snippet: str,
    ) -> None:
        canon = _normalize_param_key(param_display)
        if canon not in series_buckets:
            series_buckets[canon] = {
                "parameter_key": canon,
                "parameter_label": param_display,
                "points": [],
                "source_documents": [],
            }
        bucket = series_buckets[canon]
        if source_doc and source_doc not in bucket["source_documents"]:
            bucket["source_documents"].append(source_doc)
        bucket["points"].append(
            {
                "date": entry_date,
                "value": value,
                "numeric_value": numeric_value,
                "status_or_ref": status_or_ref,
                "source_document": source_doc,
                "snippet": snippet,
            }
        )

    for json_path in sorted(step1_dir.glob("*.json")):
        try:
            doc_data = json.loads(json_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            continue
        doc_name = str(doc_data.get("document_name") or json_path.name)
        source_docs.append(doc_name)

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

    timeline_entries.sort(key=lambda e: (e.get("date") or "9999-99-99", e.get("kind") or "", e.get("parameter") or ""))

    # Build finalized parameter_series with trend calculation
    parameter_series: list[dict[str, Any]] = []
    for bucket in series_buckets.values():
        pts = sorted(bucket["points"], key=lambda p: p.get("date") or "9999-99-99")
        # Deduplicate identical (date, value, source_document) points
        dedup_pts: list[dict[str, Any]] = []
        seen_p: set[tuple[str, str, str]] = set()
        for p in pts:
            pk = (str(p.get("date") or ""), str(p.get("value") or "").lower(), str(p.get("source_document") or ""))
            if pk not in seen_p:
                seen_p.add(pk)
                dedup_pts.append(p)

        numeric_pts = [p for p in dedup_pts if isinstance(p.get("numeric_value"), (int, float))]
        trend = "single_point"
        delta: float | None = None
        if len(numeric_pts) >= 2:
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

        parameter_series.append(
            {
                "parameter_key": bucket["parameter_key"],
                "parameter_label": bucket["parameter_label"],
                "measurement_count": len(dedup_pts),
                "cross_study": len(bucket["source_documents"]) > 1,
                "source_documents": bucket["source_documents"],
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

    # 1. Cross-study & multi-point parameter evolutions
    parameter_evolutions: list[dict[str, Any]] = []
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
        parameter_evolutions.append(
            {
                "parameter": s.get("parameter_label"),
                "measurement_count": s.get("measurement_count", len(pts)),
                "cross_study": bool(s.get("cross_study")),
                "trend": s.get("trend", "single_point"),
                "delta": s.get("delta"),
                "first_date": first_p.get("date") or "undated",
                "first_value": first_p.get("value") or "",
                "latest_date": last_p.get("date") or "undated",
                "latest_value": last_p.get("value") or "",
                "status_flags": list(dict.fromkeys(abnormal_flags))[:4],
                "source_documents": s.get("source_documents") or [],
            }
        )

    # 2. Temporal co-occurrences between ALSFRS-R changes and concurrent treatments/measurements/events
    alsfrs_entries = [
        e for e in entries
        if e.get("kind") == "alsfrs" and isinstance(e.get("numeric_value"), (int, float)) and _parse_iso_date(e.get("date"))
    ]
    non_alsfrs = [
        e for e in entries
        if e.get("kind") != "alsfrs" and _parse_iso_date(e.get("date"))
    ]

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
            d_end = _parse_iso_date(other.get("end_date")) if other.get("end_date") and other.get("end_date") != "ongoing" else None
            is_ongoing = str(other.get("end_date") or "").lower() == "ongoing"
            overlaps = False
            if is_ongoing and d_other <= d_curr:
                overlaps = True
            elif d_end and d_other <= d_curr and d_end >= d_prev:
                overlaps = True
            elif abs((d_curr - d_other).days) <= 90 or (d_prev <= d_other <= d_curr):
                overlaps = True

            if overlaps:
                lbl = str(other.get("parameter") or "").strip()
                val = str(other.get("value") or "").strip()
                tag = f"{lbl} ({val})" if val and val.lower() not in lbl.lower() else lbl
                if tag and tag not in co_items:
                    co_items.append(tag)
                if len(co_items) >= 5:
                    break

        direction = "upward_step" if step > 0 else "notable_drop"
        temporal_correlations.append(
            {
                "direction": direction,
                "period": f"{prev_e['date']} → {curr_e['date']}",
                "alsfrs_change": f"{prev_e['numeric_value']:g} → {curr_e['numeric_value']:g} ({step:+g})",
                "concurrent_factors": co_items,
                "caveat": "Temporal co-occurrence on the timeline does not prove causation; review with your ALS care team.",
            }
        )

    evaluation = {
        "schema_version": "1.0",
        "stage": "step3_timeline_evaluation",
        "generated_at": datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC"),
        "parameter_evolutions": parameter_evolutions[:15],
        "multi_point_parameter_count": sum(1 for p in parameter_evolutions if p["measurement_count"] >= 2),
        "cross_study_parameter_count": sum(1 for p in parameter_evolutions if p["cross_study"]),
        "temporal_correlations": temporal_correlations[:10],
    }

    out_path = step3_dir / "timeline_evaluation.json"
    out_path.write_text(json.dumps(evaluation, ensure_ascii=False, indent=2), encoding="utf-8")
    return evaluation, out_path
