<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="assets/logo-dark.svg">
    <img src="assets/logo.svg" alt="subtidy" width="420">
  </picture>
</p>

[![ci](https://github.com/miomao656/subtidy/actions/workflows/ci.yml/badge.svg)](https://github.com/miomao656/subtidy/actions/workflows/ci.yml)
[![coverage](https://img.shields.io/badge/coverage-100%25%20statements%20%2B%20branches-brightgreen)](https://github.com/miomao656/subtidy)
[![python](https://img.shields.io/badge/python-3.10%20%7C%203.12%20%7C%203.13-blue)](https://github.com/miomao656/subtidy)
[![license](https://img.shields.io/badge/license-MIT-green)](LICENSE)

**Find, fix and verify subtitle libraries — in any language, without losing dialogue.**

Subtitle libraries rot. Files pass through rips, converters, OCR and translation tools, and each step
leaves a trace: leftover `<font face="…">` markup, ASS override blocks, karaoke-duplicated lines,
zero-duration cues, overlapping timings, stub files, and `.hr.srt` files that are still English.

`subtidy` treats that as a **library problem, not a per-file problem**: classify everything, repair
what is safe to repair, and verify that a translation actually happened.

```console
$ subtidy audit /media/tv /media/movies
files: 23677, with issues: 18124
  crlf               10969
  markup             10349
  ass-override        7182
  duplicate-lines     6275
  overlap             3668
```

## Contents

- [Quick start](#quick-start)
- [What it does](#what-it-does)
- [Language agnostic](#language-agnostic)
- [Commands](#commands)
- [Detection](#detection)
- [Design rules](#design-rules)
- [Why not Subtitle Edit / srt-linter / srtool](#why-not-subtitle-edit--srt-linter--srtool)
- [HTTP service](#http-service)
- [Development](#development)
- [License](#license)

## Quick start

```bash
pip install .                    # or: PYTHONPATH=src python3 -m subtidy.cli …
subtidy audit      /media                       # classify, change nothing
subtidy normalize  /media --dry-run             # rehearse the repairs
subtidy normalize  /media --jobs 8              # repair in place, .orig backups, atomic writes
subtidy verify     movie.en.srt movie.hr.srt    # is this translation trustworthy?
```

Typical library maintenance run:

```bash
subtidy audit     /media --jobs 8 --fail-on 0   # cron/monitoring: exit 1 past N bad files
subtidy normalize /media --jobs 8 --journal .subtidy.journal --lock .subtidy.lock
subtidy split     /media --max-cues 2500        # break files a pipeline refuses
```

## What it does

| command | effect |
|---|---|
| `audit` | classifies every `.srt` by pathology, writes JSON, changes nothing |
| `normalize` | strips markup/overrides/entities, drops drawing + empty cues, merges karaoke repeats, fixes zero/overlap timings, wraps long lines, converts BOM/CRLF/UTF-16/cp1250 → UTF-8; `.orig` backup, atomic replace, idempotent |
| `verify` | compares a translation with its source: cue count and timings (`--strict`), empty cues, lines still in the source language |
| `split` | cuts oversize files into `name.partN.srt` |
| `doctor` | checks Python, version, working directory, language profiles and library roots |
| `serve` | the same commands over HTTP (adds `/doctor`) |

## Language agnostic

Nothing assumes a language. Inputs are **detected from content**, filename is only a hint, and the
output language is the caller's choice.

```bash
subtidy verify movie.sr.srt movie.en.srt --src-lang auto --tgt-lang en
```

- **Detection** — writing system + length-weighted stop-word profiles + diacritic fingerprints.
  Measured 180/180 real `.en`/`.hr`/`.sr` files correct with no filename hint.
- **Mislabels** — `audit` reports `language-mismatch` when a `.en.srt` is actually Croatian, the class
  of error that silently poisons a translation pipeline.
- **Families** — hr/bs/sr are one family, so a mislabel inside it is not reported as an error.
- **Verification** — flags lines that still look like the source, and targets that never left it.

## Commands

```text
subtidy audit     PATH...  [--format text|json|sarif] [--out FILE] [--jobs N] [--fail-on N]
subtidy normalize PATH...  [--dry-run] [--jobs N] [--journal FILE] [--lock FILE]
                           [--output-dir DIR] [--no-backups] [--purge-backups]
subtidy verify    SRC TARGET [--strict] [--json] [--diff] [--src-lang L] [--tgt-lang L]
subtidy split     PATH...  [--max-cues N] [--retire] [--dry-run]
subtidy doctor    [ROOT...]                     # is this installation healthy?
subtidy serve     [--root PATH]... [--host H] [--port P]
```

Exit codes: `0` clean · `1` audit found more issues than `--fail-on`, lock held, or doctor failed ·
`3` verify found content problems · `4` verify found structural problems (missing target, marker).

Safe and CI-friendly:

```bash
subtidy doctor /media                          # installation + library sanity, exit 1 if broken
subtidy audit /media --format sarif --out audit.sarif   # GitHub code scanning
subtidy normalize /media --output-dir /tmp/clean        # never mutate the library
subtidy verify movie.en.srt movie.hr.srt --diff         # cue-level differences
subtidy split /media --max-cues 2500 --retire           # and stop pipelines picking the original
subtidy normalize /media --purge-backups                # drop months of .orig files
```

Bidi controls and zero-width marks are stripped from cue text; files over 64 MB are refused rather
than loaded (a 2 GB "subtitle" is an upstream bug).

Patterns: `crlf` · `markup` · `ass-override` · `html-entity` · `drawing-junk` · `empty-cue` ·
`duplicate-lines` · `bad-timing` · `overlap` · `no-letters-cue` · `long-line` · `oversize` ·
`undersized` · `mostly-duplicate` · `multilingual-cue` · `webvtt-not-srt` · `no-cues` ·
`unreadable` · `language-mismatch`

## Detection

`audit` is the fast signal, `verify` is the trustworthy one.

| call | cost | what it answers |
|---|---|---|
| `audit PATH...` | one read per file | which files are malformed, and how |
| `verify SRC TGT` | two reads | did this translation actually happen |

`--strict` adds the 1:1 cue-count and timing checks. Only use it for output produced in the same run:
applied to legacy files (regrouped by other tools) it flags **63 % of good work**. That number is why
the strict checks are opt-in and why it is a test in this repo.

## Design rules

Each one earned by a real incident:

1. **Never delete dialogue.** Long lines are wrapped, never truncated.
2. **Atomic writes.** Write beside the file, then `os.replace()` — a dropped network mount must never
   leave a half-written subtitle.
3. **Backups on first change** (`.orig`), never overwritten after.
4. **Idempotent.** A second `normalize` changes nothing.
5. **Lossless parsing.** Damaged cues are kept, not dropped: `audit` reports them, `normalize` repairs
   them. Dropping them at parse time silently loses dialogue.
6. **Conservative detection.** Vector paths need ≥6 numeric coordinates — a looser test ate captions
   such as `CQ493.`.
7. **Two levels of verification.** Lenient checks hold for any pair; 1:1 checks are opt-in.
8. **Read-only where it matters.** `audit` never writes; the service's `/normalize` defaults to dry run.

## Why not Subtitle Edit / srt-linter / srtool

| tool | covers | misses |
|---|---|---|
| [Subtitle Edit](https://github.com/subtitleedit/subtitleedit) (`seconv`) | ~380 formats, 39 fix rules | per-file; .NET/GUI-first; no inventory, no translation-aware verification |
| [srt-linter](https://github.com/furtidev/srt-linter) | detects issues in one file | detect only, no repair, no scan |
| [srtool](https://pypi.org/project/srtool-cli/) | shift/merge/clean one file | no backups policy, no verify |
| [srtkit](https://www.npmjs.com/package/@srtkit/cli) | SDH/speaker-label cleaning | content filtering, not integrity |
| Apify "Subtitle QC" | reading-speed compliance | paid per file, uploads media to a cloud |

`subtidy` adds the missing axis: **library-scale triage plus paired source↔translation verification**,
offline, dependency-free, safe by default.

## HTTP service

```console
$ subtidy serve --root /media/tv --port 8765
```

```http
GET  /health
GET  /audit                       # summary of the configured roots
GET  /audit?root=/media/tv        # summary of one root
POST /normalize {"paths": [], "dry_run": true}
POST /verify    {"src": "…", "target": "…", "strict": false}
POST /split     {"max_cues": 2500, "dry_run": true}
GET  /doctor                      # installation and root health
```

## Development

```bash
python3 -m venv .venv && .venv/bin/pip install coverage
PYTHONPATH=src .venv/bin/python -m coverage run -m unittest discover -s tests
.venv/bin/python -m coverage report      # gate: 95 %, actual: 100 %
```

No runtime dependencies, Python ≥ 3.10. CI runs the full suite plus the coverage gate on 3.10, 3.12
and 3.13. Repo conventions for agents live in [AGENTS.md](AGENTS.md) and `.agents/`.

## License

MIT
