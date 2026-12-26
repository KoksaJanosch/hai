"""The panel inside Home Assistant. Reads the last export, never writes to Home Assistant.

It is reachable only through the Supervisor, which lets in administrators only,
and stops by itself when nobody uses it.
"""

from __future__ import annotations

import json
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from importlib.resources import files as resources
from typing import Any, Callable
from urllib.parse import parse_qs, urlsplit

from . import __version__
from .compare import MAX_TEXT, Current, parse_proposals
from .errors import HaiError
from .export import Result
from .publish import ARCHIVE_NAME, ENTRIES, build_archive

PORT = 8099
SUPERVISOR = "172.30.32.2"
IDLE_SECONDS = 30 * 60
MAX_BODY = 4 * MAX_TEXT
STATIC = {"": ("index.html", "text/html"), "app.js": ("app.js", "text/javascript"),
          "app.css": ("app.css", "text/css")}
HEADERS = {
    "Cache-Control": "no-store",
    "Content-Security-Policy": "default-src 'none'; script-src 'self'; style-src 'self'; "
                               "connect-src 'self'; base-uri 'none'; form-action 'none'; "
                               "frame-ancestors 'self'",
    "Referrer-Policy": "no-referrer", "X-Content-Type-Options": "nosniff",
}


class Panel:
    """State shared by requests: the last successful export and the last error."""

    def __init__(self, export: Callable[[], Result]) -> None:
        self._export = export
        self._lock = threading.Lock()
        self._current: Current | None = None
        self.result: Result | None = None
        self.error: str | None = None
        self.last_used = time.monotonic()

    def run(self) -> None:
        with self._lock:
            try:
                result = self._export()
                self._current, self.result, self.error = None, result, None
            except HaiError as err:
                self.error = str(err)
            except Exception:  # noqa: BLE001 - the original text could contain user data
                self.error = "internal_error"

    def files(self) -> dict[str, str]:
        if self.result is None:
            raise HaiError("no_export")
        return self.result.files

    def status(self) -> dict[str, Any]:
        result = self.result
        status: dict[str, Any] = {"version": __version__, "error": self.error, "export": None}
        if result is not None:
            report = json.loads(result.files["export-report.json"])
            status["export"] = {
                "at": json.loads(result.files["system.json"])["exported_at"],
                "counts": result.counts, "warnings": result.warnings,
                "dashboards": report["sections"]["dashboards"] != "disabled",
                "files": {n: len(result.files[n]) // 3 for n in ENTRIES if n in result.files},
            }
        return status

    def compare(self, body: Any) -> dict[str, Any]:
        text = body.get("text") if isinstance(body, dict) else None
        against = body.get("against") if isinstance(body, dict) else None
        if not isinstance(text, str) or not isinstance(against, (dict, type(None))):
            raise HaiError("request_invalid")
        proposals = parse_proposals(text)
        with self._lock:
            if self._current is None:
                self._current = Current(self.files(), self.result.rules if self.result else {})
            current = self._current
        chosen = against or {}
        return {"options": current.options(), "changes": [
            current.compare(p, chosen.get(str(i)) if isinstance(chosen.get(str(i)), str) else None)
            for i, p in enumerate(proposals)]}


def make_handler(panel: Panel, allowed: str) -> type[BaseHTTPRequestHandler]:
    class Handler(BaseHTTPRequestHandler):
        server_version, sys_version = "hai", ""
        timeout = 30

        def log_message(self, *args: Any) -> None:
            """Requests are not logged."""

        def _send(self, code: int, body: bytes, kind: str, **extra: str) -> None:
            self.send_response(code)
            for name, value in {**HEADERS, **extra}.items():
                self.send_header(name.replace("_", "-"), value)
            self.send_header("Content-Type", kind + ("; charset=utf-8" if kind != "application/zip" else ""))
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def _json(self, code: int, value: Any) -> None:
            self._send(code, json.dumps(value, ensure_ascii=False).encode(), "application/json")

        def _handle(self, action: Callable[[str, dict[str, list[str]]], None]) -> None:
            if self.client_address[0] != allowed:
                return self._json(403, {"error": "forbidden"})
            panel.last_used = time.monotonic()
            url = urlsplit(self.path)
            try:
                action(url.path.strip("/"), parse_qs(url.query))
            except HaiError as err:
                self._json(400, {"error": err.code, "source": err.source})
            except (BrokenPipeError, ConnectionError, TimeoutError):
                pass
            except Exception:  # noqa: BLE001 - the original text could contain user data
                self._json(500, {"error": "internal_error"})

        def do_GET(self) -> None:
            self._handle(self._get)

        def do_POST(self) -> None:
            self._handle(self._post)

        def _get(self, path: str, query: dict[str, list[str]]) -> None:
            if path in STATIC:
                name, kind = STATIC[path]
                return self._send(200, (resources("hai") / "static" / name).read_bytes(), kind)
            if path == "api/status":
                return self._json(200, panel.status())
            if path == "api/file":
                name = query.get("name", [""])[0]
                if name in ENTRIES and name in panel.files():
                    return self._send(200, panel.files()[name].encode(), "text/plain")
            if path == "api/archive":
                return self._send(200, build_archive(panel.files()), "application/zip",
                                  Content_Disposition=f'attachment; filename="{ARCHIVE_NAME}"')
            return self._json(404, {"error": "not_found"})

        def _post(self, path: str, query: dict[str, list[str]]) -> None:
            # A foreign page cannot send this header without permission.
            if self.headers.get("X-HAI") != "1":
                return self._json(403, {"error": "forbidden"})
            length = self.headers.get("Content-Length", "")
            if not length.isdigit() or int(length) > MAX_BODY:
                self.close_connection = True
                return self._json(413, {"error": "proposal_too_large"})
            body = self.rfile.read(int(length))
            if path == "api/export":
                panel.run()
                return self._json(200, panel.status())
            if path == "api/compare":
                try:
                    data = json.loads(body)
                except (ValueError, RecursionError):
                    raise HaiError("request_invalid") from None
                return self._json(200, panel.compare(data))
            return self._json(404, {"error": "not_found"})

    return Handler


def serve(
    panel: Panel, stop: threading.Event, *, host: str = "0.0.0.0", port: int = PORT,
    allowed: str = SUPERVISOR, idle: float = IDLE_SECONDS,
    ready: Callable[[int], None] = lambda port: None,
) -> None:
    """Serve until stopped or idle."""
    server = ThreadingHTTPServer((host, port), make_handler(panel, allowed))
    server.daemon_threads = True
    thread = threading.Thread(target=server.serve_forever, kwargs={"poll_interval": 0.2}, daemon=True)
    thread.start()
    ready(server.server_address[1])
    try:
        while not stop.wait(min(5.0, idle / 4)):
            if time.monotonic() - panel.last_used > idle:
                break
    finally:
        server.shutdown()
        server.server_close()
