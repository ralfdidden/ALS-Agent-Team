"""Per-document `.json` sidecar rules (e.g. `ignore` quotes, `ignore_sections`, `ignore_pages`) and timestamp-based file manifest cache.

Sidecar convention:
    Place a JSON file right next to any analyzed document by replacing its file
    extension with `.json` (e.g. `Labrapport_2025.pdf` -> `Labrapport_2025.json`,
    or `Notities.docx` -> `Notities.json`).

    Supported schema (v1):
    {
      "ignore": [
        "Exact or multi-line quote from the document to exclude from analysis"
      ],
      "ignore_sections": [
        "Heading of a section to exclude"
      ],
      "ignore_pages": [
        1,
        "4-6",
        10
      ],
      "document_type": "academic_als_center"
    }

File manifest cache:
    Stored strictly locally (gitignored) at `personal_agent/data/pipeline/file_manifest.json`.
    Tracks per-file timestamps, sizes, and sidecar hashes so unchanged files are reused
    without re-parsing/OCR unless the user enables `force_reanalyze` in the GUI.
"""

from __future__ import annotations

import hashlib
import json
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from private_data.pipeline import DEFAULT_PIPELINE_DIR

SIDECAR_SUFFIX = ".json"
DEFAULT_MANIFEST_PATH = DEFAULT_PIPELINE_DIR / "file_manifest.json"


def is_sidecar_file(path_or_name: str) -> bool:
    return path_or_name.replace("\\", "/").strip().lower().endswith(SIDECAR_SUFFIX)


def sidecar_candidate_keys(doc_path_or_name: str) -> tuple[str, str]:
    """Return lowercase normalized `(stem_json, full_name_json)` paths for a document."""
    norm = doc_path_or_name.replace("\\", "/").strip()
    p = Path(norm)
    parent = str(p.parent).replace("\\", "/")
    prefix = "" if parent in ("", ".") else parent + "/"
    stem = f"{prefix}{p.stem}{SIDECAR_SUFFIX}".lower()
    exact = f"{prefix}{p.name}{SIDECAR_SUFFIX}".lower()
    return stem, exact


def find_local_sidecar(file_path: Path) -> tuple[Path | None, str, str, bytes]:
    """Locate a sibling `.json` sidecar next to a local file on disk (e.g. `Lab.pdf` -> `Lab.json`)."""
    candidates = [
        file_path.with_suffix(SIDECAR_SUFFIX),
        file_path.with_name(file_path.name + SIDECAR_SUFFIX),
    ]
    for cand in candidates:
        if cand != file_path and cand.is_file():
            try:
                raw = cand.read_bytes()
                mtime = str(round(cand.stat().st_mtime, 3))
                digest = hashlib.sha256(raw).hexdigest()[:16]
                return cand, mtime, digest, raw
            except OSError:
                continue
    return None, "", "", b""


def find_mapped_sidecar(
    doc_name: str,
    sidecar_map: dict[str, tuple[bytes, str]],
) -> tuple[str, str, bytes]:
    """Locate a sidecar `.pals.json` from an uploaded/Drive in-memory map `{lower_path: (bytes, ts)}`."""
    for key in sidecar_candidate_keys(doc_name):
        if key in sidecar_map:
            raw, ts = sidecar_map[key]
            digest = hashlib.sha256(raw).hexdigest()[:16]
            return ts, digest, raw
    return "", "", b""


_MAX_PAGE_RANGE_SPAN = 10_000
_PAGE_RANGE_RE = re.compile(r"^\s*(\d+)\s*(?:-|\u2013|\u2014|\.\.)\s*(\d+)\s*$")


def parse_ignore_pages(val: Any) -> tuple[list[int], list[str]]:
    """Parse 1-based page numbers and contiguous page ranges for `ignore_pages`.

    Accepted forms:
      - Single integer or numeric string: `2`, `"2"`
      - Range string: `"4-6"`, `"4 - 6"`, `"4–6"`, `"4..6"`
      - Comma/semicolon-separated string: `"1, 4-6, 10"`
      - Object range: `{"from": 4, "to": 6}` or `{"start": 4, "end": 6}`
      - List containing any combination of the above.

    Returns `(sorted_unique_pages, error_messages)`.
    """
    if val is None or val == "" or val == []:
        return [], []

    items = val if isinstance(val, list) else [val]
    pages: set[int] = set()
    errors: list[str] = []

    def _add_single(num: int, raw_item: Any) -> None:
        if num < 1:
            errors.append(f"ignore_pages entry {raw_item!r} must be >= 1")
            return
        pages.add(num)

    def _add_range(start: int, end: int, raw_item: Any) -> None:
        if start < 1 or end < 1:
            errors.append(f"ignore_pages range {raw_item!r} must use page numbers >= 1")
            return
        if end < start:
            errors.append(f"ignore_pages range {raw_item!r} has end < start")
            return
        if (end - start) > _MAX_PAGE_RANGE_SPAN:
            errors.append(f"ignore_pages range {raw_item!r} exceeds maximum span of {_MAX_PAGE_RANGE_SPAN} pages")
            return
        pages.update(range(start, end + 1))

    for item in items:
        if isinstance(item, bool):
            errors.append(f"ignore_pages entry {item!r} is not a valid page number or range")
            continue
        if isinstance(item, int):
            _add_single(item, item)
            continue
        if isinstance(item, str):
            tokens = [tok.strip() for tok in re.split(r"[,;]", item) if tok.strip()]
            if not tokens:
                continue
            for tok in tokens:
                if tok.isdigit():
                    _add_single(int(tok), tok)
                    continue
                m = _PAGE_RANGE_RE.match(tok)
                if m:
                    _add_range(int(m.group(1)), int(m.group(2)), tok)
                    continue
                errors.append(f"invalid ignore_pages entry {tok!r}")
            continue
        if isinstance(item, dict):
            raw_start = item.get("from", item.get("start"))
            raw_end = item.get("to", item.get("end"))
            if (
                isinstance(raw_start, int)
                and not isinstance(raw_start, bool)
                and isinstance(raw_end, int)
                and not isinstance(raw_end, bool)
            ):
                _add_range(raw_start, raw_end, item)
                continue
            errors.append(f"invalid ignore_pages object {item!r} (expected integer 'from'/'to' or 'start'/'end')")
            continue
        errors.append(f"invalid ignore_pages entry {item!r}")

    return sorted(pages), errors


def format_page_ranges(pages: list[int]) -> str:
    """Format sorted 1-based page numbers compactly, e.g. `[1, 4, 5, 6, 10]` -> `'1, 4-6, 10'`."""
    if not pages:
        return ""
    uniq = sorted({p for p in pages if p >= 1})
    if not uniq:
        return ""
    ranges: list[str] = []
    start = prev = uniq[0]
    for p in uniq[1:]:
        if p == prev + 1:
            prev = p
        else:
            ranges.append(f"{start}-{prev}" if start != prev else str(start))
            start = prev = p
    ranges.append(f"{start}-{prev}" if start != prev else str(start))
    return ", ".join(ranges)


def parse_sidecar_rules(raw_bytes: bytes) -> dict[str, Any]:
    """Parse a `.json` sidecar file safely.

    Returns `{'ignore': [...], 'ignore_sections': [...], 'ignore_pages': [...], 'document_type': str, 'error': ''}`.
    """
    empty: dict[str, Any] = {
        "ignore": [],
        "ignore_sections": [],
        "ignore_pages": [],
        "document_type": "",
        "error": "",
    }
    if not raw_bytes:
        return empty
    try:
        data = json.loads(raw_bytes.decode("utf-8-sig", errors="replace"))
    except (ValueError, json.JSONDecodeError) as exc:
        return {**empty, "error": f"Invalid .json sidecar syntax: {exc}"}
    if not isinstance(data, dict):
        return {**empty, "error": ".json sidecar root must be a JSON object."}

    def _str_list(val: Any) -> list[str]:
        out: list[str] = []
        if isinstance(val, list):
            for item in val:
                if isinstance(item, str) and item.strip():
                    out.append(item.strip())
        elif isinstance(val, str) and val.strip():
            out.append(val.strip())
        return out

    raw_doc_type = data.get("document_type")
    doc_type_str = raw_doc_type.strip() if isinstance(raw_doc_type, str) else ""

    ignore_pages, page_errors = parse_ignore_pages(data.get("ignore_pages"))

    return {
        "ignore": _str_list(data.get("ignore")),
        "ignore_sections": _str_list(data.get("ignore_sections")),
        "ignore_pages": ignore_pages,
        "document_type": doc_type_str,
        "error": "; ".join(page_errors),
    }


_HEADING_PREFIX_RE = re.compile(r"^\s*(?:#{1,6}\s*|\d+(?:\.\d+)*[\.\)]\s*|[-*•]\s*)")


def _normalize_heading_text(line: str) -> str:
    cleaned = _HEADING_PREFIX_RE.sub("", line or "").strip().rstrip(":").strip()
    return re.sub(r"\s+", " ", cleaned).lower()


def _looks_like_new_heading(line: str, prev_blank: bool) -> bool:
    s = line.strip()
    if not s or len(s) > 75:
        return False
    # Markdown heading, numbered heading ("2. Results"), ALL-CAPS heading, or short heading ending in ":"
    if re.match(r"^#{1,6}\s+\S", s):
        return True
    if re.match(r"^\d+(?:\.\d+)*[\.\)]\s+[A-Z]", s) and not s.endswith("."):
        return True
    if s.startswith("---") and s.endswith("---"):
        return True
    alpha = [ch for ch in s if ch.isalpha()]
    if len(alpha) >= 4 and sum(1 for ch in alpha if ch.isupper()) / len(alpha) >= 0.85 and not re.search(r"\d+[.,]\d+", s):
        return True
    if prev_blank and len(s) <= 55 and s[0].isupper() and not s.endswith(".") and not re.search(r"\d+[.,]\d+", s):
        return True
    return False


def apply_ignore_sections_local(text: str, section_headings: list[str]) -> tuple[str, list[str]]:
    """Deterministically remove sections starting at matching headings until the next heading."""
    if not text or not section_headings:
        return text, []
    targets = [(orig, _normalize_heading_text(orig)) for orig in section_headings if _normalize_heading_text(orig)]
    if not targets:
        return text, []

    lines = text.splitlines()
    kept: list[str] = []
    matched: list[str] = []
    skipping = False
    prev_blank = True

    for ln in lines:
        stripped = ln.strip()
        norm_ln = _normalize_heading_text(stripped)

        # Check if this line matches one of the target headings to ignore
        hit_orig = None
        if stripped and len(stripped) <= 95:
            for orig, norm_t in targets:
                if norm_ln == norm_t or (len(norm_t) >= 5 and norm_ln.startswith(norm_t)):
                    hit_orig = orig
                    break

        if hit_orig is not None:
            skipping = True
            if hit_orig not in matched:
                matched.append(hit_orig)
            prev_blank = False
            continue

        if skipping:
            if not stripped:
                prev_blank = True
                continue
            if _looks_like_new_heading(stripped, prev_blank):
                skipping = False
                kept.append(ln)
                prev_blank = False
            else:
                prev_blank = False
            continue

        kept.append(ln)
        prev_blank = not bool(stripped)

    return ("\n".join(kept), matched) if matched else (text, [])


def apply_ignore_sections(
    text: str,
    section_headings: list[str],
    *,
    gemini_client: Any = None,
    use_ai: bool = True,
    api_key_override: str | None = None,
    model_override: str | None = None,
) -> tuple[str, list[str], str]:
    """Remove ignored sections using Gemini AI when available (linking text to headings), else local fallback.

    Returns `(cleaned_text, matched_sections, method)` where method is `"gemini"`, `"local"`, or `""`.
    """
    if not text or not section_headings:
        return text, [], ""

    # Quick pre-check: only invoke AI/local stripping if at least one requested heading appears in the text
    low_text = text.lower()
    present_headings = [h for h in section_headings if _normalize_heading_text(h) in low_text]
    if not present_headings:
        return text, [], ""

    if use_ai and gemini_client is not None and len(text) <= 36_000:
        try:
            cfg = gemini_client.get_config(
                api_key_override=api_key_override,
                model_override=model_override,
            )
            if cfg.configured:
                headings_list = "\n".join(f"- {h}" for h in present_headings)
                system_instruction = (
                    "You are a precise document-cleaning filter. "
                    "Given a document and a list of section headings to IGNORE, remove ONLY those headings and the "
                    "paragraphs/content that belong under them.\n"
                    "CRITICAL RULES:\n"
                    "1. Keep ALL other text, dates, lab measurements, numbers, units, and tables 100% VERBATIM.\n"
                    "2. Do NOT summarize, rephrase, translate, or add any commentary.\n"
                    "3. Output ONLY the remaining document text."
                )
                user_prompt = (
                    f"SECTIONS TO REMOVE (heading + all text belonging to that section):\n{headings_list}\n\n"
                    f"DOCUMENT TEXT:\n{text}"
                )
                res = gemini_client.generate(
                    system_instruction=system_instruction,
                    user_prompt=user_prompt,
                    api_key_override=api_key_override,
                    model_override=model_override,
                    temperature=0.0,
                    max_output_tokens=4096,
                )
                cleaned = res.text.strip()
                # Sanity guard: ensure Gemini actually returned meaningful remaining text (or doc was mostly ignored)
                if cleaned and len(cleaned) <= len(text) + 200:
                    return cleaned, present_headings, "gemini"
        except Exception:  # noqa: BLE001
            pass

    cleaned_local, matched_local = apply_ignore_sections_local(text, present_headings)
    return cleaned_local, matched_local, ("local" if matched_local else "")


def apply_ignore_quotes(text: str, ignore_quotes: list[str]) -> tuple[str, list[str]]:
    """Strip all configured `ignore` quotes from extracted document text (whitespace- & case-tolerant)."""
    if not text or not ignore_quotes:
        return text, []
    cleaned = text
    matched: list[str] = []
    for quote in ignore_quotes:
        tokens = quote.split()
        if not tokens:
            continue
        pattern = re.compile(r"\s+".join(re.escape(tok) for tok in tokens), re.IGNORECASE)
        new_text, count = pattern.subn(" ", cleaned)
        if count > 0:
            cleaned = new_text
            matched.append(quote)
    return cleaned, matched


class FileManifestCache:
    """Persistent timestamp-based cache for parsed documents under `personal_agent/data/pipeline/file_manifest.json`."""

    def __init__(self, manifest_path: Path = DEFAULT_MANIFEST_PATH) -> None:
        self.manifest_path = manifest_path
        self.entries: dict[str, dict[str, Any]] = {}
        self._load()

    def _load(self) -> None:
        if not self.manifest_path.is_file():
            return
        try:
            data = json.loads(self.manifest_path.read_text(encoding="utf-8"))
            if isinstance(data, dict) and isinstance(data.get("entries"), dict):
                self.entries = data["entries"]
        except (OSError, json.JSONDecodeError):
            self.entries = {}

    def lookup_by_timestamp(
        self,
        *,
        cache_key: str,
        file_timestamp: str,
        sidecar_timestamp: str = "",
        force_reanalyze: bool = False,
    ) -> dict[str, Any] | None:
        """Fast metadata-only cache check (used before downloading unchanged Google Drive files)."""
        if force_reanalyze or not file_timestamp:
            return None
        rec = self.entries.get(cache_key)
        if not isinstance(rec, dict):
            return None
        if (
            str(rec.get("file_timestamp") or "") == str(file_timestamp)
            and str(rec.get("sidecar_timestamp") or "") == str(sidecar_timestamp)
            and isinstance(rec.get("parsed_doc"), dict)
        ):
            return rec
        return None

    def lookup(
        self,
        *,
        cache_key: str,
        file_timestamp: str,
        file_size: int | None,
        sidecar_timestamp: str,
        sidecar_sha256: str,
        force_reanalyze: bool = False,
    ) -> dict[str, Any] | None:
        if force_reanalyze or not file_timestamp:
            return None
        rec = self.entries.get(cache_key)
        if not isinstance(rec, dict):
            return None
        if (
            str(rec.get("file_timestamp") or "") == str(file_timestamp)
            and rec.get("file_size") == file_size
            and str(rec.get("sidecar_timestamp") or "") == str(sidecar_timestamp)
            and str(rec.get("sidecar_sha256") or "") == str(sidecar_sha256)
            and isinstance(rec.get("parsed_doc"), dict)
        ):
            return rec
        return None

    def store(
        self,
        *,
        cache_key: str,
        document_name: str,
        file_timestamp: str,
        file_size: int | None,
        sidecar_timestamp: str,
        sidecar_sha256: str,
        parsed_doc_dict: dict[str, Any],
        ignored_quotes_applied: list[str],
        ignored_sections_applied: list[str] | None = None,
        ignored_pages_applied: list[int] | None = None,
    ) -> None:
        self.entries[cache_key] = {
            "document_name": document_name,
            "file_timestamp": str(file_timestamp),
            "file_size": file_size,
            "sidecar_timestamp": str(sidecar_timestamp),
            "sidecar_sha256": str(sidecar_sha256),
            "cached_at": datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC"),
            "parsed_doc": parsed_doc_dict,
            "ignored_quotes_applied": list(ignored_quotes_applied),
            "ignored_sections_applied": list(ignored_sections_applied or []),
            "ignored_pages_applied": list(ignored_pages_applied or []),
        }

    def save(self) -> None:
        try:
            self.manifest_path.parent.mkdir(parents=True, exist_ok=True)
            payload = {
                "schema_version": "1.0",
                "updated_at": datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC"),
                "entries": self.entries,
            }
            self.manifest_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
        except OSError:
            pass
