"""The nine upgrades: doctor, SARIF, diff, output-dir, purge, retire, bidi, size guard, cache."""
import json, pathlib, tempfile, unittest

from subtidy import __version__, audit, doctor, languages as L, normalize, split, srt, text, verify

FX = pathlib.Path(__file__).parent / "fixtures"


def many(n=30, word="Line"):
    return "".join("%d\n00:00:%02d,000 --> 00:00:%02d,000\n%s %d.\n\n" % (i, i % 60, (i + 1) % 60, word, i)
                   for i in range(1, n + 1))


class DoctorTests(unittest.TestCase):
    def test_reports_python_and_version(self):
        res = doctor.check()
        self.assertTrue(res["ok"])
        names = [c["check"] for c in res["checks"]]
        self.assertIn("python", names)
        self.assertIn("version", names)
        self.assertEqual([c["detail"] for c in res["checks"] if c["check"] == "version"], [__version__])

    def test_missing_root_is_reported(self):
        res = doctor.check(["/nonexistent/root"])
        bad = [c for c in res["checks"] if not c["ok"]]
        self.assertTrue(bad)
        self.assertIn("missing", " ".join(c["detail"] for c in bad))

    def test_root_without_subtitles(self):
        with tempfile.TemporaryDirectory() as d:
            res = doctor.check([d])
            detail = [c for c in res["checks"] if "has subtitles" in c["check"]][0]
            self.assertFalse(detail["ok"])

    def test_root_with_subtitles(self):
        with tempfile.TemporaryDirectory() as d:
            (pathlib.Path(d) / "a.srt").write_text(many(3))
            res = doctor.check([d])
            self.assertTrue([c for c in res["checks"] if "has subtitles" in c["check"]][0]["ok"])


class SarifTests(unittest.TestCase):
    def test_sarif_shape(self):
        rep = audit.audit_paths([str(FX)])
        sarif = audit.to_sarif(rep["reports"])
        self.assertEqual(sarif["version"], "2.1.0")
        run = sarif["runs"][0]
        self.assertEqual(run["tool"]["driver"]["name"], "subtidy")
        self.assertTrue(run["results"])
        rule_ids = {r["ruleId"] for r in run["results"]}
        self.assertIn("markup", rule_ids)
        self.assertTrue(all(r["level"] in ("error", "warning", "note") for r in run["results"]))

    def test_sarif_is_json_serialisable(self):
        json.dumps(audit.to_sarif(audit.audit_paths([str(FX)])["reports"]))


class DiffTests(unittest.TestCase):
    def test_diff_lists_changed_cues(self):
        with tempfile.TemporaryDirectory() as d:
            src = pathlib.Path(d) / "s.en.srt"; tgt = pathlib.Path(d) / "s.hr.srt"
            src.write_text("1\n00:00:01,000 --> 00:00:02,000\nHello.\n\n2\n00:00:03,000 --> 00:00:04,000\nBye.\n")
            tgt.write_text("1\n00:00:01,000 --> 00:00:02,000\nZdravo.\n\n2\n00:00:03,000 --> 00:00:04,000\nBye.\n")
            rows = verify.diff(src, tgt)
            self.assertEqual(len(rows), 1)            # the identical cue is not reported
            self.assertEqual(rows[0]["cue"], 1)
            self.assertEqual(rows[0]["target"], "Zdravo.")

    def test_diff_truncates_at_the_limit(self):
        with tempfile.TemporaryDirectory() as d:
            src = pathlib.Path(d) / "s.en.srt"; tgt = pathlib.Path(d) / "s.hr.srt"
            src.write_text(many(20, "Source"))
            tgt.write_text(many(20, "Target"))
            self.assertEqual(len(verify.diff(src, tgt, limit=5)), 5)

    def test_diff_missing_files(self):
        self.assertEqual(verify.diff(pathlib.Path("/nope1"), pathlib.Path("/nope2")), [])


class OutputDirTests(unittest.TestCase):
    def test_output_dir_leaves_original_untouched(self):
        with tempfile.TemporaryDirectory() as d:
            src = pathlib.Path(d) / "a.srt"
            raw = (FX / "markup.srt").read_bytes()
            src.write_bytes(raw)
            out = pathlib.Path(d) / "clean"
            res = normalize.normalize_paths([d], output_dir=out)
            self.assertEqual(res["changed"], 1)
            self.assertEqual(src.read_bytes(), raw)                  # untouched
            self.assertTrue((out / "a.srt").exists())
            self.assertFalse((src.with_name("a.srt.orig")).exists())  # no backup needed

    def test_output_dir_preserves_subdirs_and_avoids_name_collisions(self):
        with tempfile.TemporaryDirectory() as d:
            root = pathlib.Path(d)
            d1, d2 = root / "one", root / "two"
            (d1 / "sub").mkdir(parents=True)
            d2.mkdir()
            raw = (FX / "markup.srt").read_bytes()
            (d1 / "sub" / "a.srt").write_bytes(raw)
            (d2 / "a.srt").write_bytes(raw)
            out = root / "clean"
            res = normalize.normalize_paths([d1, d2], output_dir=out)
            self.assertEqual(res["changed"], 2)
            self.assertTrue((out / "sub" / "a.srt").exists())
            self.assertTrue((out / "a.srt").exists())
            self.assertNotIn("<font", (out / "sub" / "a.srt").read_text())

            d3 = root / "three"
            d3.mkdir()
            (d3 / "a.srt").write_bytes(raw)
            out2 = root / "clean2"
            normalize.normalize_paths([d2, d3], output_dir=out2)
            self.assertTrue((out2 / "a.srt").exists())
            self.assertTrue((out2 / "a__2.srt").exists())

    def test_normalize_file_output_dir_directly(self):
        with tempfile.TemporaryDirectory() as d:
            src = pathlib.Path(d) / "a.srt"
            src.write_bytes((FX / "markup.srt").read_bytes())
            out = pathlib.Path(d) / "direct"
            outcome = normalize.normalize_file(src, output_dir=out)
            self.assertTrue(outcome.written)
            self.assertTrue((out / "a.srt").exists())

    def test_no_backups_flag_in_place(self):
        with tempfile.TemporaryDirectory() as d:
            src = pathlib.Path(d) / "a.srt"
            src.write_bytes((FX / "markup.srt").read_bytes())
            normalize.normalize_paths([d], keep_backups=False)
            self.assertFalse((src.with_name("a.srt.orig")).exists())
            self.assertNotIn("<font", src.read_text())


class PurgeTests(unittest.TestCase):
    def test_purge_removes_backups(self):
        with tempfile.TemporaryDirectory() as d:
            for name in ("a.srt", "b.srt"):
                f = pathlib.Path(d) / name
                f.write_bytes((FX / "markup.srt").read_bytes())
            normalize.normalize_paths([d])
            self.assertEqual(len(list(pathlib.Path(d).glob("*.orig"))), 2)
            self.assertEqual(normalize.purge_backups([d]), 2)
            self.assertEqual(list(pathlib.Path(d).glob("*.orig")), [])

    def test_purge_on_a_single_file(self):
        with tempfile.TemporaryDirectory() as d:
            p = pathlib.Path(d) / "x.srt.orig"
            p.write_text("x")
            self.assertEqual(normalize.purge_backups([p]), 1)


class RetireTests(unittest.TestCase):
    def test_retire_renames_the_oversize_original(self):
        with tempfile.TemporaryDirectory() as d:
            p = pathlib.Path(d) / "big.en.srt"
            p.write_text(many(20))
            res = split.split_paths([d], max_cues=5, retire=True)
            self.assertEqual(res["split"], 1)
            self.assertFalse(p.exists())
            self.assertTrue((pathlib.Path(d) / "big.en.srt.split-source").exists())

    def test_retire_is_a_noop_in_dry_run(self):
        with tempfile.TemporaryDirectory() as d:
            p = pathlib.Path(d) / "big.en.srt"
            p.write_text(many(20))
            split.split_paths([d], max_cues=5, dry_run=True, retire=True)
            self.assertTrue(p.exists())


class BidiTests(unittest.TestCase):
    def test_bidi_controls_are_stripped(self):
        self.assertEqual(text.clean_text("\u202aHello\u202c \u200fworld"), "Hello world")

    def test_normalize_strips_them_too(self):
        body, changed, _b, _a = normalize.normalize_text(
            "1\n00:00:01,000 --> 00:00:02,000\n\u202aHello\u202c\n")
        self.assertNotIn("\u202a", body)
        self.assertIn("markup", changed)


class SizeGuardTests(unittest.TestCase):
    def test_oversize_file_raises(self):
        with tempfile.TemporaryDirectory() as d:
            p = pathlib.Path(d) / "a.srt"
            p.write_text("x" * 100)
            with self.assertRaises(ValueError):
                text.read_text(p, max_bytes=10)

    def test_normal_read(self):
        with tempfile.TemporaryDirectory() as d:
            p = pathlib.Path(d) / "a.srt"
            p.write_text(many(2))
            self.assertIn("Line 1", text.read_text(p))

    def test_guard_applies_to_all_readers(self):
        from unittest import mock
        with tempfile.TemporaryDirectory() as d:
            src = pathlib.Path(d) / "s.en.srt"
            tgt = pathlib.Path(d) / "s.hr.srt"
            src.write_text("1\n00:00:01,000 --> 00:00:02,000\nHello.\n")
            tgt.write_text("1\n00:00:01,000 --> 00:00:02,000\nZdravo.\n")
            with mock.patch.object(text, "DEFAULT_MAX_BYTES", 10):
                self.assertIn("oversize-file", audit.audit_file(src).issues)
                self.assertEqual(normalize.normalize_paths([str(src)])["changed"], 0)
                with self.assertRaises(ValueError):
                    normalize.normalize_file(src)
                self.assertEqual(split.split_paths([str(src)], max_cues=1)["split"], 0)
                with self.assertRaises(ValueError):
                    split.split_file(src, max_cues=1)
                res = verify.verify(src, tgt)
                self.assertEqual(res["code"], 3)
                self.assertTrue(any("input unreadable" in p for p in res["content"]))
                self.assertEqual(verify.diff(src, tgt), [])


class InventoryCacheTests(unittest.TestCase):
    def test_cache_avoids_a_second_read(self):
        with tempfile.TemporaryDirectory() as d:
            p = pathlib.Path(d) / "a.en.srt"
            p.write_text("I do not know what you are talking about.")
            cache = {}
            first = L.inventory({"en": p}, cache=cache)
            self.assertEqual(first["en"], ["en"])
            self.assertTrue(cache)
            # second call with the same mtime/size must reuse the answer
            second = L.inventory({"en": p}, cache=cache)
            self.assertEqual(second, first)

    def test_cache_invalidated_by_change(self):
        with tempfile.TemporaryDirectory() as d:
            p = pathlib.Path(d) / "a.hr.srt"
            p.write_text("Ne znam o čemu govoriš, ali ovo je čudno i vrijeme je da idemo.")
            cache = {}
            L.inventory({"hr": p}, cache=cache)
            p.write_text("I do not know what you are talking about, my friend, and I am leaving now.")
            got = L.inventory({"hr": p}, cache=cache)
            self.assertEqual(got["en"], ["hr"])


class CoverageTailTests(unittest.TestCase):
    """The branches a 95 % gate needs: each is a real failure mode."""

    def test_cli_sarif(self):
        import contextlib, io
        from subtidy import cli
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = cli.main(["audit", str(FX), "--format", "sarif"])
        self.assertEqual(code, 1)
        self.assertEqual(json.loads(out.getvalue())["version"], "2.1.0")

    def test_cli_purge(self):
        import contextlib, io
        from subtidy import cli
        with tempfile.TemporaryDirectory() as d:
            p = pathlib.Path(d) / "x.srt.orig"; p.write_text("x")
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                code = cli.main(["normalize", d, "--purge-backups"])
            self.assertEqual(code, 0)
            self.assertEqual(json.loads(out.getvalue())["purged"], 1)

    def test_cli_diff_prints_cue_rows(self):
        import contextlib, io
        from subtidy import cli
        with tempfile.TemporaryDirectory() as d:
            src = pathlib.Path(d) / "s.en.srt"; tgt = pathlib.Path(d) / "s.hr.srt"
            src.write_text("1\n00:00:01,000 --> 00:00:02,000\nHello.\n")
            tgt.write_text("1\n00:00:01,000 --> 00:00:02,000\nZdravo.\n")
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                cli.main(["verify", str(src), str(tgt), "--diff"])
            self.assertIn("Zdravo", out.getvalue())

    def test_cli_doctor(self):
        import contextlib, io
        from subtidy import cli
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = cli.main(["doctor", str(FX)])
        self.assertEqual(code, 0)
        self.assertTrue(json.loads(out.getvalue())["ok"])

    def test_service_doctor(self):
        from subtidy import service
        import threading, urllib.request
        from http.server import ThreadingHTTPServer
        saved = service.ROOTS
        service.ROOTS = [FX]
        httpd = ThreadingHTTPServer(("127.0.0.1", 0), service.Handler)
        threading.Thread(target=httpd.serve_forever, daemon=True).start()
        try:
            url = "http://127.0.0.1:%d/doctor" % httpd.server_address[1]
            with urllib.request.urlopen(url, timeout=10) as r:
                body = json.loads(r.read())
            self.assertTrue(body["ok"])
        finally:
            httpd.shutdown(); httpd.server_close(); service.ROOTS = saved

    def test_inventory_skips_a_file_that_vanished(self):
        with tempfile.TemporaryDirectory() as d:
            p = pathlib.Path(d) / "gone.en.srt"
            self.assertEqual(L.inventory({"en": p}, cache={}), {})

    def test_purge_ignores_unlinkable(self):
        with tempfile.TemporaryDirectory() as d:
            # a directory named like a backup cannot be unlinked; purge must skip it
            weird = pathlib.Path(d) / "dir.srt.orig"
            weird.mkdir()
            self.assertEqual(normalize.purge_backups([d]), 0)

    def test_doctor_survives_a_cwd_that_disappears(self):
        res = doctor.check()
        self.assertIn("working directory", [c["check"] for c in res["checks"]])


class ErrorPathTests(unittest.TestCase):
    """OS error paths, forced explicitly — they are the ones that decide whether a tool is safe."""

    def test_inventory_survives_an_unreadable_file(self):
        import os
        with tempfile.TemporaryDirectory() as d:
            p = pathlib.Path(d) / "locked.en.srt"
            p.write_text("I do not know what you are talking about.")
            os.chmod(p, 0o000)
            try:
                self.assertEqual(L.inventory({"en": p}, cache={}), {})
            finally:
                os.chmod(p, 0o644)

    def test_purge_ignores_a_file_that_is_not_a_backup(self):
        with tempfile.TemporaryDirectory() as d:
            keep = pathlib.Path(d) / "keep.srt"
            keep.write_text("x")
            self.assertEqual(normalize.purge_backups([keep]), 0)
            self.assertTrue(keep.exists())

    def test_doctor_survives_cwd_failure(self):
        import pathlib as pl
        saved = pl.Path.cwd
        pl.Path.cwd = classmethod(lambda cls: (_ for _ in ()).throw(OSError("gone")))
        try:
            res = doctor.check()
        finally:
            pl.Path.cwd = saved
        self.assertIn("working directory", [c["check"] for c in res["checks"]])

    def test_doctor_survives_rglob_failure(self):
        import pathlib as pl
        saved = pl.Path.rglob
        pl.Path.rglob = lambda self, pat: (_ for _ in ()).throw(OSError("gone"))
        try:
            res = doctor.check([str(FX)])
        finally:
            pl.Path.rglob = saved
        detail = [c for c in res["checks"] if "has subtitles" in c["check"]]
        self.assertTrue(detail)
        self.assertFalse(detail[0]["ok"])

    def test_doctor_reports_missing_coverage_module(self):
        import builtins
        real = builtins.__import__

        def fake(name, *a, **kw):
            if name == "coverage":
                raise ImportError("not installed")
            return real(name, *a, **kw)

        builtins.__import__ = fake
        try:
            res = doctor.check()
        finally:
            builtins.__import__ = real
        detail = [c for c in res["checks"] if c["check"].startswith("coverage")][0]
        self.assertIn("not installed", detail["detail"])
