# Design, comparison and stability

Why subtidy exists, what it detects, the rules it follows, how it compares to the alternatives, and what 1.x
promises.

## What it detects

**Reported by `audit`** (and by `--format json|sarif`):

| category | patterns |
|---|---|
| encoding | `crlf` |
| markup | `markup`, `ass-override`, `html-entity`, `drawing-junk` |
| structure | `no-cues`, `webvtt-not-srt`, `empty-cue`, `duplicate-lines`, `malformed-block`, `multilingual-cue` |
| timing | `bad-timing`, `overlap` |
| size | `oversize`, `oversize-file`, `undersized` |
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
5. **Lossless parsing.** Damaged *timings* are kept, not dropped: reversed or zero-duration cues are represented
   and `audit` reports them; `normalize` repairs them. Blocks with no parseable timing line are reported as
   `malformed-block` and `normalize` skips the whole file, so dialogue is never silently dropped.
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
