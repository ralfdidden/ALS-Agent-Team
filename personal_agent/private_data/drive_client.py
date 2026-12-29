"""Strict read-only Google Drive folder client for the Personal pALS Environment private data component.

Security & Read-Only Guardrails:
- ONLY the read-only scope `https://www.googleapis.com/auth/drive.readonly` is permitted.
- Any write scope (`drive`, `drive.file`, etc.) is rejected immediately.
- Every outbound HTTP request is hard-restricted to `GET` against allowlisted Google Drive v3
  read-only endpoints (`/drive/v3/files`, `/drive/v3/files/{id}`, `/drive/v3/files/{id}/export`).
- All mutating endpoints (`/upload/`, `/permissions`, `/copy`, etc.) and non-GET methods raise
  `DriveReadOnlyViolationError`.
"""

from __future__ import annotations

import json
import os
import re
import urllib.error
import urllib.parse
import urllib.request
from collections import deque
from collections.abc import Callable
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

from private_data.file_rules import (
    ALLOWED_EXTENSIONS_SET,
    GOOGLE_WORKSPACE_EXPORTS,
    MAX_FILE_BYTES,
    SkippedFile,
    classify_file,
    is_hidden_or_system_dir,
)

MODULE_DIR = Path(__file__).resolve().parent
PERSONAL_ROOT = MODULE_DIR.parent
DEFAULT_ENV_PATH = PERSONAL_ROOT / ".env"
DRIVE_CACHE_DIR = PERSONAL_ROOT / "data" / "drive_cache"

READONLY_SCOPE = "https://www.googleapis.com/auth/drive.readonly"
ALLOWED_SCOPES: frozenset[str] = frozenset({READONLY_SCOPE})

DRIVE_API_HOST = "www.googleapis.com"
ALLOWED_READONLY_PATH_RE = re.compile(
    r"^/drive/v3/files(?:/[A-Za-z0-9_-]+(?:/export)?)?$"
)
DRIVE_FOLDER_MIME = "application/vnd.google-apps.folder"

DRIVE_PAGE_SIZE = 100
MAX_DRIVE_FILES = 100
MAX_DRIVE_FOLDERS = 50
MAX_DRIVE_DEPTH = 10
MAX_DRIVE_PAGES_PER_FOLDER = 25
MAX_DOWNLOAD_BYTES = MAX_FILE_BYTES

NATIVE_SUPPORTED_EXTENSIONS: frozenset[str] = ALLOWED_EXTENSIONS_SET

HttpGetFn = Callable[[str, dict[str, str], float], bytes]


class DriveReadOnlyViolationError(PermissionError):
    """Raised whenever a write scope, non-GET HTTP verb, or non-allowlisted endpoint is attempted."""


class DriveConfigurationError(RuntimeError):
    """Raised when Google Drive credentials or folder inputs are missing or invalid."""


@dataclass(frozen=True)
class DriveConfig:
    scope: str = READONLY_SCOPE
    access_token: str = ""
    api_key: str = ""
    client_id: str = ""
    app_id: str = ""
    default_folder: str = ""
    local_cache: bool = False

    def public_picker_config(self) -> dict[str, Any]:
        """Return ONLY non-secret configuration safe to expose to the local browser UI."""
        return {
            "scope": READONLY_SCOPE,
            "read_only_enforced": True,
            "backend_token_configured": bool(self.access_token),
            "picker_configured": bool(self.api_key and self.client_id),
            "api_key": self.api_key,
            "client_id": self.client_id,
            "app_id": self.app_id,
            "default_folder": self.default_folder,
            "local_cache_enabled": self.local_cache,
        }


@dataclass(frozen=True)
class DriveFileEntry:
    file_id: str
    name: str
    mime_type: str
    size_bytes: int | None
    export_extension: str | None
    supported: bool
    relative_path: str = ""
    modified_time: str = ""
    skip_category: str | None = None
    skip_reason: str | None = None

    def to_dict(self) -> dict[str, Any]:
        data = asdict(self)
        if not data["relative_path"]:
            data["relative_path"] = self.name
        return data


@dataclass
class DriveFolderListing:
    folder_id: str
    entries: list[DriveFileEntry]
    include_subfolders: bool
    folders_scanned: int
    pages_fetched: int
    truncated: bool = False
    warnings: list[str] = field(default_factory=list)


@dataclass
class DriveFetchResult:
    folder_id: str
    files: list[tuple[str, bytes]]
    skipped: list[SkippedFile]
    warnings: list[str]
    folders_scanned: int
    pages_fetched: int
    file_urls: dict[str, str] = field(default_factory=dict)
    file_modified_times: dict[str, str] = field(default_factory=dict)
    skipped_cached_files: list[str] = field(default_factory=list)


def validate_scope(raw_scope: str | None) -> str:
    """Strictly verify that ONLY the read-only Google Drive scope is configured."""
    cleaned = (raw_scope or READONLY_SCOPE).strip()
    tokens = [tok for tok in re.split(r"[\s,]+", cleaned) if tok]
    if not tokens:
        return READONLY_SCOPE
    disallowed = [tok for tok in tokens if tok not in ALLOWED_SCOPES]
    if disallowed:
        raise DriveReadOnlyViolationError(
            f"Blocked non-read-only Google Drive scope(s): {', '.join(disallowed)}. "
            f"Only '{READONLY_SCOPE}' is permitted."
        )
    return READONLY_SCOPE


def enforce_readonly_request(method: str, url: str) -> None:
    """Hard-block any write HTTP method or non-read-only Google Drive endpoint."""
    verb = method.strip().upper()
    if verb != "GET":
        raise DriveReadOnlyViolationError(
            f"Blocked write/mutating HTTP method '{verb}' toward Google Drive. "
            "Only strictly read-only GET requests are allowed."
        )

    parsed = urllib.parse.urlparse(url)
    if parsed.scheme != "https" or parsed.netloc.lower() != DRIVE_API_HOST:
        raise DriveReadOnlyViolationError(
            f"Blocked non-allowlisted Google Drive host/scheme: {parsed.scheme}://{parsed.netloc}."
        )
    if not ALLOWED_READONLY_PATH_RE.match(parsed.path):
        raise DriveReadOnlyViolationError(
            f"Blocked non-read-only Google Drive endpoint path: '{parsed.path}'. "
            "Only /drive/v3/files listing, download, and export endpoints are allowed."
        )


def extract_folder_id(folder_input: str) -> str:
    """Extract a Google Drive folder ID from a Drive folder URL or validate a raw folder ID."""
    raw = folder_input.strip()
    if not raw:
        raise DriveConfigurationError("Google Drive folder URL or Folder ID is empty.")

    # Match https://drive.google.com/drive/folders/<ID> or /drive/u/0/folders/<ID>
    m_folder = re.search(r"/folders/([A-Za-z0-9_-]{10,128})", raw)
    if m_folder:
        return m_folder.group(1)

    # Match https://drive.google.com/open?id=<ID> or ?id=<ID>
    parsed = urllib.parse.urlparse(raw)
    if parsed.query:
        qs = urllib.parse.parse_qs(parsed.query)
        cand = (qs.get("id") or [""])[0].strip()
        if re.fullmatch(r"[A-Za-z0-9_-]{10,128}", cand):
            return cand

    # Raw folder ID
    if re.fullmatch(r"[A-Za-z0-9_-]{10,128}", raw):
        return raw

    raise DriveConfigurationError(
        "Could not parse a valid Google Drive Folder ID. "
        "Provide a folder URL like 'https://drive.google.com/drive/folders/<FOLDER_ID>' or a raw Folder ID."
    )


def _load_dotenv(env_path: Path = DEFAULT_ENV_PATH) -> dict[str, str]:
    """Read key=value pairs from personal_agent/.env without external dependencies."""
    values: dict[str, str] = {}
    if not env_path.is_file():
        return values
    for raw_line in env_path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, val = line.split("=", 1)
        key = key.strip()
        val = val.strip().strip('"').strip("'")
        if key:
            values[key] = val
    return values


def load_drive_config(env_path: Path = DEFAULT_ENV_PATH) -> DriveConfig:
    """Load read-only Google Drive configuration from environment variables and personal_agent/.env."""
    dotenv = _load_dotenv(env_path)

    def _get(name: str, default: str = "") -> str:
        return (os.environ.get(name) or dotenv.get(name) or default).strip()

    scope = validate_scope(_get("GOOGLE_DRIVE_SCOPE", READONLY_SCOPE))
    local_cache = _get("GOOGLE_DRIVE_LOCAL_CACHE", "false").lower() in ("1", "true", "yes")
    return DriveConfig(
        scope=scope,
        access_token=_get("GOOGLE_DRIVE_ACCESS_TOKEN"),
        api_key=_get("GOOGLE_DRIVE_API_KEY"),
        client_id=_get("GOOGLE_DRIVE_CLIENT_ID"),
        app_id=_get("GOOGLE_DRIVE_APP_ID"),
        default_folder=_get("GOOGLE_DRIVE_DEFAULT_FOLDER"),
        local_cache=local_cache,
    )


def _default_http_get(url: str, headers: dict[str, str], timeout: float) -> bytes:
    enforce_readonly_request("GET", url)
    req = urllib.request.Request(url, headers=headers, method="GET")
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.read(MAX_DOWNLOAD_BYTES + 1)


class GoogleDriveReadOnlyClient:
    """Read-only Google Drive v3 client for listing and downloading/exporting files from one folder."""

    def __init__(
        self,
        config: DriveConfig | None = None,
        http_get: HttpGetFn | None = None,
        timeout: float = 15.0,
    ) -> None:
        self.config = config or load_drive_config()
        validate_scope(self.config.scope)
        self._http_get: HttpGetFn = http_get or _default_http_get
        self.timeout = timeout

    def _readonly_get(self, url: str, token: str) -> bytes:
        """Execute a strictly read-only GET request after enforcing all write-block guardrails."""
        validate_scope(self.config.scope)
        enforce_readonly_request("GET", url)
        if not token:
            raise DriveConfigurationError(
                "No Google Drive read-only access token configured. Copy personal_agent/.env.example to "
                "personal_agent/.env and set GOOGLE_DRIVE_ACCESS_TOKEN (minted strictly with scope "
                f"{READONLY_SCOPE}), or authorize via the browser Google Picker."
            )
        headers = {
            "Authorization": f"Bearer {token}",
            "Accept": "*/*",
            "User-Agent": "PersonalPALSAgent/1.0 (ReadOnly)",
        }
        try:
            data = self._http_get(url, headers, self.timeout)
        except urllib.error.HTTPError as exc:
            detail = exc.read().decode("utf-8", errors="ignore")[:300]
            raise DriveConfigurationError(
                f"Google Drive read-only API error (HTTP {exc.code}): {detail or exc.reason}"
            ) from exc
        except urllib.error.URLError as exc:
            raise DriveConfigurationError(
                f"Could not reach Google Drive API (read-only): {exc.reason}"
            ) from exc

        if len(data) > MAX_DOWNLOAD_BYTES:
            raise DriveConfigurationError(
                f"File exceeds {MAX_DOWNLOAD_BYTES // (1024 * 1024)} MB local safety limit."
            )
        return data

    def _list_folder_children_paginated(
        self,
        folder_id: str,
        token: str,
        include_subfolders: bool,
        page_size: int = DRIVE_PAGE_SIZE,
    ) -> tuple[list[dict[str, Any]], int, bool]:
        """List direct children of a single Drive folder across all pages via nextPageToken (GET-only)."""
        if include_subfolders:
            query = f"'{folder_id}' in parents and trashed = false"
        else:
            query = f"'{folder_id}' in parents and trashed = false and mimeType != '{DRIVE_FOLDER_MIME}'"

        items: list[dict[str, Any]] = []
        pages_fetched = 0
        page_token: str | None = None
        seen_tokens: set[str] = set()
        truncated_pages = False

        while True:
            if pages_fetched >= MAX_DRIVE_PAGES_PER_FOLDER:
                truncated_pages = True
                break

            param_dict: dict[str, str] = {
                "q": query,
                "fields": "nextPageToken,files(id,name,mimeType,size,modifiedTime)",
                "pageSize": str(max(1, min(page_size, 1000))),
                "supportsAllDrives": "true",
                "includeItemsFromAllDrives": "true",
            }
            if page_token:
                param_dict["pageToken"] = page_token

            url = f"https://{DRIVE_API_HOST}/drive/v3/files?{urllib.parse.urlencode(param_dict)}"
            raw = self._readonly_get(url, token)
            payload = json.loads(raw.decode("utf-8"))
            pages_fetched += 1

            page_files = payload.get("files")
            if isinstance(page_files, list):
                items.extend(page_files)

            next_token = str(payload.get("nextPageToken") or "").strip()
            if not next_token:
                break
            if next_token in seen_tokens:
                truncated_pages = True
                break
            seen_tokens.add(next_token)
            page_token = next_token

        return items, pages_fetched, truncated_pages

    def list_folder_detailed(
        self,
        folder_input: str,
        access_token_override: str | None = None,
        include_subfolders: bool = True,
        max_files: int = MAX_DRIVE_FILES,
        max_folders: int = MAX_DRIVE_FOLDERS,
        max_depth: int = MAX_DRIVE_DEPTH,
        page_size: int = DRIVE_PAGE_SIZE,
    ) -> DriveFolderListing:
        """List readable files in a Google Drive folder using strictly GET /drive/v3/files.

        Supports `nextPageToken` pagination and optional recursive subfolder traversal (enabled by default).
        """
        root_folder_id = extract_folder_id(folder_input)
        token = (access_token_override or self.config.access_token).strip()

        entries: list[DriveFileEntry] = []
        warnings: list[str] = []
        folders_scanned = 0
        pages_fetched = 0
        truncated = False
        depth_warned = False
        folder_cap_warned = False

        queue: deque[tuple[str, str, int]] = deque([(root_folder_id, "", 0)])
        visited_folders: set[str] = {root_folder_id}

        while queue:
            current_fid, prefix_path, depth = queue.popleft()
            folders_scanned += 1
            raw_items, folder_pages, folder_pages_truncated = self._list_folder_children_paginated(
                current_fid,
                token,
                include_subfolders=include_subfolders,
                page_size=page_size,
            )
            pages_fetched += folder_pages
            if folder_pages_truncated:
                truncated = True
                warnings.append(
                    f"Pagination safety cap ({MAX_DRIVE_PAGES_PER_FOLDER} pages) reached for Drive folder '{current_fid}'."
                )

            subfolders: list[tuple[str, str]] = []
            for item in raw_items:
                fid = str(item.get("id") or "").strip()
                name = str(item.get("name") or "").strip()
                mime = str(item.get("mimeType") or "").strip()
                if not fid or not name:
                    continue

                rel_path = f"{prefix_path}/{name}" if prefix_path else name

                if mime == DRIVE_FOLDER_MIME:
                    if include_subfolders and fid not in visited_folders:
                        if is_hidden_or_system_dir(name):
                            entries.append(
                                DriveFileEntry(
                                    file_id=fid,
                                    name=name,
                                    mime_type=mime,
                                    size_bytes=None,
                                    export_extension=None,
                                    supported=False,
                                    relative_path=f"{rel_path}/",
                                    skip_category="hidden_or_system_file",
                                    skip_reason=f"Hidden/system folder ('{name}') skipped.",
                                )
                            )
                        else:
                            subfolders.append((fid, rel_path))
                    continue

                if len(entries) >= max_files:
                    truncated = True
                    continue

                raw_size = item.get("size")
                size_bytes = int(raw_size) if raw_size is not None and str(raw_size).isdigit() else None

                if rel_path.lower().endswith(".json") and (size_bytes is None or size_bytes <= 512 * 1024):
                    allowed, skip_category, skip_reason = True, None, None
                else:
                    allowed, skip_category, skip_reason = classify_file(
                        rel_path,
                        mime_type=mime,
                        size_bytes=size_bytes,
                        max_bytes=MAX_DOWNLOAD_BYTES,
                    )
                export_ext = GOOGLE_WORKSPACE_EXPORTS[mime][0] if (allowed and mime in GOOGLE_WORKSPACE_EXPORTS) else None

                entries.append(
                    DriveFileEntry(
                        file_id=fid,
                        name=name,
                        mime_type=mime,
                        size_bytes=size_bytes,
                        export_extension=export_ext,
                        supported=allowed,
                        relative_path=rel_path,
                        modified_time=str(item.get("modifiedTime") or "").strip(),
                        skip_category=skip_category,
                        skip_reason=skip_reason,
                    )
                )

            if len(entries) >= max_files and truncated:
                warnings.append(f"Google Drive scan capped at {max_files} files.")
                break

            if include_subfolders and subfolders:
                for sub_fid, sub_rel_path in sorted(subfolders, key=lambda pair: pair[1].lower()):
                    if depth + 1 > max_depth:
                        truncated = True
                        if not depth_warned:
                            warnings.append(f"Google Drive subfolder recursion capped at depth {max_depth}.")
                            depth_warned = True
                        continue
                    if len(visited_folders) >= max_folders:
                        truncated = True
                        if not folder_cap_warned:
                            warnings.append(f"Google Drive folder scan capped at {max_folders} folders.")
                            folder_cap_warned = True
                        break
                    visited_folders.add(sub_fid)
                    queue.append((sub_fid, sub_rel_path, depth + 1))

        return DriveFolderListing(
            folder_id=root_folder_id,
            entries=entries,
            include_subfolders=include_subfolders,
            folders_scanned=folders_scanned,
            pages_fetched=pages_fetched,
            truncated=truncated,
            warnings=warnings,
        )

    def list_folder_files(
        self,
        folder_input: str,
        access_token_override: str | None = None,
        include_subfolders: bool = True,
    ) -> tuple[str, list[DriveFileEntry]]:
        """List readable files inside a Google Drive folder using strictly GET /drive/v3/files."""
        listing = self.list_folder_detailed(
            folder_input,
            access_token_override=access_token_override,
            include_subfolders=include_subfolders,
        )
        return listing.folder_id, listing.entries

    def fetch_folder_detailed(
        self,
        folder_input: str,
        access_token_override: str | None = None,
        include_subfolders: bool = True,
        progress_callback: Callable[[dict[str, Any]], None] | None = None,
        skip_download_fn: Callable[[str, str, str, str], bool] | None = None,
    ) -> DriveFetchResult:
        """Read-only download/export of allowed files from a Google Drive folder, collecting structured skips.

        Never writes to Google Drive; optional local cache stays inside gitignored `personal_agent/data/drive_cache/`.
        When `skip_download_fn(folder_id, out_name, modified_time, sidecar_modified_time)` returns True for an
        unchanged file, downloading from Google Drive is skipped completely.
        """
        def _emit(payload: dict[str, Any]) -> None:
            if progress_callback is not None:
                try:
                    progress_callback(payload)
                except Exception:  # noqa: BLE001
                    pass

        _emit({
            "phase": "drive_list",
            "message": "Scanning Google Drive folder...",
            "current_document": "",
            "completed": 0,
            "total": 0,
            "percent": 3,
        })
        listing = self.list_folder_detailed(
            folder_input,
            access_token_override=access_token_override,
            include_subfolders=include_subfolders,
        )
        folder_id = listing.folder_id
        entries = listing.entries
        token = (access_token_override or self.config.access_token).strip()

        fetched: list[tuple[str, bytes]] = []
        file_urls: dict[str, str] = {}
        file_modified_times: dict[str, str] = {}
        skipped_cached_files: list[str] = []
        skipped: list[SkippedFile] = []
        warnings: list[str] = list(listing.warnings)

        if not entries:
            scope_note = " (including subfolders)" if include_subfolders else " (top-level folder only)"
            warnings.append(f"No files were found in Google Drive folder '{folder_id}'{scope_note}.")
            return DriveFetchResult(
                folder_id=folder_id,
                files=fetched,
                skipped=skipped,
                warnings=warnings,
                folders_scanned=listing.folders_scanned,
                pages_fetched=listing.pages_fetched,
            )

        # Pre-index `.json` sidecar modifiedTimes so we can verify whether a document's sibling sidecar changed
        sidecar_mtimes: dict[str, str] = {}
        for e in entries:
            rp = (e.relative_path or e.name).replace("\\", "/").strip()
            if e.supported and rp.lower().endswith(".json"):
                sidecar_mtimes[rp.lower()] = e.modified_time or ""

        def _sibling_sidecar_mtime(doc_out_name: str) -> str:
            norm = doc_out_name.replace("\\", "/").strip()
            p = Path(norm)
            parent = str(p.parent).replace("\\", "/")
            prefix = "" if parent in ("", ".") else parent + "/"
            for cand in (f"{prefix}{p.stem}.json".lower(), f"{prefix}{p.name}.json".lower()):
                if cand in sidecar_mtimes:
                    return sidecar_mtimes[cand]
            return ""

        cache_subdir: Path | None = None
        if self.config.local_cache:
            cache_subdir = DRIVE_CACHE_DIR / folder_id
            cache_subdir.mkdir(parents=True, exist_ok=True)

        # Determine which non-sidecar documents can skip downloading, and which sidecars are still needed
        needed_sidecars: set[str] = set()
        skip_doc_paths: set[str] = set()
        if skip_download_fn is not None:
            for e in entries:
                if not e.supported:
                    continue
                disp = e.relative_path or e.name
                if disp.lower().endswith(".json"):
                    continue
                if e.mime_type in GOOGLE_WORKSPACE_EXPORTS:
                    ext, _ = GOOGLE_WORKSPACE_EXPORTS[e.mime_type]
                    out_n = disp if disp.lower().endswith(ext) else f"{disp}{ext}"
                else:
                    out_n = disp
                sc_mt = _sibling_sidecar_mtime(out_n)
                if e.modified_time and skip_download_fn(folder_id, out_n, e.modified_time, sc_mt):
                    skip_doc_paths.add(out_n)
                else:
                    # Need sibling sidecar if present
                    norm = out_n.replace("\\", "/").strip()
                    p = Path(norm)
                    parent = str(p.parent).replace("\\", "/")
                    prefix = "" if parent in ("", ".") else parent + "/"
                    for cand in (f"{prefix}{p.stem}.json".lower(), f"{prefix}{p.name}.json".lower()):
                        if cand in sidecar_mtimes:
                            needed_sidecars.add(cand)

        total_supported = sum(1 for e in entries if e.supported)
        downloaded_idx = 0

        for entry in entries:
            display_name = entry.relative_path or entry.name
            ext_label = Path(entry.name).suffix.lower() or entry.mime_type or "(no extension)"
            if not entry.supported:
                skipped.append(
                    SkippedFile(
                        name=display_name,
                        origin="google_drive_readonly",
                        reason_category=entry.skip_category or "unsupported_format",
                        reason=entry.skip_reason or f"Unsupported Google Drive file ({entry.mime_type}).",
                        file_format=ext_label,
                    )
                )
                continue

            if entry.mime_type in GOOGLE_WORKSPACE_EXPORTS:
                ext, export_mime = GOOGLE_WORKSPACE_EXPORTS[entry.mime_type]
                export_params = urllib.parse.urlencode({"mimeType": export_mime})
                url = f"https://{DRIVE_API_HOST}/drive/v3/files/{entry.file_id}/export?{export_params}"
                out_name = display_name if display_name.lower().endswith(ext) else f"{display_name}{ext}"
            else:
                url = f"https://{DRIVE_API_HOST}/drive/v3/files/{entry.file_id}?alt=media&supportsAllDrives=true"
                out_name = display_name

            file_urls[out_name] = f"https://drive.google.com/file/d/{entry.file_id}/view"
            if entry.modified_time:
                file_modified_times[out_name] = entry.modified_time

            downloaded_idx += 1
            if out_name in skip_doc_paths:
                skipped_cached_files.append(out_name)
                _emit({
                    "phase": "drive_download",
                    "message": f"Reusing cached Drive file ({downloaded_idx}/{total_supported})...",
                    "current_document": display_name,
                    "completed": downloaded_idx,
                    "total": total_supported,
                    "percent": 5 + int(35 * downloaded_idx / max(1, total_supported)),
                })
                continue

            # Skip downloading sidecar `.json` if all its sibling documents were served from cache
            if skip_download_fn is not None and display_name.lower().endswith(".json"):
                if display_name.replace("\\", "/").strip().lower() not in needed_sidecars:
                    continue

            _emit({
                "phase": "drive_download",
                "message": f"Downloading from Google Drive ({downloaded_idx}/{total_supported})...",
                "current_document": display_name,
                "completed": downloaded_idx - 1,
                "total": total_supported,
                "percent": 5 + int(35 * (downloaded_idx - 1) / max(1, total_supported)),
            })

            try:
                content = self._readonly_get(url, token)
            except DriveReadOnlyViolationError:
                raise
            except Exception as exc:  # noqa: BLE001
                skipped.append(
                    SkippedFile(
                        name=display_name,
                        origin="google_drive_readonly",
                        reason_category="read_or_parse_error",
                        reason=f"Could not read/export from Google Drive: {exc}",
                        file_format=ext_label,
                    )
                )
                continue

            if cache_subdir is not None:
                try:
                    safe_parts = [
                        re.sub(r"[^A-Za-z0-9._ -]+", "_", part).strip(". ") or "item"
                        for part in out_name.replace("\\", "/").split("/")
                        if part and part not in (".", "..")
                    ]
                    target_cache = cache_subdir.joinpath(*safe_parts)
                    target_cache.parent.mkdir(parents=True, exist_ok=True)
                    target_cache.write_bytes(content)
                except OSError as exc:
                    warnings.append(f"Could not cache '{display_name}' locally: {exc}")

            fetched.append((out_name, content))

        return DriveFetchResult(
            folder_id=folder_id,
            files=fetched,
            skipped=skipped,
            warnings=warnings,
            folders_scanned=listing.folders_scanned,
            pages_fetched=listing.pages_fetched,
            file_urls=file_urls,
            file_modified_times=file_modified_times,
            skipped_cached_files=skipped_cached_files,
        )

    def fetch_folder_files(
        self,
        folder_input: str,
        access_token_override: str | None = None,
        include_subfolders: bool = True,
    ) -> tuple[str, list[tuple[str, bytes]], list[str]]:
        """Read-only download/export of supported files from a Google Drive folder (backwards-compatible tuple API)."""
        res = self.fetch_folder_detailed(
            folder_input,
            access_token_override=access_token_override,
            include_subfolders=include_subfolders,
        )
        warnings = list(res.warnings)
        for sf in res.skipped:
            warnings.append(f"Skipped '{sf.name}': {sf.reason}")
        return res.folder_id, res.files, warnings
