<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="assets/logo-dark.svg">
    <img src="assets/logo.svg" alt="subtidy" width="400">
  </picture>
</p>

<p align="center">
  <strong>Find, fix and verify subtitle libraries — in any language, without losing dialogue.</strong><br>
  <sub>Zero dependencies · Python ≥ 3.10 · MIT</sub>
</p>

<p align="center">
  <a href="https://github.com/miomao656/subtidy/actions/workflows/ci.yml"><img alt="ci" src="https://github.com/miomao656/subtidy/actions/workflows/ci.yml/badge.svg"></a>
  <img alt="coverage" src="https://img.shields.io/badge/coverage-100%25%20statements%20%2B%20branches-brightgreen">
  <img alt="python" src="https://img.shields.io/badge/python-3.10%20%7C%203.12%20%7C%203.13-blue">
  <img alt="license" src="https://img.shields.io/badge/license-MIT-green">
</p>

---

Subtitle libraries rot quietly. Files pass through rips, converters, OCR passes and translation
tools, and each step leaves a trace — leftover markup, duplicated lines, broken timings, stub files,
and translated files that were never actually translated.

Most tools fix one file at a time. **subtidy treats the library as the unit**: it inventories what is
wrong across thousands of files, repairs what can be repaired safely, and verifies that a translation
really happened.

```console
$ subtidy audit /library
files: 12480, with issues: 9214
  crlf               6102
  markup             5840
  ass-override       4021
  duplicate-lines    3389
  overlap            1902
```

<details>
<summary><b>Contents</b></summary>

- [Install](#install)
- [Quick start](#quick-start)
- [Before and after](#before-and-after)
- [Commands](#commands)
- [What it detects](#what-it-detects)
- [Language agnostic](#language-agnostic)
- [Design rules](#design-rules)
- [Why not Subtitle Edit, srt-linter or srtool](#why-not-subtitle-edit-srt-linter-or-srtool)
- [HTTP service](#http-service)
- [Development](#development)
- [License](#license)

</details>

## Install

No package index, no account. Three ways, pick one:

```bash
# 1. straight from the GitHub release asset (add @v1.0.0 to pin)
pip install https://github.com/miomao656/subtidy/releases/download/v1.0.0/subtidy-1.0.0-py3-none-any.whl

# 2. from the git tag
pip install "git+https://github.com/miomao656/subtidy.git@v1.0.0"

# 3. from a clone, without installing anything
git clone https://github.com/miomao656/subtidy && cd subtidy
PYTHONPATH=src python3 -m subtidy.cli --version
```

Every release publishes `subtidy-X.Y.Z-py3-none-any.whl`, `subtidy-X.Y.Z.tar.gz` and `SHA256SUMS.txt`
as release assets, so a mirror or an offline host can verify what it installs:

```bash
gh release download v1.0.0 --repo miomao656/subtidy --pattern "*" --dir subtidy-1.0.0
cd subtidy-1.0.0 && sha256sum -c SHA256SUMS.txt
```

`gh release download` goes through the API and is authoritative. Plain `curl` against the
`/releases/download/...` URL is CDN-backed, and for a few minutes after an asset is re-uploaded it can
still serve the previous bytes — if a checksum fails, wait a moment or use `gh`, don't assume tampering.

Check that the installation can do its job:

```console
$ subtidy doctor /library
{
 "ok": true,
 "checks": [
  {"check": "python",             "ok": true, "detail": "3.13.18",        "fatal": true},
  {"check": "version",            "ok": true, "detail": "0.3.0",          "fatal": false},
  {"check": "working directory",  "ok": true, "detail": "/home/user",     "fatal": true},
  {"check": "language profiles",  "ok": true, "detail": "27 languages",   "fatal": false},
  {"check": "root /library",      "ok": true, "detail": "readable",       "fatal": false}
 ]
}
```

## Quick start

Three commands cover most of the work:

```bash
# 1. what is wrong? (read-only, never writes)
subtidy audit /library

# 2. repair it (atomic writes, .orig backups, idempotent)
subtidy normalize /library --jobs 8

# 3. did this translation actually happen?
subtidy verify example.en.srt example.hr.srt
```

Rehearse a repair before committing to it:

```bash
subtidy normalize /library --dry-run
```

## Before and after

A cue as converters tend to leave it — markup, an override block, a duplicated line, a zero-length
timing:

```text
1
00:00:01,000 --> 00:00:02,500
<font face="SomeFont" size="30">{\i1}Line one{\i0}</font>

2
00:00:02,500 --> 00:00:02,500
Line two

3
00:00:03,000 --> 00:00:04,000
Line two
```

After `subtidy normalize`:

```text
1
00:00:01,000 --> 00:00:02,500
Line one

2
00:00:02,500 --> 00:00:04,000
Line two
```

Markup gone, the empty cue given a real duration, the repeated line merged into one span — and
**nothing is truncated**: over-long lines are wrapped, never cut.

## Commands

| command | purpose | writes? |
|---|---|:--:|
| `audit PATH…` | classify every `.srt` by pathology; text, JSON or SARIF | no |
| `normalize PATH…` | repair in place, or emit cleaned copies with `--output-dir` | yes |
| `verify SRC TARGET` | compare a translation with its source | no |
| `split PATH…` | cut oversize files into `*.partN.srt` | yes |
| `doctor [ROOT…]` | check the installation and the library roots | no |
| `serve` | the same operations over HTTP | yes |

```text
subtidy audit     PATH...  [--format text|json|sarif] [--out FILE] [--jobs N] [--fail-on N]
subtidy normalize PATH...  [--dry-run] [--jobs N] [--journal FILE] [--lock FILE]
                           [--output-dir DIR] [--no-backups] [--purge-backups]
subtidy verify    SRC TARGET [--strict] [--json] [--diff] [--src-lang L] [--tgt-lang L]
subtidy split     PATH...  [--max-cues N] [--retire] [--dry-run]
subtidy doctor    [ROOT...]
subtidy serve     [--root PATH]... [--host H] [--port P]
```

Exit codes: `0` clean · `1` audit above `--fail-on`, lock held, or doctor unhealthy ·
`3` verify content problems · `4` verify structural problems.

<details>
<summary><b>Library maintenance recipes</b></summary>

```bash
# monitoring: fail the job only when the bad-file count grows past a threshold
subtidy audit /library --jobs 8 --fail-on 5

# CI: SARIF feeds GitHub code scanning
subtidy audit /library --format sarif --out audit.sarif

# safe mode: write cleaned copies, never mutate the library
subtidy normalize /library --output-dir /tmp/clean

# resumable, single-writer run over a slow network mount
subtidy normalize /library --jobs 8 --journal .subtidy.journal --lock .subtidy.lock

# break files a pipeline refuses, and retire the oversize original
subtidy split /library --max-cues 2500 --retire

# housekeeping
subtidy normalize /library --purge-backups
```

</details>

## What it detects

**Reported by `audit`** (and by `--format json|sarif`):

| category | patterns |
|---|---|
| encoding | `crlf` |
| markup | `markup`, `ass-override`, `html-entity`, `drawing-junk` |
| structure | `no-cues`, `webvtt-not-srt`, `empty-cue`, `duplicate-lines`, `multilingual-cue` |
| timing | `bad-timing`, `overlap` |
| size | `oversize`, `undersized` |
| language | `language-mismatch`, `no-letters-cue`, `foreign-script-cue` |
| quality | `long-line`, `mostly-duplicate`, `unreadable` |

**Repaired by `normalize`** — reported in its `fixes` counters:

| fix | what it does |
|---|---|
| `encoding` | rewrites a file whose bytes are wrong even when the text is clean (BOM, UTF‑16, cp1250) |
| `crlf` | normalises line endings to `\n` |
| `markup`, `ass-override`, `html-entity` | strips formatting that is not dialogue |
| `drawing-junk`, `empty-cue` | drops cues that carry no text |
| `duplicate-lines` | merges a line repeated in consecutive cues into one span |
| `zero-duration`, `overlap` | gives empty cues a duration and clamps overlaps |
| `long-line` | wraps over-long lines (never truncates) |

`foreign-script-cue` means a cue is written in a different writing system from the rest of the file —
an English episode that keeps the odd Japanese attack name. It is not a dual-language cue: the cue is
entirely in another script, and a translation pipeline will fail on it. `verify` catches the mirror case:
a target that still contains lines in the source's script.

`audit` is the fast signal; `verify` is the trustworthy one:

| call | cost | answers |
|---|---|---|
| `audit PATH…` | one read per file | which files are malformed, and how |
| `verify SRC TGT` | two reads | did this translation actually happen |

`--strict` adds 1:1 cue-count and timing checks. Use it only for output produced in the same run:
against legacy files regrouped by other tools it flags the majority of good work. That number is why
the strict checks are opt-in — and why it is a test in this repository.

## Language agnostic

Nothing assumes a language. Inputs are **detected from content**, a filename is only a hint, and the
output language is the caller's choice.

```bash
# source language detected from the file; target handed in explicitly
subtidy verify example.sr.srt example.en.srt --src-lang auto --tgt-lang en

# cue-level differences, when counts alone are not enough
subtidy verify example.en.srt example.hr.srt --diff
```

- **Detection** — writing system, length-weighted stop-word profiles and diacritic fingerprints.
  Short fragments may honestly come back as `latin-unknown`; whole files are reliable.
- **Mislabels** — `audit` reports `language-mismatch` when `example.en.srt` is not English, the class
  of error that silently poisons a translation pipeline.
- **Families** — mutually intelligible languages (for example the south-slavic group) are one family,
  so a mislabel inside it is not reported as an error.
- **Verification** — flags lines that still look like the source, and targets that never left it.

## Design rules

Each rule exists because skipping it caused damage somewhere:

1. **Never delete dialogue.** Over-long lines are wrapped, never truncated.
2. **Atomic writes.** Write beside the file, then `os.replace()` — a dropped network mount must never
   leave a half-written subtitle.
3. **Backups on first change** (`.orig`), never overwritten afterwards.
4. **Idempotent.** A second `normalize` changes nothing.
5. **Lossless parsing.** Damaged cues are kept, not dropped: `audit` reports them and `normalize`
   repairs them. Dropping them at parse time silently loses dialogue.
6. **Conservative detection.** A vector-path test needs several numeric coordinates, so captions that
   merely look code-like (short alphanumeric codes) survive.
7. **Two levels of verification.** Lenient checks hold for any pair; 1:1 checks are opt-in.
8. **Read-only where it matters.** `audit` never writes; the service's `/normalize` defaults to dry run.

## Why not Subtitle Edit, srt-linter or srtool

| tool | covers | misses |
|---|---|---|
| [Subtitle Edit](https://github.com/subtitleedit/subtitleedit) (`seconv`) | ~380 formats, rule-based fixes | per-file; .NET/GUI-first; no inventory, no translation-aware verification |
| [srt-linter](https://github.com/furtidev/srt-linter) | detects issues in one file | detect only, no repair, no scan |
| [srtool](https://pypi.org/project/srtool-cli/) | shift/merge/clean one file | no backup policy, no verification |
| [srtkit](https://www.npmjs.com/package/@srtkit/cli) | SDH / speaker-label cleaning | content filtering, not integrity |
| hosted QC services | reading-speed compliance | paid per file, media leaves your machine |

subtidy adds the missing axis: **library-scale triage plus paired source↔translation verification**,
offline, dependency-free and safe by default.

## HTTP service

```console
$ subtidy serve --root /library --port 8765
```

| endpoint | method | body |
|---|---|---|
| `/health` | GET | — |
| `/doctor` | GET | — |
| `/audit` | GET | `?root=PATH` optional |
| `/normalize` | POST | `{"paths": [], "dry_run": true}` |
| `/verify` | POST | `{"src": "…", "target": "…", "strict": false}` |
| `/split` | POST | `{"max_cues": 2500, "dry_run": true}` |

Mutating endpoints default to `dry_run: true`; unknown paths return `404`, bad input `400`.

## Development

```bash
python3 -m venv .venv && .venv/bin/pip install coverage
PYTHONPATH=src .venv/bin/python -m coverage run -m unittest discover -s tests
.venv/bin/python -m coverage report        # gate 95 % · actual 100 %
```

No runtime dependencies, Python ≥ 3.10. CI runs the suite and the coverage gate on 3.10, 3.12 and
3.13. Repository conventions for agents live in [AGENTS.md](AGENTS.md) and [`.agents/`](.agents/).

## Stability

`1.0.0` means the surface below will not break within the 1.x series:

- **commands and flags** — long-form flags are stable; positionals keep their order
- **exit codes** — `0` clean, `1` audit above `--fail-on` / lock held / doctor unhealthy,
  `3` verify content problems, `4` verify structural problems
- **pathology patterns** — new ones may be added, existing names will not be renamed or removed
- **JSON report shape** — `files`, `files_with_issues`, `issue_counts`, and per-file
  `path`/`cues`/`lang`/`issues`; keys may be added, existing meanings will not change
- **HTTP endpoints** — `/health`, `/doctor`, `/audit`, `/normalize`, `/verify`, `/split`

Anything that must change is announced one minor version ahead and removed only in a major.

## License

MIT. The logo lives in [`assets/`](assets) — edit the SVG, re-render the PNG. Changes are listed in
[CHANGELOG.md](CHANGELOG.md).
