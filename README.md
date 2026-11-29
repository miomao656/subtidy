# subtidy

**Find, fix and verify subtitle-library pathologies — without losing dialogue.**

Subtitle libraries rot. Files pass through converters, rips, OCR passes and translation tools,
and each stage leaves a trace: leftover `<font face="…">` markup, ASS override blocks,
karaoke-duplicated lines, zero-duration cues, subtitle timings that overlap, and whole files that
claim to be Croatian while still being English.

`subtidy` treats that as a **library problem, not a per-file problem**. It classifies the whole
library, repairs what can be repaired safely, and verifies translations against their sources.

```
subtidy audit      /media/tv /media/movies          # classify everything, change nothing
subtidy normalize  /media/tv /media/movies          # repair in place, .orig backups, atomic writes
subtidy verify     movie.en.srt movie.hr.srt        # is this translation trustworthy?
subtidy serve --root /media/tv --port 8765          # same three over HTTP
```

A 23 000-file library is I/O-bound, so both bulk commands take `--jobs`:

```
subtidy audit     /media --jobs 8 --fail-on 0        # cron/monitoring: exit 1 past N bad files
subtidy normalize /media --jobs 8 --dry-run          # rehearse before writing anything
```

`--fail-on N` makes `audit` usable as a monitoring probe: exit 1 only when more than N files have
problems, so a slow drift toward rot does not page anyone while a regression does.

**Test coverage: 100 % of statements** (368 statements, 63 tests, gate at 95 % in CI on Python
3.10 / 3.12 / 3.13).

## Why not Subtitle Edit / srt-linter / srtool?

Those are good tools and each covers a slice of this:

| tool | what it does | what it does not do |
|---|---|---|
| [Subtitle Edit](https://github.com/subtitleedit/subtitleedit) (`seconv`) | converts ~380 formats, 39 "fix common errors" rules | per-file; GUI-first .NET; no library inventory, no translation-aware verification |
| [srt-linter](https://github.com/furtidev/srt-linter) | detects issues in one file, TUI | detect only, single file, no repair |
| [srtool](https://pypi.org/project/srtool-cli/) | shift/merge/clean one file | no inventory, no backups policy, no verification |
| [srtkit](https://www.npmjs.com/package/@srtkit/cli) | cleans SDH/speaker labels/music cues | content filtering, not integrity |
| Apify "Subtitle QC" actors | reading speed / CPS compliance reports | paid per file, uploads media to a cloud |

`subtidy` adds the missing axis: **library-scale triage plus paired source↔translation verification**,
offline, dependency-free (stdlib only), safe by default.

## Design rules (each one earned by a real incident)

1. **Never delete dialogue.** Long lines are *wrapped*, never truncated.
2. **Atomic writes.** Write beside the file and `os.replace()`; a dropped network mount must never
   leave a half-written subtitle.
3. **Backups on first change** (`.orig`), never overwritten afterwards.
4. **Idempotent.** Running `normalize` twice changes nothing the second time.
5. **Conservative detection.** A vector-path test that needs ≥6 numeric coordinates — the looser
   version ate real captions like `CQ493.`.
6. **Verification has two levels.** Lenient checks hold for every pair (empty cues, untranslated
   lines, partial markers). Strict checks (1:1 cue count and timings) only for output produced in
   the same run — applied to legacy files they flag 63 % of good work.
7. **Read-only by default where it matters.** `audit` never writes; `serve`'s `/normalize` defaults
   to `dry_run: true`.

## What it detects

`crlf` · `markup` · `ass-override` · `html-entity` · `drawing-junk` · `empty-cue` ·
`duplicate-lines` · `bad-timing` · `overlap` · `no-letters-cue` · `long-line` · `oversize` ·
`mostly-duplicate` · `no-cues` · `unreadable`

## Install

```bash
pip install subtidy            # from this repo: pip install .
# or run without installing
PYTHONPATH=src python3 -m subtidy.cli audit /media
```

## Service

```
GET  /health
GET  /audit                          # summary of the configured roots
GET  /audit?root=/media/tv           # summary of one root
POST /normalize {"paths": [...], "dry_run": true}
POST /verify    {"src": "...", "target": "...", "strict": false}
```

## Development

```bash
PYTHONPATH=src python3 -m unittest discover -s tests -v
```

The test suite pins every rule above with a fixture: markup, drawing junk, zero-duration,
overlap, duplicate runs, long-line wrapping, idempotency, atomicity, untranslated detection,
lenient-vs-strict verification.

## License

MIT
