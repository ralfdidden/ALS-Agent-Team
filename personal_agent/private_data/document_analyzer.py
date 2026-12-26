"""Local Private Document & Folder Analyzer for the Personal pALS Environment.

Reads and normalizes local personal files (PDF, Excel, Word, Google exports/shortcuts/links,
OpenDocument, CSV, Markdown, plain text, or a local folder) strictly on the local machine and
compares detected patterns against the Central Agent Network knowledge base (central/output/)
with a graceful local stub fallback.
"""

from __future__ import annotations

import base64
import io
import json
import re
import xml.etree.ElementTree as ET
import zipfile
import zlib
from collections import deque
from dataclasses import asdict, dataclass, field
from datetime import date, datetime, timedelta, timezone
from html.parser import HTMLParser
from pathlib import Path, PurePosixPath
from typing import Any

from dialogue.gemini_client import GeminiClient, GeminiError, truncate_text
from dialogue.knowledge_client import (
    DEFAULT_CENTRAL_OUTPUT_DIR,
    MEDICAL_DISCLAIMER,
    PERSONAL_ROOT,
    SourceCitation,
    sanitize_for_central,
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

    def to_summary_dict(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "file_format": self.file_format,
            "origin": self.origin,
            "status": self.status,
            "char_count": self.char_count,
            "note": self.note,
            "content_summary": list(self.content_summary),
            "source_url": self.source_url,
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
    contextual_suggestions: list[dict[str, Any]] = field(default_factory=list)
    executive_summary: list[dict[str, str]] = field(default_factory=list)
    ai_synthesis: dict[str, Any] | None = None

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


def _extract_docx_xml_structured(xml_bytes: bytes) -> str:
    """Extract Word XML preserving table rows (tab-separated cells) and paragraphs (newline-separated)."""
    try:
        root = ET.fromstring(xml_bytes)
    except ET.ParseError:
        return ""

    lines: list[str] = []

    def _local(tag: str) -> str:
        return tag.rsplit("}", 1)[-1]

    def _walk(node: ET.Element, inside_table: bool = False) -> None:
        lname = _local(node.tag)
        if lname == "tbl":
            for child in node:
                if _local(child.tag) == "tr":
                    cells: list[str] = []
                    for tc in child:
                        if _local(tc.tag) == "tc":
                            cell_text = _normalize_text(" ".join(t.strip() for t in tc.itertext() if t and t.strip()))
                            cells.append(cell_text)
                    if any(cells):
                        lines.append("\t".join(cells))
            return
        if lname == "p" and not inside_table:
            p_text = _normalize_text(" ".join(t.strip() for t in node.itertext() if t and t.strip()))
            if p_text:
                lines.append(p_text)
            return
        for child in node:
            _walk(child, inside_table=inside_table)

    _walk(root)
    return "\n".join(lines).strip("\n")


def _extract_docx(raw: bytes) -> tuple[str, str, str]:
    try:
        with zipfile.ZipFile(io.BytesIO(raw)) as zf:
            xml_names = [
                n for n in zf.namelist()
                if n.startswith("word/") and n.endswith(".xml")
                and any(tok in n for tok in ("document.xml", "header", "footer", "footnotes"))
            ]
            if not xml_names:
                return "", "unreadable", "No Word XML body found inside .docx archive."
            chunks = [_extract_docx_xml_structured(zf.read(n)) for n in sorted(xml_names)]
            text = "\n".join(c for c in chunks if c).strip("\n")
            return (text, "parsed", "Extracted structured text and tables locally from Word (.docx) XML.") if text else (
                "",
                "unreadable",
                "Word (.docx) contained no readable text nodes.",
            )
    except zipfile.BadZipFile:
        return "", "unreadable", "File is not a valid .docx ZIP archive."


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


def _extract_pptx(raw: bytes) -> tuple[str, str, str]:
    try:
        with zipfile.ZipFile(io.BytesIO(raw)) as zf:
            slide_names = sorted(
                n for n in zf.namelist() if n.startswith("ppt/slides/slide") and n.endswith(".xml")
            )
            chunks = [_extract_xml_text(zf.read(n)) for n in slide_names]
            text = _normalize_text(" ".join(c for c in chunks if c))
            if text:
                return text, "parsed", f"Extracted text locally from {len(slide_names)} slide(s)."
            return "", "unreadable", "Presentation (.pptx) contained no readable text."
    except zipfile.BadZipFile:
        return "", "unreadable", "File is not a valid .pptx ZIP archive."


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


def _ocr_pdf_image_pages(raw: bytes, page_texts: list[str], max_ocr_pages: int = MAX_OCR_PAGES_PER_PDF) -> tuple[list[str], int]:
    """Run 100% local OCR on PDF pages that contain embedded images/scans with little unique selectable text."""
    try:
        import pymupdf as fitz  # type: ignore[import-not-found]
    except Exception:  # noqa: BLE001
        return page_texts, 0

    ocr_engine = _get_local_ocr_engine()
    if ocr_engine is None:
        return page_texts, 0

    # Identify repeating header/footer lines across multi-page PDFs so footer-only pages are detected accurately
    line_page_counts: dict[str, int] = {}
    num_pages = len(page_texts)
    if num_pages >= 3:
        for ptxt in page_texts:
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


def _extract_pdf(raw: bytes) -> tuple[str, str, str]:
    # Optional fast path if pypdf is available in the user's environment
    try:
        import pypdf  # type: ignore[import-not-found]

        reader = pypdf.PdfReader(io.BytesIO(raw))
        raw_pages = [page.extract_text() or "" for page in reader.pages]
        enriched_pages, ocr_count = _ocr_pdf_image_pages(raw, raw_pages)

        page_lines: list[str] = []
        for ptxt in enriched_pages:
            for ln in ptxt.splitlines():
                cleaned = _normalize_text(ln)
                if cleaned:
                    page_lines.append(cleaned)
        text = "\n".join(page_lines).strip()
        if text:
            ocr_note = f" + local OCR on {ocr_count} image page(s)" if ocr_count else ""
            return text, "parsed", f"Extracted text from {len(reader.pages)} PDF page(s) via pypdf{ocr_note}."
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
        return text, "parsed", "Extracted text locally from PDF content streams."
    return (
        "",
        "unreadable",
        "No embedded text found in PDF (it may be a scanned image, custom-encoded font, or encrypted PDF). "
        "Export as searchable text/DOCX or paste key excerpts to include it.",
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


def extract_document_bytes(name: str, raw: bytes, origin: str = "upload") -> ParsedDocument:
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

    try:
        if ext == ".docx":
            text, status, note = _extract_docx(raw)
        elif ext == ".xlsx":
            text, status, note = _extract_xlsx(raw)
        elif ext == ".pptx":
            text, status, note = _extract_pptx(raw)
        elif ext in (".odt", ".ods", ".odp"):
            text, status, note = _extract_opendocument(raw, ext)
        elif ext == ".pdf":
            text, status, note = _extract_pdf(raw)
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

    return ParsedDocument(
        name=name,
        file_format=ext,
        origin=origin,
        status=status,
        char_count=len(text),
        note=note,
        text=text[:60000],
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
        ("Smoking history", re.compile(r"\b(?:smoking|smoker|cigarette\w*)\b", re.I)),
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
    ) -> None:
        self.central_output_dir = central_output_dir
        self.drive_client = drive_client
        self.gemini_client = gemini_client or GeminiClient()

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
        use_ai: bool = True,
        gemini_api_key: str | None = None,
        gemini_model: str | None = None,
    ) -> AnalysisReport:
        """Ingest personal files/folder/Drive folder locally and compare against central research knowledge."""
        docs: list[ParsedDocument] = []
        skipped: list[SkippedFile] = []
        drive_warnings: list[str] = []
        drive_used = False

        def _ingest_bytes(fname: str, raw: bytes, origin: str, note_prefix: str = "", source_url: str = "") -> bool:
            """Validate, parse, and route one file into `docs` (included) or `skipped` without crashing."""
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
            try:
                parsed_doc = extract_document_bytes(fname, raw, origin=origin)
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

            if note_prefix:
                parsed_doc.note = f"{note_prefix}{parsed_doc.note}"
            docs.append(parsed_doc)
            return True

        # 1. Uploaded files from browser (base64 encoded)
        for item in uploaded_files or []:
            fname = str(item.get("name") or "uploaded_file").strip()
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
            _ingest_bytes(fname, raw, origin="upload")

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
                            _ingest_bytes(target_dir.name, raw_bytes, origin="local_folder")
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

                        if _ingest_bytes(rel_name, raw_bytes, origin="local_folder", source_url=child.resolve().as_uri()):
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
                fetch_res = client.fetch_folder_detailed(
                    drive_folder.strip(),
                    access_token_override=drive_access_token,
                    include_subfolders=include_subfolders,
                )
                drive_warnings.extend(fetch_res.warnings)
                skipped.extend(fetch_res.skipped)
                prefix = f"[Google Drive read-only folder {fetch_res.folder_id}] "
                for fname, raw_bytes in fetch_res.files:
                    _ingest_bytes(
                        fname,
                        raw_bytes,
                        origin="google_drive_readonly",
                        note_prefix=prefix,
                        source_url=fetch_res.file_urls.get(fname, ""),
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

        # Extract signals strictly from parsed local text
        combined_text = "\n".join(d.text for d in docs if d.text)
        detected_themes: dict[str, list[str]] = {}
        for theme, patterns in SIGNAL_CATALOG.items():
            matched = [label for label, pat in patterns if pat.search(combined_text)]
            if matched:
                detected_themes[theme] = matched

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

        probable_causes = self._build_probable_causes(detected_themes, causes_report, docs)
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

        file_summary = {
            "included_count": len(docs),
            "skipped_count": len(skipped),
            "total_seen": len(docs) + len(skipped),
        }

        timeline_bundle = extract_timeline_and_suggestions(
            [(d.name, d.text) for d in docs if d.text],
            correlations_report=correlations_report,
        )
        timeline_payload = {k: v for k, v in timeline_bundle.items() if k != "contextual_suggestions"}
        contextual_suggestions = timeline_bundle.get("contextual_suggestions", [])
        all_tl_events = timeline_payload.get("events", [])
        for d in docs:
            d.content_summary = self._summarize_document(d, all_tl_events)

        executive_summary = self._build_executive_summary(
            docs=docs,
            skipped=skipped,
            detected_themes=detected_themes,
            probable_causes=probable_causes,
            slowing_suggestions=slowing_suggestions,
            timeline_payload=timeline_payload,
            loaded_reports=loaded_reports,
        )

        ai_synthesis: dict[str, Any] | None = None
        if use_ai:
            cfg = self.gemini_client.get_config(
                api_key_override=gemini_api_key,
                model_override=gemini_model,
            )
            if cfg.configured:
                ai_synthesis = self._build_ai_synthesis(
                    docs=docs,
                    detected_themes=detected_themes,
                    probable_causes=probable_causes,
                    slowing_suggestions=slowing_suggestions,
                    timeline_payload=timeline_payload,
                    executive_summary=executive_summary,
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
            contextual_suggestions=contextual_suggestions,
            executive_summary=executive_summary,
            ai_synthesis=ai_synthesis,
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

    @staticmethod
    def _extract_document_evidence_for_theme(theme: str, docs: list[ParsedDocument]) -> list[dict[str, str]]:
        """Collect per-document clickable links and short factual indications of what matched a given cause theme."""
        patterns = SIGNAL_CATALOG.get(theme)
        if not patterns:
            return []
        evidence: list[dict[str, str]] = []
        for doc in docs:
            if not doc.text:
                continue
            matched_labels: list[str] = []
            first_match_span: tuple[int, int] | None = None
            for label, pat in patterns:
                m = pat.search(doc.text)
                if m:
                    matched_labels.append(label)
                    if first_match_span is None:
                        first_match_span = m.span()
            if not matched_labels:
                continue

            snippet = ""
            if first_match_span is not None:
                start, end = first_match_span
                # Extract the containing line or a compact window around the first match
                line_start = doc.text.rfind("\n", 0, start)
                line_end = doc.text.find("\n", end)
                seg_start = (line_start + 1) if line_start >= 0 else max(0, start - 50)
                seg_end = line_end if (line_end >= 0 and line_end - seg_start <= 140) else min(len(doc.text), end + 70)
                if seg_end - seg_start > 140:
                    seg_start = max(seg_start, start - 40)
                    seg_end = min(len(doc.text), seg_start + 130)
                raw_seg = _normalize_text(doc.text[seg_start:seg_end])
                if raw_seg:
                    prefix = "…" if seg_start > 0 and doc.text[seg_start - 1] != "\n" else ""
                    suffix = "…" if seg_end < len(doc.text) and doc.text[seg_end] != "\n" else ""
                    snippet = f"{prefix}{raw_seg}{suffix}"

            terms_str = ", ".join(matched_labels[:4])
            indication = f"{terms_str} — “{snippet}”" if snippet else terms_str
            evidence.append(
                {
                    "name": doc.name,
                    "url": doc.source_url,
                    "indication": indication,
                }
            )
        return evidence[:8]

    def _build_probable_causes(
        self,
        detected_themes: dict[str, list[str]],
        causes_report: dict[str, Any] | None,
        docs: list[ParsedDocument] | None = None,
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

        scored: list[tuple[int, float, CauseHypothesisMatch]] = []
        doc_list = docs or []
        for c in central_causes:
            theme = self._theme_for_cause_name(c.get("name", ""))
            matched_terms = detected_themes.get(theme, [])
            doc_evidence = self._extract_document_evidence_for_theme(theme, doc_list) if matched_terms else []
            score = c.get("evidence_score")
            if matched_terms:
                match_level = "Direct document overlap"
                summary = (
                    f"Matched personal document terms ({', '.join(matched_terms)}) align with this "
                    f"central ALS cause pillar: {c.get('summary', '')}"
                )
                caveat = (
                    "Keyword overlap in personal records is a hypothesis for clinical discussion—not proof "
                    "that this factor caused ALS."
                )
            else:
                match_level = "General central baseline (no direct document signal)"
                summary = (
                    f"No direct keywords for this theme were found in the supplied documents. "
                    f"Shown as central reference: {c.get('summary', '')}"
                )
                caveat = "Included for context because ~90% of ALS cases are sporadic with no single identified trigger."

            scored.append(
                (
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
            scored.append(
                (
                    len(im_terms) + 1,
                    80.0,
                    CauseHypothesisMatch(
                        rank=1,
                        cause_name="Immune-Mediated Factor / Potential ALS Mimicker (Differential Check)",
                        category="Immunological / Differential Diagnosis",
                        evidence_strength="Moderate partial explanation (ALS Reversals ST.A.R.-1)",
                        central_score=61.0,
                        match_level="Direct document overlap",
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

        scored.sort(key=lambda item: (item[0] > 0, item[0], item[1]), reverse=True)
        results: list[CauseHypothesisMatch] = []
        for idx, (_, _, obj) in enumerate(scored[:5], start=1):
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
    def _summarize_document(doc: ParsedDocument, timeline_events: list[dict[str, Any]]) -> list[str]:
        """Generate 2–3 short, factual summary lines describing what information was found in a document."""
        if doc.status in ("unreadable", "metadata_only") or not doc.text.strip():
            return [doc.note or "No readable text extracted from this file."]

        lines_out: list[str] = []
        doc_events = [ev for ev in timeline_events if ev.get("source_file") == doc.name]
        alsfrs_evs = [ev for ev in doc_events if ev.get("track") == "alsfrs"]
        other_evs = [ev for ev in doc_events if ev.get("track") != "alsfrs"]

        # 1. Timeline / structured findings from this document
        if alsfrs_evs:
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
            if matched:
                nice_theme = theme_labels.get(theme, theme.replace("_", " ").title())
                doc_theme_parts.append(f"{nice_theme} ({', '.join(matched[:2])})")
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
                # Pick first meaningful non-boilerplate line as a short content preview
                preview = ""
                for ln in raw_lines[:15]:
                    cleaned = _normalize_text(ln)
                    if len(cleaned) < 12:
                        continue
                    if re.match(r"^(?:https?://|www\.|page\s+\d+|\d+$)", cleaned, re.IGNORECASE):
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
        docs: list[ParsedDocument],
        skipped: list[SkippedFile],
        detected_themes: dict[str, list[str]],
        probable_causes: list[CauseHypothesisMatch],
        slowing_suggestions: list[SlowingSuggestion],
        timeline_payload: dict[str, Any],
        loaded_reports: list[str],
    ) -> list[dict[str, str]]:
        """Build a structured ~20-30 line executive narrative summarizing all local investigation findings."""
        sections: list[dict[str, str]] = []

        # 1. Scope & Data Reviewed
        parsed_docs = [d for d in docs if d.status in ("parsed", "partial")]
        total_chars = sum(d.char_count for d in parsed_docs)
        origins = sorted({d.origin for d in docs})
        origin_names = {
            "google_drive_readonly": "read-only Google Drive",
            "local_folder": "local folder",
            "upload": "uploaded files",
            "google_link": "Google links",
            "pasted_note": "pasted notes",
        }
        origin_str = ", ".join(origin_names.get(o, o) for o in origins) or "local input"
        central_str = (
            f"{len(loaded_reports)} Central Knowledge report(s) ({', '.join(Path(p).name for p in loaded_reports)})"
            if loaded_reports
            else "the local Central Knowledge stub baseline"
        )
        skip_note = (
            f" {len(skipped)} additional item(s) (unsupported, temporary, or system files) were skipped cleanly without interrupting the run."
            if skipped
            else " No files had to be skipped."
        )
        sections.append(
            {
                "heading": "1. Scope & Sources Reviewed",
                "body": (
                    f"This local investigation analyzed {len(docs)} included input(s) ({len(parsed_docs)} with readable text, "
                    f"totaling {total_chars:,} extracted characters) sourced from {origin_str}, and cross-referenced them against "
                    f"{central_str}.{skip_note} All personal document contents remained strictly on your local machine."
                ),
            }
        )

        # 2. ALSFRS-R Trajectory & Timeline Overview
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

            # Estimate monthly slope when dates are valid ISO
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
                "which is unusual given typical ALS progression and worth reviewing alongside concurrent logs."
                if increases
                else " No upward steps were observed between consecutive ALSFRS-R measurements."
            )
            drop_str = (
                f" There were {len(notable_drops)} notable drop(s) of 2 or more points ({', '.join(f'{d}: {v:g}' for d, v in notable_drops[:4])})."
                if notable_drops
                else ""
            )
            period_str = ""
            if period_evs:
                p_list = "; ".join(f"{e.get('label')} ({e.get('display_date') or e.get('date')})" for e in period_evs[:4])
                period_str = f" Additionally, {len(period_evs)} multi-date period(s) were extracted from your records ({p_list}), shown as horizontal bars under the chart."
            elif non_alsfrs:
                period_str = f" In addition, {len(non_alsfrs)} dated event(s), treatment(s), or measurement(s) were placed on the timeline."

            sections.append(
                {
                    "heading": "2. Personal ALSFRS-R Trajectory & Timeline",
                    "body": (
                        f"Across {len(alsfrs_pts)} dated ALSFRS-R measurements from {first_p['date']} ({first_p['numeric_value']:g}/48) "
                        f"to {last_p['date']} ({last_p['numeric_value']:g}/48), the net change is {delta:+g} points{slope_note}."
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
                    "heading": "2. Personal Timeline Overview",
                    "body": (
                        f"No multi-point ALSFRS-R trajectory was detected ({len(alsfrs_pts)} score found), "
                        f"but {len(non_alsfrs)} dated event(s), period(s), treatment(s), or measurement(s) were extracted: {sample_ev}."
                    ),
                }
            )
        else:
            sections.append(
                {
                    "heading": "2. Personal Timeline Overview",
                    "body": (
                        "No dated ALSFRS-R score series or dated clinical events were recognized in the supplied files. "
                        "Adding a spreadsheet or note with dates and ALSFRS-R scores (0–48) enables automatic trajectory charting."
                    ),
                }
            )

        # 3. Key Patterns & Themes Detected
        theme_labels = {
            "genetic": "Genetics",
            "environmental": "Environmental exposures & toxins",
            "oxidative": "Oxidative stress & mitochondrial function",
            "glutamate": "Glutamate / excitotoxicity",
            "protein": "Protein aggregation (TDP-43)",
            "immune_mimicker": "Immune / infectious / differential signals",
            "supplements_lifestyle": "Medications, supplements & lifestyle",
        }
        if detected_themes:
            theme_parts = [
                f"{theme_labels.get(k, k)} ({', '.join(v[:4])})"
                for k, v in detected_themes.items()
                if v
            ]
            sections.append(
                {
                    "heading": "3. Biological, Environmental & Clinical Signals Detected",
                    "body": (
                        f"Text extraction (including structured tables and local PDF OCR where needed) surfaced {len(theme_parts)} "
                        f"relevant ALS research theme(s) in your files: {'; '.join(theme_parts)}. "
                        "These signals form the basis for the document-linked pattern comparisons below."
                    ),
                }
            )
        else:
            sections.append(
                {
                    "heading": "3. Biological, Environmental & Clinical Signals Detected",
                    "body": (
                        "No specific ALS domain keywords (genetics, oxidative stress, environmental toxins, medications, or immune markers) "
                        "matched in the readable text of the supplied documents; the report therefore presents the general Central Knowledge baseline."
                    ),
                }
            )

        # 4. Alignment with Central Cause Hypotheses
        direct_causes = [c for c in probable_causes if c.matched_terms]
        baseline_causes = [c for c in probable_causes if not c.matched_terms]
        if direct_causes:
            cause_bits = []
            for c in direct_causes[:3]:
                doc_names = ", ".join(ev["name"] for ev in c.document_evidence[:2])
                src_part = f" via {doc_names}" if doc_names else ""
                cause_bits.append(f"#{c.rank} {c.cause_name} ({', '.join(c.matched_terms[:3])}{src_part})")
            missing_note = (
                f" Other major ALS pillars without direct matches in your current folder include: "
                f"{', '.join(c.cause_name for c in baseline_causes[:2])}."
                if baseline_causes
                else ""
            )
            sections.append(
                {
                    "heading": "4. Pattern Alignment with Central ALS Cause Hypotheses",
                    "body": (
                        f"The strongest document-level overlaps with Central ALS research are: {'; '.join(cause_bits)}.{missing_note} "
                        "Because ~90% of ALS cases are sporadic and multifactorial, overlapping terms represent investigative hypotheses "
                        "to discuss with a neurologist rather than confirmed individual causes."
                    ),
                }
            )
        else:
            sections.append(
                {
                    "heading": "4. Pattern Alignment with Central ALS Cause Hypotheses",
                    "body": (
                        "None of the top Central ALS cause pillars had direct keyword overlap with the supplied documents. "
                        "Section 1 below lists the highest-ranked general scientific hypotheses for reference."
                    ),
                }
            )

        # 5. Care-Team Discussion Options & Evidence Safety Checks
        if slowing_suggestions:
            top_sugg = [f"{s.title} ({s.evidence_tier})" for s in slowing_suggestions[:3]]
            refuted = [s.title for s in slowing_suggestions if "refuted" in s.evidence_tier.lower()]
            refuted_note = (
                f" Evidence safety check: {refuted[0]} is flagged so unproven or clinically negative protocols are clearly separated from active research."
                if refuted
                else ""
            )
            sections.append(
                {
                    "heading": "5. Care-Team Discussion Options & Safety Checks",
                    "body": (
                        f"Key evidence-grounded topics to review with your neurologist or multidisciplinary ALS clinic include: "
                        f"{'; '.join(top_sugg)}.{refuted_note}"
                    ),
                }
            )

        # 6. Data Gaps, Nuance & Medical Framing
        unreadable_count = sum(1 for d in docs if d.status in ("unreadable", "metadata_only"))
        gap_note = (
            f" Note that {unreadable_count} file(s) yielded metadata only or limited text, so some details may not be captured."
            if unreadable_count
            else " All included files yielded readable text for local inspection."
        )
        sections.append(
            {
                "heading": "6. Nuance, Limitations & Next Steps",
                "body": (
                    f"{gap_note.strip()} Pattern overlaps, observational timelines, and N=1 or cohort associations do not prove causation "
                    "and do not constitute a medical diagnosis or prescription. Use the chart, linked document evidence, and Tab 2 (Interactive ALS Dialogue) "
                    "to prepare concrete questions for your treating neurologist or ALS care team."
                ),
            }
        )

        return sections

    def _build_ai_synthesis(
        self,
        *,
        docs: list[ParsedDocument],
        detected_themes: dict[str, list[str]],
        probable_causes: list[CauseHypothesisMatch],
        slowing_suggestions: list[SlowingSuggestion],
        timeline_payload: dict[str, Any],
        executive_summary: list[dict[str, str]],
        api_key_override: str | None,
        model_override: str | None,
    ) -> dict[str, Any]:
        """Generate a compact, cost-bounded Gemini synthesis over parsed documents and central knowledge."""
        system_instruction = (
            "You are a careful, empathetic, scientifically rigorous personal ALS document synthesis assistant.\n"
            "Rules:\n"
            "1. Write in the dominant language of the user's documents/notes (Dutch if mostly Dutch, otherwise English).\n"
            "2. Carefully check for NEGATIONS and context in medical reports (e.g. 'negative for C9orf72' or 'no abnormalities') "
            "that simple keyword matching may have flagged.\n"
            "3. Structure your response cleanly with 3 short headings:\n"
            "   - Key Patterns & Clinical Nuances\n"
            "   - Timeline, Measurements & Trajectory Observations\n"
            "   - Concrete Questions & Topics for Your Neurologist / ALS Care Team\n"
            "4. Cite document filenames when referencing findings. Never fabricate data.\n"
            "5. Always maintain scientific humility: correlation is not causation, and this is not a diagnosis or prescription."
        )

        # Build a compact, strictly bounded prompt so even 200+ reports cost < 1 cent
        parts: list[str] = []

        if executive_summary:
            exec_lines = [f"- {s.get('heading', '')}: {s.get('body', '')}" for s in executive_summary]
            parts.append("LOCAL RULE-BASED SUMMARY:\n" + "\n".join(exec_lines))

        if detected_themes:
            theme_lines = [f"- {k}: {', '.join(v[:8])}" for k, v in detected_themes.items() if v]
            parts.append("KEYWORD-MATCHED THEMES:\n" + "\n".join(theme_lines))

        alsfrs_pts = timeline_payload.get("alsfrs_points") or []
        tl_events = timeline_payload.get("events") or []
        if alsfrs_pts or tl_events:
            tl_lines: list[str] = []
            if alsfrs_pts:
                sample_pts = ", ".join(
                    f"{p.get('date')}: {p.get('numeric_value')}" for p in alsfrs_pts[:20] if isinstance(p, dict)
                )
                tl_lines.append(f"ALSFRS-R points ({len(alsfrs_pts)}): {sample_pts}")
            other_ev = [e for e in tl_events if isinstance(e, dict) and e.get("track") != "alsfrs"]
            for e in other_ev[:25]:
                tl_lines.append(f"- [{e.get('track', 'event')}] {e.get('display_date') or e.get('date')}: {e.get('label')}")
            parts.append("EXTRACTED TIMELINE:\n" + "\n".join(tl_lines))

        if probable_causes:
            cause_lines = [
                f"- #{c.rank} {c.cause_name} ({c.match_level}; terms: {', '.join(c.matched_terms[:5])})"
                for c in probable_causes[:5]
            ]
            parts.append("CENTRAL CAUSE HYPOTHESES:\n" + "\n".join(cause_lines))

        if slowing_suggestions:
            sugg_lines = [f"- {s.title} ({s.evidence_tier}): {s.rationale[:180]}" for s in slowing_suggestions[:5]]
            parts.append("CENTRAL DISCUSSION OPTIONS:\n" + "\n".join(sugg_lines))

        # Distribute a fixed ~22,000-char excerpt budget fairly across readable documents
        readable_docs = [d for d in docs if d.text and d.text.strip()]
        if readable_docs:
            budget = 22_000
            per_doc_cap = max(450, min(2_500, budget // max(1, len(readable_docs))))
            doc_blocks: list[str] = []
            used_chars = 0
            for d in readable_docs:
                if used_chars >= budget:
                    break
                excerpt = truncate_text(d.text.strip(), per_doc_cap)
                block = f"### {d.name} ({d.file_format})\n{excerpt}"
                doc_blocks.append(block)
                used_chars += len(block)
            parts.append("BOUNDED PERSONAL DOCUMENT EXCERPTS:\n" + "\n\n".join(doc_blocks))

        user_prompt = "\n\n".join(parts)
        try:
            result = self.gemini_client.generate(
                system_instruction=system_instruction,
                user_prompt=user_prompt,
                api_key_override=api_key_override,
                model_override=model_override,
                temperature=0.2,
                max_output_tokens=1600,
            )
            return {
                "used": True,
                "model": result.usage.model,
                "summary": result.text,
                "usage": result.usage.to_dict(),
                "error": "",
            }
        except GeminiError as exc:
            return {
                "used": False,
                "model": "",
                "summary": "",
                "usage": None,
                "error": str(exc),
            }
