"""Regressions from the 1.1.1 review: timestamps, wrapping, results, lock staleness, service limits."""
import json
import pathlib
import tempfile
import time
import unittest
from unittest import mock

from subtidy import run, srt, service, verify
from subtidy import normalize, split

CUE = "%d\n00:00:%02d,000 --> 00:00:%02d,000\n%s\n\n"


def write_lib(root: pathlib.Path, n: int = 30, width: int = 0) -> pathlib.Path:
    text = "".join(CUE % (i, i % 60, (i + 1) % 60,
                          ("word " * ((width // 5) + 1)) if width else "Ovo je linija %d." % i)
                   for i in range(1, n + 1))
    path = root / "x.srt"
    path.write_text(text)
    return path


class StampTests(unittest.TestCase):
    def test_rounding_never_emits_sixty_seconds(self):
        self.assertEqual(srt.stamp(59.9996), "00:01:00,000")
        self.assertEqual(srt.stamp(3599.9999), "01:00:00,000")
        self.assertEqual(srt.stamp(-3), "00:00:00,000")
        self.assertEqual(srt.stamp(0.0004), "00:00:00,000")
        self.assertEqual(srt.stamp(12.3456), "00:00:12,346")


class NormalizeWrapTests(unittest.TestCase):
    def test_long_line_is_wrapped_not_just_reported(self):
        body, changed, before, after = normalize.normalize_text(
            CUE % (1, 1, 2, "word " * 80))
        self.assertIn("long-line", changed)
        lines = [l for l in body.splitlines() if l and "-->" not in l and not l.isdigit()]
        self.assertEqual(len(lines), 2)                      # balanced two-line repair
        self.assertLessEqual(max(len(l) for l in lines), 250)
        self.assertEqual(sum(l.count("word") for l in lines), 80)   # nothing lost

    def test_normalize_paths_returns_per_file_results(self):
        with tempfile.TemporaryDirectory() as d:
            root = pathlib.Path(d)
            write_lib(root, width=400)
            res = normalize.normalize_paths([str(root)])
            self.assertEqual(res["changed"], 1)
            self.assertIn("long-line", res["results"][0]["changed"])
            self.assertTrue(res["results"][0]["written"])
            res2 = normalize.normalize_paths([str(root)])
            self.assertEqual(res2["changed"], 0)           # idempotent

    def test_dry_run_does_not_consume_the_journal(self):
        with tempfile.TemporaryDirectory() as d:
            root = pathlib.Path(d)
            write_lib(root, width=400)
            journal = root / "j.jsonl"
            dry = normalize.normalize_paths([str(root)], dry_run=True, journal=journal)
            self.assertEqual(dry["changed"], 1)
            self.assertFalse(journal.exists())
            real = normalize.normalize_paths([str(root)], journal=journal)
            self.assertEqual(real["changed"], 1)


class SplitResultTests(unittest.TestCase):
    def test_cli_split_reports_part_paths(self):
        import contextlib, io
        from subtidy import cli

        with tempfile.TemporaryDirectory() as d:
            root = pathlib.Path(d)
            write_lib(root, n=40)
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                code = cli.main(["split", str(root), "--max-cues", "10"])
            self.assertEqual(code, 0)
            res = json.loads(out.getvalue())
            self.assertEqual(res["split"], 1)
            self.assertEqual(len(res["results"][0]["parts"]), 4)
            self.assertTrue(pathlib.Path(res["results"][0]["parts"][0]).name.endswith("part1.srt"))


class ServiceLimitTests(unittest.TestCase):
    def _serve(self, roots):
        from http.server import ThreadingHTTPServer
        import threading

        with mock.patch.object(service, "ROOTS", [pathlib.Path(r) for r in roots]):
            httpd = ThreadingHTTPServer(("127.0.0.1", 0), service.Handler)
            threading.Thread(target=httpd.serve_forever, daemon=True).start()
            return httpd, httpd.server_address[1]

    def test_oversized_body_is_413(self):
        import socket

        with tempfile.TemporaryDirectory() as d:
            httpd, port = self._serve([d])
            try:
                # declare an oversized body and read the refusal without sending it: deterministic
                req = ("POST /normalize HTTP/1.1\r\nHost: 127.0.0.1\r\n"
                       "Content-Type: application/json\r\nContent-Length: %d\r\n"
                       "Connection: close\r\n\r\n" % (service.MAX_BODY + 10))
                with socket.create_connection(("127.0.0.1", port), timeout=5) as sock:
                    sock.sendall(req.encode())
                    data = sock.recv(4096)
                self.assertIn(b"413", data.split(b"\r\n")[0])
            finally:
                httpd.shutdown()

    def test_audit_root_query_overrides_configured_roots(self):
        import urllib.request

        with tempfile.TemporaryDirectory() as a, tempfile.TemporaryDirectory() as b:
            write_lib(pathlib.Path(a))
            httpd, port = self._serve([b])
            try:
                with urllib.request.urlopen("http://127.0.0.1:%d/audit?root=%s" % (port, a), timeout=5) as r:
                    res = json.loads(r.read())
                self.assertEqual(res["files"], 1)
            finally:
                httpd.shutdown()

    def test_split_response_includes_parts(self):
        import urllib.request

        with tempfile.TemporaryDirectory() as d:
            write_lib(pathlib.Path(d), n=30)
            httpd, port = self._serve([d])
            try:
                req = urllib.request.Request(
                    "http://127.0.0.1:%d/split" % port,
                    data=json.dumps({"paths": [d], "max_cues": 10}).encode(),
                    headers={"Content-Type": "application/json"})
                with urllib.request.urlopen(req, timeout=5) as r:
                    res = json.loads(r.read())
                self.assertEqual(res["split"], 1)
                self.assertTrue(res["results"][0]["parts"])
            finally:
                httpd.shutdown()


class VerifySourceTests(unittest.TestCase):
    def test_missing_source_is_structural(self):
        with tempfile.TemporaryDirectory() as d:
            target = pathlib.Path(d) / "x.hr.srt"
            target.write_text(CUE % (1, 1, 2, "hrvatski tekst"))
            res = verify.verify(pathlib.Path(d) / "missing.en.srt", target)
            self.assertEqual(res["code"], 4)
            self.assertIn("source missing", res["structural"])


class LockStaleTests(unittest.TestCase):
    def test_release_without_ownership_leaves_foreign_lock(self):
        with tempfile.TemporaryDirectory() as d:
            path = pathlib.Path(d) / "x.lock"
            path.write_text(str(__import__("os").getpid()))
            run.Lock(path).release()
            self.assertTrue(path.exists())

    def test_dead_pid_lock_is_reclaimed(self):
        with tempfile.TemporaryDirectory() as d:
            path = pathlib.Path(d) / "x.lock"
            path.write_text("999999")                     # pid that does not exist
            lock = run.Lock(path)
            self.assertTrue(lock.acquire())
            lock.release()

    def test_live_and_garbage_locks_are_kept(self):
        with tempfile.TemporaryDirectory() as d:
            path = pathlib.Path(d) / "x.lock"
            path.write_text(str(__import__("os").getpid()))
            self.assertFalse(run.Lock(path).acquire())
            path.write_text("not-a-pid")
            self.assertFalse(run.Lock(path).acquire())

    def test_zero_pid_and_disappearing_lock_are_handled(self):
        with tempfile.TemporaryDirectory() as d:
            path = pathlib.Path(d) / "x.lock"
            path.write_text("0")
            self.assertFalse(run.Lock(path).acquire())
            lock = run.Lock(path)
            with mock.patch.object(pathlib.Path, "unlink", side_effect=FileNotFoundError):
                lock._break_stale()          # the race where another run removed it first

    def test_permission_error_means_held(self):
        with tempfile.TemporaryDirectory() as d:
            path = pathlib.Path(d) / "x.lock"
            path.write_text(str(__import__("os").getpid()))
            with mock.patch.object(run.os, "kill", side_effect=PermissionError):
                self.assertFalse(run.Lock(path).acquire())


class LongLineConsistencyTests(unittest.TestCase):
    def test_wrap_of_blank_text_is_empty(self):
        self.assertEqual(srt.wrap_text(""), "")
        self.assertEqual(srt.wrap_text("   "), "")

    def test_wrap_balances_two_lines_within_the_limit(self):
        text = "riječ " * 60                       # 359 characters
        wrapped = srt.wrap_text(text.strip())
        self.assertIn("\n", wrapped)
        self.assertEqual(wrapped.replace("\n", " "), text.strip())
        self.assertLessEqual(max(len(l) for l in wrapped.split("\n")), 250)

    def test_very_long_text_keeps_wrapping_without_loss(self):
        text = " ".join(["word"] * 300)            # ~1500 characters
        wrapped = srt.wrap_text(text)
        self.assertEqual(wrapped.replace("\n", " "), text)
        self.assertTrue(all(len(line) <= 84 for line in wrapped.split("\n")))

    def test_normalize_then_audit_agrees_long_line_is_fixed(self):
        from subtidy import audit
        body, changed, _, _ = normalize.normalize_text(CUE % (1, 1, 2, "riječ " * 60))
        self.assertIn("long-line", changed)
        rep = audit.audit_text(body)
        self.assertNotIn("long-line", rep.issues)


class LongLineEdgeTests(unittest.TestCase):
    def test_audit_flags_a_rendered_line_over_the_limit(self):
        from subtidy import audit
        text = CUE % (1, 1, 2, "x" * 260)          # one unbreakable line
        self.assertIn("long-line", audit.audit_text(text).issues)

    def test_unbreakable_long_word_is_left_alone_and_idempotent(self):
        text = CUE % (1, 1, 2, "x" * 260)          # wrap cannot improve it
        body, changed, _, _ = normalize.normalize_text(text)
        self.assertNotIn("long-line", changed)     # no claim of a repair that cannot happen
        body2, changed2, _, _ = normalize.normalize_text(body)
        self.assertEqual(body, body2)
        self.assertNotIn("long-line", changed2)
