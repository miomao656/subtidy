"""Format edge cases: encodings, lenient timings, WebVTT in disguise, dual-language cues."""
import unittest

from subtidy import audit, normalize, srt, text, verify

SRT = "1\n00:00:01,500 --> 00:00:02,750\nHello there my friend, how are you today\n"


class EncodingTests(unittest.TestCase):
    def test_utf16_le_with_bom(self):
        raw = b"\xff\xfe" + SRT.encode("utf-16-le")
        self.assertIn("Hello there", text.decode(raw))

    def test_utf16_be_with_bom(self):
        raw = b"\xfe\xff" + SRT.encode("utf-16-be")
        self.assertIn("Hello there", text.decode(raw))

    def test_utf16_le_without_bom(self):
        self.assertIn("Hello there", text.decode(SRT.encode("utf-16-le")))

    def test_utf16_be_without_bom(self):
        self.assertIn("Hello there", text.decode(SRT.encode("utf-16-be")))

    def test_utf32(self):
        raw = b"\xff\xfe\x00\x00" + SRT.encode("utf-32-le")
        self.assertIn("Hello there", text.decode(raw))

    def test_utf32_be_with_bom(self):
        raw = b"\x00\x00\xfe\xff" + SRT.encode("utf-32-be")
        self.assertIn("Hello there", text.decode(raw))

    def test_cp1252_western(self):
        raw = "Zdravo, ça va très bien".encode("cp1252")
        self.assertIn("ça", text.decode(raw))


class LenientTimingTests(unittest.TestCase):
    def test_missing_milliseconds(self):
        cues = srt.parse("1\n00:00:01 --> 00:00:02\nHello\n")
        self.assertEqual(len(cues), 1)
        self.assertAlmostEqual(cues[0].start, 1.0)
        self.assertAlmostEqual(cues[0].end, 2.0)

    def test_dot_separator(self):
        self.assertEqual(len(srt.parse("1\n00:00:01.500 --> 00:00:02.750\nHi\n")), 1)

    def test_short_fraction(self):
        cues = srt.parse("1\n00:00:01,5 --> 00:00:02,75\nHi\n")
        self.assertAlmostEqual(cues[0].start, 1.5)

    def test_four_digit_fraction_is_scaled(self):
        cues = srt.parse("1\n00:00:01,1234 --> 00:00:02,0500\nHi\n")
        self.assertAlmostEqual(cues[0].start, 1.1234)
        self.assertAlmostEqual(cues[0].end, 2.05)

    def test_hours_over_99(self):
        cues = srt.parse("1\n100:00:01,500 --> 100:00:02,750\nHi\n")
        self.assertAlmostEqual(cues[0].start, 360001.5)

    def test_missing_index(self):
        cues = srt.parse("00:00:01,500 --> 00:00:02,750\nHi\n")
        self.assertEqual(len(cues), 1)
        self.assertEqual(cues[0].index, "")

    def test_reversed_timing_is_kept_but_flagged(self):
        # the parser is lossless: dropping the cue here would silently lose dialogue
        cues = srt.parse("1\n00:00:05,000 --> 00:00:02,000\nHi\n")
        self.assertEqual(len(cues), 1)
        self.assertIn("bad-timing", audit.audit_text("1\n00:00:05,000 --> 00:00:02,000\nHi\n", "x").issues)

    def test_negative_timing_is_rejected(self):
        self.assertEqual(srt.parse("1\n-00:00:01,500 --> 00:00:02,750\nHi\n"), [])


class RoundTripTests(unittest.TestCase):
    def test_dual_language_lines_survive(self):
        raw = "1\n00:00:01,500 --> 00:00:02,750\nHello\nZdravo\n"
        cues = srt.parse(raw)
        self.assertEqual(cues[0].lines, ["Hello", "Zdravo"])
        out = srt.dump(cues)
        self.assertIn("Hello\nZdravo", out)

    def test_wrapped_text_is_rewrapped(self):
        cues = [srt.Cue("1", 1.0, 2.0, " ".join(["word"] * 40))]
        out = srt.dump(cues)
        self.assertIn("\n", out.split("\n\n")[0])


class FormatSniffTests(unittest.TestCase):
    def test_webvtt_masquerading_as_srt(self):
        rep = audit.audit_text("WEBVTT\n\n00:01.500 --> 00:02.750\nHello\n", "x.en.srt")
        self.assertEqual(rep.issues, ["webvtt-not-srt"])

    def test_empty_file_is_no_cues(self):
        self.assertIn("no-cues", audit.audit_text("", "x.en.srt").issues)

    def test_audit_reports_crlf(self):
        raw = "1\r\n00:00:01,000 --> 00:00:02,000\r\nHello.\r\n"
        self.assertIn("crlf", audit.audit_text(raw, "x.en.srt").issues)

    def test_audit_reports_zero_duration_and_duplicate_lines(self):
        zero = "1\n00:00:01,000 --> 00:00:01,000\nHello.\n"
        self.assertIn("bad-timing", audit.audit_text(zero, "x.en.srt").issues)
        dup = ("1\n00:00:01,000 --> 00:00:02,000\nHello there.\n\n"
               "2\n00:00:02,000 --> 00:00:03,000\nHello there.\n")
        self.assertIn("duplicate-lines", audit.audit_text(dup, "x.en.srt").issues)


class DualLanguageTests(unittest.TestCase):
    def test_dual_language_cue_flagged(self):
        # Latin + Cyrillic: different writing systems, the case that breaks translation
        text_ = "".join("%d\n00:00:%02d,000 --> 00:00:%02d,000\nHello there, my friend\n"
                        "Привет тебе, мой друг\n\n" % (i, i % 60, (i + 1) % 60) for i in range(1, 25))
        self.assertIn("multilingual-cue", audit.audit_text(text_, "x.en.srt").issues)

    def test_latin_pair_is_deliberately_not_flagged(self):
        text_ = "".join("%d\n00:00:%02d,000 --> 00:00:%02d,000\nHello there, my friend\n"
                        "Zdravo prijatelju moj\n\n" % (i, i % 60, (i + 1) % 60) for i in range(1, 25))
        self.assertNotIn("multilingual-cue", audit.audit_text(text_, "x.en.srt").issues)

    def test_same_language_wrapped_cue_not_flagged(self):
        text_ = "".join("%d\n00:00:%02d,000 --> 00:00:%02d,000\nHello there my friend,\nhow are you today\n\n"
                        % (i, i % 60, (i + 1) % 60) for i in range(1, 25))
        self.assertNotIn("multilingual-cue", audit.audit_text(text_, "x.en.srt").issues)

    def test_normalize_keeps_both_lines(self):
        raw = "1\n00:00:01,500 --> 00:00:02,750\n<font>Hello</font>\n<font>Zdravo</font>\n"
        body, changed, _b, after = normalize.normalize_text(raw)
        self.assertEqual(after, 1)
        self.assertIn("Hello\nZdravo", body)
        self.assertIn("markup", changed)


class EncodingRewriteTests(unittest.TestCase):
    def test_bom_only_file_is_rewritten(self):
        import pathlib, tempfile
        from subtidy import normalize
        body = "1\n00:00:01,000 --> 00:00:02,000\nLine one\n"
        with tempfile.TemporaryDirectory() as d:
            p = pathlib.Path(d) / "bom.en.srt"
            p.write_bytes(b"\xef\xbb\xbf" + body.encode())
            out = normalize.normalize_file(p)
            self.assertIn("encoding", out.changed)
            self.assertTrue(out.written)
            self.assertFalse(p.read_bytes().startswith(b"\xef\xbb\xbf"))

    def test_utf16_file_is_rewritten_as_utf8(self):
        import pathlib, tempfile
        from subtidy import normalize
        body = "1\n00:00:01,000 --> 00:00:02,000\nLine one\n"
        with tempfile.TemporaryDirectory() as d:
            p = pathlib.Path(d) / "u16.en.srt"
            p.write_bytes(body.encode("utf-16-le"))
            normalize.normalize_file(p)
            self.assertIn("Line one", p.read_text(encoding="utf-8"))

    def test_clean_utf8_file_is_not_rewritten(self):
        import pathlib, tempfile
        from subtidy import normalize
        with tempfile.TemporaryDirectory() as d:
            p = pathlib.Path(d) / "ok.en.srt"
            p.write_text("1\n00:00:01,000 --> 00:00:02,000\nLine one\n")
            self.assertFalse(normalize.normalize_file(p).written)


class LabelFlagTests(unittest.TestCase):
    """Filename suffixes that look like languages but are flags — "en.hi.srt" is hearing-impaired."""

    def test_flag_suffixes_are_not_languages(self):
        body = "".join("%d\n00:00:%02d,000 --> 00:00:%02d,000\nI do not know what you are talking about, friend.\n\n"
                       % (i, i % 60, (i + 1) % 60) for i in range(1, 25))
        for name in ("clip.en.hi.srt", "clip.en.sdh.srt", "clip.en.cc.srt", "clip.en.forced.srt"):
            rep = audit.audit_text(body, name)
            self.assertNotIn("language-mismatch", rep.issues, name)
            self.assertEqual(rep.lang, "en", name)

    def test_flag_then_language_is_still_read(self):
        body = "".join("%d\n00:00:%02d,000 --> 00:00:%02d,000\nI do not know what you are talking about, friend.\n\n"
                       % (i, i % 60, (i + 1) % 60) for i in range(1, 25))
        self.assertEqual(audit.audit_text(body, "clip.sdh.en.srt").lang, "en")

    def test_unknown_long_suffix_is_not_a_language(self):
        # "clip.something.srt": a 9-letter suffix is a name, not a language code
        self.assertIsNone(audit._hinted_lang("clip.something.srt"))

    def test_region_code_reduces_to_language(self):
        self.assertEqual(audit._hinted_lang("clip.pt-br.srt"), "pt")

    def test_short_ambiguous_lines_are_not_dual_language(self):
        # both lines are short and weakly detected: wrapping, not two languages
        cue = srt.parse("1\n00:00:01,000 --> 00:00:02,000\nHi.\nOk.\n")[0]
        self.assertFalse(audit.dual_language(cue))

    def test_latin_pair_is_not_flagged(self):
        # English + Croatian on two lines cannot be told from wrapped text without a language
        # model; being silent is better than flagging most of the library
        cue = srt.parse("1\n00:00:01,000 --> 00:00:02,000\nI will not let you go alone tonight.\n"
                        "Neću te pustiti da ideš sam večeras.\n")[0]
        self.assertFalse(audit.dual_language(cue))

    def test_confident_dual_language_still_flagged(self):
        cue = srt.parse("1\n00:00:01,000 --> 00:00:02,000\nI do not know what you are talking about, my friend.\n"
                        "Не знам о чему говориш, пријатељу мој.\n")[0]
        self.assertTrue(audit.dual_language(cue))


class ScriptLeftoverVerifyTests(unittest.TestCase):
    """verify used to miss untranslated CJK entirely: stop-word checks carry no CJK stop words."""

    def _write(self, path, lines):
        path.write_text("".join("%d\n00:00:%02d,000 --> 00:00:%02d,000\n%s\n\n"
                                % (i, i % 60, (i + 1) % 60, lines[i % len(lines)])
                                for i in range(1, 41)), encoding="utf-8")

    def test_japanese_left_in_a_croatian_target_is_reported(self):
        import tempfile, pathlib
        with tempfile.TemporaryDirectory() as d:
            p = pathlib.Path(d)
            self._write(p / "a.ja.srt", ["俺たちは今二人揃っていれば戦える"])
            self._write(p / "a.hr.srt", ["Sada smo zajedno, možemo se boriti.", "俺たちは今二人揃っていれば戦える"])
            out = verify.verify(p / "a.ja.srt", p / "a.hr.srt", strict=False, src_lang="ja")
            self.assertFalse(out["ok"])
            self.assertTrue(any("still in" in c for c in out["content"]), out["content"])

    def test_a_translated_target_stays_clean(self):
        import tempfile, pathlib
        with tempfile.TemporaryDirectory() as d:
            p = pathlib.Path(d)
            self._write(p / "a.ja.srt", ["俺たちは今二人揃っていれば戦える"])
            self._write(p / "a.hr.srt", ["Sada smo zajedno, možemo se boriti."])
            out = verify.verify(p / "a.ja.srt", p / "a.hr.srt", strict=False, src_lang="ja")
            self.assertTrue(out["ok"], out["content"])

    def test_latin_to_latin_is_unaffected(self):
        import tempfile, pathlib
        with tempfile.TemporaryDirectory() as d:
            p = pathlib.Path(d)
            self._write(p / "a.en.srt", ["I do not know what you are talking about, my friend."])
            self._write(p / "a.hr.srt", ["Ne znam o čemu govoriš, prijatelju moj."])
            out = verify.verify(p / "a.en.srt", p / "a.hr.srt", strict=False, src_lang="en")
            self.assertTrue(out["ok"], out["content"])
