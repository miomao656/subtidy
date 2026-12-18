# Rule: testing

- Every behaviour change ships with a test that **fails before** it and passes after.
- Every bug fix ships with a test named after the bug (`test_reversed_timing_is_kept_but_flagged`).
- Use `unittest`, not pytest. Tests must run with no external network and no media files.
- Fixtures are generated inline or live in `tests/fixtures/`; never read from `/srv/media`.
- One assertion concept per test; a test that checks five things hides which one broke.
- Coverage of `src/subtidy` must stay at **100 % statements and branches**.
- Do not reach for `# pragma: no cover` except for the interpreter entry line, which is measured by a
  subprocess test instead.
- Time-dependent tests use small real waits (≤ 0.5 s), never sleeps longer than that.
- A test that needs the filesystem uses `tempfile.TemporaryDirectory()`.
- If a change makes an existing test fail, decide whether the behaviour or the test is wrong, and say
  which in the commit body. Silently editing the assertion is a review failure.
