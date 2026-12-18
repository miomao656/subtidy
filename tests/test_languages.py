import pathlib, unittest

from subtidy import audit, languages as L

CASES = [
    ("The ship sails at dawn and you have the key.", "en"),
    ("Ne znam o čemu govoriš, ali ovo je čudno i vrijeme je da idemo.", "hr"),
    ("Корабль плывёт на рассвете, и у тебя есть ключ.", "ru"),
    ("Корабель пливе на світанку, і в тебе є ключ.", "uk"),
    ("Корабът отплава на разсъмване и ти имаш ключа.", "bg"),
    ("船は夜明けに出航する。", "ja"),
    ("배가 새벽에 출항한다.", "ko"),
    ("السفينة تبحر عند الفجر.", "ar"),
]


class ScriptTests(unittest.TestCase):
    def test_scripts(self):
        self.assertEqual(L.script_of("Привет"), "cyrillic")
        self.assertEqual(L.script_of("船は"), "kana")
        self.assertEqual(L.script_of("السفينة"), "arabic")
        self.assertEqual(L.script_of("hello"), "latin")
        self.assertEqual(L.script_of("1234"), "latin")

    def test_dominance_not_merely_presence(self):
        mixed = "Hello there. " * 20 + "船は"
        self.assertEqual(L.script_of(mixed), "latin")

    def test_expected_script(self):
        self.assertEqual(L.expected_script("ru"), "cyrillic")
        self.assertEqual(L.expected_script("en"), "latin")
        self.assertEqual(L.expected_script("xx"), "latin")


class DetectTests(unittest.TestCase):
    def test_languages(self):
        for text, want in CASES:
            got, conf = L.detect(text)
            same_family = L.FAMILIES.get(got) and L.FAMILIES.get(got) == L.FAMILIES.get(want)
            self.assertTrue(got == want or same_family, "%r -> %s (want %s)" % (text[:30], got, want))
            self.assertGreater(conf, 0.0)

    def test_empty_and_junk(self):
        self.assertEqual(L.detect("")[0], "unknown")
        self.assertEqual(L.detect("   ")[0], "unknown")
        self.assertEqual(L.detect("123 456")[0], "unknown")   # no words at all

    def test_filters_non_latin_profiles_on_latin_text(self):
        got, _ = L.detect("This is the only thing you have to do.")
        self.assertEqual(got, "en")

    def test_short_fragment_can_be_unknown(self):
        got, _ = L.detect("Brod plovi u zoru i ti imaš ključ.")
        self.assertIn(got, ("hr", "bs", "latin-unknown", "unknown"))

    def test_hint_resolves_a_family_tie(self):
        text = "Ne znam o čemu govoriš, ali ovo je čudno."
        a, _ = L.detect(text, hint="hr")
        b, _ = L.detect(text, hint="bs")
        self.assertEqual(L.FAMILIES.get(a), "south-slavic")
        self.assertEqual(L.FAMILIES.get(b), "south-slavic")

    def test_hint_cannot_turn_english_into_croatian(self):
        got, _ = L.detect("I do not know what you are talking about, my friend.", hint="hr")
        self.assertEqual(got, "en")

    def test_hint_only_helps_when_the_language_is_a_candidate(self):
        got, _ = L.detect("I do not know what you are talking about.", hint="zz")
        self.assertEqual(got, "en")

    def test_cyrillic_family_branches(self):
        self.assertEqual(L._cyrillic_family("тест ђ"), "sr")
        self.assertEqual(L._cyrillic_family("тест і"), "uk")
        self.assertEqual(L._cyrillic_family("тест ы"), "ru")
        self.assertEqual(L._cyrillic_family("т ъ ъ"), "bg")
        self.assertIsNone(L._cyrillic_family("тест"))


class LookLikeTests(unittest.TestCase):
    def test_matches_own_language(self):
        self.assertTrue(L.looks_like("I do not know what you are talking about", "en"))

    def test_rejects_other_language(self):
        self.assertFalse(L.looks_like("Zdravo, kako si?", "en"))

    def test_unknown_language_is_false(self):
        self.assertFalse(L.looks_like("anything", "zz"))

    def test_short_line_is_no_longer_evidence(self):
        # this used to return True and caused good Croatian lines to be called French
        self.assertFalse(L.looks_like("the key", "en"))
        self.assertFalse(L.looks_like("Ne vidim je!", "fr"))

    def test_script_mismatch_is_false(self):
        self.assertFalse(L.looks_like("Привет", "en"))


class RemainingLanguageBranches(unittest.TestCase):
    def test_cyrillic_without_a_family_letter_falls_through_to_scoring(self):
        got, _ = L.detect("тест тест тест")
        self.assertIn(got, ("ru", "uk", "bg", "latin-unknown"))

    def test_latin_profile_is_downweighted_on_cyrillic_text(self):
        # a stray Latin stop word must not win a Cyrillic sample
        got, _ = L.detect("тест тест тест the")
        self.assertNotEqual(got, "en")

    def test_looks_like_rejects_a_script_mismatch(self):
        self.assertFalse(L.looks_like("hello there friend", "ru"))


class HintTieBreakTests(unittest.TestCase):
    def test_hint_does_not_override_a_clear_winner(self):
        # English text with a couple of Dutch words: the hint must not flip the answer
        text = "The ship sails at dawn and you have the key in het water with de crew."
        got, _ = L.detect(text, hint="nl")
        self.assertEqual(got, "en")


class InventoryTests(unittest.TestCase):
    def test_inventory_groups_by_detected_language(self):
        import tempfile, pathlib
        d = pathlib.Path(tempfile.mkdtemp())
        (d / "a.en.srt").write_text("I do not know what you are talking about.")
        (d / "b.hr.srt").write_text("Ne znam o čemu govoriš, ali ovo je čudno i vrijeme je da idemo.")
        inv = L.inventory({"en": d / "a.en.srt", "hr": d / "b.hr.srt"})
        self.assertEqual(inv["en"], ["en"])
        # hr / bs / sr are one family; which of them wins is not the point
        slavic = [k for k in inv if L.FAMILIES.get(k) == "south-slavic"]
        self.assertTrue(slavic, inv)

    def test_inventory_skips_unreadable(self):
        import pathlib, tempfile
        d = pathlib.Path(tempfile.mkdtemp())
        self.assertEqual(L.inventory({"en": d / "missing.srt"}), {})

    def test_names_and_family(self):
        self.assertEqual(L.name("hr"), "Croatian")
        self.assertEqual(L.name("zz"), "zz")
        self.assertEqual(L.name(""), "")
        self.assertTrue(L.same_language("hr", "bs"))
        self.assertTrue(L.same_language("hr", "hr"))      # identical labels
        self.assertFalse(L.same_language("en", "hr"))
        self.assertFalse(L.same_language("", "hr"))


class IsoCodeTests(unittest.TestCase):
    def test_three_letter_codes_canonicalise(self):
        self.assertEqual(L.canonical("eng"), "en")
        self.assertEqual(L.canonical("hrv"), "hr")
        self.assertEqual(L.canonical("cze"), "cs")
        self.assertEqual(L.canonical("swe"), "sv")
        self.assertEqual(L.canonical("pt-br"), "pt")
        self.assertEqual(L.canonical("EN"), "en")
        self.assertEqual(L.canonical("zzz"), "zzz")

    def test_names_cover_all_profiles(self):
        for code in ("da", "fi", "id", "sv"):
            self.assertNotEqual(L.name(code), code)

    def test_names_accept_three_letter_codes(self):
        self.assertEqual(L.name("hrv"), "Croatian")
        self.assertEqual(L.name("eng"), "English")


class EvidenceThresholdTests(unittest.TestCase):
    """A language needs real words: two one-letter particles once made Czech score as Portuguese."""

    def test_particles_alone_are_not_evidence(self):
        self.assertIn(L.detect("o a o a")[0], ("latin-unknown", "unknown"))

    def test_czech_sentence_is_czech(self):
        got, _ = L.detect("Nevím, o čem mluvíš, příteli, a už jdu.")
        self.assertEqual(got, "cs")

    def test_short_english_still_detected(self):
        self.assertEqual(L.detect("I do not know what you are talking about.")[0], "en")


class NewProfileTests(unittest.TestCase):
    CASES = [
        ("中文的一句字幕内容在这里", "zh"),
        ("これは日本語の字幕です", "ja"),
        ("Dette er en dansk sætning om noget", "da"),
        ("Det här är en svensk mening", "sv"),
        ("Tämä on suomalainen lause ja se on hyvä", "fi"),
        ("Ini adalah kalimat bahasa Indonesia", "id"),
        ("Nevím, o čem mluvíš, příteli, a už jdu.", "cs"),
    ]

    def test_profiles(self):
        for text, want in self.CASES:
            got, _ = L.detect(text)
            same = got == want or (L.FAMILIES.get(got) and L.FAMILIES.get(got) == L.FAMILIES.get(want))
            self.assertTrue(same, "%r -> %s (want %s)" % (text[:20], got, want))

    def test_kana_share_decides_japanese_not_one_stray_char(self):
        chinese_with_one_kana = "這是一個中文字幕測試內容" + "の"
        self.assertEqual(L.detect(chinese_with_one_kana)[0], "zh")


class UnverifiableLanguageTests(unittest.TestCase):
    def test_no_mismatch_for_a_language_we_cannot_detect(self):
        body = "".join("%d\n00:00:%02d,000 --> 00:00:%02d,000\nVarje mening är en rad text.\n\n"
                       % (i, i % 60, (i + 1) % 60) for i in range(1, 25))
        # 'tlh' (Klingon) has no profile: reporting a mismatch would be a guess
        self.assertNotIn("language-mismatch", audit.audit_text(body, "clip.tlh.srt").issues)


class LookLikePrecisionTests(unittest.TestCase):
    """One matched stop word is coincidence: 'je' exists in French and in Croatian."""

    FALSE_FRIENDS = [
        ("Lako te je slomiti.", "fr"),
        ("Ne vidim je!", "fr"),
        ("Je li to Tao?", "fr"),
        ("Ona je dio Vječnih,", "fr"),
    ]

    def test_croatian_lines_are_not_french(self):
        for text, lang in self.FALSE_FRIENDS:
            self.assertFalse(L.looks_like(text, lang), text)

    def test_real_french_lines_are_french(self):
        self.assertTrue(L.looks_like("Je ne sais pas si c'est vrai.", "fr"))
        self.assertTrue(L.looks_like(
            "Je ne savais pas que tu étais là, mais je suis content de te voir enfin.", "fr"))


class ForeignScriptCueTests(unittest.TestCase):
    """A cue entirely in another script is not a dual-language cue: it is an untranslatable insert."""

    def _file(self, lines):
        return "".join("%d\n00:00:%02d,000 --> 00:00:%02d,000\n%s\n\n"
                       % (i, i % 60, (i + 1) % 60, lines[i % len(lines)]) for i in range(1, 25))

    def test_english_file_with_japanese_cues(self):
        body = self._file(["I will never give up on this.", "5分も血を吸われ続ければ、あの世行きだ。"])
        self.assertIn("foreign-script-cue", audit.audit_text(body, "episode.en.srt").issues)

    def test_pure_english_is_clean(self):
        body = self._file(["I will never give up on this.", "Believe it, my friend."])
        self.assertNotIn("foreign-script-cue", audit.audit_text(body, "episode.en.srt").issues)

    def test_a_japanese_file_is_not_flagged(self):
        body = self._file(["俺たちは今二人揃っていれば戦える", "違うかランギルスまった"])
        self.assertNotIn("foreign-script-cue", audit.audit_text(body, "episode.ja.srt").issues)

    def test_no_cues_is_zero(self):
        self.assertEqual(audit.foreign_script_cues([]), 0)

    def test_a_croatian_file_with_one_english_line_is_not_flagged(self):
        body = self._file(["Ne znam o čemu govoriš.", "I do not know what you mean."])
        self.assertNotIn("foreign-script-cue", audit.audit_text(body, "episode.hr.srt").issues)
