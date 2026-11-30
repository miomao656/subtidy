# Changelog

All notable changes to this project. The format follows [Keep a Changelog](https://keepachangelog.com/),
and the project adheres to [Semantic Versioning](https://semver.org/).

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
