"""Unified file allowlist, skip rules, and skipped-file reporting for Personal pALS Environment private data investigation.

Explicitly supported formats:
- PDF: .pdf
- Excel: .xlsx, .xls
- Word: .docx, .doc
- Google Docs / Sheets / Slides formats & exports:
  .gdoc, .gsheet, .gslides, .pptx, .odt, .ods, .odp
  (plus native Google Workspace MIME types exported read-only from Google Drive)

Automatically skipped without failing the analysis:
- Temporary / lock files (starting with '~$', '.~lock.', '~WRL', ending with '~', or .tmp/.temp/.bak/.swp/...)
- Hidden / system files and folders ('.DS_Store', 'Thumbs.db', 'desktop.ini', '__MACOSX', or starting with '.')
- Any other unsupported extension or MIME type
- Files exceeding the local 12 MB safety cap
"""

from __future__ import annotations

from dataclasses import asdict, dataclass
from pathlib import Path, PurePosixPath
from typing import Any

MAX_FILE_BYTES = 12 * 1024 * 1024  # 12 MB safety cap per file

ALLOWED_EXTENSIONS: tuple[str, ...] = (
    ".pdf",
    ".xlsx",
    ".xls",
    ".docx",
    ".doc",
    ".pptx",
    ".odt",
    ".ods",
    ".odp",
    ".gdoc",
    ".gsheet",
    ".gslides",
)
ALLOWED_EXTENSIONS_SET: frozenset[str] = frozenset(ALLOWED_EXTENSIONS)

# Google Workspace MIME types -> (exported file extension, export MIME type)
GOOGLE_WORKSPACE_EXPORTS: dict[str, tuple[str, str]] = {
    "application/vnd.google-apps.document": (
        ".docx",
        "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    ),
    "application/vnd.google-apps.spreadsheet": (
        ".xlsx",
        "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    ),
    "application/vnd.google-apps.presentation": (
        ".pptx",
        "application/vnd.openxmlformats-officedocument.presentationml.presentation",
    ),
}

SYSTEM_FILENAMES: frozenset[str] = frozenset(
    {
        ".ds_store",
        "thumbs.db",
        "ehthumbs.db",
        "desktop.ini",
        "icon\r",
        "__macosx",
    }
)

TEMP_EXTENSIONS: frozenset[str] = frozenset(
    {
        ".tmp",
        ".temp",
        ".bak",
        ".swp",
        ".swo",
        ".part",
        ".crdownload",
        ".lck",
        ".lock",
    }
)


@dataclass
class SkippedFile:
    name: str
    origin: str  # "upload" | "local_folder" | "google_drive_readonly"
    reason_category: str  # "temporary_file" | "hidden_or_system_file" | "unsupported_format" | "file_too_large" | "read_or_parse_error"
    reason: str
    file_format: str = ""

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def is_hidden_or_system_dir(dir_name: str) -> bool:
    """Return True if a directory name is hidden (starts with '.') or a known OS metadata folder."""
    cleaned = dir_name.strip()
    if not cleaned:
        return False
    lower = cleaned.lower()
    return cleaned.startswith(".") or lower in SYSTEM_FILENAMES


def classify_file(
    path_or_name: str,
    *,
    mime_type: str | None = None,
    size_bytes: int | None = None,
    max_bytes: int = MAX_FILE_BYTES,
) -> tuple[bool, str | None, str | None]:
    """Check whether a file is permitted by the private data allowlist or should be skipped.

    Returns `(allowed, reason_category, reason_message)`.
    """
    normalized = path_or_name.replace("\\", "/").strip()
    parts = [p for p in PurePosixPath(normalized).parts if p not in ("", "/")]
    basename = parts[-1] if parts else normalized
    parent_parts = parts[:-1]
    lower_name = basename.lower()
    ext = Path(basename).suffix.lower()

    # 1. Temporary / lock files (e.g. ~$report.docx, .~lock.doc#, file.tmp)
    if basename.startswith("~$"):
        return (
            False,
            "temporary_file",
            "Temporary Office lock file (starts with '~$').",
        )
    if (
        lower_name.startswith(".~lock.")
        or basename.startswith("~WRL")
        or basename.endswith("~")
        or ext in TEMP_EXTENSIONS
    ):
        return (
            False,
            "temporary_file",
            f"Temporary or backup file ('{basename}').",
        )

    # 2. Hidden / OS system files and folders (e.g. .DS_Store, Thumbs.db, desktop.ini, .hidden/*)
    if lower_name in SYSTEM_FILENAMES:
        return (
            False,
            "hidden_or_system_file",
            f"System metadata file ('{basename}').",
        )
    if basename.startswith("."):
        return (
            False,
            "hidden_or_system_file",
            f"Hidden file ('{basename}' starts with '.').",
        )
    for seg in parent_parts:
        if is_hidden_or_system_dir(seg):
            return (
                False,
                "hidden_or_system_file",
                f"Located inside hidden/system folder ('{seg}').",
            )

    # 3. Allowlist check (PDF, Excel, Word, Google Docs/Sheets/Slides formats & exports)
    is_google_native = bool(mime_type and mime_type in GOOGLE_WORKSPACE_EXPORTS)
    if not is_google_native and ext not in ALLOWED_EXTENSIONS_SET:
        fmt_label = ext or (mime_type or "no extension")
        return (
            False,
            "unsupported_format",
            f"Unsupported file format ('{fmt_label}'). Allowed: PDF (.pdf), Excel (.xlsx/.xls), "
            "Word (.docx/.doc), and Google Docs/Sheets/Slides formats/exports.",
        )

    # 4. File size safety cap
    if size_bytes is not None and size_bytes > max_bytes:
        return (
            False,
            "file_too_large",
            f"File exceeds {max_bytes // (1024 * 1024)} MB local safety limit.",
        )

    return True, None, None
