#!/usr/bin/env python3
"""Lightweight local HTTP server for the Personal pALS Environment ALS Q&A web UI."""

from __future__ import annotations

import argparse
import json
import sys
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

APP_DIR = Path(__file__).resolve().parent
STATIC_DIR = APP_DIR / "static"
PERSONAL_ROOT = APP_DIR.parent
if str(PERSONAL_ROOT) not in sys.path:
    sys.path.insert(0, str(PERSONAL_ROOT))

from app.knowledge_client import CentralKnowledgeClient, DEFAULT_CENTRAL_OUTPUT_DIR  # noqa: E402


def make_handler(client: CentralKnowledgeClient) -> type[BaseHTTPRequestHandler]:
    """Create a request handler bound to the configured CentralKnowledgeClient."""

    class PersonalAgentHandler(BaseHTTPRequestHandler):
        def log_message(self, format: str, *args: object) -> None:  # noqa: A002
            print(f"[personal_agent] {self.address_string()} - {format % args}")

        def _send_json(self, payload: dict[str, object], status: HTTPStatus = HTTPStatus.OK) -> None:
            body = json.dumps(payload, ensure_ascii=False, indent=2).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(body)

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

        def do_GET(self) -> None:  # noqa: N802
            if self.path in ("/", "/index.html"):
                self._send_html(STATIC_DIR / "index.html")
                return
            if self.path == "/api/health":
                self._send_json({"status": "ok", **client.get_status()})
                return
            self.send_error(HTTPStatus.NOT_FOUND, "Endpoint not found")

        def do_POST(self) -> None:  # noqa: N802
            if self.path != "/api/ask":
                self.send_error(HTTPStatus.NOT_FOUND, "Endpoint not found")
                return

            try:
                content_length = int(self.headers.get("Content-Length", "0"))
                raw_body = self.rfile.read(max(0, content_length))
                data = json.loads(raw_body.decode("utf-8") or "{}")
            except (ValueError, json.JSONDecodeError):
                self._send_json({"error": "Invalid JSON body."}, status=HTTPStatus.BAD_REQUEST)
                return

            question = str(data.get("question") or "").strip()
            if not question:
                self._send_json({"error": "Please enter a non-empty question."}, status=HTTPStatus.BAD_REQUEST)
                return

            include_central = bool(data.get("include_central", True))
            response = client.answer_question(question=question, include_central=include_central)
            self._send_json(response.to_dict())

    return PersonalAgentHandler


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Start the lightweight local ALS Q&A web interface for the Personal pALS Environment."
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
        help="Optional future HTTP base URL for the Central Agent Network UC6 interface.",
    )
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    client = CentralKnowledgeClient(
        central_output_dir=args.central_output,
        central_api_url=args.central_url,
    )
    status = client.get_status()
    server = ThreadingHTTPServer((args.host, args.port), make_handler(client))
    print("=" * 68)
    print(" Personal pALS Environment — Local ALS Q&A Web UI")
    print(f" URL:   http://{args.host}:{args.port}")
    print(f" Mode:  {status['mode']}")
    print(" Press Ctrl+C to stop.")
    print("=" * 68)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nShutting down Personal pALS Environment server.")
    finally:
        server.server_close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
