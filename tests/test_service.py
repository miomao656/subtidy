import json, pathlib, threading, unittest, urllib.request
from http.server import ThreadingHTTPServer

from subtidy import service

FX = pathlib.Path(__file__).parent / "fixtures"


def _call(url, payload=None):
    req = urllib.request.Request(url, method="POST" if payload is not None else "GET",
                                 data=json.dumps(payload).encode() if payload is not None else None,
                                 headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=10) as r:
            return r.status, json.loads(r.read())
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read() or b"{}")


class ServiceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        service.ROOTS = [FX]
        cls.httpd = ThreadingHTTPServer(("127.0.0.1", 0), service.Handler)
        cls.base = "http://127.0.0.1:%d" % cls.httpd.server_address[1]
        cls.thread = threading.Thread(target=cls.httpd.serve_forever, daemon=True)
        cls.thread.start()

    @classmethod
    def tearDownClass(cls):
        cls.httpd.shutdown()
        cls.httpd.server_close()

    def test_health(self):
        code, body = _call(self.base + "/health")
        self.assertEqual(code, 200)
        self.assertTrue(body["ok"])

    def test_audit_default_roots(self):
        code, body = _call(self.base + "/audit")
        self.assertEqual(code, 200)
        self.assertGreater(body["files_with_issues"], 0)

    def test_audit_query_root(self):
        code, body = _call(self.base + "/audit?root=" + str(FX))
        self.assertEqual(code, 200)
        self.assertEqual(body["files"], 3)

    def test_audit_no_roots_configured(self):
        saved = service.ROOTS
        service.ROOTS = []
        try:
            code, body = _call(self.base + "/audit")
            self.assertEqual(code, 400)
        finally:
            service.ROOTS = saved

    def test_normalize_defaults_to_dry_run(self):
        code, body = _call(self.base + "/normalize", {})
        self.assertEqual(code, 200)
        self.assertTrue(body["dry_run"])

    def test_verify_endpoint(self):
        import tempfile
        with tempfile.TemporaryDirectory() as d:
            src = pathlib.Path(d) / "s.en.srt"; tgt = pathlib.Path(d) / "s.hr.srt"
            src.write_text("1\n00:00:01,000 --> 00:00:02,000\nHello there.\n")
            tgt.write_text("1\n00:00:01,000 --> 00:00:02,000\nZdravo.\n")
            code, body = _call(self.base + "/verify", {"src": str(src), "target": str(tgt)})
            self.assertEqual(code, 200)
            self.assertTrue(body["ok"], body)

    def test_split_endpoint(self):
        code, body = _call(self.base + "/split", {"max_cues": 1, "dry_run": True})
        self.assertEqual(code, 200)
        self.assertIn("split", body)

    def test_verify_requires_fields(self):
        code, _ = _call(self.base + "/verify", {"src": "x"})
        self.assertEqual(code, 400)

    def test_bad_json(self):
        req = urllib.request.Request(self.base + "/normalize", data=b"{not json",
                                     method="POST", headers={"Content-Type": "application/json"})
        try:
            urllib.request.urlopen(req, timeout=10)
        except urllib.error.HTTPError as e:
            self.assertEqual(e.code, 400)

    def test_unknown_paths(self):
        code, _ = _call(self.base + "/nope")
        self.assertEqual(code, 404)
        code, _ = _call(self.base + "/nope", {})
        self.assertEqual(code, 404)
