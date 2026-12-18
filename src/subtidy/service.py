"""HTTP service: audit / normalize / verify over HTTP, stdlib only."""
from __future__ import annotations
import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs

from . import __version__, audit, doctor, normalize, split, verify

ROOTS: list[Path] = []
MAX_BODY = 1_000_000


class Handler(BaseHTTPRequestHandler):
    server_version = "subtidy/" + __version__

    def log_message(self, fmt, *args):
        pass

    def _send(self, code: int, payload: dict):
        body = json.dumps(payload).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        path, _, query = self.path.partition("?")
        if path == "/health":
            return self._send(200, {"ok": True, "version": __version__, "roots": [str(r) for r in ROOTS]})
        if path == "/doctor":
            return self._send(200, doctor.check([str(r) for r in ROOTS]))
        if path == "/audit":
            targets = self._paths_from(query) or [r for r in ROOTS]
            if not targets:
                return self._send(400, {"error": "no roots configured"})
            rep = audit.audit_paths(targets)
            return self._send(200, {k: v for k, v in rep.items() if k != "reports"})
        return self._send(404, {"error": "unknown path"})

    def do_POST(self):
        try:
            length = int(self.headers.get("Content-Length") or 0)
            if length < 0:
                return self._send(400, {"error": "invalid Content-Length"})
            if length > MAX_BODY:
                return self._send(413, {"error": "request body over %d bytes" % MAX_BODY})
            body = json.loads(self.rfile.read(length) or b"{}")
        except Exception as exc:
            return self._send(400, {"error": "bad json: %s" % exc})
        if not isinstance(body, dict):
            return self._send(400, {"error": "body must be a JSON object"})
        def _paths(default):
            paths = body.get("paths")
            if paths is None:
                return default
            if not isinstance(paths, list) or not all(isinstance(p, str) and p for p in paths):
                raise ValueError("paths must be a list of paths")
            return paths
        def _bool(name, default):
            value = body.get(name, default)
            if not isinstance(value, bool):
                raise ValueError("%s must be a boolean" % name)
            return value
        if self.path == "/normalize":
            try:
                paths = _paths([str(r) for r in ROOTS])
                dry_run = _bool("dry_run", True)
            except ValueError as exc:
                return self._send(400, {"error": str(exc)})
            res = normalize.normalize_paths(paths, dry_run=dry_run)
            return self._send(200, res)
        if self.path == "/verify":
            src, tgt = body.get("src"), body.get("target")
            if not isinstance(src, str) or not src or not isinstance(tgt, str) or not tgt:
                return self._send(400, {"error": "src and target required"})
            try:
                strict = _bool("strict", False)
            except ValueError as exc:
                return self._send(400, {"error": str(exc)})
            return self._send(200, verify.verify(Path(src), Path(tgt), strict=strict,
                                                 src_lang=body.get("src_lang", "auto"),
                                                 tgt_lang=body.get("tgt_lang", "auto")))
        if self.path == "/split":
            try:
                paths = _paths([str(r) for r in ROOTS])
                dry_run = _bool("dry_run", True)
            except ValueError as exc:
                return self._send(400, {"error": str(exc)})
            max_cues = body.get("max_cues", 2500)
            if isinstance(max_cues, bool) or not isinstance(max_cues, int) or max_cues < 1:
                return self._send(400, {"error": "max_cues must be a positive integer"})
            res = split.split_paths(paths, max_cues=max_cues, dry_run=dry_run)
            return self._send(200, res)
        return self._send(404, {"error": "unknown path"})

    def _paths_from(self, query: str):
        for value in parse_qs(query).get("root", []):
            return [value]
        return []


def serve(roots, host: str = "127.0.0.1", port: int = 8765):
    global ROOTS
    ROOTS = [Path(r) for r in roots]
    httpd = ThreadingHTTPServer((host, port), Handler)
    print("subtidy service on http://%s:%d  roots=%s" % (host, port, [str(r) for r in ROOTS]))
    httpd.serve_forever()
