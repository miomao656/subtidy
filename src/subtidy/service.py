"""HTTP service: audit / normalize / verify over HTTP, stdlib only."""
from __future__ import annotations
import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from . import __version__, audit, doctor, normalize, split, verify

ROOTS: list[Path] = []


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
            targets = [r for r in ROOTS] or self._paths_from(query)
            if not targets:
                return self._send(400, {"error": "no roots configured"})
            rep = audit.audit_paths(targets)
            return self._send(200, {k: v for k, v in rep.items() if k != "reports"})
        return self._send(404, {"error": "unknown path"})

    def do_POST(self):
        try:
            length = int(self.headers.get("Content-Length") or 0)
            body = json.loads(self.rfile.read(length) or b"{}")
        except Exception as exc:
            return self._send(400, {"error": "bad json: %s" % exc})
        if self.path == "/normalize":
            paths = body.get("paths") or [str(r) for r in ROOTS]
            res = normalize.normalize_paths(paths, dry_run=bool(body.get("dry_run", True)))
            return self._send(200, res)
        if self.path == "/verify":
            src, tgt = body.get("src"), body.get("target")
            if not src or not tgt:
                return self._send(400, {"error": "src and target required"})
            return self._send(200, verify.verify(Path(src), Path(tgt), strict=bool(body.get("strict")),
                                                 src_lang=body.get("src_lang", "auto"),
                                                 tgt_lang=body.get("tgt_lang", "auto")))
        if self.path == "/split":
            paths = body.get("paths") or [str(r) for r in ROOTS]
            res = split.split_paths(paths, max_cues=int(body.get("max_cues", 2500)),
                                    dry_run=bool(body.get("dry_run", True)))
            return self._send(200, {k: v for k, v in res.items() if k != "results"})
        return self._send(404, {"error": "unknown path"})

    def _paths_from(self, query: str):
        for part in query.split("&"):
            k, _, v = part.partition("=")
            if k == "root" and v:
                return [v]
        return []


def serve(roots, host: str = "127.0.0.1", port: int = 8765):
    global ROOTS
    ROOTS = [Path(r) for r in roots]
    httpd = ThreadingHTTPServer((host, port), Handler)
    print("subtidy service on http://%s:%d  roots=%s" % (host, port, [str(r) for r in ROOTS]))
    httpd.serve_forever()
