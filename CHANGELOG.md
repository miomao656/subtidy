# Changelog

All notable changes to this project. The format follows [Keep a Changelog](https://keepachangelog.com/),
and the project adheres to [Semantic Versioning](https://semver.org/).

## [1.1.7] — 2026-12-18

### Fixed

- The per-file byte guard now applies to every reader (`audit`, `normalize`, `split`, `verify`, `diff`) through
  `text.read_bytes`; audit reports `oversize-file`, normalize/split skip, and verify reports an input problem
  instead of crashing.

### Documentation

- Updated pathology, operations and use-case docs for the global guard.

## [1.1.6] — 2026-12-18

### Fixed

- `normalize --output-dir` now preserves relative subdirectories and avoids overwriting duplicate basenames
  (`a.srt`, `a__2.srt`).
- CLI `audit`, `normalize` and `split` return exit 1 with a JSON error for nonexistent input paths instead of
  silently reporting zero files.

### Documentation

- Updated command docs, use cases and test counts.

## [1.1.5] — 2026-12-18

### Fixed

- Mixed valid and malformed subtitle blocks are now flagged as `malformed-block`; `normalize` refuses to
  rewrite those files instead of silently dropping the unparseable block. Direct `normalize_text` callers get
  the original text back unchanged. Normalize results add `skipped_malformed` and per-file `skipped` fields.

### Documentation

- Updated audit pathology, normalize result schema, design invariant and test counts.

## [1.1.4] — 2026-12-18

### Fixed

- `audit` now reports `crlf`, zero-duration `bad-timing`, and consecutive `duplicate-lines`; it previously
  missed them despite documenting them.
- `verify --strict` now compares cue end timestamps as well as starts; `--src-lang`/`--tgt-lang` accept
  ISO3 codes and canonicalise them.
- Four-digit timestamp fractions are scaled instead of truncated.
- `Lock.release` only removes a lock it owns; `normalize --lock --purge-backups` releases its lock before exit.
- HTTP service rejects malformed bodies, non-list paths, invalid booleans/`max_cues`, and negative
  `Content-Length` with 400 (no handler crashes).
- Added display names for Danish, Finnish, Indonesian and Swedish; documentation now reports 31 profiles.

### Documentation

- Corrected strict timing, service validation, language-profile count and `text.read_text` guard wording.
- Documented the remaining parser limitation: blocks with no parseable timing line are skipped and can be
  dropped by `normalize`.

## [1.1.3] — 2026-12-18

### Changed

- Documentation cleanup: replaced internal consumer references and paths with generic downstream wording;
  removed generated onboarding delivery metadata from the repository.

## [1.1.2] — 2026-12-13

### Fixed

- **`long-line` was reported but not really repaired**: `wrap_text()` put everything after the first 84
  characters on line two, so a 359-character cue became 83 + 275 characters and `audit` kept flagging it after
  `normalize` claimed the fix. Wrapping now balances two lines when both fit the 250-character pathological limit,
  and falls back to as many `width`-sized lines as needed for longer text (still never truncating).
- **`audit` measured the joined cue text** for `long-line` instead of the rendered lines, so an already-wrapped cue
  could stay flagged forever; it now checks each rendered line.
- A line that cannot be improved (a single unbreakable word over the limit) is no longer reported as a `normalize`
  change.

### Tests

226 tests, 100 % statements and branches. Regression coverage for balanced wrapping, unbreakable words, escape-proof
text, and normalize→audit agreement.

## [1.1.1] — 2026-12-13

Review pass: correctness fixes, resumable-run hardening, actionable results, and the onboarding/documentation set.
The 1.x promise is unchanged.

### Fixed

- **Timestamps could emit `:60`** — `stamp()` formatted float seconds directly, so 59.9996 s became
  `00:00:60,000` (invalid SRT). It now rounds to whole milliseconds before splitting.
- **`normalize` reported `long-line` without wrapping it** — the wrap was never applied and the early-return skipped
  the write, so the fix count lied. Long lines are now wrapped to two lines and the repair is idempotent.
- **`normalize`/`split` dropped per-file results** — normalized files now report `path`, `changed`, `written`
  (previously a claimed-but-dead field); `split` reports the written part paths; both are exposed over HTTP too.
- **A dry run consumed the journal** — `--dry-run` no longer marks files finished, so the real run still processes them.
- **`verify` treated a missing source as "nothing to compare"** and could return ok; it is now a structural problem
  (exit 4).
- **A crashed run could hold the lock forever** — stale locks (recorded pid gone) are reclaimed; live or
  foreign-owned locks still block, and a disappearing lock file is handled.
- **The HTTP service** now caps request bodies at 1 MB (413), and `/audit?root=` overrides configured roots instead
  of being ignored; `/split` returns the written parts.

### Added

- `install.sh` — one command, installs the release wheel through uv → pipx → pip, verifies `SHA256SUMS.txt` via the
  GitHub API when `gh` is available, optional `--systemd ROOT`, `--from-git`, `--uninstall`.
- `ONBOARDING.md` (four tracks + verify checklist + troubleshooting), `USE-CASES.md` (65 use cases mapped to tests),
  `docs/architecture.md`, `docs/commands.md`, `docs/operations.md`, `docs/design.md`, and an illustrated onboarding
  flow diagram (`docs/diagrams/onboarding.html`).
- README restructured to match the family style: one-command install, quick start, command table, docs index.

### Tests

220 tests (was 207), 100 % statements and branches; new regressions cover timestamp rounding, idempotent wrapping,
per-file results, dry-run journal semantics, missing-source verify, stale locks, 413 responses and `/audit` root
selection.

## [1.1.0] — 2026-11-30

Additive release: one new pathology and one new verification check, both for mixed-script libraries.
The 1.x promise is unchanged (new patterns and keys are allowed; existing ones are not renamed).

### Added

- **`audit`: `foreign-script-cue`** — a cue written in a different writing system from the rest of the
  file (an English episode keeping a Japanese attack name). Distinct from `multilingual-cue`, which is
  two scripts inside one cue. Found while a translation pipeline spent a night on files where two such
  cues rejected whole 222-cue episodes.
- **`verify`: script-leftover check** — a target that still contains lines in the source's writing
  system is now reported (`N line(s) still in kana script`). `looks_like()` is stop-word based and the
  CJK profiles carry no stop words, so untranslated Japanese was previously invisible to every content
  check: measured 61 of 256 cues still Japanese in a target that `verify` called ok.

207 tests, coverage still 100 % statements and branches.

## [1.0.0] — 2026-11-29

First stable release. The CLI surface, the JSON report shape, the pathology pattern names and the exit
codes are now covered by a compatibility promise (see *Stability* in the README).

### Commands

- `subtidy audit PATH…` — classify every `.srt` by pathology; `--format text|json|sarif`,
  `--out FILE`, `--jobs N`, `--fail-on N`.
- `subtidy normalize PATH…` — repair in place with atomic writes and `.orig` backups; `--dry-run`,
  `--jobs N`, `--journal FILE`, `--lock FILE`, `--output-dir DIR`, `--no-backups`, `--purge-backups`.
- `subtidy verify SRC TARGET` — paired source↔translation checks; `--strict`, `--json`, `--diff`,
  `--src-lang`, `--tgt-lang`.
- `subtidy split PATH…` — cut oversize files into `*.partN.srt`; `--max-cues N`, `--retire`, `--dry-run`.
- `subtidy doctor [ROOT…]` — installation and library health.
- `subtidy serve` — the same over HTTP: `/health`, `/doctor`, `/audit`, `/normalize`, `/verify`, `/split`.

### Detection

- 31 language profiles across Latin, Cyrillic, Greek, Arabic, Hebrew, CJK, Hangul, Thai and Devanagari
  scripts, with length-weighted stop words, diacritic fingerprints, language families and ISO 639-2
  (three-letter) code support.
- Content-based sidecar inventory; a filename is only a hint.
- `language-mismatch` and `multilingual-cue` patterns, both tuned against a 24 000-file library after
  their first versions proved to be almost entirely false positives.

### Formats

- UTF-8/16/32 with or without BOM, cp1250 and cp1252 decoding; a 64 MB read guard.
- Cue blocks without an index, missing milliseconds, dot separators, hours beyond 99.
- Parsing is lossless: damaged cues are kept for `audit` to report and `normalize` to repair.
- WebVTT-in-.srt detection; ASS drawing paths and `{\…}` overrides removed; bidi controls stripped.

### Safety

- Atomic writes (`os.replace`), `.orig` backups that are never overwritten, idempotent normalisation.
- Two-level verification: lenient checks for every pair, 1:1 cue-count/timing checks only with `--strict`
  (applied to legacy files they flag the majority of good work — this is measured, not assumed).
- Writes are opt-in: `audit` and `verify` never modify; the service's `/normalize` defaults to dry run.

### Quality

- 199 tests, **100 % statement and branch coverage**, gate at 95 % in CI on Python 3.10, 3.12 and 3.13.
- Zero runtime dependencies.

## [0.3.6] and earlier

Development series: audit/normalize/verify core, language detection, split, resumable runs, doctor,
SARIF output, diff, output-dir mode, backup purging, split retiring. Every bug fixed in this series was
found by running the tool against a real library — see `.agents/rules/shared/testing.md` for why each
one has a test named after it.

[1.0.0]: https://github.com/miomao656/subtidy/releases/tag/v1.0.0
