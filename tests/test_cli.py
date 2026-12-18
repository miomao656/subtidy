import contextlib, io, json, pathlib, tempfile, unittest

from subtidy import cli

FX = pathlib.Path(__file__).parent / "fixtures"


def run(*argv):
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        try:
            code = cli.main(list(argv))
        except SystemExit as exc:
            code = exc.code
    return code, out.getvalue(), err.getvalue()


class CliTests(unittest.TestCase):
    def test_audit_json_and_exit(self):
        code, out, _ = run("audit", str(FX), "--json")
        self.assertEqual(code, 1)                 # fixtures have issues
        self.assertIn("files_with_issues", json.loads(out))

    def test_audit_clean_dir_exits_zero(self):
        with tempfile.TemporaryDirectory() as d:
            p = pathlib.Path(d) / "ok.srt"
            p.write_text("".join("%d\n00:00:%02d,000 --> 00:00:%02d,000\nOvo je linija %d.\n\n"
                                 % (i, i % 60, (i + 1) % 60, i) for i in range(1, 30)))
            code, out, _ = run("audit", d)
            self.assertEqual(code, 0)
            self.assertIn("files: 1", out)
            code, out2, _ = run("audit", d, "--json")
            self.assertEqual(json.loads(out2)["files_with_issues"], 0)

    def test_audit_writes_report(self):
        with tempfile.TemporaryDirectory() as d:
            rep = pathlib.Path(d) / "r.json"
            code, _, _ = run("audit", str(FX), "--out", str(rep), "--json")
            self.assertTrue(rep.exists())
            self.assertIn("reports", json.loads(rep.read_text()))

    def test_normalize_dry_run_does_not_write(self):
        with tempfile.TemporaryDirectory() as d:
            p = pathlib.Path(d) / "a.srt"
            p.write_bytes((FX / "markup.srt").read_bytes())
            before = p.read_bytes()
            code, out, _ = run("normalize", d, "--dry-run")
            self.assertEqual(code, 0)
            self.assertTrue(json.loads(out)["dry_run"])
            self.assertEqual(p.read_bytes(), before)

    def test_verify_good_pair(self):
        with tempfile.TemporaryDirectory() as d:
            src = pathlib.Path(d) / "s.en.srt"; tgt = pathlib.Path(d) / "s.hr.srt"
            src.write_text("1\n00:00:01,000 --> 00:00:02,000\nHello there.\n")
            tgt.write_text("1\n00:00:01,000 --> 00:00:02,000\nZdravo.\n")
            code, out, _ = run("verify", str(src), str(tgt))
            self.assertEqual(code, 0, out)

    def test_verify_detects_untranslated_target(self):
        with tempfile.TemporaryDirectory() as d:
            src = pathlib.Path(d) / "s.en.srt"; tgt = pathlib.Path(d) / "s.hr.srt"
            src.write_text("1\n00:00:01,000 --> 00:00:02,000\nHello there.\n")
            tgt.write_text("1\n00:00:01,000 --> 00:00:02,000\nHello there.\n")
            code, out, _ = run("verify", str(src), str(tgt), "--json")
            self.assertEqual(code, 3)
            self.assertTrue(any("looks like" in p for p in json.loads(out)["content"]))

    def test_verify_missing_target(self):
        with tempfile.TemporaryDirectory() as d:
            code, _, _ = run("verify", str(FX / "markup.srt"), str(pathlib.Path(d) / "nope.hr.srt"))
            self.assertEqual(code, 4)

    def test_verify_json_strict(self):
        with tempfile.TemporaryDirectory() as d:
            src = pathlib.Path(d) / "s.en.srt"; tgt = pathlib.Path(d) / "s.hr.srt"
            src.write_text("1\n00:00:01,000 --> 00:00:02,000\nOne.\n\n2\n00:00:03,000 --> 00:00:04,000\nTwo.\n")
            tgt.write_text("1\n00:00:01,000 --> 00:00:02,000\nJedan.\n")
            code, out, _ = run("verify", str(src), str(tgt), "--json", "--strict")
            self.assertEqual(code, 3)
            self.assertFalse(json.loads(out)["ok"])

    def test_version_flag(self):
        code, _, _ = run("--version")
        self.assertEqual(code, 0)

    def test_no_command_exits(self):
        code, _, _ = run()
        self.assertEqual(code, 2)

    def test_audit_jobs_and_fail_on_threshold(self):
        code, out, _ = run("audit", str(FX), "--jobs", "4", "--json")
        self.assertEqual(code, 1)
        self.assertGreater(json.loads(out)["files_with_issues"], 0)
        code, _, _ = run("audit", str(FX), "--fail-on", "999")
        self.assertEqual(code, 0)          # threshold not exceeded

    def test_normalize_jobs(self):
        with tempfile.TemporaryDirectory() as d:
            (pathlib.Path(d) / "a.srt").write_bytes((FX / "markup.srt").read_bytes())
            code, out, _ = run("normalize", d, "--jobs", "4", "--dry-run")
            self.assertEqual(code, 0)
            self.assertEqual(json.loads(out)["changed"], 1)

    def test_purge_backups_with_lock_releases_lock(self):
        with tempfile.TemporaryDirectory() as d:
            orig = pathlib.Path(d) / "a.srt.orig"
            orig.write_text("backup")
            lock = pathlib.Path(d) / "run.lock"
            code, out, _ = run("normalize", d, "--purge-backups", "--lock", str(lock))
            self.assertEqual(code, 0)
            self.assertEqual(json.loads(out)["purged"], 1)
            self.assertFalse(lock.exists())

    def test_nonexistent_input_paths_are_errors(self):
        for args in (("audit", "/definitely/missing"), ("normalize", "/definitely/missing"),
                     ("split", "/definitely/missing")):
            code, out, _ = run(*args)
            self.assertEqual(code, 1, args)
            self.assertEqual(json.loads(out)["error"], "path does not exist")

    def test_serve_delegates(self):
        from subtidy import service
        called = {}
        saved = service.serve
        service.serve = lambda roots, host, port: called.update(roots=roots, host=host, port=port)
        try:
            code, _, _ = run("serve", "--root", "a", "--port", "9000")
            self.assertEqual(code, 0)
            self.assertEqual(called["port"], 9000)
        finally:
            service.serve = saved
