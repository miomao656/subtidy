import io, json, os, pathlib, tempfile, unittest

from subtidy import audit, normalize, srt, verify
from subtidy.text import clean_text, is_drawing, decode

FX = pathlib.Path(__file__).parent / "fixtures"


class TextTests(unittest.TestCase):
    def test_markup_and_overrides_removed(self):
        self.assertEqual(clean_text('<font face="x" size="30">Hello</font>'), "Hello")
        self.assertEqual(clean_text("{\\i1}Hi{\\i0}"), "Hi")

    def test_entities(self):
        self.assertEqual(clean_text("Tom &amp; Jerry"), "Tom & Jerry")

    def test_drawing_detected_but_captions_kept(self):
        self.assertTrue(is_drawing("m 385.98 0 l 4.55 64.75 0 69.17 3.34 192 5.8 196.73"))
        # the review that produced this test: a loose test ate real captions
        self.assertFalse(is_drawing("CQ493."))
        self.assertFalse(is_drawing("Road Closed"))

    def test_decode_crlf_and_bom(self):
        self.assertEqual(decode(b"\xef\xbb\xbfhi"), "hi")
        self.assertIn("\n", decode(b"a\r\nb"))


class ParseTests(unittest.TestCase):
    def test_roundtrip_timings(self):
        cues = srt.parse("1\n00:00:01,500 --> 00:00:02,250\nHi\n")
        self.assertAlmostEqual(cues[0].start, 1.5)
        self.assertAlmostEqual(cues[0].end, 2.25)
        self.assertIn("00:00:01,500 --> 00:00:02,250", srt.dump(cues))

    def test_wrap_never_truncates(self):
        long = " ".join(["word"] * 60)
        wrapped = srt.wrap_text(long, width=84)
        self.assertEqual(wrapped.replace("\n", " "), long)
        self.assertIn("\n", wrapped)


class NormalizeTests(unittest.TestCase):
    def _norm(self, text):
        body, changed, before, after = normalize.normalize_text(text)
        return body, changed, before, after

    def test_markup_and_crlf_fixed(self):
        body, changed, _, _ = self._norm(decode((FX / "markup.srt").read_bytes()))
        self.assertIn("markup", changed)
        self.assertNotIn("<font", body)
        self.assertNotIn("{\\", body)
        self.assertEqual(body.count("-->"), 2)

    def test_drawing_dropped_caption_kept(self):
        body, changed, before, after = self._norm((FX / "drawing.srt").read_text())
        self.assertIn("drawing-junk", changed)
        self.assertIn("CQ493.", body)          # not a path -> kept
        self.assertIn("2018.", body)           # no letters -> kept verbatim
        self.assertEqual((before, after), (3, 2))

    def test_zero_duration_and_overlap_fixed(self):
        body, changed, _, _ = self._norm((FX / "timing.srt").read_text())
        self.assertIn("zero-duration", changed)
        self.assertIn("overlap", changed)
        cues = srt.parse(body)
        for c in cues:
            self.assertGreater(c.end, c.start)
        for a, b in zip(cues, cues[1:]):
            self.assertGreaterEqual(b.start, a.end - 0.005)

    def test_duplicate_run_merged_into_one_span(self):
        text = "1\n00:00:01,000 --> 00:00:02,000\n.\n\n2\n00:00:02,000 --> 00:00:03,000\n.\n\n3\n00:00:03,000 --> 00:00:04,000\n.\n"
        body, changed, before, after = self._norm(text)
        self.assertIn("duplicate-lines", changed)
        self.assertEqual((before, after), (3, 1))
        self.assertAlmostEqual(srt.parse(body)[0].end, 4.0)

    def test_long_line_wrapped_not_cut(self):
        long = " ".join(["word"] * 80)
        text = "1\n00:00:01,000 --> 00:00:05,000\n%s\n" % long
        body, _, _, _ = self._norm(text)
        self.assertIn("word", body)
        self.assertEqual(body.count("word"), 80)      # nothing discarded

    def test_idempotent_and_atomic(self):
        with tempfile.TemporaryDirectory() as d:
            p = pathlib.Path(d) / "a.srt"
            p.write_bytes((FX / "markup.srt").read_bytes())
            first = normalize.normalize_file(p)
            self.assertTrue(first.written)
            self.assertTrue(p.with_name("a.srt.orig").exists())
            self.assertFalse(p.with_name("a.srt.subtidy-tmp").exists())
            second = normalize.normalize_file(p)
            self.assertFalse(second.written)          # idempotent
            self.assertEqual(second.changed, [])


class AuditTests(unittest.TestCase):
    def test_issues_classified(self):
        rep = audit.audit_file(FX / "markup.srt")
        self.assertIn("markup", rep.issues)
        rep2 = audit.audit_file(FX / "drawing.srt")
        self.assertIn("drawing-junk", rep2.issues)


class VerifyTests(unittest.TestCase):
    def test_untranslated_lines_detected(self):
        """The 1072-file incident: English text written into a .hr.srt."""
        with tempfile.TemporaryDirectory() as d:
            src = pathlib.Path(d) / "s.en.srt"
            tgt = pathlib.Path(d) / "s.hr.srt"
            block = "".join("%d\n00:00:%02d,000 --> 00:00:%02d,000\nYou have the key and the door is open.\n\n"
                            % (i, i, i + 1) for i in range(1, 12))
            src.write_text(block); tgt.write_text(block)
            res = verify.verify(src, tgt)
            self.assertFalse(res["ok"])
            self.assertTrue(any("look like" in p or "still" in p for p in res["content"]), res)

    def test_legacy_regrouped_pair_passes_lenient_fails_strict(self):
        with tempfile.TemporaryDirectory() as d:
            src = pathlib.Path(d) / "s.en.srt"
            tgt = pathlib.Path(d) / "s.hr.srt"
            src.write_text("1\n00:00:01,000 --> 00:00:02,000\nHello there.\n\n2\n00:00:03,000 --> 00:00:04,000\nGood day.\n")
            tgt.write_text("1\n00:00:01,000 --> 00:00:02,000\nZdravo.\n")
            self.assertTrue(verify.verify(src, tgt)["ok"])                 # lenient: fine
            self.assertFalse(verify.verify(src, tgt, strict=True)["ok"])   # strict: count differs

    def test_marker_is_structural(self):
        with tempfile.TemporaryDirectory() as d:
            src = pathlib.Path(d) / "s.en.srt"; tgt = pathlib.Path(d) / "s.hr.srt"
            src.write_text("1\n00:00:01,000 --> 00:00:02,000\nHello.\n")
            tgt.write_text("1\n00:00:01,000 --> 00:00:02,000\nZdravo.\n")
            tgt.with_name("s.hr.srt.incomplete").write_text("{}")
            res = verify.verify(src, tgt)
            self.assertEqual(res["code"], 4)


if __name__ == "__main__":
    unittest.main()


class UndersizedTests(unittest.TestCase):
    def test_stub_file_is_flagged(self):
        from subtidy import audit
        stub = "1\n00:00:01,000 --> 00:00:02,000\nHi.\n"
        self.assertIn("undersized", audit.audit_text(stub, "x").issues)

    def test_normal_file_is_not_flagged(self):
        from subtidy import audit
        block = "".join("%d\n00:00:%02d,000 --> 00:00:%02d,000\nLine.\n\n" % (i, i % 60, (i + 1) % 60)
                        for i in range(1, 30))
        self.assertNotIn("undersized", audit.audit_text(block, "x").issues)
