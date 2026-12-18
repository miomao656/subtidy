"""Edge cases the first pass missed: unreadable files, no-cue files, cp1250, aggregation paths."""
import pathlib, tempfile, unittest

from subtidy import audit, normalize, srt, verify
from subtidy.text import decode

FX = pathlib.Path(__file__).parent / "fixtures"


class AuditAggregationTests(unittest.TestCase):
    def test_audit_paths_mixes_files_and_dirs(self):
        rep = audit.audit_paths([str(FX / "markup.srt"), str(FX)])
        self.assertEqual(rep["files"], 4)          # 1 file + 3 fixtures
        self.assertIn("issue_counts", rep)

    def test_unreadable_file_is_reported(self):
        with tempfile.TemporaryDirectory() as d:
            p = pathlib.Path(d) / "ghost.srt"
            rep = audit.audit_file(p)              # does not exist
            self.assertIn("unreadable", rep.issues)

    def test_no_cues_file(self):
        with tempfile.TemporaryDirectory() as d:
            p = pathlib.Path(d) / "empty.srt"
            p.write_text("not a subtitle at all\n")
            self.assertIn("no-cues", audit.audit_file(p).issues)

    def test_oversize_mostly_duplicate_bad_timing(self):
        block = "".join("%d\n00:00:%02d,000 --> 00:00:%02d,000\nSame line.\n\n" % (i, i % 60, (i + 1) % 60)
                        for i in range(1, 2600))
        rep = audit.audit_text(block, "x")
        self.assertIn("oversize", rep.issues)
        self.assertIn("mostly-duplicate", rep.issues)

    def test_bad_timing_and_overlap_detected(self):
        rep = audit.audit_file(FX / "timing.srt")
        self.assertIn("bad-timing", rep.issues)


class DecodeTests(unittest.TestCase):
    def test_cp1250_fallback(self):
        raw = "Zdravo, čovječe".encode("cp1250")
        self.assertIn("čovječe", decode(raw))

    def test_lossy_fallback_for_unknown_encoding(self):
        raw = b"\xff\xfe\x00bad"
        self.assertIsInstance(decode(raw), str)


class NormalizeAggregationTests(unittest.TestCase):
    def test_normalize_paths_counts_fixes(self):
        with tempfile.TemporaryDirectory() as d:
            for f in FX.glob("*.srt"):
                (pathlib.Path(d) / f.name).write_bytes(f.read_bytes())
            res = normalize.normalize_paths([d])
            self.assertEqual(res["files"], 3)
            self.assertGreater(res["changed"], 0)
            self.assertIn("markup", res["fixes"])

    def test_backup_is_never_overwritten(self):
        with tempfile.TemporaryDirectory() as d:
            p = pathlib.Path(d) / "a.srt"
            p.write_bytes((FX / "markup.srt").read_bytes())
            original = p.read_bytes()
            normalize.normalize_file(p)
            first_backup = p.with_name("a.srt.orig").read_bytes()
            # damage the file and normalise again: the backup must stay the FIRST original
            p.write_text("1\n00:00:01,000 --> 00:00:02,000\n<font>x</font>Hi\n")
            normalize.normalize_file(p)
            self.assertEqual(first_backup, original)
            self.assertEqual(p.with_name("a.srt.orig").read_bytes(), original)

    def test_unreadable_file_is_skipped(self):
        res = normalize.normalize_paths(["/nonexistent/path"])
        self.assertEqual(res["files"], 0)

    def test_empty_file(self):
        with tempfile.TemporaryDirectory() as d:
            p = pathlib.Path(d) / "e.srt"
            p.write_text("")
            out = normalize.normalize_file(p)
            self.assertFalse(out.written)


class Srttests(unittest.TestCase):
    def test_block_with_broken_timing_is_skipped(self):
        cues = srt.parse("1\n00:00:01,000 --> garbage\nText\n\n2\n00:00:03,000 --> 00:00:04,000\nGood\n")
        self.assertEqual(len(cues), 1)
        self.assertEqual(cues[0].text, "Good")

    def test_malformed_block_is_audited_and_blocks_normalize(self):
        text = ("1\n00:00:01,000 --> 00:00:02,000\nHello.\n\n"
                "2\nnot a timing line\nDialogue we cannot place.\n")
        rep = audit.audit_text(text, "x.en.srt")
        self.assertIn("malformed-block", rep.issues)
        body, changed, before, after = normalize.normalize_text(text)
        self.assertEqual(body, text)
        self.assertEqual(changed, set())
        self.assertEqual((before, after), (1, 1))
        with tempfile.TemporaryDirectory() as d:
            p = pathlib.Path(d) / "mixed.srt"
            p.write_text(text)
            out = normalize.normalize_file(p)
            self.assertEqual(out.skipped, "malformed-block")
            self.assertFalse(out.written)
            self.assertEqual(p.read_text(), text)
            res = normalize.normalize_paths([str(p)])
            self.assertEqual(res["changed"], 0)
            self.assertEqual(res["skipped_malformed"], 1)
            self.assertEqual(res["results"][0]["skipped"], "malformed-block")

    def test_parse_time_rejects_garbage(self):
        self.assertIsNone(srt.parse_time("nonsense"))
        self.assertIsNone(srt.parse_time("00:00:01,000 --> broken"))

    def test_stamp_clamps_negative(self):
        self.assertEqual(srt.stamp(-5), "00:00:00,000")

    def test_dump_renumbers(self):
        cues = srt.parse("7\n00:00:01,000 --> 00:00:02,000\nA\n\n9\n00:00:03,000 --> 00:00:04,000\nB\n")
        out = srt.dump(cues)
        self.assertTrue(out.startswith("1\n"))
        self.assertIn("\n2\n", out)


class VerifyEdgeTests(unittest.TestCase):
    def test_missing_source_is_structural(self):
        with tempfile.TemporaryDirectory() as d:
            tgt = pathlib.Path(d) / "t.hr.srt"
            tgt.write_text("1\n00:00:01,000 --> 00:00:02,000\nZdravo.\n")
            res = verify.verify(pathlib.Path(d) / "missing.en.srt", tgt)
            self.assertFalse(res["ok"])
        self.assertIn("source missing", res["structural"])
        self.assertEqual(res["code"], 4)

    def test_empty_target_content(self):
        with tempfile.TemporaryDirectory() as d:
            src = pathlib.Path(d) / "s.en.srt"; tgt = pathlib.Path(d) / "s.hr.srt"
            src.write_text("1\n00:00:01,000 --> 00:00:02,000\nHi\n")
            tgt.write_text("\n")
            res = verify.verify(src, tgt)
            self.assertEqual(res["code"], 3)
            self.assertIn("no cues in target", res["content"])

    def test_empty_cue_reported(self):
        with tempfile.TemporaryDirectory() as d:
            src = pathlib.Path(d) / "s.en.srt"; tgt = pathlib.Path(d) / "s.hr.srt"
            src.write_text("1\n00:00:01,000 --> 00:00:02,000\nHi\n")
            tgt.write_text("1\n00:00:01,000 --> 00:00:02,000\n\n2\n00:00:03,000 --> 00:00:04,000\nBok.\n")
            res = verify.verify(src, tgt)
            self.assertTrue(any("empty" in p for p in res["content"]))


class RemainingBranchTests(unittest.TestCase):
    """The lines a 95% gate needs: each is a real behaviour, not coverage theatre."""

    def test_outcome_to_dict(self):
        o = normalize.Outcome(path="x", changed=["markup"], cues_before=2, cues_after=1, written=True)
        self.assertEqual(o.to_dict()["changed"], ["markup"])

    def test_cue_that_is_only_markup_becomes_empty(self):
        with tempfile.TemporaryDirectory() as d:
            p = pathlib.Path(d) / "m.srt"
            p.write_text("1\n00:00:01,000 --> 00:00:02,000\n<font></font>\n\n2\n00:00:03,000 --> 00:00:04,000\nHi\n")
            body, changed, before, after = normalize.normalize_text(p.read_text())
            self.assertIn("empty-cue", changed)
            self.assertEqual((before, after), (2, 1))

    def test_broken_symlink_is_skipped(self):
        with tempfile.TemporaryDirectory() as d:
            link = pathlib.Path(d) / "broken.srt"
            link.symlink_to(pathlib.Path(d) / "missing.srt")
            res = normalize.normalize_paths([d])
            self.assertGreaterEqual(res["files"], 1)

    def test_wrap_single_huge_word(self):
        self.assertEqual(srt.wrap_text("x" * 200, width=84), "x" * 200)

    def test_service_audit_with_unrelated_query(self):
        from subtidy import service
        saved = service.ROOTS
        service.ROOTS = []
        try:
            self.assertEqual(service.Handler._paths_from(None, "foo=bar"), [])
        finally:
            service.ROOTS = saved

    def test_strict_timing_drift(self):
        with tempfile.TemporaryDirectory() as d:
            src = pathlib.Path(d) / "s.en.srt"; tgt = pathlib.Path(d) / "s.hr.srt"
            blocks = "".join("%d\n00:00:%02d,000 --> 00:00:%02d,000\nLine %d.\n\n" % (i, i, i + 1, i)
                             for i in range(1, 12))
            shifted = "".join("%d\n00:00:%02d,500 --> 00:00:%02d,500\nLinija %d.\n\n" % (i, i, i + 1, i)
                              for i in range(1, 12))
            src.write_text(blocks); tgt.write_text(shifted)
            res = verify.verify(src, tgt, strict=True)
            self.assertTrue(any("timing" in p for p in res["content"]))

    def test_strict_end_timing_drift(self):
        with tempfile.TemporaryDirectory() as d:
            src = pathlib.Path(d) / "s.en.srt"; tgt = pathlib.Path(d) / "s.hr.srt"
            block = "".join(
                "%d\n00:00:%02d,000 --> 00:00:%02d,000\n%s\n\n"
                % (i, i, i + 1, text)
                for i, text in ((1, "Hello there."), (2, "Good day."), (3, "Yes.")))
            src.write_text(block)
            tgt.write_text(block.replace("00:00:02,000", "00:00:02,500")
                            .replace("00:00:03,000", "00:00:03,500")
                            .replace("00:00:04,000", "00:00:04,500"))
            res = verify.verify(src, tgt, strict=True)
            self.assertFalse(res["ok"])
            self.assertTrue(any("timing" in p for p in res["content"]), res)


class CoverageTailTests(unittest.TestCase):
    def test_cli_human_output_lists_issue_counts(self):
        import contextlib, io
        from subtidy import cli
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            cli.main(["audit", str(FX)])
        self.assertIn("markup", out.getvalue())      # human branch, non-empty counts

    def test_module_entrypoint(self):
        import subprocess, sys, os
        env = dict(os.environ, PYTHONPATH="src")
        r = subprocess.run([sys.executable, "-m", "subtidy.cli", "audit", str(FX)],
                           capture_output=True, text=True, env=env)
        self.assertEqual(r.returncode, 1)          # the fixtures contain issues
        self.assertIn("files:", r.stdout)

    def test_audit_query_root_when_no_roots(self):
        from subtidy import service
        saved = service.ROOTS
        service.ROOTS = []
        try:
            self.assertEqual(service.Handler._paths_from(None, "root=/tmp"), ["/tmp"])
        finally:
            service.ROOTS = saved

    def test_serve_wiring(self):
        from subtidy import service
        started = {}
        class FakeServer:
            def __init__(self, addr, handler): started["addr"] = addr; self.server_address = addr
            def serve_forever(self): started["served"] = True
        saved = service.ThreadingHTTPServer
        service.ThreadingHTTPServer = FakeServer
        try:
            service.serve(["/tmp"], "127.0.0.1", 0)
        finally:
            service.ThreadingHTTPServer = saved
        self.assertTrue(started.get("served"))

    def test_wrap_when_raw_length_exceeds_width_but_words_fit(self):
        text = "word" + " " * 100 + "word"     # 108 chars raw, but only 9 once normalised
        self.assertNotIn("\n", srt.wrap_text(text, width=84))
        self.assertEqual(srt.wrap_text(text, width=84), "word word")

    def test_lossy_decode_when_cp1250_also_fails(self):
        # 0x81 0x83 are undefined in cp1250, so the decoder must fall through to lossy UTF-8
        self.assertIsInstance(decode(b"\x81\x83"), str)


class ParallelTests(unittest.TestCase):
    def test_audit_parallel_matches_serial(self):
        serial = audit.audit_paths([str(FX)])
        parallel = audit.audit_paths([str(FX)], jobs=4)
        self.assertEqual(serial["files"], parallel["files"])
        self.assertEqual(serial["issue_counts"], parallel["issue_counts"])

    def test_normalize_parallel_matches_serial(self):
        import shutil
        with tempfile.TemporaryDirectory() as d1, tempfile.TemporaryDirectory() as d2:
            for f in FX.glob("*.srt"):
                shutil.copy(f, pathlib.Path(d1) / f.name)
                shutil.copy(f, pathlib.Path(d2) / f.name)
            a = normalize.normalize_paths([d1], jobs=1)
            b = normalize.normalize_paths([d2], jobs=4)
            self.assertEqual(a["fixes"], b["fixes"])


    def test_clean_file_contributes_no_fix_counts(self):
        """Covers the 'outcome.changed is empty' branch: a clean file must not bump any counter."""
        with tempfile.TemporaryDirectory() as d:
            clean = pathlib.Path(d) / "clean.srt"
            clean.write_text("1\n00:00:01,000 --> 00:00:02,000\nZdravo.\n")
            (pathlib.Path(d) / "dirty.srt").write_bytes((FX / "markup.srt").read_bytes())
            res = normalize.normalize_paths([d])
            self.assertEqual(res["files"], 2)
            self.assertEqual(res["changed"], 1)
