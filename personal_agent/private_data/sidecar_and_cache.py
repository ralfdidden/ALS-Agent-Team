"""Per-document `.json` sidecar rules (e.g. `ignore` quotes) and timestamp-based file manifest cache.

Sidecar convention:
    Place a JSON file right next to any analyzed document by replacing its file
    extension with `.json` (e.g. `Labrapport_2025.pdf` -> `Labrapport_2025.json`,
    or `Notities.docx` -> `Notities.json`).

    Supported schema (v1):
    {
      "ignore": [
        "Exact or multi-line quote from the document to exclude from analysis"
      ]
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


def parse_sidecar_rules(raw_bytes: bytes) -> dict[str, Any]:
    """Parse a `.pals.json` sidecar file safely; returns `{'ignore': [...], 'error': ''}`."""
    if not raw_bytes:
        return {"ignore": [], "error": ""}
    try:
        data = json.loads(raw_bytes.decode("utf-8-sig", errors="replace"))
    except (ValueError, json.JSONDecodeError) as exc:
        return {"ignore": [], "error": f"Invalid .pals.json syntax: {exc}"}
    if not isinstance(data, dict):
        return {"ignore": [], "error": ".pals.json root must be a JSON object."}
    raw_ignore = data.get("ignore")
    ignore_list: list[str] = []
    if isinstance(raw_ignore, list):
        for item in raw_ignore:
            if isinstance(item, str) and item.strip():
                ignore_list.append(item.strip())
    elif isinstance(raw_ignore, str) and raw_ignore.strip():
        ignore_list.append(raw_ignore.strip())
    return {"ignore": ignore_list, "error": ""}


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
