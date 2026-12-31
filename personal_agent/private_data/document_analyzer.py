"""Local Private Document & Folder Analyzer for the Personal pALS Environment.

Reads and normalizes local personal files (PDF, Excel, Word, Google exports/shortcuts/links,
OpenDocument, CSV, Markdown, plain text, or a local folder) strictly on the local machine and
compares detected patterns against the Central Agent Network knowledge base (central/output/)
with a graceful local stub fallback.
"""

from __future__ import annotations

import base64
import hashlib
import io
import json
import re
import xml.etree.ElementTree as ET
import zipfile
import zlib
from collections import deque
from collections.abc import Callable
from dataclasses import asdict, dataclass, field
from datetime import date, datetime, timedelta, timezone
from html.parser import HTMLParser
from pathlib import Path, PurePosixPath
from typing import Any

from dialogue.gemini_client import GeminiClient
from dialogue.knowledge_client import (
    DEFAULT_CENTRAL_OUTPUT_DIR,
    MEDICAL_DISCLAIMER,
    PERSONAL_ROOT,
    SourceCitation,
    sanitize_for_central,
)
from private_data.document_types import (
    DEFAULT_DOCUMENT_TYPE_PRIORITY,
    classify_and_summarize_batch,
    classify_and_summarize_document,
    classify_document_type,
    classify_document_type_heuristic,
    get_document_type_catalog,
    get_document_type_info,
    normalize_document_type,
    normalize_enabled_types,
    normalize_priority_order,
    priority_rank_map,
)
from private_data.drive_client import (
    DriveConfigurationError,
    DriveReadOnlyViolationError,
    GoogleDriveReadOnlyClient,
    READONLY_SCOPE,
)
from private_data.file_rules import (
    ALLOWED_EXTENSIONS,
    MAX_FILE_BYTES,
    SkippedFile,
    classify_file,
    is_hidden_or_system_dir,
)
from private_data.pipeline import DEFAULT_PIPELINE_DIR
from private_data.sidecar_and_cache import (
    FileManifestCache,
    apply_ignore_quotes,
    apply_ignore_sections,
    find_local_sidecar,
    find_mapped_sidecar,
    format_page_ranges,
    is_sidecar_file,
    parse_sidecar_rules,
)
from private_data.timeline_extractor import extract_timeline_and_suggestions

SUPPORTED_EXTENSIONS: tuple[str, ...] = ALLOWED_EXTENSIONS

MAX_FOLDER_FILES = 100
MAX_FOLDER_DEPTH = 10


class _HTMLTextExtractor(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self._skip = False
        self._chunks: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag.lower() in ("script", "style", "noscript"):
            self._skip = True

    def handle_endtag(self, tag: str) -> None:
        if tag.lower() in ("script", "style", "noscript"):
            self._skip = False

    def handle_data(self, data: str) -> None:
        if not self._skip:
            txt = data.strip()
            if txt:
                self._chunks.append(txt)

    def get_text(self) -> str:
        return " ".join(self._chunks)


@dataclass
class ParsedDocument:
    name: str
    file_format: str
    origin: str  # "upload" | "local_folder" | "google_link" | "pasted_note"
    status: str  # "parsed" | "partial" | "metadata_only" | "unreadable"
    char_count: int = 0
    note: str = ""
    text: str = ""
    content_summary: list[str] = field(default_factory=list)
    source_url: str = ""
    from_cache: bool = False
    ignored_quotes_applied: list[str] = field(default_factory=list)
    ignored_sections_applied: list[str] = field(default_factory=list)
    ignored_pages_applied: list[int] = field(default_factory=list)
    document_type: str = "background_reference"
    document_type_source: str = "default"  # "sidecar" | "ai" | "heuristic" | "default"
    document_type_reason: str = ""
    priority_rank: int = 10
    excluded_by_type: bool = False
    ai_content_summary: list[str] = field(default_factory=list)

    def to_summary_dict(self) -> dict[str, Any]:
        dt_info = get_document_type_info(self.document_type)
        return {
            "name": self.name,
            "file_format": self.file_format,
            "origin": self.origin,
            "status": self.status,
            "char_count": self.char_count,
            "note": self.note,
            "content_summary": list(self.content_summary),
            "source_url": self.source_url,
            "from_cache": self.from_cache,
            "ignored_quotes_count": len(self.ignored_quotes_applied),
            "ignored_sections_count": len(self.ignored_sections_applied),
            "ignored_pages_count": len(self.ignored_pages_applied),
            "ignored_pages_applied": list(self.ignored_pages_applied),
            "document_type": dt_info["id"],
            "document_type_label": dt_info["label"],
            "document_type_short_label": dt_info["short_label"],
            "document_type_source": self.document_type_source,
            "document_type_reason": self.document_type_reason,
            "priority_rank": self.priority_rank,
            "excluded_by_type": self.excluded_by_type,
        }


@dataclass
class CauseHypothesisMatch:
    rank: int
    cause_name: str
    category: str
    evidence_strength: str
    central_score: float | None
    match_level: str  # "Direct document overlap" | "General central baseline (no direct document signal)"
    matched_terms: list[str] = field(default_factory=list)
    hypothesis_summary: str = ""
    caveat: str = ""
    document_evidence: list[dict[str, str]] = field(default_factory=list)


@dataclass
class SlowingSuggestion:
    title: str
    category: str
    evidence_tier: str
    rationale: str
    discussion_prompt: str
    caution: str


@dataclass
class AnalysisReport:
    generated_at: str
    central_mode: str  # "central_local_hook" | "local_stub"
    loaded_central_reports: list[str]
    anonymized_topic_query: str
    documents_processed: list[dict[str, Any]]
    detected_themes: dict[str, list[str]]
    probable_causes: list[CauseHypothesisMatch]
    slowing_suggestions: list[SlowingSuggestion]
    sources: list[SourceCitation]
    caveats_and_nuance: list[str]
    saved_report_path: str | None = None
    include_subfolders: bool = True
    skipped_files: list[dict[str, Any]] = field(default_factory=list)
    file_summary: dict[str, int] = field(default_factory=dict)
    timeline: dict[str, Any] = field(default_factory=dict)
    timeline_evaluation: dict[str, Any] = field(default_factory=dict)
    contextual_suggestions: list[dict[str, Any]] = field(default_factory=list)
    executive_summary: list[dict[str, str]] = field(default_factory=list)
    ai_synthesis: dict[str, Any] | None = None
    document_type_priority: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


# --- Local format-specific text extractors (zero required third-party dependencies) ---


def _normalize_text(raw: str) -> str:
    return re.sub(r"\s+", " ", raw).strip()


def _extract_xml_text(xml_bytes: bytes) -> str:
    try:
        root = ET.fromstring(xml_bytes)
    except ET.ParseError:
        return ""
    parts = [t.strip() for t in root.itertext() if t and t.strip()]
    return _normalize_text(" ".join(parts))


def _extract_docx_xml_structured(
    xml_bytes: bytes,
    ignore_pages: set[int] | None = None,
    track_pages: bool = False,
) -> tuple[str, list[int]]:
    """Extract Word XML preserving table rows (tab-separated cells) and paragraphs (newline-separated).

    When `track_pages=True` and `ignore_pages` is provided, tracks 1-based page numbers via explicit
    `<w:br w:type="page"/>`, `<w:lastRenderedPageBreak/>`, and `<w:pageBreakBefore/>` markers.
    """
    try:
        root = ET.fromstring(xml_bytes)
    except ET.ParseError:
        return "", []

    lines: list[str] = []
    skip = ignore_pages or set()
    use_page_filter = track_pages and bool(skip)
    current_page = 1
    seen_pages: set[int] = {1}

    def _local(tag: str) -> str:
        return tag.rsplit("}", 1)[-1]

    def _has_page_break_before(p_node: ET.Element) -> bool:
        for child in p_node:
            if _local(child.tag) == "pPr":
                for prop in child:
                    if _local(prop.tag) == "pageBreakBefore":
                        val = next((v for k, v in prop.attrib.items() if _local(k) == "val"), "true")
                        return val.lower() not in ("0", "false")
        return False

    def _collect_text_with_breaks(node: ET.Element) -> list[str]:
        nonlocal current_page
        kept_parts: list[str] = []
        lname = _local(node.tag)
        if lname == "lastRenderedPageBreak":
            current_page += 1
            seen_pages.add(current_page)
            return kept_parts
        if lname == "br":
            br_type = next((v for k, v in node.attrib.items() if _local(k) == "type"), "")
            if br_type.lower() == "page":
                current_page += 1
                seen_pages.add(current_page)
                return kept_parts
        if node.text and node.text.strip() and current_page not in skip:
            kept_parts.append(node.text.strip())
        for child in node:
            kept_parts.extend(_collect_text_with_breaks(child))
            if child.tail and child.tail.strip() and current_page not in skip:
                kept_parts.append(child.tail.strip())
        return kept_parts

    def _walk(node: ET.Element, inside_table: bool = False) -> None:
        nonlocal current_page
        lname = _local(node.tag)
        if lname == "tbl":
            for child in node:
                if _local(child.tag) == "tr":
                    cells: list[str] = []
                    for tc in child:
                        if _local(tc.tag) == "tc":
                            if use_page_filter:
                                parts = _collect_text_with_breaks(tc)
                            else:
                                parts = [t.strip() for t in tc.itertext() if t and t.strip()]
                            cell_text = _normalize_text(" ".join(parts))
                            cells.append(cell_text)
                    if any(cells):
                        lines.append("\t".join(cells))
            return
        if lname == "p" and not inside_table:
            if use_page_filter and _has_page_break_before(node):
                current_page += 1
                seen_pages.add(current_page)
            if use_page_filter:
                parts = _collect_text_with_breaks(node)
            else:
                parts = [t.strip() for t in node.itertext() if t and t.strip()]
            p_text = _normalize_text(" ".join(parts))
            if p_text:
                lines.append(p_text)
            return
        for child in node:
            _walk(child, inside_table=inside_table)

    _walk(root)
    applied = sorted(skip & seen_pages) if use_page_filter else []
    return "\n".join(lines).strip("\n"), applied


def _extract_docx(raw: bytes, ignore_pages: set[int] | None = None) -> tuple[str, str, str, list[int]]:
    try:
        with zipfile.ZipFile(io.BytesIO(raw)) as zf:
            xml_names = [
                n for n in zf.namelist()
                if n.startswith("word/") and n.endswith(".xml")
                and any(tok in n for tok in ("document.xml", "header", "footer", "footnotes"))
            ]
            if not xml_names:
                return "", "unreadable", "No Word XML body found inside .docx archive.", []
            chunks: list[str] = []
            applied_pages: list[int] = []
            for n in sorted(xml_names):
                is_body = n == "word/document.xml"
                chunk, applied = _extract_docx_xml_structured(
                    zf.read(n),
                    ignore_pages=ignore_pages if is_body else None,
                    track_pages=is_body,
                )
                if chunk:
                    chunks.append(chunk)
                if is_body and applied:
                    applied_pages = applied
            text = "\n".join(chunks).strip("\n")
            if text:
                return text, "parsed", "Extracted structured text and tables locally from Word (.docx) XML.", applied_pages
            if applied_pages:
                return (
                    "",
                    "parsed",
                    f"All content in Word (.docx) was skipped via sidecar ignore_pages ({format_page_ranges(applied_pages)}).",
                    applied_pages,
                )
            return "", "unreadable", "Word (.docx) contained no readable text nodes.", []
    except zipfile.BadZipFile:
        return "", "unreadable", "File is not a valid .docx ZIP archive.", []


_EXCEL_BUILTIN_DATE_FMT_IDS: frozenset[int] = frozenset(
    {14, 15, 16, 17, 22, 27, 28, 29, 30, 31, 32, 33, 34, 35, 36, 50, 51, 52, 53, 54, 55, 56, 57, 58}
)


def _is_excel_date_format_code(fmt_code: str) -> bool:
    """Return True if a custom Excel numFmt formatCode represents a calendar date."""
    # Remove quoted literals, escaped chars, and bracketed locale/color tags like [$-413] or [Red]
    cleaned = re.sub(r'"[^"]*"', "", fmt_code)
    cleaned = re.sub(r"\\.", "", cleaned)
    cleaned = re.sub(r"\[[^\]]*\]", "", cleaned).lower()
    if not cleaned:
        return False
    # Calendar dates contain year ('y') or day ('d') tokens
    return ("y" in cleaned) or ("d" in cleaned)


def _parse_xlsx_date_style_indices(zf: zipfile.ZipFile) -> set[int]:
    """Identify cellXfs style indices (`s` attribute) that format numeric values as Excel dates."""
    date_styles: set[int] = set()
    if "xl/styles.xml" not in zf.namelist():
        return date_styles
    try:
        styles_root = ET.fromstring(zf.read("xl/styles.xml"))
    except ET.ParseError:
        return date_styles

    custom_date_fmt_ids: set[int] = set()
    for elem in styles_root.iter():
        if elem.tag.endswith("}numFmt") or elem.tag == "numFmt":
            raw_id = elem.attrib.get("numFmtId", "")
            fmt_code = elem.attrib.get("formatCode", "")
            if raw_id.isdigit() and _is_excel_date_format_code(fmt_code):
                custom_date_fmt_ids.add(int(raw_id))

    all_date_fmt_ids = _EXCEL_BUILTIN_DATE_FMT_IDS | custom_date_fmt_ids

    for elem in styles_root.iter():
        if elem.tag.endswith("}cellXfs") or elem.tag == "cellXfs":
            xf_idx = 0
            for child in elem:
                if child.tag.endswith("}xf") or child.tag == "xf":
                    raw_fmt = child.attrib.get("numFmtId", "")
                    if raw_fmt.isdigit() and int(raw_fmt) in all_date_fmt_ids:
                        date_styles.add(xf_idx)
                    xf_idx += 1
            break
    return date_styles


def _is_xlsx_1904_date_system(zf: zipfile.ZipFile) -> bool:
    if "xl/workbook.xml" not in zf.namelist():
        return False
    try:
        wb_root = ET.fromstring(zf.read("xl/workbook.xml"))
    except ET.ParseError:
        return False
    for elem in wb_root.iter():
        if elem.tag.endswith("}workbookPr") or elem.tag == "workbookPr":
            return elem.attrib.get("date1904", "").lower() in ("1", "true")
    return False


def _excel_serial_to_iso_date(val_text: str, use_1904: bool = False) -> str | None:
    try:
        serial = float(val_text)
    except ValueError:
        return None
    # Restrict to plausible calendar years (roughly 1970–2064)
    if not (25569.0 <= serial <= 60000.0):
        return None
    base = date(1904, 1, 1) if use_1904 else date(1899, 12, 30)
    return (base + timedelta(days=int(serial))).isoformat()


def _excel_col_index(cell_ref: str) -> int | None:
    m = re.match(r"^([A-Za-z]+)", cell_ref)
    if not m:
        return None
    idx = 0
    for ch in m.group(1).upper():
        idx = idx * 26 + (ord(ch) - ord("A") + 1)
    return idx - 1


def _extract_xlsx(raw: bytes) -> tuple[str, str, str]:
    try:
        with zipfile.ZipFile(io.BytesIO(raw)) as zf:
            shared_strings: list[str] = []
            if "xl/sharedStrings.xml" in zf.namelist():
                try:
                    ss_root = ET.fromstring(zf.read("xl/sharedStrings.xml"))
                    for si in ss_root.iter():
                        if si.tag.endswith("}si") or si.tag == "si":
                            shared_strings.append(_normalize_text(" ".join(si.itertext())))
                except ET.ParseError:
                    pass

            date_style_indices = _parse_xlsx_date_style_indices(zf)
            use_1904 = _is_xlsx_1904_date_system(zf)

            sheet_names = sorted(
                n for n in zf.namelist() if n.startswith("xl/worksheets/sheet") and n.endswith(".xml")
            )
            row_lines: list[str] = []
            for sname in sheet_names:
                try:
                    s_root = ET.fromstring(zf.read(sname))
                except ET.ParseError:
                    continue
                for row_elem in s_root.iter():
                    if not (row_elem.tag.endswith("}row") or row_elem.tag == "row"):
                        continue
                    row_cells: dict[int, str] = {}
                    fallback_col = 0
                    for cell in row_elem:
                        if not (cell.tag.endswith("}c") or cell.tag == "c"):
                            continue
                        col_idx = _excel_col_index(cell.attrib.get("r", ""))
                        if col_idx is None:
                            col_idx = fallback_col
                        fallback_col = col_idx + 1
                        if col_idx >= 64:
                            continue

                        ctype = cell.attrib.get("t", "")
                        style_raw = cell.attrib.get("s", "")
                        val_text = ""
                        for child in cell:
                            if child.tag.endswith("}v") or child.tag == "v":
                                val_text = (child.text or "").strip()
                            elif child.tag.endswith("}is") or child.tag == "is":
                                val_text = _normalize_text(" ".join(child.itertext()))
                        if not val_text:
                            continue

                        resolved = ""
                        if ctype == "s" and val_text.isdigit():
                            idx = int(val_text)
                            if 0 <= idx < len(shared_strings):
                                resolved = shared_strings[idx]
                        elif ctype == "d":
                            resolved = val_text[:10]
                        elif ctype in ("", "n") and style_raw.isdigit() and int(style_raw) in date_style_indices:
                            iso_d = _excel_serial_to_iso_date(val_text, use_1904=use_1904)
                            resolved = iso_d or val_text
                        else:
                            resolved = _normalize_text(val_text)

                        if resolved:
                            row_cells[col_idx] = resolved

                    if row_cells:
                        max_col = max(row_cells)
                        ordered = [row_cells.get(c, "") for c in range(max_col + 1)]
                        row_lines.append("\t".join(ordered).rstrip("\t"))

            text = "\n".join(row_lines).strip("\n")
            if text:
                return text, "parsed", f"Extracted structured rows locally from {len(sheet_names)} Excel worksheet(s)."
            return "", "unreadable", "Excel (.xlsx) contained no readable cell text."
    except zipfile.BadZipFile:
        return "", "unreadable", "File is not a valid .xlsx ZIP archive."


def _pptx_slide_sort_key(name: str) -> tuple[int, str]:
    m = re.search(r"slide(\d+)\.xml$", name)
    return (int(m.group(1)) if m else 10**9, name)


def _extract_pptx(raw: bytes, ignore_pages: set[int] | None = None) -> tuple[str, str, str, list[int]]:
    skip = ignore_pages or set()
    try:
        with zipfile.ZipFile(io.BytesIO(raw)) as zf:
            slide_names = sorted(
                (n for n in zf.namelist() if n.startswith("ppt/slides/slide") and n.endswith(".xml")),
                key=_pptx_slide_sort_key,
            )
            chunks: list[str] = []
            applied_pages: list[int] = []
            for idx, n in enumerate(slide_names, start=1):
                if idx in skip:
                    applied_pages.append(idx)
                    continue
                chunk = _extract_xml_text(zf.read(n))
                if chunk:
                    chunks.append(chunk)
            text = _normalize_text(" ".join(chunks))
            if text:
                kept_count = len(slide_names) - len(applied_pages)
                return text, "parsed", f"Extracted text locally from {kept_count}/{len(slide_names)} slide(s).", applied_pages
            if slide_names and len(applied_pages) == len(slide_names):
                return (
                    "",
                    "parsed",
                    f"All {len(slide_names)} slide(s) skipped via sidecar ignore_pages ({format_page_ranges(applied_pages)}).",
                    applied_pages,
                )
            return "", "unreadable", "Presentation (.pptx) contained no readable text.", applied_pages
    except zipfile.BadZipFile:
        return "", "unreadable", "File is not a valid .pptx ZIP archive.", []


def _extract_opendocument(raw: bytes, ext: str) -> tuple[str, str, str]:
    try:
        with zipfile.ZipFile(io.BytesIO(raw)) as zf:
            if "content.xml" not in zf.namelist():
                return "", "unreadable", f"OpenDocument ({ext}) archive missing content.xml."
            text = _extract_xml_text(zf.read("content.xml"))
            if text:
                return text, "parsed", f"Extracted text locally from OpenDocument / Google export ({ext})."
            return "", "unreadable", f"OpenDocument ({ext}) contained no readable text."
    except zipfile.BadZipFile:
        return "", "unreadable", f"File is not a valid {ext} ZIP archive."


def _unescape_pdf_literal(token: str) -> str:
    token = token.replace(r"\(", "(").replace(r"\)", ")").replace(r"\\", "\\")
    token = token.replace(r"\n", " ").replace(r"\r", " ").replace(r"\t", " ")
    return token


def _extract_pdf_text_from_stream(stream_text: str) -> list[str]:
    found: list[str] = []
    # Match (text) Tj
    for m in re.finditer(r"\(((?:\\.|[^\\()])+)\)\s*Tj", stream_text):
        cleaned = _unescape_pdf_literal(m.group(1)).strip()
        if cleaned:
            found.append(cleaned)
    # Match [(text) -120 (text)] TJ
    for arr in re.finditer(r"\[(.*?)\]\s*TJ", stream_text, re.DOTALL):
        pieces = [_unescape_pdf_literal(p) for p in re.findall(r"\(((?:\\.|[^\\()])+)\)", arr.group(1))]
        joined = "".join(pieces).strip()
        if joined:
            found.append(joined)
    return found


_RAPID_OCR_ENGINE: Any = None
_RAPID_OCR_LOAD_ATTEMPTED: bool = False
MAX_OCR_PAGES_PER_PDF = 8


def _get_local_ocr_engine() -> Any:
    """Lazily initialize optional 100% local RapidOCR engine (no cloud calls)."""
    global _RAPID_OCR_ENGINE, _RAPID_OCR_LOAD_ATTEMPTED
    if not _RAPID_OCR_LOAD_ATTEMPTED:
        _RAPID_OCR_LOAD_ATTEMPTED = True
        try:
            from rapidocr_onnxruntime import RapidOCR  # type: ignore[import-not-found]

            _RAPID_OCR_ENGINE = RapidOCR()
        except Exception:  # noqa: BLE001
            _RAPID_OCR_ENGINE = None
    return _RAPID_OCR_ENGINE


def _ocr_pdf_image_pages(
    raw: bytes,
    page_texts: list[str],
    max_ocr_pages: int = MAX_OCR_PAGES_PER_PDF,
    skip_pages: set[int] | None = None,
) -> tuple[list[str], int]:
    """Run 100% local OCR on PDF pages that contain embedded images/scans with little unique selectable text."""
    try:
        import pymupdf as fitz  # type: ignore[import-not-found]
    except Exception:  # noqa: BLE001
        return page_texts, 0

    ocr_engine = _get_local_ocr_engine()
    if ocr_engine is None:
        return page_texts, 0

    skip = skip_pages or set()

    # Identify repeating header/footer lines across multi-page PDFs so footer-only pages are detected accurately
    line_page_counts: dict[str, int] = {}
    active_pages = [ptxt for idx, ptxt in enumerate(page_texts) if (idx + 1) not in skip]
    num_pages = len(active_pages)
    if num_pages >= 3:
        for ptxt in active_pages:
            seen_on_page = {_normalize_text(ln).lower() for ln in ptxt.splitlines() if ln.strip()}
            for norm_ln in seen_on_page:
                line_page_counts[norm_ln] = line_page_counts.get(norm_ln, 0) + 1
    boilerplate_lines = {ln for ln, cnt in line_page_counts.items() if cnt >= max(3, int(num_pages * 0.5))}

    updated_pages = list(page_texts)
    ocr_pages_done = 0

    try:
        doc = fitz.open(stream=raw, filetype="pdf")
    except Exception:  # noqa: BLE001
        return page_texts, 0

    try:
        if len(updated_pages) < len(doc):
            updated_pages.extend([""] * (len(doc) - len(updated_pages)))

        zoom = fitz.Matrix(150.0 / 72.0, 150.0 / 72.0)
        for p_idx in range(len(doc)):
            if (p_idx + 1) in skip:
                continue
            if ocr_pages_done >= max_ocr_pages:
                break
            page = doc[p_idx]
            images = page.get_images(full=False)
            if not images:
                continue

            unique_lines = [
                _normalize_text(ln)
                for ln in (updated_pages[p_idx] or "").splitlines()
                if ln.strip() and _normalize_text(ln).lower() not in boilerplate_lines
            ]
            unique_chars = sum(len(ln) for ln in unique_lines)

            # OCR pages that have almost no unique text, or hybrid pages with large embedded screenshots/tables
            needs_ocr = unique_chars < 220
            if not needs_ocr and unique_chars < 900:
                page_area = max(1.0, float(page.rect.width * page.rect.height))
                img_area = 0.0
                for info in page.get_image_info():
                    bbox = info.get("bbox")
                    if bbox and len(bbox) == 4:
                        img_area += max(0.0, (bbox[2] - bbox[0]) * (bbox[3] - bbox[1]))
                if (img_area / page_area) >= 0.20:
                    needs_ocr = True

            if not needs_ocr:
                continue

            try:
                pix = page.get_pixmap(matrix=zoom, alpha=False)
                ocr_res, _ = ocr_engine(pix.tobytes("png"))
            except Exception:  # noqa: BLE001
                continue

            if not ocr_res:
                continue

            ocr_lines: list[str] = []
            for item in ocr_res:
                if isinstance(item, (list, tuple)) and len(item) >= 2:
                    txt = _normalize_text(str(item[1]))
                    if txt:
                        ocr_lines.append(txt)
            if ocr_lines:
                ocr_pages_done += 1
                existing = "\n".join(unique_lines)
                ocr_block = "\n".join(ocr_lines)
                updated_pages[p_idx] = f"{existing}\n{ocr_block}".strip() if existing else ocr_block
    finally:
        doc.close()

    return updated_pages, ocr_pages_done


def _extract_pdf(raw: bytes, ignore_pages: set[int] | None = None) -> tuple[str, str, str, list[int]]:
    skip = ignore_pages or set()

    # Optional fast path if pypdf is available in the user's environment
    try:
        import pypdf  # type: ignore[import-not-found]

        reader = pypdf.PdfReader(io.BytesIO(raw))
        total_pages = len(reader.pages)
        applied_pages = sorted(p for p in skip if 1 <= p <= total_pages)
        raw_pages = [
            "" if (idx + 1) in skip else (page.extract_text() or "")
            for idx, page in enumerate(reader.pages)
        ]
        enriched_pages, ocr_count = _ocr_pdf_image_pages(raw, raw_pages, skip_pages=skip)

        page_lines: list[str] = []
        for idx, ptxt in enumerate(enriched_pages):
            if (idx + 1) in skip:
                continue
            for ln in ptxt.splitlines():
                cleaned = _normalize_text(ln)
                if cleaned:
                    page_lines.append(cleaned)
        text = "\n".join(page_lines).strip()
        if text:
            ocr_note = f" + local OCR on {ocr_count} image page(s)" if ocr_count else ""
            kept_pages = total_pages - len(applied_pages)
            page_summary = f"{kept_pages}/{total_pages}" if applied_pages else str(total_pages)
            return text, "parsed", f"Extracted text from {page_summary} PDF page(s) via pypdf{ocr_note}.", applied_pages
        if total_pages > 0 and len(applied_pages) == total_pages:
            return (
                "",
                "parsed",
                f"All {total_pages} PDF page(s) skipped via sidecar ignore_pages ({format_page_ranges(applied_pages)}).",
                applied_pages,
            )
    except Exception:  # noqa: BLE001
        pass

    # Secondary page-aware path via PyMuPDF (fitz) if pypdf failed or is unavailable
    try:
        import pymupdf as fitz  # type: ignore[import-not-found]

        doc = fitz.open(stream=raw, filetype="pdf")
        try:
            total_pages = len(doc)
            applied_pages = sorted(p for p in skip if 1 <= p <= total_pages)
            raw_pages = [
                "" if (idx + 1) in skip else (doc[idx].get_text("text") or "")
                for idx in range(total_pages)
            ]
        finally:
            doc.close()

        enriched_pages, ocr_count = _ocr_pdf_image_pages(raw, raw_pages, skip_pages=skip)
        page_lines = []
        for idx, ptxt in enumerate(enriched_pages):
            if (idx + 1) in skip:
                continue
            for ln in ptxt.splitlines():
                cleaned = _normalize_text(ln)
                if cleaned:
                    page_lines.append(cleaned)
        text = "\n".join(page_lines).strip()
        if text:
            ocr_note = f" + local OCR on {ocr_count} image page(s)" if ocr_count else ""
            kept_pages = total_pages - len(applied_pages)
            page_summary = f"{kept_pages}/{total_pages}" if applied_pages else str(total_pages)
            return text, "parsed", f"Extracted text from {page_summary} PDF page(s) via PyMuPDF{ocr_note}.", applied_pages
        if total_pages > 0 and len(applied_pages) == total_pages:
            return (
                "",
                "parsed",
                f"All {total_pages} PDF page(s) skipped via sidecar ignore_pages ({format_page_ranges(applied_pages)}).",
                applied_pages,
            )
    except Exception:  # noqa: BLE001
        pass

    # Zero-dependency stdlib PDF text extractor (supports uncompressed & FlateDecode streams)
    extracted: list[str] = []
    for match in re.finditer(rb"stream(?:\r\n|\n|\r)(.*?)endstream", raw, re.DOTALL):
        blob = match.group(1)
        candidates = [blob]
        for wbits in (zlib.MAX_WBITS, -zlib.MAX_WBITS):
            try:
                candidates.append(zlib.decompress(blob, wbits))
                break
            except zlib.error:
                continue
        for cand in candidates:
            decoded = cand.decode("latin-1", errors="ignore")
            if "Tj" in decoded or "TJ" in decoded:
                extracted.extend(_extract_pdf_text_from_stream(decoded))

    # Fallback on raw PDF body for simple uncompressed PDFs without stream boundaries
    if not extracted:
        decoded_raw = raw.decode("latin-1", errors="ignore")
        extracted.extend(_extract_pdf_text_from_stream(decoded_raw))

    text = _normalize_text(" ".join(extracted))
    if len(text) >= 15:
        fallback_note = "Extracted text locally from PDF content streams."
        if skip:
            fallback_note += " (Note: ignore_pages requires pypdf or PyMuPDF and could not be applied in stdlib fallback.)"
        return text, "parsed", fallback_note, []
    return (
        "",
        "unreadable",
        "No embedded text found in PDF (it may be a scanned image, custom-encoded font, or encrypted PDF). "
        "Export as searchable text/DOCX or paste key excerpts to include it.",
        [],
    )


def _extract_legacy_binary_office(raw: bytes, ext: str) -> tuple[str, str, str]:
    # Best-effort extraction of printable UTF-16LE and ASCII text runs from legacy .doc / .xls
    utf16_runs = re.findall(rb"(?:[\x20-\x7e]\x00){5,}", raw)
    ascii_runs = re.findall(rb"[\x20-\x7e]{6,}", raw)
    parts = [r.decode("utf-16le", errors="ignore") for r in utf16_runs]
    if len(parts) < 5:
        parts.extend(r.decode("ascii", errors="ignore") for r in ascii_runs)
    text = _normalize_text(" ".join(parts))[:40000]
    if len(text) >= 30:
        return (
            text,
            "partial",
            f"Best-effort text extraction from legacy binary {ext}. Saving as .docx/.xlsx or .pdf improves accuracy.",
        )
    return (
        "",
        "unreadable",
        f"Could not extract clean text from legacy binary {ext}. Please save as .docx/.xlsx or .pdf.",
    )


def _extract_google_shortcut(raw: bytes, ext: str) -> tuple[str, str, str]:
    try:
        data = json.loads(raw.decode("utf-8", errors="replace"))
        url = str(data.get("url") or "")
        doc_id = str(data.get("doc_id") or "")
        info = _normalize_text(f"Google shortcut ({ext}) {url} {doc_id}")
        return (
            info,
            "metadata_only",
            f"Google Drive desktop shortcut ({ext}) only contains a cloud link, not document text. "
            "Export the Google Doc/Sheet/Slide to .pdf, .docx, or .xlsx for full local analysis.",
        )
    except json.JSONDecodeError:
        return (
            raw.decode("utf-8", errors="ignore")[:2000],
            "metadata_only",
            f"Google shortcut file ({ext}) could not be parsed as JSON; export to .pdf/.docx/.xlsx for full analysis.",
        )


def extract_document_bytes(
    name: str,
    raw: bytes,
    origin: str = "upload",
    ignore_pages: list[int] | set[int] | None = None,
) -> ParsedDocument:
    """Parse a single allowed file's raw bytes locally into a normalized ParsedDocument.

    Never raises on malformed or corrupt file content; parse failures return `status='unreadable'`.
    """
    ext = Path(name).suffix.lower() or "(no extension)"
    if len(raw) > MAX_FILE_BYTES:
        return ParsedDocument(
            name=name,
            file_format=ext,
            origin=origin,
            status="unreadable",
            note=f"File exceeds {MAX_FILE_BYTES // (1024 * 1024)} MB safety limit and was skipped.",
        )

    skip_pages = {p for p in (ignore_pages or []) if isinstance(p, int) and p >= 1}
    applied_pages: list[int] = []
    try:
        if ext == ".docx":
            text, status, note, applied_pages = _extract_docx(raw, ignore_pages=skip_pages or None)
        elif ext == ".xlsx":
            text, status, note = _extract_xlsx(raw)
        elif ext == ".pptx":
            text, status, note, applied_pages = _extract_pptx(raw, ignore_pages=skip_pages or None)
        elif ext in (".odt", ".ods", ".odp"):
            text, status, note = _extract_opendocument(raw, ext)
        elif ext == ".pdf":
            text, status, note, applied_pages = _extract_pdf(raw, ignore_pages=skip_pages or None)
        elif ext in (".doc", ".xls"):
            text, status, note = _extract_legacy_binary_office(raw, ext)
        elif ext in (".gdoc", ".gsheet", ".gslides"):
            text, status, note = _extract_google_shortcut(raw, ext)
        else:
            return ParsedDocument(
                name=name,
                file_format=ext,
                origin=origin,
                status="unreadable",
                note=f"Unsupported file format '{ext}'. Allowed: {', '.join(SUPPORTED_EXTENSIONS)}.",
            )
    except Exception as exc:  # noqa: BLE001
        return ParsedDocument(
            name=name,
            file_format=ext,
            origin=origin,
            status="unreadable",
            note=f"Failed to parse {ext} file safely: {exc}",
        )

    if skip_pages and ext not in (".pdf", ".pptx", ".docx"):
        note = f"{note} [sidecar .json note: ignore_pages is only supported for .pdf, .pptx, and .docx]"

    return ParsedDocument(
        name=name,
        file_format=ext,
        origin=origin,
        status=status,
        char_count=len(text),
        note=note,
        text=text[:60000],
        ignored_pages_applied=applied_pages,
    )


# --- Domain signal patterns (inspectable, source-grounded, never fabricated) ---

SIGNAL_CATALOG: dict[str, tuple[tuple[str, re.Pattern[str]], ...]] = {
    "genetic": (
        ("C9orf72", re.compile(r"\bc9orf72\b", re.I)),
        ("SOD1", re.compile(r"\bsod1\b", re.I)),
        ("TARDBP", re.compile(r"\btardbp\b", re.I)),
        ("FUS", re.compile(r"\bfus\b", re.I)),
        ("TBK1 / NEK1 / OPTN", re.compile(r"\b(?:tbk1|nek1|optn)\b", re.I)),
        ("IGFBP7 / rs4242007", re.compile(r"\b(?:igfbp7|rs4242007)\b", re.I)),
        ("Familial / hereditary history", re.compile(r"\b(?:familial|hereditary|family\s+history\s+of\s+als|genetic\s+mutation|whole[- ]genome)\b", re.I)),
    ),
    "environmental": (
        ("Pesticides / herbicides", re.compile(r"\b(?:pesticid\w*|herbicid\w*|agricultural\s+chemical\w*)\b", re.I)),
        ("Heavy metals (lead / mercury)", re.compile(r"\b(?:heavy\s+metal\w*|\blead\s+exposure|mercury|arsenic)\b", re.I)),
        ("Solvents / industrial chemicals", re.compile(r"\b(?:solvents?|benzene|formaldehyde|chemical\s+exposure)\b", re.I)),
        ("Tobacco / smoke mention", re.compile(r"\b(?:smoking|smoker|cigarette\w*)\b", re.I)),
        ("Military service", re.compile(r"\b(?:military|veteran\w*|deployment)\b", re.I)),
        ("BMAA / cyanobacteria", re.compile(r"\b(?:bmaa|cyanobacteri\w*|algal\s+bloom)\b", re.I)),
        ("Head trauma / concussions", re.compile(r"\b(?:head\s+trauma|concussion\w*|traumatic\s+brain\s+injur\w*)\b", re.I)),
    ),
    "oxidative": (
        ("Oxidative stress", re.compile(r"\boxidative\s+stress\b", re.I)),
        ("Mitochondrial dysfunction", re.compile(r"\bmitochondri\w*\b", re.I)),
        ("Free radicals / ROS", re.compile(r"\b(?:free\s+radical\w*|reactive\s+oxygen\s+species)\b", re.I)),
        ("Edaravone / Radicava", re.compile(r"\b(?:edaravone|radicava)\b", re.I)),
    ),
    "glutamate": (
        ("Glutamate / excitotoxicity", re.compile(r"\b(?:glutamat\w*|excitotox\w*|eaat2)\b", re.I)),
        ("Riluzole", re.compile(r"\briluzol\w*\b", re.I)),
        ("Cortical hyperexcitability", re.compile(r"\b(?:hyperexcitab\w*|fasciculation\w*)\b", re.I)),
    ),
    "protein": (
        ("TDP-43 pathology", re.compile(r"\btdp-?43\b", re.I)),
        ("Protein aggregation / misfolding", re.compile(r"\b(?:protein\s+aggregat\w*|misfolded\s+protein\w*|autophag\w*|proteostasis)\b", re.I)),
        ("Neurofilament light (NfL)", re.compile(r"\b(?:neurofilament|\bnfl\b)\b", re.I)),
    ),
    "immune_mimicker": (
        ("Myasthenia gravis (MG)", re.compile(r"\bmyasthenia\s+gravis\b", re.I)),
        ("Purely lower motor neuron (LMN) / EMG", re.compile(r"\b(?:lower\s+motor\s+neuron|\blmn\b|multifocal\s+motor\s+neuropathy|\bmmn\b)\b", re.I)),
        ("Autoimmune / antibody panel", re.compile(r"\b(?:autoimmun\w*|antibody|anti-?gm1|azathioprine|ivig|mimicker)\b", re.I)),
    ),
    "supplements_lifestyle": (
        ("Curcumin / Theracurmin", re.compile(r"\b(?:curcumin|theracurmin)\b", re.I)),
        ("Luteolin", re.compile(r"\bluteolin\b", re.I)),
        ("Cannabidiol (CBD)", re.compile(r"\b(?:cannabidiol|\bcbd\b)\b", re.I)),
        ("Glutathione", re.compile(r"\bglutathione\b", re.I)),
        ("Vitamin D / Fish oil / Copper", re.compile(r"\b(?:vitamin\s*d|fish\s*oil|omega-?3|copper\s+supplement)\b", re.I)),
        ("HMB (beta-hydroxy-beta-methylbutyrate)", re.compile(r"\b(?:hmb|methylbutyrate)\b", re.I)),
        ("Lunasin", re.compile(r"\blunasin\b", re.I)),
        ("Astaxanthin / Ozone therapy", re.compile(r"\b(?:astaxanthin|ozone\s+therap\w*)\b", re.I)),
        ("Multidisciplinary care (nutrition / NIV / PT)", re.compile(r"\b(?:nutrition\w*|caloric|non-?invasive\s+ventilation|\bniv\b|fvc|physical\s+therap\w*|speech\s+therap\w*)\b", re.I)),
    ),
}


class PersonalDocumentAnalyzer:
    """Local private data analysis agent comparing personal documents against the Central Knowledge Base."""

    def __init__(
        self,
        central_output_dir: Path = DEFAULT_CENTRAL_OUTPUT_DIR,
        drive_client: GoogleDriveReadOnlyClient | None = None,
        gemini_client: GeminiClient | None = None,
        pipeline_dir: Path = DEFAULT_PIPELINE_DIR,
    ) -> None:
        from agents.ai_synthesis.agent import AISynthesisAgent
        from agents.document_extraction.agent import DocumentExtractionAgent
        from agents.timeline_evaluation.agent import TimelineEvaluationAgent
        from agents.virtual_timeline.agent import VirtualTimelineAgent

        self.central_output_dir = central_output_dir
        self.drive_client = drive_client
        self.gemini_client = gemini_client or GeminiClient()
        self.pipeline_dir = pipeline_dir
        self.extraction_agent = DocumentExtractionAgent(pipeline_dir=pipeline_dir)
        self.timeline_agent = VirtualTimelineAgent(pipeline_dir=pipeline_dir)
        self.evaluation_agent = TimelineEvaluationAgent(pipeline_dir=pipeline_dir)
        self.ai_synthesis_agent = AISynthesisAgent(gemini_client=self.gemini_client)

    def analyze(
        self,
        uploaded_files: list[dict[str, Any]] | None = None,
        folder_path: str | None = None,
        drive_folder: str | None = None,
        drive_access_token: str | None = None,
        google_links: list[str] | None = None,
        pasted_notes: str | None = None,
        save_local_report: bool = False,
        include_subfolders: bool = True,
        force_reanalyze: bool = False,
        use_ai: bool = True,
        gemini_api_key: str | None = None,
        gemini_model: str | None = None,
        document_type_priority: list[str] | None = None,
        enabled_document_types: list[str] | None = None,
        progress_callback: Callable[[dict[str, Any]], None] | None = None,
    ) -> AnalysisReport:
        """Ingest personal files/folder/Drive folder locally and compare against central research knowledge."""
        priority_order = normalize_priority_order(document_type_priority)
        enabled_types = normalize_enabled_types(enabled_document_types)
        rank_map = priority_rank_map(priority_order)
        disabled_types = [t for t in priority_order if t not in enabled_types]
        def _emit(
            *,
            phase: str,
            message: str,
            current_document: str = "",
            completed: int = 0,
            total: int = 0,
            percent: int = 0,
        ) -> None:
            if progress_callback is not None:
                try:
                    progress_callback(
                        {
                            "phase": phase,
                            "message": message,
                            "current_document": current_document,
                            "completed": completed,
                            "total": total,
                            "percent": max(0, min(100, int(percent))),
                        }
                    )
                except Exception:  # noqa: BLE001
                    pass

        _emit(phase="starting", message="Starting local document analysis...", percent=2)
        docs: list[ParsedDocument] = []
        skipped: list[SkippedFile] = []
        drive_warnings: list[str] = []
        drive_used = False
        manifest_cache = FileManifestCache()
        manifest_dirty = False
        pending_ai_classify: list[dict[str, Any]] = []

        # Pre-collect any uploaded `.pals.json` sidecar files so they apply to sibling uploaded documents
        uploaded_sidecars: dict[str, tuple[bytes, str]] = {}
        for item in uploaded_files or []:
            fname = str(item.get("name") or "").strip()
            if is_sidecar_file(fname):
                b64 = str(item.get("content_base64") or "")
                if b64:
                    try:
                        sc_bytes = base64.b64decode(b64, validate=False)
                        sc_ts = str(item.get("last_modified") or "")
                        uploaded_sidecars[fname.replace("\\", "/").lower()] = (sc_bytes, sc_ts)
                    except Exception:  # noqa: BLE001
                        pass

        def _ingest_bytes(
            fname: str,
            raw: bytes,
            origin: str,
            note_prefix: str = "",
            source_url: str = "",
            cache_key: str = "",
            file_timestamp: str = "",
            sidecar_bytes: bytes = b"",
            sidecar_timestamp: str = "",
            sidecar_sha256: str = "",
        ) -> bool:
            """Validate, check timestamp cache, apply `.pals.json` ignore rules, parse, and route one file."""
            nonlocal manifest_dirty
            ext_label = Path(fname).suffix.lower() or "(no extension)"
            allowed, skip_cat, skip_reason = classify_file(fname, size_bytes=len(raw))
            if not allowed:
                skipped.append(
                    SkippedFile(
                        name=fname,
                        origin=origin,
                        reason_category=skip_cat or "unsupported_format",
                        reason=skip_reason or "File skipped by allowlist rules.",
                        file_format=ext_label,
                    )
                )
                return False

            # Check persistent timestamp manifest cache before re-parsing/OCR
            if cache_key and file_timestamp:
                cached = manifest_cache.lookup(
                    cache_key=cache_key,
                    file_timestamp=file_timestamp,
                    file_size=len(raw),
                    sidecar_timestamp=sidecar_timestamp,
                    sidecar_sha256=sidecar_sha256,
                    force_reanalyze=force_reanalyze,
                )
                if cached is not None:
                    pd_data = cached["parsed_doc"]
                    cached_dt = normalize_document_type(pd_data.get("document_type"))
                    cached_dt_src = str(pd_data.get("document_type_source") or "")
                    cached_dt_reason = str(pd_data.get("document_type_reason") or "")
                    cached_ai_sum = [str(x).strip() for x in (pd_data.get("ai_content_summary") or []) if str(x).strip()]
                    cached_text = str(pd_data.get("text") or "")
                    parsed_doc = ParsedDocument(
                        name=str(pd_data.get("name") or fname),
                        file_format=str(pd_data.get("file_format") or ext_label),
                        origin=str(pd_data.get("origin") or origin),
                        status=str(pd_data.get("status") or "parsed"),
                        char_count=int(pd_data.get("char_count") or 0),
                        note=str(pd_data.get("note") or "") + " [reused from timestamp cache]",
                        text=cached_text,
                        source_url=source_url or str(pd_data.get("source_url") or ""),
                        from_cache=True,
                        ignored_quotes_applied=list(cached.get("ignored_quotes_applied") or []),
                        ignored_sections_applied=list(cached.get("ignored_sections_applied") or []),
                        ignored_pages_applied=list(cached.get("ignored_pages_applied") or []),
                        document_type=cached_dt or "background_reference",
                        document_type_source=cached_dt_src or "default",
                        document_type_reason=cached_dt_reason,
                        ai_content_summary=cached_ai_sum,
                    )
                    docs.append(parsed_doc)
                    needs_ai_summary_backfill = use_ai and bool(cached_text.strip()) and not cached_ai_sum
                    if not cached_dt or needs_ai_summary_backfill:
                        sc_dt_raw = parse_sidecar_rules(sidecar_bytes).get("document_type", "") if sidecar_bytes else ""
                        pending_ai_classify.append(
                            {
                                "doc": parsed_doc,
                                "cache_key": cache_key,
                                "preserve_existing_type": bool(cached_dt),
                                "sidecar_document_type": sc_dt_raw or cached_dt or None,
                                "pd_data_ref": pd_data,
                            }
                        )
                    return True

            # Parse optional sibling `.json` sidecar rules BEFORE extraction so `ignore_pages` skips pages/OCR early
            rules: dict[str, Any] = parse_sidecar_rules(sidecar_bytes) if sidecar_bytes else {}
            requested_ignore_pages: list[int] = list(rules.get("ignore_pages") or [])

            try:
                parsed_doc = extract_document_bytes(
                    fname,
                    raw,
                    origin=origin,
                    ignore_pages=requested_ignore_pages or None,
                )
                if source_url:
                    parsed_doc.source_url = source_url
            except Exception as exc:  # noqa: BLE001
                skipped.append(
                    SkippedFile(
                        name=fname,
                        origin=origin,
                        reason_category="read_or_parse_error",
                        reason=f"Parse error: {exc}",
                        file_format=ext_label,
                    )
                )
                return False

            if parsed_doc.status == "unreadable":
                skipped.append(
                    SkippedFile(
                        name=fname,
                        origin=origin,
                        reason_category="read_or_parse_error",
                        reason=f"{note_prefix}{parsed_doc.note}",
                        file_format=parsed_doc.file_format,
                    )
                )
                return False

            # Apply optional sibling `.json` sidecar `ignore_pages`, `ignore_sections`, `ignore`, and `document_type` rules
            ignored_applied: list[str] = []
            ignored_sections_applied: list[str] = []
            ignored_pages_applied: list[int] = list(parsed_doc.ignored_pages_applied or [])
            sidecar_doc_type = ""
            if sidecar_bytes:
                if ignored_pages_applied:
                    note_prefix = f"{note_prefix}[sidecar .json: ignored page(s) {format_page_ranges(ignored_pages_applied)}] "
                raw_sc_dt = str(rules.get("document_type") or "").strip()
                if raw_sc_dt:
                    norm_sc_dt = normalize_document_type(raw_sc_dt)
                    if norm_sc_dt:
                        sidecar_doc_type = norm_sc_dt
                        note_prefix = f"{note_prefix}[sidecar .json: document_type={norm_sc_dt}] "
                    else:
                        note_prefix = f"{note_prefix}[sidecar .json warning: unknown document_type '{raw_sc_dt}'] "
                if rules.get("ignore_sections"):
                    cleaned_sec, ignored_sections_applied, sec_method = apply_ignore_sections(
                        parsed_doc.text,
                        rules["ignore_sections"],
                        gemini_client=self.gemini_client,
                        use_ai=use_ai,
                        api_key_override=gemini_api_key,
                        model_override=gemini_model,
                    )
                    parsed_doc.text = cleaned_sec
                    parsed_doc.char_count = len(cleaned_sec)
                    parsed_doc.ignored_sections_applied = ignored_sections_applied
                    if ignored_sections_applied:
                        note_prefix = f"{note_prefix}[sidecar .json: ignored {len(ignored_sections_applied)} section(s) via {sec_method}] "
                if rules.get("ignore"):
                    cleaned_text, ignored_applied = apply_ignore_quotes(parsed_doc.text, rules["ignore"])
                    parsed_doc.text = cleaned_text
                    parsed_doc.char_count = len(cleaned_text)
                    parsed_doc.ignored_quotes_applied = ignored_applied
                    if ignored_applied:
                        note_prefix = f"{note_prefix}[sidecar .json: ignored {len(ignored_applied)} quote(s)] "
                if rules.get("error"):
                    note_prefix = f"{note_prefix}[sidecar .json warning: {rules['error']}] "

            # Initialize document type locally; batched AI classification + summary runs once after ingestion
            if sidecar_doc_type:
                parsed_doc.document_type = sidecar_doc_type
                parsed_doc.document_type_source = "sidecar"
                parsed_doc.document_type_reason = "Explicitly set in .json sidecar"
            else:
                h_type, h_reason = classify_document_type_heuristic(parsed_doc.name, parsed_doc.text, origin=parsed_doc.origin)
                parsed_doc.document_type = h_type
                parsed_doc.document_type_source = "default" if "(default)" in h_reason else "heuristic"
                parsed_doc.document_type_reason = h_reason

            if note_prefix:
                parsed_doc.note = f"{note_prefix}{parsed_doc.note}"

            pd_cache_dict: dict[str, Any] = {
                "name": parsed_doc.name,
                "file_format": parsed_doc.file_format,
                "origin": parsed_doc.origin,
                "status": parsed_doc.status,
                "char_count": parsed_doc.char_count,
                "note": parsed_doc.note,
                "text": parsed_doc.text,
                "source_url": parsed_doc.source_url,
                "document_type": parsed_doc.document_type,
                "document_type_source": parsed_doc.document_type_source,
                "document_type_reason": parsed_doc.document_type_reason,
                "ai_content_summary": parsed_doc.ai_content_summary,
            }

            # Store in persistent manifest cache for future runs
            if cache_key and file_timestamp:
                manifest_cache.store(
                    cache_key=cache_key,
                    document_name=parsed_doc.name,
                    file_timestamp=file_timestamp,
                    file_size=len(raw),
                    sidecar_timestamp=sidecar_timestamp,
                    sidecar_sha256=sidecar_sha256,
                    parsed_doc_dict=pd_cache_dict,
                    ignored_quotes_applied=ignored_applied,
                    ignored_sections_applied=ignored_sections_applied,
                    ignored_pages_applied=ignored_pages_applied,
                )
                manifest_dirty = True

            if use_ai and (parsed_doc.text.strip() or not sidecar_doc_type):
                pending_ai_classify.append(
                    {
                        "doc": parsed_doc,
                        "cache_key": cache_key,
                        "preserve_existing_type": False,
                        "sidecar_document_type": sidecar_doc_type or None,
                        "pd_data_ref": manifest_cache.entries[cache_key]["parsed_doc"]
                        if (cache_key and cache_key in manifest_cache.entries)
                        else None,
                    }
                )

            docs.append(parsed_doc)
            return True

        # 1. Uploaded files from browser (base64 encoded)
        upload_candidates = [
            item for item in (uploaded_files or [])
            if not is_sidecar_file(str(item.get("name") or "").strip())
        ]
        total_uploads = len(upload_candidates)
        for u_idx, item in enumerate(upload_candidates, start=1):
            fname = str(item.get("name") or "uploaded_file").strip()
            _emit(
                phase="parsing",
                message=f"Analyzing uploaded document ({u_idx}/{total_uploads})...",
                current_document=fname,
                completed=u_idx - 1,
                total=total_uploads,
                percent=8 + int(70 * (u_idx - 1) / max(1, total_uploads)),
            )
            ext_label = Path(fname).suffix.lower() or "(no extension)"
            from_folder = bool(item.get("from_folder", False))
            if not include_subfolders and from_folder:
                rel_parts = PurePosixPath(fname.replace("\\", "/")).parts
                if len(rel_parts) > 2:
                    continue

            client_read_error = str(item.get("client_read_error") or "").strip()
            if client_read_error:
                skipped.append(
                    SkippedFile(
                        name=fname,
                        origin="upload",
                        reason_category="read_or_parse_error",
                        reason=f"Browser could not read file: {client_read_error}",
                        file_format=ext_label,
                    )
                )
                continue

            raw_size = item.get("size_bytes")
            declared_size = int(raw_size) if isinstance(raw_size, int) or (isinstance(raw_size, str) and raw_size.isdigit()) else None
            allowed, skip_cat, skip_reason = classify_file(fname, size_bytes=declared_size)
            if not allowed:
                skipped.append(
                    SkippedFile(
                        name=fname,
                        origin="upload",
                        reason_category=skip_cat or "unsupported_format",
                        reason=skip_reason or "File skipped by allowlist rules.",
                        file_format=ext_label,
                    )
                )
                continue

            b64 = str(item.get("content_base64") or "")
            if not b64:
                skipped.append(
                    SkippedFile(
                        name=fname,
                        origin="upload",
                        reason_category="read_or_parse_error",
                        reason="File content was empty or could not be read.",
                        file_format=ext_label,
                    )
                )
                continue
            try:
                raw = base64.b64decode(b64, validate=False)
            except Exception as exc:  # noqa: BLE001
                skipped.append(
                    SkippedFile(
                        name=fname,
                        origin="upload",
                        reason_category="read_or_parse_error",
                        reason=f"Could not decode uploaded file bytes: {exc}",
                        file_format=ext_label,
                    )
                )
                continue
            sc_ts, sc_sha, sc_bytes = find_mapped_sidecar(fname, uploaded_sidecars)
            upload_ts = str(item.get("last_modified") or "")
            _ingest_bytes(
                fname,
                raw,
                origin="upload",
                cache_key=f"upload:{fname.replace(chr(92), '/')}",
                file_timestamp=upload_ts,
                sidecar_bytes=sc_bytes,
                sidecar_timestamp=sc_ts,
                sidecar_sha256=sc_sha,
            )

        # 2. Local folder path scan (strictly local read-only; recursive subfolders on by default)
        folder_warning: str | None = None
        if folder_path and folder_path.strip():
            target_dir = Path(folder_path.strip()).expanduser()
            if not target_dir.is_absolute():
                target_dir = (PERSONAL_ROOT.parent / target_dir).resolve()
            if not target_dir.exists():
                folder_warning = f"Local folder not found: {target_dir}"
            elif target_dir.is_file():
                ext_label = target_dir.suffix.lower() or "(no extension)"
                try:
                    file_size = target_dir.stat().st_size
                except OSError as exc:
                    skipped.append(
                        SkippedFile(
                            name=target_dir.name,
                            origin="local_folder",
                            reason_category="read_or_parse_error",
                            reason=f"Could not inspect local file: {exc}",
                            file_format=ext_label,
                        )
                    )
                    file_size = None
                if file_size is not None:
                    allowed, skip_cat, skip_reason = classify_file(target_dir.name, size_bytes=file_size)
                    if not allowed:
                        skipped.append(
                            SkippedFile(
                                name=target_dir.name,
                                origin="local_folder",
                                reason_category=skip_cat or "unsupported_format",
                                reason=skip_reason or "File skipped by allowlist rules.",
                                file_format=ext_label,
                            )
                        )
                    else:
                        try:
                            raw_bytes = target_dir.read_bytes()
                        except OSError as exc:
                            skipped.append(
                                SkippedFile(
                                    name=target_dir.name,
                                    origin="local_folder",
                                    reason_category="read_or_parse_error",
                                    reason=f"Could not read local file: {exc}",
                                    file_format=ext_label,
                                )
                            )
                        else:
                            _, sc_ts, sc_sha, sc_bytes = find_local_sidecar(target_dir)
                            local_ts = str(round(target_dir.stat().st_mtime, 3))
                            _ingest_bytes(
                                target_dir.name,
                                raw_bytes,
                                origin="local_folder",
                                source_url=target_dir.resolve().as_uri(),
                                cache_key=f"local:{target_dir.resolve()}",
                                file_timestamp=local_ts,
                                sidecar_bytes=sc_bytes,
                                sidecar_timestamp=sc_ts,
                                sidecar_sha256=sc_sha,
                            )
            else:
                count = 0
                depth_capped = False
                queue: deque[tuple[Path, int]] = deque([(target_dir, 0)])
                while queue:
                    current_dir, depth = queue.popleft()
                    try:
                        children = sorted(current_dir.iterdir(), key=lambda p: p.name.lower())
                    except OSError as exc:
                        rel_dir = current_dir.relative_to(target_dir).as_posix() if current_dir != target_dir else "."
                        skipped.append(
                            SkippedFile(
                                name=f"{rel_dir}/",
                                origin="local_folder",
                                reason_category="read_or_parse_error",
                                reason=f"Could not list directory: {exc}",
                                file_format="folder",
                            )
                        )
                        continue
                    for child in children:
                        rel_name = child.relative_to(target_dir).as_posix()
                        if child.is_dir():
                            if is_hidden_or_system_dir(child.name):
                                skipped.append(
                                    SkippedFile(
                                        name=f"{rel_name}/",
                                        origin="local_folder",
                                        reason_category="hidden_or_system_file",
                                        reason=f"Hidden/system folder ('{child.name}') skipped.",
                                        file_format="folder",
                                    )
                                )
                                continue
                            if include_subfolders and not child.is_symlink():
                                if depth + 1 <= MAX_FOLDER_DEPTH:
                                    queue.append((child, depth + 1))
                                else:
                                    depth_capped = True
                            continue
                        if not child.is_file():
                            continue
                        if is_sidecar_file(child.name):
                            continue  # Sidecar `.pals.json` files attach automatically to sibling documents

                        ext_label = child.suffix.lower() or "(no extension)"
                        try:
                            file_size = child.stat().st_size
                        except OSError as exc:
                            skipped.append(
                                SkippedFile(
                                    name=rel_name,
                                    origin="local_folder",
                                    reason_category="read_or_parse_error",
                                    reason=f"Could not inspect local file: {exc}",
                                    file_format=ext_label,
                                )
                            )
                            continue

                        allowed, skip_cat, skip_reason = classify_file(rel_name, size_bytes=file_size)
                        if not allowed:
                            skipped.append(
                                SkippedFile(
                                    name=rel_name,
                                    origin="local_folder",
                                    reason_category=skip_cat or "unsupported_format",
                                    reason=skip_reason or "File skipped by allowlist rules.",
                                    file_format=ext_label,
                                )
                            )
                            continue

                        if count >= MAX_FOLDER_FILES:
                            folder_warning = f"Folder scan capped at {MAX_FOLDER_FILES} supported files."
                            queue.clear()
                            break

                        try:
                            raw_bytes = child.read_bytes()
                        except OSError as exc:
                            skipped.append(
                                SkippedFile(
                                    name=rel_name,
                                    origin="local_folder",
                                    reason_category="read_or_parse_error",
                                    reason=f"Could not read local file: {exc}",
                                    file_format=ext_label,
                                )
                            )
                            continue

                        _, sc_ts, sc_sha, sc_bytes = find_local_sidecar(child)
                        local_ts = str(round(child.stat().st_mtime, 3))
                        _emit(
                            phase="parsing",
                            message=f"Analyzing local document ({count + 1})...",
                            current_document=rel_name,
                            completed=count,
                            total=0,
                            percent=min(78, 12 + count * 2),
                        )
                        if _ingest_bytes(
                            rel_name,
                            raw_bytes,
                            origin="local_folder",
                            source_url=child.resolve().as_uri(),
                            cache_key=f"local:{child.resolve()}",
                            file_timestamp=local_ts,
                            sidecar_bytes=sc_bytes,
                            sidecar_timestamp=sc_ts,
                            sidecar_sha256=sc_sha,
                        ):
                            count += 1
                if depth_capped and not folder_warning:
                    folder_warning = f"Local subfolder recursion capped at depth {MAX_FOLDER_DEPTH}."
                if count == 0 and not folder_warning:
                    scope_note = " (including subfolders)" if include_subfolders else " (top-level folder only)"
                    folder_warning = (
                        f"No supported readable files ({', '.join(SUPPORTED_EXTENSIONS)}) found in {target_dir}{scope_note}."
                    )

        # 2b. Google Drive folder (strictly read-only via drive.readonly scope; recursive subfolders on by default)
        if drive_folder and drive_folder.strip():
            drive_used = True
            client = self.drive_client or GoogleDriveReadOnlyClient()
            try:
                def _can_skip_drive_download(fid: str, out_name: str, mtime: str, sc_mtime: str) -> bool:
                    ckey = f"drive:{fid}/{out_name.replace(chr(92), '/')}"
                    return (
                        manifest_cache.lookup_by_timestamp(
                            cache_key=ckey,
                            file_timestamp=f"mtime:{mtime}",
                            sidecar_timestamp=sc_mtime,
                            force_reanalyze=force_reanalyze,
                        )
                        is not None
                    )

                fetch_res = client.fetch_folder_detailed(
                    drive_folder.strip(),
                    access_token_override=drive_access_token,
                    include_subfolders=include_subfolders,
                    progress_callback=progress_callback,
                    skip_download_fn=_can_skip_drive_download,
                )
                drive_warnings.extend(fetch_res.warnings)
                skipped.extend(fetch_res.skipped)
                prefix = f"[Google Drive read-only folder {fetch_res.folder_id}] "

                # 2b-i. Restore unchanged Google Drive files directly from manifest cache (0 bytes downloaded!)
                for cached_fname in fetch_res.skipped_cached_files:
                    ckey = f"drive:{fetch_res.folder_id}/{cached_fname.replace(chr(92), '/')}"
                    rec = manifest_cache.entries.get(ckey)
                    if not isinstance(rec, dict) or not isinstance(rec.get("parsed_doc"), dict):
                        continue
                    pd_data = rec["parsed_doc"]
                    cached_dt = normalize_document_type(pd_data.get("document_type"))
                    cached_dt_src = str(pd_data.get("document_type_source") or "")
                    cached_dt_reason = str(pd_data.get("document_type_reason") or "")
                    cached_ai_sum = [str(x).strip() for x in (pd_data.get("ai_content_summary") or []) if str(x).strip()]
                    cached_text = str(pd_data.get("text") or "")
                    parsed_doc = ParsedDocument(
                        name=str(pd_data.get("name") or cached_fname),
                        file_format=str(pd_data.get("file_format") or (Path(cached_fname).suffix.lower() or "")),
                        origin="google_drive_readonly",
                        status=str(pd_data.get("status") or "parsed"),
                        char_count=int(pd_data.get("char_count") or 0),
                        note=str(pd_data.get("note") or "") + " [reused from timestamp cache (Drive download skipped)]",
                        text=cached_text,
                        source_url=fetch_res.file_urls.get(cached_fname, "") or str(pd_data.get("source_url") or ""),
                        from_cache=True,
                        ignored_quotes_applied=list(rec.get("ignored_quotes_applied") or []),
                        ignored_sections_applied=list(rec.get("ignored_sections_applied") or []),
                        ignored_pages_applied=list(rec.get("ignored_pages_applied") or []),
                        document_type=cached_dt or "background_reference",
                        document_type_source=cached_dt_src or "default",
                        document_type_reason=cached_dt_reason,
                        ai_content_summary=cached_ai_sum,
                    )
                    docs.append(parsed_doc)
                    if not cached_dt or (use_ai and bool(cached_text.strip()) and not cached_ai_sum):
                        pending_ai_classify.append(
                            {
                                "doc": parsed_doc,
                                "cache_key": ckey,
                                "preserve_existing_type": bool(cached_dt),
                                "sidecar_document_type": cached_dt if cached_dt_src == "sidecar" else None,
                                "pd_data_ref": pd_data,
                            }
                        )

                # 2b-ii. Process newly downloaded/changed Google Drive files
                drive_sidecars: dict[str, tuple[bytes, str]] = {}
                for fname, raw_bytes in fetch_res.files:
                    if is_sidecar_file(fname):
                        sc_mtime = fetch_res.file_modified_times.get(fname, "") or hashlib.sha256(raw_bytes).hexdigest()[:16]
                        drive_sidecars[fname.replace("\\", "/").lower()] = (raw_bytes, sc_mtime)
                drive_docs = [(fname, raw_bytes) for fname, raw_bytes in fetch_res.files if not is_sidecar_file(fname)]
                total_drive_docs = len(drive_docs)
                for d_idx, (fname, raw_bytes) in enumerate(drive_docs, start=1):
                    _emit(
                        phase="parsing",
                        message=f"Analyzing document ({d_idx}/{total_drive_docs})...",
                        current_document=fname,
                        completed=d_idx - 1,
                        total=total_drive_docs,
                        percent=40 + int(35 * (d_idx - 1) / max(1, total_drive_docs)),
                    )
                    sc_ts, sc_sha, sc_bytes = find_mapped_sidecar(fname, drive_sidecars)
                    drive_mtime = fetch_res.file_modified_times.get(fname, "")
                    drive_sig = f"mtime:{drive_mtime}" if drive_mtime else f"sha256:{hashlib.sha256(raw_bytes).hexdigest()[:20]}"
                    _ingest_bytes(
                        fname,
                        raw_bytes,
                        origin="google_drive_readonly",
                        note_prefix=prefix,
                        source_url=fetch_res.file_urls.get(fname, ""),
                        cache_key=f"drive:{fetch_res.folder_id}/{fname.replace(chr(92), '/')}",
                        file_timestamp=drive_sig,
                        sidecar_bytes=sc_bytes,
                        sidecar_timestamp=sc_ts,
                        sidecar_sha256=sc_sha,
                    )
            except DriveReadOnlyViolationError:
                raise
            except DriveConfigurationError as exc:
                drive_warnings.append(str(exc))
                skipped.append(
                    SkippedFile(
                        name=f"Google Drive folder ({drive_folder.strip()[:60]})",
                        origin="google_drive_readonly",
                        reason_category="read_or_parse_error",
                        reason=str(exc),
                        file_format="Google Drive (read-only)",
                    )
                )

        # 3. Google Docs / Sheets / Slides links (metadata only — never fetched externally for privacy)
        for raw_link in google_links or []:
            link = raw_link.strip()
            if not link:
                continue
            gtype = "Google Workspace link"
            if "docs.google.com/document" in link:
                gtype = "Google Doc link"
            elif "docs.google.com/spreadsheets" in link:
                gtype = "Google Sheet link"
            elif "docs.google.com/presentation" in link:
                gtype = "Google Slides link"
            docs.append(
                ParsedDocument(
                    name=link[:90] + ("..." if len(link) > 90 else ""),
                    file_format=gtype,
                    origin="google_link",
                    status="metadata_only",
                    char_count=0,
                    note=(
                        "Cloud links are intentionally not fetched over the internet to protect privacy. "
                        "Export the Google file as .pdf, .docx, or .xlsx and upload it, or paste relevant text below."
                    ),
                )
            )

        # 4. Optional pasted notes / excerpts
        if pasted_notes and pasted_notes.strip():
            cleaned_notes = _normalize_text(pasted_notes)
            docs.append(
                ParsedDocument(
                    name="Pasted personal notes / excerpts",
                    file_format="text",
                    origin="pasted_note",
                    status="parsed",
                    char_count=len(cleaned_notes),
                    note="Normalized locally in memory.",
                    text=cleaned_notes[:60000],
                )
            )

        if not docs and not skipped and not folder_warning and not drive_warnings:
            raise ValueError(
                "Please provide at least one file, a local folder path, a Google Drive folder, a Google link, or pasted notes to analyze."
            )

        # Batched Gemini AI classification + content summary (7 docs/call -> stays well under Free Tier 15 RPM)
        if pending_ai_classify:
            _emit(
                phase="ai_classify",
                message=f"Classifying & summarizing {len(pending_ai_classify)} document(s) in batches...",
                current_document="",
                completed=0,
                total=len(pending_ai_classify),
                percent=78,
            )
            batch_inputs = [
                {
                    "id": str(idx),
                    "name": item["doc"].name,
                    "origin": item["doc"].origin,
                    "text": item["doc"].text,
                    "sidecar_document_type": item.get("sidecar_document_type"),
                }
                for idx, item in enumerate(pending_ai_classify)
            ]
            batch_out = classify_and_summarize_batch(
                batch_inputs,
                gemini_client=self.gemini_client,
                use_ai=use_ai,
                api_key_override=gemini_api_key,
                model_override=gemini_model,
                batch_size=7,
            )
            for idx, item in enumerate(pending_ai_classify):
                res_tuple = batch_out.get(str(idx))
                if not res_tuple:
                    continue
                dt_new, src_new, reason_new, sum_new = res_tuple
                pdoc = item["doc"]
                pd_ref = item.get("pd_data_ref")
                if not item.get("preserve_existing_type"):
                    pdoc.document_type = dt_new
                    pdoc.document_type_source = src_new
                    pdoc.document_type_reason = reason_new
                    if isinstance(pd_ref, dict):
                        pd_ref["document_type"] = dt_new
                        pd_ref["document_type_source"] = src_new
                        pd_ref["document_type_reason"] = reason_new
                        manifest_dirty = True
                if sum_new:
                    pdoc.ai_content_summary = sum_new
                    if isinstance(pd_ref, dict):
                        pd_ref["ai_content_summary"] = sum_new
                        manifest_dirty = True

        # Assign priority ranks and apply user's document type enable/disable filter
        for d in docs:
            if d.origin in ("google_link", "pasted_note") and d.document_type_source == "default" and not d.document_type_reason:
                dt_id, dt_source, dt_reason = classify_document_type(
                    name=d.name,
                    text=d.text,
                    origin=d.origin,
                    gemini_client=self.gemini_client,
                    use_ai=False,
                )
                d.document_type = dt_id
                d.document_type_source = dt_source
                d.document_type_reason = dt_reason
            d.document_type = normalize_document_type(d.document_type) or "background_reference"
            d.priority_rank = rank_map.get(d.document_type, len(priority_order))
            d.excluded_by_type = d.document_type not in enabled_types
            if d.excluded_by_type:
                dt_lbl = get_document_type_info(d.document_type)["label"]
                excl_tag = f"[excluded by document type filter: {dt_lbl}]"
                if excl_tag not in d.note:
                    d.note = f"{excl_tag} {d.note}".strip()

        # Sort active documents by configured priority rank (1 = highest) so downstream stages prefer higher-priority sources
        active_docs = sorted(
            [d for d in docs if not d.excluded_by_type],
            key=lambda d: (d.priority_rank, d.name.lower()),
        )
        excluded_by_type_count = len(docs) - len(active_docs)
        doc_type_priority_meta: dict[str, Any] = {
            "priority_order": priority_order,
            "enabled_types": [t for t in priority_order if t in enabled_types],
            "disabled_types": disabled_types,
            "excluded_documents_count": excluded_by_type_count,
            "catalog": get_document_type_catalog(),
        }

        # Extract signals strictly from active parsed local text
        _emit(
            phase="signals",
            message=f"Comparing {len(active_docs)} active document(s) against central ALS knowledge...",
            current_document="",
            completed=len(docs),
            total=len(docs),
            percent=82,
        )
        combined_text = "\n".join(d.text for d in active_docs if d.text)
        detected_themes: dict[str, list[str]] = {}
        precomputed_theme_ev: dict[str, list[dict[str, str]]] = {}
        for theme, patterns in SIGNAL_CATALOG.items():
            matched = [label for label, pat in patterns if pat.search(combined_text)]
            if not matched:
                continue
            # Filter out terms that ONLY appeared in generic lab-brochure background text (e.g. "E.g., cigarette smoke")
            theme_ev = self._extract_document_evidence_for_theme(theme, active_docs)
            if theme == "genetic" and theme_ev:
                theme_ev = self._verify_genetic_evidence_with_ai(
                    theme_ev,
                    use_ai=use_ai,
                    api_key_override=gemini_api_key,
                    model_override=gemini_model,
                )
            precomputed_theme_ev[theme] = theme_ev
            personal_ev = [e for e in theme_ev if e.get("evidence_type") in ("measurement", "qualitative_finding")]
            if not personal_ev:
                continue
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

        # Build privacy-minimized topic query for transparency logging (zero raw document text!)
        theme_names = ", ".join(sorted(detected_themes.keys())) or "general ALS overview"
        anonymized_query = sanitize_for_central(
            f"Compare ALS probable causes, reversals, and recovery correlations for themes: {theme_names}"
        )

        # Load Central Knowledge Base (central/output/) with clean local stub fallback
        causes_report = self._load_central_json("als_causes.json")
        reversals_report = self._load_central_json("als_reversals.json")
        correlations_report = self._load_central_json("correlation_analysis.json")
        loaded_reports: list[str] = []
        if causes_report:
            loaded_reports.append("central/output/als_causes.json")
        if reversals_report:
            loaded_reports.append("central/output/als_reversals.json")
        if correlations_report:
            loaded_reports.append("central/output/correlation_analysis.json")
        central_mode = "central_local_hook" if loaded_reports else "local_stub"

        probable_causes = self._build_probable_causes(
            detected_themes,
            causes_report,
            active_docs,
            precomputed_evidence=precomputed_theme_ev,
        )
        slowing_suggestions = self._build_slowing_suggestions(detected_themes, reversals_report, correlations_report)
        sources = self._collect_sources(causes_report, reversals_report, correlations_report)

        caveats: list[str] = [
            "Hypothesis & pattern comparison only: overlapping terms between your personal files and scientific literature do NOT prove what caused ALS and do NOT replace a neurologist's clinical diagnosis.",
            "Not a medical prescription: suggestions to slow ALS progression are research-grounded discussion topics to review with your treating neurologist or multidisciplinary ALS clinic—never start, stop, or alter medications or supplements independently.",
            "Correlation does not imply causation: statistical associations in ST.A.R. cohorts or single N=1 reversal cases do not establish clinical efficacy.",
        ]
        if not loaded_reports:
            caveats.append(
                "Local stub mode active: no central/output/*.json reports were found locally. "
                "Run run_all.bat (Windows) or ./run_all.sh (Linux/macOS) to populate live PubMed, ClinicalTrials.gov, and registry data."
            )
        if folder_warning:
            caveats.append(f"Folder scan notice: {folder_warning}")
        if drive_used:
            subfolder_mode = "recursive subfolders included" if include_subfolders else "top-level folder only"
            caveats.append(
                f"Google Drive read-only safeguard active (scope: {READONLY_SCOPE}; {subfolder_mode}): "
                "files were read strictly via paginated GET requests for local analysis; no changes were written to Google Drive."
            )
        for dw in drive_warnings:
            caveats.append(f"Google Drive notice: {dw}")
        if skipped:
            caveats.append(
                f"Skipped {len(skipped)} file(s)/folder(s) without interrupting the analysis "
                "(temporary/hidden/system files, unsupported formats, or unreadable/corrupt files). "
                "See the Skipped Files table for per-item reasons."
            )
        unreadable = [d.name for d in docs if d.status in ("unreadable", "metadata_only")]
        if unreadable:
            caveats.append(
                f"Metadata-only Google shortcut/link items ({len(unreadable)}: {', '.join(unreadable[:4])}): "
                "export as .pdf, .docx, or .xlsx (or use the Read-Only Google Drive folder selector) for full text extraction."
            )
        if reversals_report and reversals_report.get("privacy_and_overlap_note"):
            caveats.append(str(reversals_report["privacy_and_overlap_note"]))
        caveats.append(MEDICAL_DISCLAIMER)

        if manifest_dirty:
            manifest_cache.save()

        cached_count = sum(1 for d in docs if d.from_cache)
        file_summary = {
            "included_count": len(docs),
            "active_count": len(active_docs),
            "excluded_by_type_count": excluded_by_type_count,
            "skipped_count": len(skipped),
            "total_seen": len(docs) + len(skipped),
            "cached_count": cached_count,
            "reanalyzed_count": len(docs) - cached_count,
        }

        timeline_bundle = extract_timeline_and_suggestions(
            [(d.name, d.text) for d in active_docs if d.text],
            correlations_report=correlations_report,
        )
        timeline_payload = {k: v for k, v in timeline_bundle.items() if k != "contextual_suggestions"}
        contextual_suggestions = timeline_bundle.get("contextual_suggestions", [])
        all_tl_events = timeline_payload.get("events", [])
        genetic_ev_by_doc: dict[str, list[dict[str, str]]] = {}
        for ge in precomputed_theme_ev.get("genetic", []):
            genetic_ev_by_doc.setdefault(str(ge.get("name") or ""), []).append(ge)
        for d in docs:
            d.content_summary = self._summarize_document(
                d,
                all_tl_events,
                precomputed_genetic_ev=genetic_ev_by_doc.get(d.name),
            )

        def _verified_evidence_extractor(theme: str, target_docs: list[ParsedDocument]) -> list[dict[str, str]]:
            if theme == "genetic" and "genetic" in precomputed_theme_ev:
                names = {td.name for td in target_docs}
                return [e for e in precomputed_theme_ev["genetic"] if e.get("name") in names]
            return self._extract_document_evidence_for_theme(theme, target_docs)

        # 4-Agent Local Pipeline (strictly local & gitignored under personal_agent/data/pipeline/):
        # Stage 1: DocumentExtractionAgent -> Stage 2: VirtualTimelineAgent -> Stage 3: TimelineEvaluationAgent
        timeline_evaluation: dict[str, Any] = {}
        try:
            _emit(
                phase="pipeline_step1",
                message="Step 1/4: Writing structured per-document extractions...",
                completed=len(docs),
                total=len(docs),
                percent=85,
            )
            self.extraction_agent.run(
                docs=active_docs,
                signal_catalog=SIGNAL_CATALOG,
                evidence_extractor=_verified_evidence_extractor,
            )
            _emit(
                phase="pipeline_step2",
                message="Step 2/4: Building unified virtual timeline...",
                completed=len(docs),
                total=len(docs),
                percent=88,
            )
            self.timeline_agent.run(
                gemini_client=self.gemini_client,
                use_ai=use_ai,
                api_key_override=gemini_api_key,
                model_override=gemini_model,
            )
            _emit(
                phase="pipeline_step3",
                message="Step 3/4: Evaluating timeline & temporal correlations...",
                completed=len(docs),
                total=len(docs),
                percent=91,
            )
            timeline_evaluation, _ = self.evaluation_agent.run()
        except Exception:  # noqa: BLE001
            timeline_evaluation = {}

        executive_summary = self._build_executive_summary(
            detected_themes=detected_themes,
            probable_causes=probable_causes,
            slowing_suggestions=slowing_suggestions,
            timeline_payload=timeline_payload,
            timeline_evaluation=timeline_evaluation,
        )

        # Stage 4: AISynthesisAgent (optional bounded Gemini synthesis)
        _emit(
            phase="ai_synthesis",
            message="Step 4/4: Generating Gemini AI synthesis..." if use_ai else "Finalizing local analysis report...",
            completed=len(docs),
            total=len(docs),
            percent=94,
        )
        ai_synthesis = self.ai_synthesis_agent.run(
            docs=active_docs,
            detected_themes=detected_themes,
            probable_causes=probable_causes,
            slowing_suggestions=slowing_suggestions,
            timeline_payload=timeline_payload,
            timeline_evaluation=timeline_evaluation,
            executive_summary=executive_summary,
            document_type_priority=doc_type_priority_meta,
            use_ai=use_ai,
            api_key_override=gemini_api_key,
            model_override=gemini_model,
        )

        report = AnalysisReport(
            generated_at=datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC"),
            central_mode=central_mode,
            loaded_central_reports=loaded_reports,
            anonymized_topic_query=anonymized_query,
            documents_processed=[d.to_summary_dict() for d in docs],
            detected_themes=detected_themes,
            probable_causes=probable_causes,
            slowing_suggestions=slowing_suggestions,
            sources=sources,
            caveats_and_nuance=caveats,
            include_subfolders=include_subfolders,
            skipped_files=[sf.to_dict() for sf in skipped],
            file_summary=file_summary,
            timeline=timeline_payload,
            timeline_evaluation=timeline_evaluation,
            contextual_suggestions=contextual_suggestions,
            executive_summary=executive_summary,
            ai_synthesis=ai_synthesis,
            document_type_priority=doc_type_priority_meta,
        )

        # Optionally save a local JSON report ONLY inside gitignored personal_agent/data/analyses/
        if save_local_report:
            analyses_dir = PERSONAL_ROOT / "data" / "analyses"
            analyses_dir.mkdir(parents=True, exist_ok=True)
            stamp = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
            out_path = analyses_dir / f"analysis_{stamp}.json"
            out_path.write_text(json.dumps(report.to_dict(), indent=2, ensure_ascii=False), encoding="utf-8")
            report.saved_report_path = str(out_path.relative_to(PERSONAL_ROOT.parent))

        return report

    def _load_central_json(self, filename: str) -> dict[str, Any] | None:
        path = self.central_output_dir / filename
        if not path.is_file():
            return None
        try:
            return json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            return None

    @staticmethod
    def _theme_for_cause_name(name: str) -> str:
        low = name.lower()
        if any(k in low for k in ("genetic", "hereditary")):
            return "genetic"
        if any(k in low for k in ("environmental", "toxic")):
            return "environmental"
        if any(k in low for k in ("oxidative", "mitochondri")):
            return "oxidative"
        if any(k in low for k in ("glutamate", "excitotox")):
            return "glutamate"
        if any(k in low for k in ("protein", "tdp-43")):
            return "protein"
        return "other"

    _GENERAL_BACKGROUND_RE = re.compile(
        r"(?:\be\.g\.,?|\b(?:"
        r"algemene\s+informatie|achtergrondinformatie|toelichting|wat\s+is\b|"
        r"is\s+een\s+(?:zwaar|giftig|eiwit|gen|stof|enzym|neurotransmitter|belangrijk|veelvoorkomend)|"
        r"kan\s+leiden\s+tot|wordt\s+geassocieerd\s+met|speelt\s+een\s+rol\s+bij|"
        r"in\s+de\s+literatuur|onderzoek\s+toont|wetenschappelijk\s+onderzoek|bijvoorbeeld|"
        r"referentie\s+uitleg|overzicht\s+van|algemeen\s+geldt|zijn\s+ware\b|"
        r"general\s+information|background\s+information|overview\b|what\s+is\b|"
        r"is\s+a\s+(?:heavy|toxic|protein|gene|substance|enzyme|neurotransmitter|common)|"
        r"can\s+(?:cause|lead\s+to|reduce)|is\s+associated\s+with|plays\s+a\s+role\s+in|"
        r"in\s+general|for\s+example|studies\s+(?:show|suggest)|literature\s+(?:shows|suggests)|"
        r"sources?\s+of\s+exposure|major\s+sources?|common\s+sources?|another\s+potential|potential\s+exposure|"
        r"byproduct\s+of|outgassing|found\s+in\s+(?:foods?|many|various)|"
        r"detoxif(?:y|ies|ication)|polymorphisms?\s+can\s+result|"
        r"polycyclic\s+aromatic|charbroiled\s+(?:foods?|meats?)|inhibitors\s+substrates|substrates\s+inducers|"
        r"also\s+(?:high|present)\s+in\b|burning\s+of\b|other\s+treatments?\s+to\s+reduce|"
        r"in\s+smokers|female\s+smokers|smokers\s+and\s+in|smokersand|"
        r"motor\s+vehicle\s+exhaust|car\s+exhaust|diesel\s+exhaust|exhaust\s+fumes|smoking\s+cessation|stop\s+smoking|"
        r"minimizing\s+risk|minimize\s+exposure|reduce\s+exposure|avoid\s+exposure|is\s+harmful|second[- ]?hand\s+smoke|even\s+occasional|"
        r"food\s+and\s+cigarette\s+smoke|tobacco\s+and\s+cigarettes|cigarette\s+smoke,\s+gasoline"
        r")\b)",
        re.I,
    )
    _GENERIC_SMOKE_ONLY_RE = re.compile(r"^\s*(?:e\.g\.?,?\s*)?(?:cigarette\s+)?smok(?:e|ing)\s*\.?\s*$", re.I)
    _EXPLICIT_NEGATION_RE = re.compile(
        r"(?:\b(?:roken|smoking|tobacco|sigaretten|cigarettes?)\s*[:=-]?\s*(?:niet|geen|nee|nooit|no|none|never|negative)\b|"
        r"\b(?:non[- ]?smoker|never\s+smoked|does\s+not\s+smoke|no\s+smoking|niet[- ]?roker|rookt\s+niet)\b)",
        re.I,
    )
    _GENETIC_POSITIVE_RE = re.compile(
        r"(?:\b(?:"
        r"positive|positief|positiv|positif|positivo|"
        r"detected|aangetoond|nachgewiesen|détecté|detectado|"
        r"pathogenic|pathogeen|pathogen|pathogène|patogénico|"
        r"heterozygous|heterozygoot|heterozygot|hétérozygote|"
        r"homozygous|homozygoot|homozygot|homozygote|"
        r"carrier|drager|träger|porteur|portador|"
        r"repeat\s+expansion\s+(?:found|present|detected|confirmed)|"
        r"mutatie\s+(?:vastgesteld|gevonden|aangetoond)|"
        r"mutation\s+(?:detected|identified|found|confirmed)"
        r")\b|(?<![A-Za-z0-9])\+/[\+-](?![A-Za-z0-9])|(?<![A-Za-z0-9])-/\+(?![A-Za-z0-9]))",
        re.I,
    )
    _GENETIC_NEGATIVE_RE = re.compile(
        r"(?:\b(?:"
        r"not\s+detected|negative|negatief|negativ|négatif|negativo|"
        r"uitgesloten|ausgeschlossen|exclu|excluded|"
        r"niet\s+aangetoond|nicht\s+nachgewiesen|non\s+détecté|no\s+detectado|"
        r"wild[- ]?type|geen\s+mutatie|no\s+mutation|keine\s+mutation|aucune\s+mutation|sin\s+mutaci[oó]n|"
        r"unauffällig|normal\s+(?:allele|genotype|result|repeat)"
        r")\b|(?<![A-Za-z0-9])-/-?(?=\s|$|[.,;)\]]))",
        re.I,
    )
    _GENETIC_EDUCATIONAL_RE = re.compile(
        r"\b(?:"
        r"belangrijkste\s+gen|mogelijkheid\s+van\s+dna|familie\s+voor|familiaire\s+pati|"
        r"cellular\s+health|present\s+in\s+the\s+cytosol|present\s+in\s+the\s+mitochondria|"
        r"changes\s+in\s+the\s+sod\s+enzyme|genetic\s+counseling|preimplantatie"
        r")\b",
        re.I,
    )

    _UNIT_PATTERN = (
        r"(?:µg/L|ug/L|mcg/L|µg/g|ug/g|µg/dL|ug/dL|µg/m3|ug/m3|µg/m³|ug/m³|"
        r"ng/mL|ng/L|ng/g|mg/L|mg/dL|mg/kg|mg/g|mmol/L|µmol/L|umol/L|nmol/L|pmol/L|"
        r"pg/mL|g/L|U/L|U/mL|IU/L|IU/mL|kU/L|mEq/L|ppb|ppm|Bq/m3|Bq/m³|%|kPa|mmHg|"
        r"copies/mL|cells/µL|cells/uL|score|index|ratio)"
    )

    _VALUE_WITH_UNIT_RE = re.compile(
        r"^\s*(?:\([^)]{1,35}\)\s*)?(?:[:=|]\s*|\s{1,6})"
        r"(?P<val>(?:<=|>=|<|>|≤|≥)?\s*\d+(?:[.,]\d+)?\s*" + _UNIT_PATTERN + r")(?=$|[\s,;)\]])",
        re.I,
    )

    _TABULAR_VALUE_RE = re.compile(
        r"^\s*(?:\([^)]{1,35}\)\s*)?(?:[:=|]\s*|\t+|\s{2,})"
        r"(?P<val>(?:<=|>=|<|>|≤|≥)?\s*\d+(?:[.,]\d+)?)(?=$|[\s,;)\]])"
    )

    _DATE_OR_YEAR_RE = re.compile(r"^(?:19\d\d|20\d\d)$|^\d{1,2}[-/]\d{1,2}[-/]\d{2,4}$|^\d{4}[-/]\d{1,2}[-/]\d{1,2}$")

    _QUALITATIVE_RESULT_RE = re.compile(
        r"\b(?:"
        r"sterk\s+verhoogd|licht\s+verhoogd|verhoogd|verlaagd|afwijkend|te\s+hoog|te\s+laag|"
        r"niet\s+aangetoond|aangetoond|positief|negatief|normaal|binnen\s+referentie|"
        r"pathogeen|niet\s+gevonden|gevonden|aanwezig|afwezig|blootstelling|blootgesteld|"
        r"elevated|borderline|abnormal|high|low|not\s+detected|detected|positive|negative|"
        r"normal|within\s+range|pathogenic|present|absent|exposed|exposure"
        r")\b",
        re.I,
    )

    _REF_RANGE_RE = re.compile(
        r"(?:\((?:ref(?:erentie)?|norm(?:aal)?|reference)[^)]{0,35}\)|\b(?:ref(?:erentie)?|norm(?:aal)?)\s*[:=]?\s*(?:<=|>=|<|>|≤|≥)?\s*\d+(?:[.,]\d+)?(?:\s*[-–]\s*\d+(?:[.,]\d+)?)?(?:\s*[A-Za-zµ%/³]+)?)",
        re.I,
    )

    @classmethod
    def _extract_document_evidence_for_theme(cls, theme: str, docs: list[ParsedDocument]) -> list[dict[str, str]]:
        """Collect per-document evidence separating actual measurements, qualitative findings, and general mentions."""
        patterns = SIGNAL_CATALOG.get(theme)
        if not patterns:
            return []

        measurements: list[dict[str, str]] = []
        qualitative: list[dict[str, str]] = []
        general: list[dict[str, str]] = []

        for doc in docs:
            if not doc.text:
                continue
            doc_meas: list[dict[str, str]] = []
            doc_qual: list[dict[str, str]] = []
            doc_gen: list[dict[str, str]] = []
            seen_keys: set[tuple[str, str]] = set()

            for label, pat in patterns:
                hit_count = 0
                for m in pat.finditer(doc.text):
                    hit_count += 1
                    if hit_count > 25:
                        break
                    start, end = m.span()
                    line_start = doc.text.rfind("\n", 0, start)
                    line_end = doc.text.find("\n", end)
                    seg_start = (line_start + 1) if line_start >= 0 else 0
                    seg_end = line_end if line_end >= 0 else len(doc.text)
                    raw_line = doc.text[seg_start:seg_end]

                    # If the line is long (e.g. flattened PDF/pasted text without newlines),
                    # narrow to the containing sentence / clause around the match.
                    rel_start = start - seg_start
                    rel_end = end - seg_start
                    if len(raw_line) > 160:
                        left_chunk = raw_line[max(0, rel_start - 120) : rel_start]
                        right_chunk = raw_line[rel_end : min(len(raw_line), rel_end + 120)]
                        # Find last sentence/section boundary before match
                        left_breaks = [bm.end() for bm in re.finditer(r"(?:[.!?]\s+|---+\s*|\|\s*)", left_chunk)]
                        local_offset = left_breaks[-1] if left_breaks else 0
                        sub_start = max(0, rel_start - 120) + local_offset
                        # Find first sentence/section boundary after match
                        right_break = re.search(r"(?:[.!?](?:\s+|$)|\s+---+\s*)", right_chunk)
                        sub_end = rel_end + (right_break.end() if right_break else len(right_chunk))
                        raw_line = raw_line[sub_start:sub_end]
                        rel_start = start - (seg_start + sub_start)
                        rel_end = end - (seg_start + sub_start)

                    full_line = _normalize_text(raw_line)
                    if not full_line:
                        continue

                    after_match = raw_line[rel_end : rel_end + 70]

                    # 1. Try extracting a quantified measurement right after the parameter
                    measured_val = ""
                    m_unit = cls._VALUE_WITH_UNIT_RE.match(after_match)
                    if m_unit:
                        measured_val = _normalize_text(m_unit.group("val"))
                    else:
                        m_tab = cls._TABULAR_VALUE_RE.match(after_match)
                        if m_tab:
                            cand = _normalize_text(m_tab.group("val"))
                            bare = re.sub(r"^[<>≤≥=\s]+", "", cand)
                            if bare and not cls._DATE_OR_YEAR_RE.match(bare):
                                measured_val = cand

                    # 2. Extract status/reference notes strictly in the immediate post-match window
                    status_window = raw_line[rel_end : rel_end + 65]
                    status_bits: list[str] = []
                    m_qual = cls._QUALITATIVE_RESULT_RE.search(status_window)
                    if m_qual:
                        status_bits.append(m_qual.group(0).strip())
                    m_ref = cls._REF_RANGE_RE.search(status_window)
                    if m_ref:
                        ref_txt = _normalize_text(m_ref.group(0)).strip("()")
                        if ref_txt and ref_txt.lower() not in " ".join(status_bits).lower():
                            status_bits.append(ref_txt)
                    status_or_ref = " · ".join(status_bits)

                    # 3. Determine specific parameter name on this line (e.g. "Mercury (urine)") vs fallback label
                    left_side = _normalize_text(raw_line[:rel_end])
                    param_name = label
                    if 2 <= len(left_side) <= 45 and not cls._GENERAL_BACKGROUND_RE.search(left_side):
                        cleaned_left = re.sub(r"^(?:[-*•]\s*|\d{4}[-/]\d{1,2}[-/]\d{1,2}\s*[-:]?\s*)", "", left_side).strip(" :|-")
                        if 2 <= len(cleaned_left) <= 40:
                            param_name = cleaned_left
                    elif m.group(0).strip():
                        # If matched token itself is a crisp parameter name with parenthetical qualifier, use it
                        qual_paren = re.match(r"^\s*(\([^)]{1,24}\))", after_match)
                        if qual_paren and measured_val:
                            param_name = f"{m.group(0).strip()} {qual_paren.group(1)}"

                    # 4. Classify: actual measurement vs qualitative finding vs general background text
                    surrounding_ctx = _normalize_text(
                        doc.text[max(0, start - 90) : min(len(doc.text), end + 110)]
                    )
                    is_negated = bool(cls._EXPLICIT_NEGATION_RE.search(full_line))
                    is_general_prose = (
                        is_negated
                        or bool(cls._GENERAL_BACKGROUND_RE.search(full_line))
                        or (not measured_val and bool(cls._GENERAL_BACKGROUND_RE.search(surrounding_ctx)))
                        or bool(cls._GENERIC_SMOKE_ONLY_RE.match(full_line))
                        or (len(full_line) > 180 and not measured_val and not m_qual)
                    )

                    genetic_status = ""
                    if theme == "genetic":
                        # For genetic ALS markers (SOD1, C9orf72, FUS, TARDBP, etc.), a bare gene name
                        # without an explicit positive result on the SAME line/clause (or with negation/educational
                        # context) must NOT be promoted to a personal positive mutation finding.
                        # Note: we do NOT pull distant lines (e.g. "*heterozygous for MTHFR") into positive matching.
                        if cls._GENETIC_NEGATIVE_RE.search(full_line):
                            ev_type = "general_mention"
                            genetic_status = "negative"
                        elif cls._GENETIC_EDUCATIONAL_RE.search(full_line) or cls._GENETIC_EDUCATIONAL_RE.search(surrounding_ctx) or is_general_prose:
                            ev_type = "general_mention"
                            genetic_status = "educational"
                        elif cls._GENETIC_POSITIVE_RE.search(full_line):
                            ev_type = "qualitative_finding"
                            genetic_status = "positive"
                        else:
                            ev_type = "general_mention"
                            genetic_status = "unreadable_result"
                    elif measured_val and not is_negated and not cls._GENERAL_BACKGROUND_RE.search(full_line):
                        ev_type = "measurement"
                    elif not is_general_prose:
                        ev_type = "qualitative_finding"
                    else:
                        ev_type = "general_mention"

                    dedup_key = (param_name.lower(), measured_val.lower() or ev_type)
                    if dedup_key in seen_keys:
                        continue
                    seen_keys.add(dedup_key)

                    # Compact snippet
                    if len(full_line) > 150:
                        win_start = max(0, rel_start - 40)
                        win_end = min(len(raw_line), win_start + 145)
                        snippet = _normalize_text(raw_line[win_start:win_end])
                        if win_start > 0:
                            snippet = "…" + snippet
                        if win_end < len(raw_line):
                            snippet = snippet + "…"
                    else:
                        snippet = full_line

                    if ev_type == "measurement":
                        val_part = f"{measured_val} ({status_or_ref})" if status_or_ref else measured_val
                        indication = f"{param_name}: {val_part} — “{snippet}”"
                    elif ev_type == "qualitative_finding":
                        qual_part = f"{param_name} ({status_or_ref})" if status_or_ref else f"{param_name} (qualitative / non-quantifiable)"
                        indication = f"{qual_part} — “{snippet}”"
                    elif genetic_status == "negative":
                        indication = f"{param_name} [tested negative / excluded] — “{snippet}”"
                    elif genetic_status == "unreadable_result":
                        indication = f"{param_name} [gene listed without readable result — check original PDF] — “{snippet}”"
                    else:
                        indication = f"{param_name} [general background text, no personal measurement] — “{snippet}”"

                    dt_info = get_document_type_info(getattr(doc, "document_type", None))
                    entry = {
                        "name": doc.name,
                        "url": doc.source_url,
                        "document_type": dt_info["id"],
                        "document_type_label": dt_info["label"],
                        "document_type_short_label": dt_info["short_label"],
                        "priority_rank": str(getattr(doc, "priority_rank", 10)),
                        "parameter": param_name,
                        "matched_label": label,
                        "measured_value": measured_val,
                        "status_or_ref": status_or_ref,
                        "evidence_type": ev_type,
                        "genetic_status": genetic_status,
                        "context_window": surrounding_ctx[:260],
                        "snippet": snippet,
                        "indication": indication,
                    }

                    if ev_type == "measurement":
                        doc_meas.append(entry)
                    elif ev_type == "qualitative_finding":
                        doc_qual.append(entry)
                    else:
                        doc_gen.append(entry)

            # Separate real personal measurements/findings from general background text per document
            if doc_meas or doc_qual:
                measurements.extend(doc_meas[:3])
                qualitative.extend(doc_qual[:2])
            elif doc_gen:
                general.append(doc_gen[0])

        measurements.sort(key=lambda e: int(e.get("priority_rank") or 10))
        qualitative.sort(key=lambda e: int(e.get("priority_rank") or 10))
        general.sort(key=lambda e: int(e.get("priority_rank") or 10))
        combined = measurements + qualitative + general
        return combined[:10]

    def _verify_genetic_evidence_with_ai(
        self,
        genetic_ev: list[dict[str, str]],
        *,
        use_ai: bool = True,
        api_key_override: str | None = None,
        model_override: str | None = None,
    ) -> list[dict[str, str]]:
        """Optionally verify genetic mention snippets with one bounded multilingual Gemini call.

        Handles any language (NL, EN, DE, FR, ES, IT, PL, etc.) and distinguishes:
        - positive (actual mutation/variant/expansion detected in the patient)
        - negative (tested negative / excluded / normal / wild-type)
        - unreadable_result (gene listed in panel/table without readable result text)
        - educational (general background/brochure text or discussion of DNA testing)

        Falls back silently to the deterministic multilingual rule classification when AI is disabled or unavailable.
        """
        if not genetic_ev or not use_ai:
            return genetic_ev
        cfg = self.gemini_client.get_config(
            api_key_override=api_key_override,
            model_override=model_override,
        )
        if not cfg.configured:
            return genetic_ev

        items_for_prompt = [
            {
                "id": idx,
                "document": e.get("name", ""),
                "gene": e.get("matched_label") or e.get("parameter") or "",
                "context": e.get("context_window") or e.get("snippet") or "",
            }
            for idx, e in enumerate(genetic_ev[:12])
        ]
        system_instruction = (
            "You are a multilingual clinical genetics text classifier for an ALS personal document tool.\n"
            "For each snippet mentioning an ALS-related gene (in ANY language), classify whether the snippet shows:\n"
            "- \"positive\": the patient actually tested POSITIVE / carries / has a pathogenic mutation, variant, or repeat expansion.\n"
            "- \"negative\": the patient tested NEGATIVE / normal / wild-type / mutation excluded.\n"
            "- \"unreadable_result\": a lab panel/table lists the gene name, but the actual result value/symbol is missing or graphical.\n"
            "- \"educational\": general background/brochure/statistics text or merely discussing the option of DNA testing.\n"
            "Never treat a bare gene name in a table or general educational sentence as \"positive\".\n"
            "Return ONLY valid JSON: {\"items\": [{\"id\": 0, \"status\": \"positive\"|\"negative\"|\"unreadable_result\"|\"educational\", \"reason\": \"brief reason\"}]}"
        )
        user_prompt = json.dumps({"items": items_for_prompt}, ensure_ascii=False)
        try:
            res = self.gemini_client.generate(
                system_instruction=system_instruction,
                user_prompt=user_prompt,
                api_key_override=api_key_override,
                model_override=model_override,
                temperature=0.0,
                max_output_tokens=600,
            )
            raw = res.text.strip()
            if raw.startswith("```"):
                raw = re.sub(r"^```(?:json)?\s*", "", raw)
                raw = re.sub(r"\s*```$", "", raw)
            parsed = json.loads(raw)
            verdicts = {
                int(it["id"]): str(it.get("status") or "").strip().lower()
                for it in (parsed.get("items") or [])
                if isinstance(it, dict) and "id" in it
            }
        except Exception:  # noqa: BLE001
            return genetic_ev

        verified: list[dict[str, str]] = []
        for idx, e in enumerate(genetic_ev):
            updated = dict(e)
            status = verdicts.get(idx)
            if status in ("positive", "negative", "unreadable_result", "educational"):
                updated["genetic_status"] = status
                param_name = updated.get("parameter") or updated.get("matched_label") or "Genetic marker"
                snippet = updated.get("snippet") or ""
                if status == "positive":
                    updated["evidence_type"] = "qualitative_finding"
                    updated["indication"] = f"{param_name} (positive genetic finding) — “{snippet}”"
                elif status == "negative":
                    updated["evidence_type"] = "general_mention"
                    updated["indication"] = f"{param_name} [tested negative / excluded] — “{snippet}”"
                elif status == "unreadable_result":
                    updated["evidence_type"] = "general_mention"
                    updated["indication"] = f"{param_name} [gene listed without readable result — check original PDF] — “{snippet}”"
                else:
                    updated["evidence_type"] = "general_mention"
                    updated["indication"] = f"{param_name} [general educational text, no personal mutation finding] — “{snippet}”"
            verified.append(updated)
        return verified

    def _build_probable_causes(
        self,
        detected_themes: dict[str, list[str]],
        causes_report: dict[str, Any] | None,
        docs: list[ParsedDocument] | None = None,
        precomputed_evidence: dict[str, list[dict[str, str]]] | None = None,
    ) -> list[CauseHypothesisMatch]:
        central_causes = causes_report.get("top_causes", []) if causes_report else [
            {
                "rank": 1,
                "name": "Genetic Mutations and Hereditary Predisposition",
                "category": "Genetic",
                "evidence_strength": "Strongly supported (stub baseline)",
                "evidence_score": None,
                "summary": "Gene variants (such as C9orf72, SOD1, TARDBP, FUS) directly drive familial ALS (~5-10%) and may contribute to sporadic susceptibility.",
            },
            {
                "rank": 2,
                "name": "Environmental Factors and Toxic Exposures",
                "category": "Environmental",
                "evidence_strength": "Strongly supported (stub baseline)",
                "evidence_score": None,
                "summary": "Pesticides, heavy metals, solvents, smoking, military service, or cyanotoxins (BMAA) are investigated as triggers in susceptible individuals.",
            },
            {
                "rank": 3,
                "name": "Oxidative Stress and Mitochondrial Dysfunction",
                "category": "Metabolic / Cellular",
                "evidence_strength": "Strongly supported (stub baseline)",
                "evidence_score": None,
                "summary": "Impaired mitochondrial energy production and reactive oxygen species injure high-demand motor neurons.",
            },
            {
                "rank": 4,
                "name": "Glutamate Excitotoxicity (Neuronal Overstimulation)",
                "category": "Neurochemical",
                "evidence_strength": "Moderate to strong (stub baseline)",
                "evidence_score": None,
                "summary": "Excess synaptic glutamate causes sustained neuronal overstimulation and calcium-mediated toxicity.",
            },
            {
                "rank": 5,
                "name": "Protein Aggregation and Impaired Protein Clearance (e.g., TDP-43)",
                "category": "Cellular / Molecular",
                "evidence_strength": "Moderate to strong (stub baseline)",
                "evidence_score": None,
                "summary": "Cytoplasmic aggregation of misfolded proteins—particularly TDP-43—is observed in the vast majority of ALS cases.",
            },
        ]

        scored: list[tuple[int, int, int, float, CauseHypothesisMatch]] = []
        doc_list = docs or []
        for c in central_causes:
            theme = self._theme_for_cause_name(c.get("name", ""))
            matched_terms = detected_themes.get(theme, [])
            if matched_terms:
                if precomputed_evidence is not None and theme in precomputed_evidence:
                    doc_evidence = precomputed_evidence[theme]
                else:
                    doc_evidence = self._extract_document_evidence_for_theme(theme, doc_list)
            else:
                doc_evidence = []
            meas_ev = [e for e in doc_evidence if e.get("evidence_type") == "measurement"]
            qual_ev = [e for e in doc_evidence if e.get("evidence_type") == "qualitative_finding"]
            has_personal_finding = bool(meas_ev or qual_ev)
            best_priority_bonus = 0
            if has_personal_finding:
                ranks = [int(e.get("priority_rank") or 10) for e in (meas_ev + qual_ev)]
                best_priority_bonus = max(0, 11 - min(ranks)) if ranks else 0
            score = c.get("evidence_score")
            if matched_terms and has_personal_finding:
                evidence_tier_rank = 3 if meas_ev else 2
                match_level = (
                    "Measured parameter overlap"
                    if meas_ev
                    else "Qualitative document finding"
                )
                param_bits = [
                    f"{e['parameter']}: {e['measured_value']}" if e.get("measured_value") else e["parameter"]
                    for e in (meas_ev + qual_ev)[:3]
                ]
                summary = (
                    f"Personal document findings ({'; '.join(param_bits)}) align with this "
                    f"central ALS cause pillar: {c.get('summary', '')}"
                )
                caveat = (
                    "Measured or qualitative findings in personal records are hypotheses for clinical discussion—not proof "
                    "that this factor caused ALS."
                )
            elif matched_terms:
                evidence_tier_rank = 1
                match_level = "General document mention only (no personal measurement)"
                summary = (
                    f"Terms ({', '.join(matched_terms)}) appeared only in general/background text of your documents "
                    f"(no personal measurement detected). Central reference: {c.get('summary', '')}"
                )
                caveat = (
                    "General background or educational text in a report is separated from actual patient measurements "
                    "and does not indicate a personal abnormal value."
                )
            else:
                evidence_tier_rank = 0
                match_level = "General central baseline (no direct document signal)"
                summary = (
                    f"No direct keywords for this theme were found in the supplied documents. "
                    f"Shown as central reference: {c.get('summary', '')}"
                )
                caveat = "Included for context because ~90% of ALS cases are sporadic with no single identified trigger."

            scored.append(
                (
                    evidence_tier_rank,
                    best_priority_bonus,
                    len(matched_terms),
                    float(score or 0.0),
                    CauseHypothesisMatch(
                        rank=1,
                        cause_name=str(c.get("name", "")),
                        category=str(c.get("category", "")),
                        evidence_strength=str(c.get("evidence_strength", "")),
                        central_score=score,
                        match_level=match_level,
                        matched_terms=matched_terms,
                        hypothesis_summary=summary,
                        caveat=caveat,
                        document_evidence=doc_evidence,
                    ),
                )
            )

        # Also surface immune/mimicker differential hypothesis explicitly if detected in user files
        if "immune_mimicker" in detected_themes:
            im_terms = detected_themes["immune_mimicker"]
            im_evidence = self._extract_document_evidence_for_theme("immune_mimicker", doc_list)
            im_meas = [e for e in im_evidence if e.get("evidence_type") == "measurement"]
            im_qual = [e for e in im_evidence if e.get("evidence_type") == "qualitative_finding"]
            im_tier = 3 if im_meas else (2 if im_qual else 1)
            im_ranks = [int(e.get("priority_rank") or 10) for e in (im_meas + im_qual)]
            im_priority_bonus = max(0, 11 - min(im_ranks)) if im_ranks else 0
            im_level = (
                "Measured parameter overlap"
                if im_meas
                else ("Qualitative document finding" if im_qual else "General document mention only (no personal measurement)")
            )
            scored.append(
                (
                    im_tier,
                    im_priority_bonus,
                    len(im_terms) + 1,
                    80.0,
                    CauseHypothesisMatch(
                        rank=1,
                        cause_name="Immune-Mediated Factor / Potential ALS Mimicker (Differential Check)",
                        category="Immunological / Differential Diagnosis",
                        evidence_strength="Moderate partial explanation (ALS Reversals ST.A.R.-1)",
                        central_score=61.0,
                        match_level=im_level,
                        matched_terms=im_terms,
                        hypothesis_summary=(
                            f"Your documents mention {', '.join(im_terms)}. Central ALS Reversals and Correlation Analysis data notes that "
                            "myasthenia gravis, purely lower motor neuron (LMN) syndromes, or rare antibody-mediated "
                            "mimickers are key differential checks evaluated in ALS reversal investigations."
                        ),
                        caveat="Only a neurologist using EMG and targeted antibody panels can evaluate mimickers.",
                        document_evidence=im_evidence,
                    ),
                )
            )

        scored.sort(key=lambda item: (item[0], item[1], item[2], item[3]), reverse=True)
        results: list[CauseHypothesisMatch] = []
        for idx, (_, _, _, _, obj) in enumerate(scored[:5], start=1):
            obj.rank = idx
            results.append(obj)
        return results

    def _build_slowing_suggestions(
        self,
        detected_themes: dict[str, list[str]],
        reversals_report: dict[str, Any] | None,
        correlations_report: dict[str, Any] | None,
    ) -> list[SlowingSuggestion]:
        suggestions: list[SlowingSuggestion] = []

        # 1. Multidisciplinary ALS care & approved disease-modifying review (always clinically foundational)
        suggestions.append(
            SlowingSuggestion(
                title="Multidisciplinary ALS Clinic Care & Approved Disease-Modifying Therapies",
                category="Clinical Standard of Care",
                evidence_tier="Established clinical care",
                rationale=(
                    "Specialized multidisciplinary ALS care (neurology, respiratory monitoring/NIV, nutrition, "
                    "physical & speech therapy) together with approved therapies targeting core pathways "
                    "(such as riluzole for glutamate excitotoxicity or edaravone for oxidative stress, where "
                    "regionally approved) remains the evidence-based foundation for slowing functional decline."
                ),
                discussion_prompt=(
                    "Ask your neurologist whether your current treatment plan covers approved disease-modifying "
                    "options, respiratory (FVC/NIV) monitoring, and nutritional support."
                ),
                caution="Medication choice and eligibility must always be determined by your treating neurologist.",
            )
        )

        # 2. Genetic testing / counseling & IGFBP7 / targeted trials (if genetic signals or top correlation)
        igfbp7_note = (
            "Correlation Analysis ranks IGFBP7/IGF-1 genetic resistance #1 (replicated GWAS association in ST.A.R.-2, "
            "translating into the HMB pilot trial NCT07589764)."
            if correlations_report
            else "Central reversal research highlights IGFBP7/IGF-1 genetic resistance pathways (ST.A.R.-2 / NCT07589764)."
        )
        suggestions.append(
            SlowingSuggestion(
                title="Genetic Counseling, Targeted Gene Therapies & IGFBP7 Research Trials",
                category="Genetics & Clinical Trials",
                evidence_tier="Moderate to strong (research / clinical trial stage)",
                rationale=(
                    (
                        f"Your documents reference genetic terms ({', '.join(detected_themes['genetic'])}). "
                        if "genetic" in detected_themes
                        else ""
                    )
                    + "Comprehensive genetic testing (e.g., SOD1, C9orf72, FUS, TARDBP) can identify eligibility "
                    f"for gene-targeted therapies or clinical trials. {igfbp7_note}"
                ),
                discussion_prompt=(
                    "Ask your care team about clinical genetic testing panels and whether any gene-targeted "
                    "or R.O.A.R./ST.A.R. clinical trials are appropriate for your profile."
                ),
                caution="HMB/IGFBP7 modulation (NCT07589764) is still investigational and not clinically proven to slow ALS.",
            )
        )

        # 3. Immune / differential workup if LMN / immune terms found
        if "immune_mimicker" in detected_themes:
            suggestions.append(
                SlowingSuggestion(
                    title="Re-evaluate Treatable ALS Mimickers & Immune Markers",
                    category="Differential Diagnosis",
                    evidence_tier="Moderate (ALS Reversals ST.A.R.-1 observation)",
                    rationale=(
                        f"Matched document terms ({', '.join(detected_themes['immune_mimicker'])}) overlap with "
                        "ALS Reversals and Correlation Analysis findings showing higher prevalence of myasthenia gravis "
                        "and purely LMN syndromes in a subset of reversal cases."
                    ),
                    discussion_prompt=(
                        "Ask your neurologist whether repeat EMG or specific autoimmune/neuropathy panels "
                        "(e.g., MG antibodies, anti-GM1 for MMN) have already been ruled out."
                    ),
                    caution="Classic mimickers explain only a minority of reversal cases; never self-treat with immunosuppressants.",
                )
            )

        # 4. Oxidative stress / ST.A.R.-1 supplement associations (explicitly marked as observational)
        star1_supp_text = (
            "ST.A.R.-1 (n=36) reported higher odds of curcumin/Theracurmin (NCT04499963), luteolin, "
            "glutathione, vitamin D, fish oil, and CBD—statistically associated, not proven causal."
        )
        suggestions.append(
            SlowingSuggestion(
                title="Review Supplement & Interaction Safety (ST.A.R.-1 Associations)",
                category="Supplements & Safety",
                evidence_tier="Moderate observational association (causality NOT proven)",
                rationale=(
                    (
                        f"Your documents mention {', '.join(detected_themes['supplements_lifestyle'])}. "
                        if "supplements_lifestyle" in detected_themes
                        else ""
                    )
                    + f"In the Central Knowledge Base, {star1_supp_text}"
                ),
                discussion_prompt=(
                    "Bring a complete list of any supplements you take or are considering to your neurologist "
                    "or pharmacist to screen for drug interactions, liver/bleeding risks, and realistic evidence."
                ),
                caution="Observational odds in ST.A.R.-1 do NOT prove that supplements slow or reverse ALS.",
            )
        )

        # 5. Environmental exposure minimization if environmental terms matched
        if "environmental" in detected_themes:
            suggestions.append(
                SlowingSuggestion(
                    title="Reduce Ongoing Neurotoxic Environmental Exposures",
                    category="Environmental / Lifestyle",
                    evidence_tier="Hypothetical / precautionary (ALS Causes & StARLiTE)",
                    rationale=(
                        f"Your documents mention environmental exposures ({', '.join(detected_themes['environmental'])}). "
                        "While ALS Causes research ranks environmental toxins among suspected ALS triggers, the StARLiTE cohort "
                        "(n=25) in the ALS Reversals report found no single uniform exposure profile explaining reversals."
                    ),
                    discussion_prompt=(
                        "Discuss practical exposure-reduction steps (e.g., avoiding pesticides/solvents, smoking cessation) "
                        "as general health precautions with your care team."
                    ),
                    caution="Avoiding exposures is a prudent general measure, not a proven method to reverse ALS.",
                )
            )

        # 6. Explicit warning for refuted / weak N=1 interventions (Lunasin, astaxanthin/ozone cocktails)
        if any(
            k in " ".join(detected_themes.get("supplements_lifestyle", [])).lower()
            for k in ("lunasin", "astaxanthin", "ozone")
        ) or correlations_report:
            suggestions.append(
                SlowingSuggestion(
                    title="Caution on Clinically Refuted or Weak N=1 Claims (Lunasin, Alternative Cocktails)",
                    category="Evidence Safety Check",
                    evidence_tier="Refuted (Lunasin) / Weak N=1 (Astaxanthin, Ozone)",
                    rationale=(
                        "Central ALS Reversals and Correlation Analysis data explicitly shows that Lunasin failed to slow ALS progression in "
                        "Dr. Bedlack's prospective R.O.A.R. trial (NCT02709330). Single N=1 ALSUntangled cases "
                        "involving astaxanthin (#69) or ozone therapy (#68) occurred inside multi-agent cocktails "
                        "with no clinical ALS trials, and ozone carries potential dose-dependent side effects."
                    ),
                    discussion_prompt=(
                        "Before spending money or taking risks on unproven protocols, check ALSUntangled reviews "
                        "and consult your ALS care team."
                    ),
                    caution="Unproven or refuted protocols can carry financial burden, interactions, or direct harm.",
                )
            )

        return suggestions

    @staticmethod
    def _collect_sources(
        causes_report: dict[str, Any] | None,
        reversals_report: dict[str, Any] | None,
        correlations_report: dict[str, Any] | None,
    ) -> list[SourceCitation]:
        citations: list[SourceCitation] = []
        seen: set[str] = set()

        def _add(title: str, url: str, origin: str) -> None:
            if url and url not in seen and len(citations) < 10:
                seen.add(url)
                citations.append(SourceCitation(title=title, url=url, origin=origin))

        if causes_report:
            for c in causes_report.get("top_causes", [])[:3]:
                for s in c.get("sources", [])[:1]:
                    _add(s.get("title", ""), s.get("url", ""), "ALS Causes")
        if reversals_report:
            po_url = reversals_report.get("program_overview", {}).get("confirmed_count_source_url")
            if po_url:
                _add("ALS Reversals Primary Registry (alsreversals.com)", po_url, "ALS Reversals")
            for t in reversals_report.get("clinical_trials", [])[:3]:
                _add(f"{t.get('nct_id')}: {t.get('title')}", t.get("url", ""), "ALS Reversals (ClinicalTrials.gov)")
        if correlations_report:
            for item in correlations_report.get("top_correlations", [])[:3]:
                for s in item.get("sources", [])[:1]:
                    origin = (
                        "Correlation Analysis / ALS Causes"
                        if s.get("origin_agent") == "als_causes"
                        else "Correlation Analysis / ALS Reversals"
                    )
                    _add(s.get("title", ""), s.get("url", ""), origin)

        if not citations:
            _add(
                "NINDS — Amyotrophic Lateral Sclerosis (ALS) Overview",
                "https://www.ninds.nih.gov/health-information/disorders/amyotrophic-lateral-sclerosis-als",
                "Local Stub Reference",
            )
            _add(
                "ALS Reversals Registry (Duke ALS Clinic / ST.A.R. & R.O.A.R.)",
                "https://alsreversals.com/",
                "Local Stub Reference",
            )

        return citations

    @staticmethod
    def _summarize_document(
        doc: ParsedDocument,
        timeline_events: list[dict[str, Any]],
        precomputed_genetic_ev: list[dict[str, str]] | None = None,
    ) -> list[str]:
        """Generate 2–3 short, factual summary lines describing what information was found in a document."""
        if doc.status in ("unreadable", "metadata_only") or not doc.text.strip():
            return [doc.note or "No readable text extracted from this file."]

        lines_out: list[str] = []
        # 0. Prefer cached Gemini AI factual content summary when available
        ai_sum = [str(s).strip() for s in (getattr(doc, "ai_content_summary", None) or []) if str(s).strip()]
        if ai_sum:
            lines_out.extend(ai_sum[:2])

        doc_events = [ev for ev in timeline_events if ev.get("source_file") == doc.name]
        alsfrs_evs = [ev for ev in doc_events if ev.get("track") == "alsfrs"]
        other_evs = [ev for ev in doc_events if ev.get("track") != "alsfrs"]

        # 1. Timeline / structured findings from this document
        if alsfrs_evs and len(lines_out) < 3:
            first_ev, last_ev = alsfrs_evs[0], alsfrs_evs[-1]
            span = f"{first_ev.get('date')} → {last_ev.get('date')}" if len(alsfrs_evs) >= 2 else str(first_ev.get("date"))
            score_span = (
                f"{first_ev.get('numeric_value'):g} → {last_ev.get('numeric_value'):g}/48"
                if len(alsfrs_evs) >= 2
                and isinstance(first_ev.get("numeric_value"), (int, float))
                and isinstance(last_ev.get("numeric_value"), (int, float))
                else str(first_ev.get("value", ""))
            )
            lines_out.append(f"ALSFRS-R trajectory: {len(alsfrs_evs)} score(s) ({span}, {score_span}).")
        if ai_sum:
            return lines_out[:3]
        if other_evs:
            sample_labels = []
            for ev in other_evs:
                lbl = str(ev.get("label") or "").strip()
                if lbl and lbl not in sample_labels:
                    sample_labels.append(lbl)
                if len(sample_labels) >= 3:
                    break
            dates = [str(ev.get("display_date") or ev.get("date") or "") for ev in other_evs if ev.get("date")]
            date_note = f"{dates[0]} … {dates[-1]}" if len(dates) >= 2 and dates[0] != dates[-1] else (dates[0] if dates else "")
            lbl_str = ", ".join(sample_labels)
            lines_out.append(
                f"Dated events/items ({len(other_evs)}{', ' + date_note if date_note else ''}): {lbl_str}."
            )

        # 2. Domain signals / themes detected in this specific document
        theme_labels = {
            "genetic": "Genetics",
            "environmental": "Environmental",
            "oxidative": "Oxidative stress",
            "glutamate": "Glutamate/Excitotoxicity",
            "protein": "Protein/TDP-43",
            "immune_mimicker": "Immune/Infections",
            "supplements_lifestyle": "Medications/Supplements",
        }
        doc_theme_parts: list[str] = []
        for theme, patterns in SIGNAL_CATALOG.items():
            matched = [label for label, pat in patterns if pat.search(doc.text)]
            if not matched:
                continue
            if theme == "genetic" and precomputed_genetic_ev is not None:
                theme_ev = precomputed_genetic_ev
            else:
                theme_ev = PersonalDocumentAnalyzer._extract_document_evidence_for_theme(theme, [doc])
            personal_ev = [e for e in theme_ev if e.get("evidence_type") in ("measurement", "qualitative_finding")]
            if not personal_ev:
                continue
            personal_blob = " ".join(
                f"{e.get('parameter', '')} {e.get('snippet', '')}" for e in personal_ev
            )
            filtered = [
                lbl for lbl in matched
                if any((e.get("matched_label") or "") == lbl for e in personal_ev)
                or any(pat.search(personal_blob) for l2, pat in patterns if l2 == lbl)
            ]
            if filtered:
                nice_theme = theme_labels.get(theme, theme.replace("_", " ").title())
                doc_theme_parts.append(f"{nice_theme} ({', '.join(filtered[:2])})")
            if len(doc_theme_parts) >= 3:
                break
        if doc_theme_parts and len(lines_out) < 3:
            lines_out.append("Detected topics: " + "; ".join(doc_theme_parts) + ".")

        # 3. Structural or text preview line (table headers or first meaningful text line)
        if len(lines_out) < 3:
            raw_lines = [ln for ln in doc.text.splitlines() if ln.strip()]
            tab_lines = [ln for ln in raw_lines if "\t" in ln]
            if len(tab_lines) >= 2:
                header_cells = [c.strip() for c in tab_lines[0].split("\t") if c.strip()][:5]
                if header_cells:
                    lines_out.append(f"Table (~{len(tab_lines)} rows) with columns: {', '.join(header_cells)}.")
                else:
                    lines_out.append(f"Structured table with ~{len(tab_lines)} rows.")
            else:
                # Pick first meaningful non-boilerplate line (skipping email headers & greetings) as a short preview
                preview = ""
                for ln in raw_lines[:30]:
                    cleaned = _normalize_text(ln)
                    if len(cleaned) < 12:
                        continue
                    if re.match(
                        r"^(?:https?://|www\.|page\s+\d+|\d+$|"
                        r"(?:van|aan|verzonden|onderwerp|datum|afzender|cc|bcc|from|to|sent|date|subject|re|fw|fwd)\s*:|"
                        r"(?:beste|geachte|hoi|hallo|dear|hi|hello)\b)",
                        cleaned,
                        re.IGNORECASE,
                    ):
                        continue
                    preview = cleaned[:115] + ("…" if len(cleaned) > 115 else "")
                    break
                if preview:
                    lines_out.append(f"Preview: “{preview}”")

        if not lines_out:
            lines_out.append(f"Parsed {doc.char_count} characters of text (no specific ALS themes or dated entries matched).")

        return lines_out[:3]

    @staticmethod
    def _build_executive_summary(
        detected_themes: dict[str, list[str]],
        probable_causes: list[CauseHypothesisMatch],
        slowing_suggestions: list[SlowingSuggestion],
        timeline_payload: dict[str, Any],
        timeline_evaluation: dict[str, Any] | None = None,
    ) -> list[dict[str, str]]:
        """Build a pALS-focused executive summary strictly about ALS course, measurements, correlations, and care-team topics.

        Deliberately avoids technical metadata (character counts, file counts, skipped files, or JSON filenames).
        """
        sections: list[dict[str, str]] = []
        eval_data = timeline_evaluation or {}

        # 1. ALS Course & Functional Trajectory (ALSFRS-R)
        alsfrs_pts = [
            p for p in (timeline_payload.get("alsfrs_points") or [])
            if isinstance(p.get("numeric_value"), (int, float))
        ]
        all_events = timeline_payload.get("events") or []
        non_alsfrs = [e for e in all_events if e.get("track") != "alsfrs"]
        period_evs = [e for e in non_alsfrs if e.get("end_date")]

        if len(alsfrs_pts) >= 2:
            first_p, last_p = alsfrs_pts[0], alsfrs_pts[-1]
            delta = round(float(last_p["numeric_value"]) - float(first_p["numeric_value"]), 1)
            increases = []
            notable_drops = []
            for idx in range(1, len(alsfrs_pts)):
                step = round(float(alsfrs_pts[idx]["numeric_value"]) - float(alsfrs_pts[idx - 1]["numeric_value"]), 1)
                if step > 0:
                    increases.append((alsfrs_pts[idx]["date"], step))
                elif step <= -2.0:
                    notable_drops.append((alsfrs_pts[idx]["date"], step))

            slope_note = ""
            try:
                d0 = date.fromisoformat(str(first_p["date"])[:10])
                d1 = date.fromisoformat(str(last_p["date"])[:10])
                months = (d1 - d0).days / 30.4375
                if months >= 1.0:
                    slope = delta / months
                    slope_note = f" (average rate of {slope:+.2f} points/month over {months:.1f} months)"
            except ValueError:
                pass

            inc_str = (
                f" Notably, {len(increases)} upward step(s) occurred ({', '.join(f'{d}: +{v:g}' for d, v in increases[:4])}), "
                "which is unusual in typical ALS progression and worth reviewing alongside concurrent treatments or exposures."
                if increases
                else " No upward steps were observed between consecutive ALSFRS-R scores."
            )
            drop_str = (
                f" Notable declines of 2 or more points occurred at {', '.join(f'{d} ({v:g})' for d, v in notable_drops[:4])}."
                if notable_drops
                else ""
            )
            period_str = ""
            if period_evs:
                p_list = "; ".join(f"{e.get('label')} ({e.get('display_date') or e.get('date')})" for e in period_evs[:4])
                period_str = f" Ongoing or multi-date periods logged alongside this course include: {p_list}."

            sections.append(
                {
                    "heading": "1. ALS Course & Functional Trajectory (ALSFRS-R)",
                    "body": (
                        f"Between {first_p['date']} ({first_p['numeric_value']:g}/48) and {last_p['date']} "
                        f"({last_p['numeric_value']:g}/48), the net ALSFRS-R change is {delta:+g} points{slope_note}."
                        f"{inc_str}{drop_str}{period_str}"
                    ),
                }
            )
        elif non_alsfrs:
            sample_ev = "; ".join(
                f"{e.get('display_date') or e.get('date')}: {e.get('label')}" for e in non_alsfrs[:5]
            )
            sections.append(
                {
                    "heading": "1. ALS Timeline Overview",
                    "body": (
                        f"Key dated clinical events, treatments, or measurements on your timeline include: {sample_ev}."
                    ),
                }
            )
        else:
            sections.append(
                {
                    "heading": "1. ALS Timeline Overview",
                    "body": (
                        "No dated ALSFRS-R trajectory was found yet. Tracking dated ALSFRS-R scores (0–48) alongside "
                        "treatments and lab results helps reveal stabilization or progression patterns over time."
                    ),
                }
            )

        # 2. Combined Measurements & Parameter Evolution Across Studies
        evolutions = [
            e for e in (eval_data.get("parameter_evolutions") or [])
            if str(e.get("parameter") or "").lower() != "alsfrs-r"
        ]
        if evolutions:
            evo_bits: list[str] = []
            for e in evolutions[:5]:
                p_name = e.get("parameter") or ""
                if e.get("measurement_count", 0) >= 2:
                    evo_bits.append(
                        f"{p_name}: {e.get('first_value')} ({e.get('first_date')}) → {e.get('latest_value')} ({e.get('latest_date')}, {e.get('trend')})"
                    )
                else:
                    flags = f" [{', '.join(e.get('status_flags') or [])}]" if e.get("status_flags") else ""
                    evo_bits.append(f"{p_name}: {e.get('latest_value')} ({e.get('latest_date')}){flags}")
            sections.append(
                {
                    "heading": "2. Measurements & Parameter Evolution on Your Timeline",
                    "body": (
                        f"Across your combined timeline, the following health parameters stand out: {'; '.join(evo_bits)}. "
                        "Placing repeated measurements from separate check-ups onto one timeline makes gradual trends easier to spot."
                    ),
                }
            )

        # 3. Temporal Co-Occurrences & Correlations
        temp_corrs = eval_data.get("temporal_correlations") or []
        if temp_corrs:
            corr_bits = []
            for tc in temp_corrs[:4]:
                factors = ", ".join(tc.get("concurrent_factors") or []) or "no concurrent logged factors"
                corr_bits.append(f"{tc.get('period')} (ALSFRS-R {tc.get('alsfrs_change')}): {factors}")
            sections.append(
                {
                    "heading": "3. Timeline Co-Occurrences & Potential Correlations",
                    "body": (
                        f"Comparing functional changes with concurrent treatments, measurements, and events highlights: {'; '.join(corr_bits)}. "
                        "Timing overlap can point to helpful discussion topics, though correlation on a timeline does not prove causation."
                    ),
                }
            )

        # 4. Suspected ALS Factors & Personal Findings (strictly separating measured/qualitative from general text)
        personal_causes = [
            c for c in probable_causes
            if any(ev.get("evidence_type") in ("measurement", "qualitative_finding") for ev in c.document_evidence)
        ]
        if personal_causes:
            cause_bits = []
            for c in personal_causes[:3]:
                ev_bits = []
                for ev in c.document_evidence:
                    if ev.get("evidence_type") == "measurement" and ev.get("measured_value"):
                        ev_bits.append(f"{ev['parameter']}: {ev['measured_value']}")
                    elif ev.get("evidence_type") == "qualitative_finding":
                        st = f" ({ev['status_or_ref']})" if ev.get("status_or_ref") else ""
                        ev_bits.append(f"{ev['parameter']}{st}")
                ev_str = f" — {', '.join(ev_bits[:2])}" if ev_bits else ""
                cause_bits.append(f"{c.cause_name}{ev_str}")
            sections.append(
                {
                    "heading": "4. Suspected ALS Factors & Personal Findings",
                    "body": (
                        f"Personal measurements and observations align most closely with: {'; '.join(cause_bits)}. "
                        "Because ~90% of ALS cases are sporadic and multifactorial, these findings serve as hypotheses "
                        "to explore with your neurologist rather than confirmed individual causes."
                    ),
                }
            )
        elif detected_themes:
            theme_labels = {
                "genetic": "genetics",
                "environmental": "environmental exposures",
                "oxidative": "oxidative stress & mitochondria",
                "glutamate": "glutamate / excitotoxicity",
                "protein": "protein aggregation (TDP-43)",
                "immune_mimicker": "immune / differential markers",
                "supplements_lifestyle": "medications, supplements & lifestyle",
            }
            theme_str = ", ".join(theme_labels.get(k, k) for k in detected_themes if detected_themes[k])
            sections.append(
                {
                    "heading": "4. Suspected ALS Factors & Clinical Context",
                    "body": (
                        f"Relevant ALS topics referenced include {theme_str}, though mostly as general background "
                        "rather than personal abnormal measurements. See the detailed hypotheses below for full context."
                    ),
                }
            )

        # 5. Practical Pointers & Areas of Attention
        if slowing_suggestions:
            top_sugg = [f"{s.title} ({s.evidence_tier})" for s in slowing_suggestions[:3]]
            refuted = [s.title for s in slowing_suggestions if "refuted" in s.evidence_tier.lower()]
            refuted_note = (
                f" Note on safety & evidence: {refuted[0]} is explicitly flagged so disproven or clinically negative claims stay clearly separated from active research."
                if refuted
                else ""
            )
            sections.append(
                {
                    "heading": "5. Practical Pointers & Areas of Attention",
                    "body": (
                        f"Key areas of attention and practical pointers worth exploring further include: "
                        f"{'; '.join(top_sugg)}.{refuted_note} These pointers are informational starting points "
                        "for personal exploration—not medical advice or a prescription."
                    ),
                }
            )

        return sections
