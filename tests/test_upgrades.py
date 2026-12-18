"""split, resumable journal, lock, language plumbing — the upgrades, each pinned."""
import contextlib, io, json, pathlib, tempfile, unittest

from subtidy import cli, languages as L, normalize, run, split, srt, verify

FX = pathlib.Path(__file__).parent / "fixtures"


def big_srt(n=30):
    return "".join("%d\n00:00:%02d,000 --> 00:00:%02d,000\nLine %d.\n\n" % (i, i % 60, (i + 1) % 60, i)
                   for i in range(1, n + 1))


class SplitTests(unittest.TestCase):
    def test_split_file_writes_parts(self):
        with tempfile.TemporaryDirectory() as d:
            p = pathlib.Path(d) / "big.en.srt"
            p.write_text(big_srt(30))
            parts = split.split_file(p, max_cues=10)
            self.assertEqual(len(parts), 3)
            self.assertTrue(all(x.exists() for x in parts))
            self.assertEqual([x.name for x in parts],
                             ["big.en.part1.srt", "big.en.part2.srt", "big.en.part3.srt"])
            self.assertEqual(sum(len(srt.parse(x.read_text())) for x in parts), 30)

    def test_split_file_leaves_small_file_alone(self):
        with tempfile.TemporaryDirectory() as d:
            p = pathlib.Path(d) / "small.en.srt"
            p.write_text(big_srt(5))
            self.assertEqual(split.split_file(p, max_cues=10), [])

    def test_split_dry_run_writes_nothing(self):
        with tempfile.TemporaryDirectory() as d:
            p = pathlib.Path(d) / "big.en.srt"
            p.write_text(big_srt(10))
            parts = split.split_file(p, max_cues=4, dry_run=True)
            self.assertEqual(len(parts), 3)
            self.assertFalse(any(x.exists() for x in parts))

    def test_split_paths_aggregates(self):
        with tempfile.TemporaryDirectory() as d:
            (pathlib.Path(d) / "a.en.srt").write_text(big_srt(20))
            (pathlib.Path(d) / "b.en.srt").write_text(big_srt(3))
            res = split.split_paths([d], max_cues=5, dry_run=True)
            self.assertEqual(res["files"], 2)
            self.assertEqual(res["split"], 1)

    def test_split_rejects_bad_limit(self):
        with self.assertRaises(ValueError):
            srt.split(srt.parse(big_srt(2)), 0)


class LockTests(unittest.TestCase):
    def test_acquire_and_release(self):
        with tempfile.TemporaryDirectory() as d:
            lock = run.Lock(pathlib.Path(d) / "x.lock")
            self.assertTrue(lock.acquire())
            self.assertTrue(lock.path.exists())
            lock.release()
            self.assertFalse(lock.path.exists())

    def test_second_acquire_fails(self):
        with tempfile.TemporaryDirectory() as d:
            p = pathlib.Path(d) / "x.lock"
            first = run.Lock(p); self.assertTrue(first.acquire())
            second = run.Lock(p)
            self.assertFalse(second.acquire())
            first.release()
            self.assertTrue(second.acquire())
            second.release()

    def test_context_manager_raises_when_held(self):
        with tempfile.TemporaryDirectory() as d:
            p = pathlib.Path(d) / "x.lock"
            holder = run.Lock(p); holder.acquire()
            try:
                with self.assertRaises(RuntimeError):
                    with run.Lock(p):
                        pass
            finally:
                holder.release()

    def test_context_manager_releases(self):
        with tempfile.TemporaryDirectory() as d:
            p = pathlib.Path(d) / "x.lock"
            with run.Lock(p):
                self.assertTrue(p.exists())
            self.assertFalse(p.exists())

    def test_release_after_lock_file_disappears(self):
        with tempfile.TemporaryDirectory() as d:
            lock = run.Lock(pathlib.Path(d) / "x.lock")
            self.assertTrue(lock.acquire())
            lock.path.unlink()
            lock.release()          # must not raise if the file vanished

    def test_release_when_never_acquired(self):
        with tempfile.TemporaryDirectory() as d:
            run.Lock(pathlib.Path(d) / "x.lock").release()      # must not raise


class JournalTests(unittest.TestCase):
    def test_mark_and_resume(self):
        with tempfile.TemporaryDirectory() as d:
            jp = pathlib.Path(d) / "journal.jsonl"
            j = run.Journal(jp)
            j.mark("/a.srt"); j.mark("/b.srt"); j.mark("/a.srt")   # duplicate is ignored
            self.assertEqual(jp.read_text().count("\n"), 2)
            j2 = run.Journal(jp)
            self.assertEqual(j2.pending(["/a.srt", "/c.srt"]), ["/c.srt"])

    def test_corrupt_line_is_ignored(self):
        with tempfile.TemporaryDirectory() as d:
            jp = pathlib.Path(d) / "j.jsonl"
            jp.write_text('{"path": "/a.srt"}\nnot json\n')
            self.assertEqual(run.Journal(jp).done, {"/a.srt"})

    def test_missing_journal_is_empty(self):
        with tempfile.TemporaryDirectory() as d:
            self.assertEqual(run.Journal(pathlib.Path(d) / "nope").done, set())


class ResumableNormalizeTests(unittest.TestCase):
    def test_journal_skips_finished_files(self):
        with tempfile.TemporaryDirectory() as d:
            for i, f in enumerate(FX.glob("*.srt")):
                (pathlib.Path(d) / f.name).write_bytes(f.read_bytes())
            jp = pathlib.Path(d) / "journal.jsonl"
            first = normalize.normalize_paths([d], journal=jp)
            self.assertEqual(first["skipped_by_journal"], 0)
            second = normalize.normalize_paths([d], journal=jp)
            self.assertEqual(second["files"], 0)
            self.assertEqual(second["skipped_by_journal"], 3)


class CliUpgradeTests(unittest.TestCase):
    def _run(self, *argv):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = cli.main(list(argv))
        return code, out.getvalue()

    def test_split_command(self):
        with tempfile.TemporaryDirectory() as d:
            (pathlib.Path(d) / "a.en.srt").write_text(big_srt(20))
            code, out = self._run("split", d, "--max-cues", "5", "--dry-run")
            self.assertEqual(code, 0)
            self.assertEqual(json.loads(out)["split"], 1)

    def test_normalize_with_journal_and_lock(self):
        with tempfile.TemporaryDirectory() as d:
            (pathlib.Path(d) / "a.srt").write_bytes((FX / "markup.srt").read_bytes())
            lock = pathlib.Path(d) / "run.lock"
            journal = pathlib.Path(d) / "j.jsonl"
            code, out = self._run("normalize", d, "--journal", str(journal), "--lock", str(lock))
            self.assertEqual(code, 0)
            self.assertIn("skipped_by_journal", json.loads(out))
            self.assertFalse(lock.exists())            # released even on success

    def test_normalize_refuses_when_locked(self):
        with tempfile.TemporaryDirectory() as d:
            lock = pathlib.Path(d) / "run.lock"
            holder = run.Lock(lock); self.assertTrue(holder.acquire())
            try:
                code, out = self._run("normalize", d, "--lock", str(lock))
                self.assertEqual(code, 1)
                self.assertIn("lock", json.loads(out)["error"])
            finally:
                holder.release()

    def test_verify_language_flags(self):
        with tempfile.TemporaryDirectory() as d:
            src = pathlib.Path(d) / "s.en.srt"; tgt = pathlib.Path(d) / "s.hr.srt"
            src.write_text("1\n00:00:01,000 --> 00:00:02,000\nHello there.\n")
            tgt.write_text("1\n00:00:01,000 --> 00:00:02,000\nZdravo.\n")
            code, out = self._run("verify", str(src), str(tgt), "--json",
                                  "--src-lang", "en", "--tgt-lang", "hr")
            self.assertEqual(code, 0)
            self.assertEqual(json.loads(out)["src_lang"], "en")

    def test_verify_language_flags_canonicalise_iso3(self):
        import tempfile
        with tempfile.TemporaryDirectory() as d:
            src = pathlib.Path(d) / "s.en.srt"; tgt = pathlib.Path(d) / "s.hr.srt"
            src.write_text("1\n00:00:01,000 --> 00:00:02,000\nHello there.\n")
            tgt.write_text("1\n00:00:01,000 --> 00:00:02,000\nHello there.\n")
            res = verify.verify(src, tgt, src_lang="eng", tgt_lang="hrv")
            self.assertEqual(res["src_lang"], "en")
            self.assertEqual(res["target_lang"], "en")
            self.assertFalse(res["ok"])


class LanguagePlumbingTests(unittest.TestCase):
    def test_audit_flags_language_mismatch(self):
        from subtidy import audit
        with tempfile.TemporaryDirectory() as d:
            p = pathlib.Path(d) / "movie.en.srt"     # claims English
            p.write_text("1\n00:00:01,000 --> 00:00:02,000\nNe znam o čemu govoriš, ali ovo je čudno i vrijeme je.\n")
            rep = audit.audit_file(p)
            self.assertEqual(L.FAMILIES.get(rep.lang), "south-slavic")
            self.assertIn("language-mismatch", rep.issues)

    def test_audit_accepts_a_matching_language(self):
        from subtidy import audit
        with tempfile.TemporaryDirectory() as d:
            p = pathlib.Path(d) / "movie.en.srt"
            p.write_text("1\n00:00:01,000 --> 00:00:02,000\nI do not know what you are talking about, my friend.\n")
            rep = audit.audit_file(p)
            self.assertNotIn("language-mismatch", rep.issues)

    def test_detect_filters_a_single_short_accidental_word(self):
        from subtidy import languages as L
        got, _ = L.detect("the xyz qqq zzz")        # one 3-letter hit among 4 tokens
        self.assertEqual(got, "latin-unknown")

    def test_detect_uses_a_digraph(self):
        from subtidy import languages as L
        got, _ = L.detect("Het schip vaart bij zonsopgang uit met zijn bemanning.")
        self.assertIn(got, ("nl", "latin-unknown"))

    def test_looks_like_rejects_text_without_words(self):
        from subtidy import languages as L
        self.assertFalse(L.looks_like("123 456", "en"))

    def test_detect_on_script_text_with_no_latin_profiles(self):
        from subtidy import languages as L
        self.assertEqual(L.detect("船は夜明けに出航する。")[0], "ja")


class LockWaitTests(unittest.TestCase):
    def test_wait_then_fail(self):
        with tempfile.TemporaryDirectory() as d:
            import time
            p = pathlib.Path(d) / "x.lock"
            holder = run.Lock(p); holder.acquire()
            try:
                t0 = time.time()
                self.assertFalse(run.Lock(p).acquire(wait=0.3))
                self.assertGreaterEqual(time.time() - t0, 0.2)   # it actually waited
            finally:
                holder.release()


class SplitErrorTests(unittest.TestCase):
    def test_unreadable_file_is_skipped(self):
        with tempfile.TemporaryDirectory() as d:
            link = pathlib.Path(d) / "broken.en.srt"
            link.symlink_to(pathlib.Path(d) / "missing.srt")
            res = split.split_paths([d], max_cues=1)
            self.assertEqual(res["split"], 0)
