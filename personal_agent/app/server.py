#!/usr/bin/env python3
"""Lightweight local HTTP server for the Personal pALS Environment ALS Q&A & Document Analysis UI."""

from __future__ import annotations

import argparse
import json
import sys
import threading
import time
import urllib.parse
import uuid
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

APP_DIR = Path(__file__).resolve().parent
STATIC_DIR = APP_DIR / "static"
PERSONAL_ROOT = APP_DIR.parent
if str(PERSONAL_ROOT) not in sys.path:
    sys.path.insert(0, str(PERSONAL_ROOT))

from agents.als_dialogue.agent import ALSDialogueAgent  # noqa: E402
from dialogue.knowledge_client import CentralKnowledgeClient, DEFAULT_CENTRAL_OUTPUT_DIR  # noqa: E402
from private_data.document_analyzer import PersonalDocumentAnalyzer, SUPPORTED_EXTENSIONS  # noqa: E402
from private_data.document_types import get_document_type_catalog  # noqa: E402
from private_data.drive_client import (  # noqa: E402
    DriveConfigurationError,
    DriveReadOnlyViolationError,
    GoogleDriveReadOnlyClient,
    READONLY_SCOPE,
    load_drive_config,
)

MAX_REQUEST_BYTES = 100 * 1024 * 1024  # 100 MB request cap for multi-file uploads
API_ENDPOINTS: tuple[str, ...] = (
    "/api/health",
    "/api/ask",
    "/api/analyze",
    "/api/analyze/start",
    "/api/analyze/status/<job_id>",
    "/api/export/timeline.csv",
    "/api/drive/config",
    "/api/drive/list",
)


def make_handler(
    client: CentralKnowledgeClient,
    analyzer: PersonalDocumentAnalyzer | None = None,
    drive_client: GoogleDriveReadOnlyClient | None = None,
) -> type[BaseHTTPRequestHandler]:
    """Create a request handler bound to the configured CentralKnowledgeClient, DocumentAnalyzer, and DriveClient."""
    readonly_drive = drive_client
    doc_analyzer = analyzer or PersonalDocumentAnalyzer(
        central_output_dir=client.central_output_dir,
        drive_client=readonly_drive,
    )

    def _get_drive_client() -> GoogleDriveReadOnlyClient:
        return readonly_drive or GoogleDriveReadOnlyClient(config=load_drive_config())

    analyze_jobs: dict[str, dict[str, Any]] = {}
    analyze_jobs_lock = threading.Lock()

    def _prune_old_jobs_locked() -> None:
        finished = [
            (jid, job.get("finished_at") or job.get("started_at") or 0.0)
            for jid, job in analyze_jobs.items()
            if job.get("status") != "running"
        ]
        if len(finished) > 8:
            finished.sort(key=lambda x: x[1])
            for jid, _ in finished[:-8]:
                analyze_jobs.pop(jid, None)

    def _extract_analyze_kwargs(data: dict[str, object]) -> dict[str, Any]:
        files_raw = data.get("files")
        uploaded_files = files_raw if isinstance(files_raw, list) else []
        links_raw = data.get("google_links")
        google_links = links_raw if isinstance(links_raw, list) else []
        prio_raw = data.get("document_type_priority")
        doc_type_priority = [str(x) for x in prio_raw] if isinstance(prio_raw, list) else None
        enabled_raw = data.get("enabled_document_types")
        enabled_doc_types = [str(x) for x in enabled_raw] if isinstance(enabled_raw, list) else None
        return {
            "uploaded_files": uploaded_files,
            "folder_path": str(data.get("folder_path") or "").strip() or None,
            "drive_folder": str(data.get("drive_folder") or "").strip() or None,
            "drive_access_token": str(data.get("drive_access_token") or "").strip() or None,
            "google_links": [str(x) for x in google_links],
            "pasted_notes": str(data.get("pasted_notes") or "").strip() or None,
            "save_local_report": bool(data.get("save_local_report", False)),
            "include_subfolders": bool(data.get("include_subfolders", True)),
            "force_reanalyze": bool(data.get("force_reanalyze", False)),
            "use_ai": bool(data.get("use_ai", True)),
            "gemini_api_key": str(data.get("gemini_api_key") or "").strip() or None,
            "gemini_model": str(data.get("gemini_model") or "").strip() or None,
            "document_type_priority": doc_type_priority,
            "enabled_document_types": enabled_doc_types,
        }

    class PersonalAgentHandler(BaseHTTPRequestHandler):
        def log_message(self, format: str, *args: object) -> None:  # noqa: A002
            print(f"[personal_agent] {self.address_string()} - {format % args}")

        def _normalized_path(self) -> str:
            raw_path = urllib.parse.urlsplit(getattr(self, "path", "/") or "/").path or "/"
            return raw_path.rstrip("/") or "/"

        def _is_api_path(self, path: str | None = None) -> bool:
            target = path if path is not None else self._normalized_path()
            return target == "/api" or target.startswith("/api/")

        def _send_json(self, payload: dict[str, object], status: HTTPStatus | int = HTTPStatus.OK) -> None:
            body = json.dumps(payload, ensure_ascii=False, indent=2).encode("utf-8")
            self.send_response(int(status))
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(body)

        def send_error(self, code: int, message: str | None = None, explain: str | None = None) -> None:
            """Always return JSON for /api/* routes instead of BaseHTTPRequestHandler's default HTML page."""
            path = self._normalized_path()
            if self._is_api_path(path):
                try:
                    default_msg = HTTPStatus(code).phrase
                except ValueError:
                    default_msg = "HTTP Error"
                self._send_json(
                    {
                        "error": message or default_msg,
                        "status": int(code),
                        "path": path,
                        "available_endpoints": list(API_ENDPOINTS),
                    },
                    status=code,
                )
                return
            super().send_error(code, message, explain)

        def _send_html(self, html_path: Path) -> None:
            if not html_path.is_file():
                self.send_error(HTTPStatus.NOT_FOUND, "UI file not found")
                return
            body = html_path.read_bytes()
            self.send_response(HTTPStatus.OK)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def _read_json_body(self) -> dict[str, object] | None:
            try:
                content_length = int(self.headers.get("Content-Length", "0"))
            except ValueError:
                self._send_json({"error": "Invalid Content-Length header."}, status=HTTPStatus.BAD_REQUEST)
                return None
            if content_length > MAX_REQUEST_BYTES:
                self._send_json(
                    {"error": f"Request exceeds maximum allowed size ({MAX_REQUEST_BYTES // (1024 * 1024)} MB)."},
                    status=HTTPStatus.REQUEST_ENTITY_TOO_LARGE,
                )
                return None
            try:
                raw_body = self.rfile.read(max(0, content_length))
                parsed = json.loads(raw_body.decode("utf-8") or "{}")
                if not isinstance(parsed, dict):
                    raise ValueError("JSON root must be an object.")
                return parsed
            except (ValueError, json.JSONDecodeError):
                self._send_json({"error": "Invalid JSON body."}, status=HTTPStatus.BAD_REQUEST)
                return None

        def do_GET(self) -> None:  # noqa: N802
            path = self._normalized_path()
            try:
                if path in ("/", "/index.html"):
                    self._send_html(STATIC_DIR / "index.html")
                    return
                if path == "/personal.html":
                    self._send_html(STATIC_DIR / "personal.html")
                    return
                if path.startswith("/api/central-data/"):
                    fname = path.split("/api/central-data/", 1)[1]
                    allowed = {
                        "correlation_analysis.json",
                        "practical_suggestions.json",
                        "promising_treatments.json",
                        "als_causes.json",
                    }
                    if fname not in allowed:
                        self._send_json({"error": "Not allowed"}, status=HTTPStatus.NOT_FOUND)
                        return
                    target = client.central_output_dir / fname
                    if not target.is_file():
                        self._send_json({"error": f"{fname} not found locally"}, status=HTTPStatus.NOT_FOUND)
                        return
                    self._send_json(json.loads(target.read_text(encoding="utf-8")))
                    return
                if path == "/api/export/timeline.csv":
                    csv_path = doc_analyzer.pipeline_dir / "step3_evaluation" / "als_timeline_export.csv"
                    if not csv_path.is_file():
                        self._send_json(
                            {"error": "No timeline CSV export available yet. Run an analysis first."},
                            status=HTTPStatus.NOT_FOUND,
                        )
                        return
                    body = csv_path.read_bytes()
                    self.send_response(HTTPStatus.OK)
                    self.send_header("Content-Type", "text/csv; charset=utf-8")
                    self.send_header("Content-Disposition", 'attachment; filename="als_timeline_export.csv"')
                    self.send_header("Content-Length", str(len(body)))
                    self.send_header("Cache-Control", "no-store")
                    self.end_headers()
                    self.wfile.write(body)
                    return
                if path == "/api/health":
                    self._send_json(
                        {
                            "status": "ok",
                            "api_endpoints": list(API_ENDPOINTS),
                            "supported_extensions": list(SUPPORTED_EXTENSIONS),
                            "drive_readonly_scope": READONLY_SCOPE,
                            "document_types": get_document_type_catalog(),
                            **client.get_status(),
                        }
                    )
                    return
                if path == "/api/drive/config":
                    try:
                        cfg = _get_drive_client().config
                        self._send_json(cfg.public_picker_config())
                    except DriveReadOnlyViolationError as exc:
                        self._send_json({"error": str(exc)}, status=HTTPStatus.FORBIDDEN)
                    return
                if path.startswith("/api/analyze/status/"):
                    job_id = path.split("/api/analyze/status/", 1)[1].strip()
                    with analyze_jobs_lock:
                        job = analyze_jobs.get(job_id)
                        if job is None:
                            snapshot = None
                        else:
                            elapsed = round(
                                (job.get("finished_at") or time.monotonic()) - float(job.get("started_at") or time.monotonic()),
                                1,
                            )
                            snapshot = {
                                "job_id": job["job_id"],
                                "status": job["status"],
                                "phase": job["phase"],
                                "message": job["message"],
                                "current_document": job["current_document"],
                                "completed": job["completed"],
                                "total": job["total"],
                                "percent": job["percent"],
                                "elapsed_seconds": max(0.0, elapsed),
                                "error": job["error"],
                                "status_code": job["status_code"],
                                "result": job["result"] if job["status"] == "done" else None,
                            }
                    if snapshot is None:
                        self._send_json({"error": f"Analysis job not found: {job_id}"}, status=HTTPStatus.NOT_FOUND)
                        return
                    self._send_json(snapshot)
                    return
                if self._is_api_path(path):
                    self._send_json(
                        {
                            "error": f"API endpoint not found: {path}",
                            "available_endpoints": list(API_ENDPOINTS),
                        },
                        status=HTTPStatus.NOT_FOUND,
                    )
                    return
                self.send_error(HTTPStatus.NOT_FOUND, "Endpoint not found")
            except Exception as exc:  # noqa: BLE001
                if self._is_api_path(path):
                    self._send_json({"error": f"Internal server error: {exc}"}, status=HTTPStatus.INTERNAL_SERVER_ERROR)
                else:
                    self.send_error(HTTPStatus.INTERNAL_SERVER_ERROR, str(exc))

        def do_POST(self) -> None:  # noqa: N802
            path = self._normalized_path()
            try:
                if path == "/api/ask":
                    data = self._read_json_body()
                    if data is None:
                        return
                    question = str(data.get("question") or "").strip()
                    if not question:
                        self._send_json({"error": "Please enter a non-empty question."}, status=HTTPStatus.BAD_REQUEST)
                        return
                    include_central = bool(data.get("include_central", True))
                    include_web = bool(data.get("include_web", True))
                    use_ai = bool(data.get("use_ai", True))
                    gemini_api_key = str(data.get("gemini_api_key") or "").strip() or None
                    gemini_model = str(data.get("gemini_model") or "").strip() or None
                    raw_history = data.get("conversation_history")
                    conversation_history = (
                        [h for h in raw_history if isinstance(h, dict)]
                        if isinstance(raw_history, list)
                        else None
                    )
                    local_context = data.get("local_context")
                    if local_context is not None and not isinstance(local_context, dict):
                        local_context = None
                    response = client.answer_question(
                        question=question,
                        include_central=include_central,
                        include_web=include_web,
                        local_context=local_context,
                        use_ai=use_ai,
                        gemini_api_key=gemini_api_key,
                        gemini_model=gemini_model,
                        conversation_history=conversation_history,
                    )
                    self._send_json(response.to_dict())
                    return

                if path == "/api/drive/list":
                    data = self._read_json_body()
                    if data is None:
                        return
                    drive_folder = str(data.get("drive_folder") or "").strip()
                    drive_token = str(data.get("drive_access_token") or "").strip() or None
                    include_subfolders = bool(data.get("include_subfolders", True))
                    try:
                        dc = _get_drive_client()
                        listing = dc.list_folder_detailed(
                            drive_folder,
                            access_token_override=drive_token,
                            include_subfolders=include_subfolders,
                        )
                    except DriveReadOnlyViolationError as exc:
                        self._send_json({"error": str(exc)}, status=HTTPStatus.FORBIDDEN)
                        return
                    except DriveConfigurationError as exc:
                        self._send_json({"error": str(exc)}, status=HTTPStatus.BAD_REQUEST)
                        return
                    included_count = sum(1 for e in listing.entries if e.supported)
                    skipped_count = len(listing.entries) - included_count
                    self._send_json(
                        {
                            "folder_id": listing.folder_id,
                            "scope": READONLY_SCOPE,
                            "read_only_enforced": True,
                            "include_subfolders": listing.include_subfolders,
                            "folders_scanned": listing.folders_scanned,
                            "pages_fetched": listing.pages_fetched,
                            "truncated": listing.truncated,
                            "warnings": listing.warnings,
                            "included_count": included_count,
                            "skipped_count": skipped_count,
                            "files": [e.to_dict() for e in listing.entries],
                        }
                    )
                    return

                if path == "/api/analyze/start":
                    data = self._read_json_body()
                    if data is None:
                        return
                    analyze_kwargs = _extract_analyze_kwargs(data)
                    job_id = uuid.uuid4().hex[:16]
                    now = time.monotonic()
                    with analyze_jobs_lock:
                        _prune_old_jobs_locked()
                        analyze_jobs[job_id] = {
                            "job_id": job_id,
                            "status": "running",
                            "phase": "starting",
                            "message": "Starting local document analysis...",
                            "current_document": "",
                            "completed": 0,
                            "total": 0,
                            "percent": 1,
                            "started_at": now,
                            "finished_at": None,
                            "error": None,
                            "status_code": int(HTTPStatus.OK),
                            "result": None,
                        }

                    def _on_progress(update: dict[str, Any]) -> None:
                        with analyze_jobs_lock:
                            job = analyze_jobs.get(job_id)
                            if job is None or job["status"] != "running":
                                return
                            for key in ("phase", "message", "current_document", "completed", "total", "percent"):
                                if key in update:
                                    job[key] = update[key]

                    def _run_job() -> None:
                        try:
                            report = doc_analyzer.analyze(
                                **analyze_kwargs,
                                progress_callback=_on_progress,
                            )
                            report_dict = report.to_dict()
                            with analyze_jobs_lock:
                                job = analyze_jobs.get(job_id)
                                if job is not None:
                                    job["status"] = "done"
                                    job["phase"] = "done"
                                    job["message"] = "Analysis complete."
                                    job["current_document"] = ""
                                    job["percent"] = 100
                                    job["finished_at"] = time.monotonic()
                                    job["result"] = report_dict
                        except DriveReadOnlyViolationError as exc:
                            with analyze_jobs_lock:
                                job = analyze_jobs.get(job_id)
                                if job is not None:
                                    job["status"] = "error"
                                    job["phase"] = "error"
                                    job["error"] = str(exc)
                                    job["status_code"] = int(HTTPStatus.FORBIDDEN)
                                    job["finished_at"] = time.monotonic()
                        except ValueError as exc:
                            with analyze_jobs_lock:
                                job = analyze_jobs.get(job_id)
                                if job is not None:
                                    job["status"] = "error"
                                    job["phase"] = "error"
                                    job["error"] = str(exc)
                                    job["status_code"] = int(HTTPStatus.BAD_REQUEST)
                                    job["finished_at"] = time.monotonic()
                        except Exception as exc:  # noqa: BLE001
                            with analyze_jobs_lock:
                                job = analyze_jobs.get(job_id)
                                if job is not None:
                                    job["status"] = "error"
                                    job["phase"] = "error"
                                    job["error"] = f"Analysis error: {exc}"
                                    job["status_code"] = int(HTTPStatus.INTERNAL_SERVER_ERROR)
                                    job["finished_at"] = time.monotonic()

                    worker = threading.Thread(target=_run_job, name=f"analyze-{job_id}", daemon=True)
                    worker.start()
                    self._send_json(
                        {
                            "job_id": job_id,
                            "status": "running",
                            "phase": "starting",
                            "message": "Starting local document analysis...",
                            "current_document": "",
                            "percent": 1,
                        },
                        status=HTTPStatus.ACCEPTED,
                    )
                    return

                if path == "/api/analyze":
                    data = self._read_json_body()
                    if data is None:
                        return
                    analyze_kwargs = _extract_analyze_kwargs(data)
                    try:
                        report = doc_analyzer.analyze(**analyze_kwargs)
                    except DriveReadOnlyViolationError as exc:
                        self._send_json({"error": str(exc)}, status=HTTPStatus.FORBIDDEN)
                        return
                    except ValueError as exc:
                        self._send_json({"error": str(exc)}, status=HTTPStatus.BAD_REQUEST)
                        return
                    except Exception as exc:  # noqa: BLE001
                        self._send_json({"error": f"Analysis error: {exc}"}, status=HTTPStatus.INTERNAL_SERVER_ERROR)
                        return

                    self._send_json(report.to_dict())
                    return

                self._send_json(
                    {
                        "error": f"API endpoint not found: {path}",
                        "available_endpoints": list(API_ENDPOINTS),
                    },
                    status=HTTPStatus.NOT_FOUND,
                )
            except Exception as exc:  # noqa: BLE001
                self._send_json({"error": f"Internal server error: {exc}"}, status=HTTPStatus.INTERNAL_SERVER_ERROR)

    return PersonalAgentHandler


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Start the lightweight local ALS Q&A & Document Analysis UI for the Personal pALS Environment."
    )
    parser.add_argument("--host", default="127.0.0.1", help="Host address to bind (default: 127.0.0.1).")
    parser.add_argument("--port", type=int, default=8080, help="Port number to listen on (default: 8080).")
    parser.add_argument(
        "--central-output",
        type=Path,
        default=DEFAULT_CENTRAL_OUTPUT_DIR,
        help="Path to local central/output directory for verified JSON reports.",
    )
    parser.add_argument(
        "--central-url",
        default=None,
        help="Optional future HTTP base URL for the Central Agent Network knowledge query interface.",
    )
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    dialogue_agent = ALSDialogueAgent(
        central_output_dir=args.central_output,
        central_api_url=args.central_url,
    )
    client = dialogue_agent.client
    analyzer = PersonalDocumentAnalyzer(central_output_dir=args.central_output)
    status = client.get_status()
    server = ThreadingHTTPServer((args.host, args.port), make_handler(client, analyzer))
    print("=" * 72)
    print(" Personal pALS Environment — Local ALS Q&A & Document Analysis UI")
    print(f" URL:         http://{args.host}:{args.port}")
    print(f" Mode:        {status['mode']}")
    ai_desc = (
        f"Gemini ({status['ai_model']}) via {status['ai_config_source']}"
        if status.get("ai_configured")
        else "Rule-based fallback (set GEMINI_API_KEY in .env or UI)"
    )
    print(f" AI Engine:   {ai_desc}")
    print(f" Drive Scope: {READONLY_SCOPE} (strict read-only enforced)")
    print(" Press Ctrl+C to stop.")
    print("=" * 72)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nShutting down Personal pALS Environment server.")
    finally:
        server.server_close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
