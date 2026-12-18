# Architecture

subtidy is a stdlib-only Python package: a tolerant SRT model, text/encoding repair, script/stop-word language
detection, and three operations (`audit`, `normalize`, `verify`) plus `split` and an HTTP wrapper around the same
functions.

```
                    ┌──────────── cli.py / service.py ────────────┐
                    │                                             │
   .srt files ──► srt.parse ──► audit.audit_text ──► Report ──► JSON / text / SARIF
        │              │
        │              ├── normalize.normalize_text ──► srt.dump ──► atomic write (+ .orig)
        │              │        └── run.Lock / run.Journal
        │              └── verify.verify ──► structural/content problems ──► exit 3/4
        └── text.decode (UTF-8/16/32, cp1250/1252) + text.clean_text
             languages.detect (script → stop-words → diacritics)
```

## Modules

| module | responsibility |
|---|---|
| `srt.py` | parse/dump/wrap/split. Tolerant on input (missing index, missing ms, hours > 99, reversed timings kept), canonical on output |
| `text.py` | bytes→text for every encoding a converter emits; markup/override/entity/bidi/whitespace cleaning; ASS-drawing detection; size guard |
| `languages.py` | script detection, per-language stop-word profiles, diacritic scoring, families (latin/cyrillic/…), canonical names, inventory |
| `audit.py` | classify a file by pathology (read-only), aggregate counts, SARIF; parallel readers |
| `normalize.py` | repair in place or to `--output-dir`: markup, CRLF, drawings, duplicates, zero/overlap, wrapping, encoding; atomic write, `.orig` backup |
| `verify.py` | paired source↔target: empty cues, untranslated lines, same-language target, script leftovers; `--strict` adds cue count/timing; cue diff |
| `split.py` | break oversize files into `name.partN.srt`; optional retire of the original |
| `run.py` | advisory `Lock` (pid-based, stale locks reclaimed) and append-only `Journal` for resumable runs |
| `doctor.py` | installation sanity: Python version, cwd writability, language profiles, roots, dev tooling |
| `service.py` | stdlib HTTP service over audit/normalize/verify/split, JSON in/out, 1 MB body cap |
| `cli.py` | argument parsing and dispatch; the documented exit codes live here |

## Invariants

1. **Lossless parsing.** The parser never drops damage it can represent: reversed timings are kept and flagged,
   blocks it cannot understand are skipped (and reported as fewer cues) instead of aborting the run.
2. **Nothing is silently cut.** Long lines are wrapped, not truncated; a single word wider than the limit stays whole;
   a repaired cue may only lose empty/markup-only/drawing content.
3. **Writes are atomic and reversible.** `file.srt.subtidy-tmp` + `os.replace`; the first original is kept as
   `file.srt.orig` unless `--no-backups`. An older `.orig` is never overwritten.
4. **Runs are resumable and exclusive.** `--lock` refuses a second walk; a lock whose pid is gone is reclaimed.
   `--journal` skips files finished in an earlier run (dry runs do not consume it).
5. **Encoding repair is byte-based.** A file is rewritten when its decoded text needs repair **or** its bytes are not
   canonical UTF-8 (BOM, UTF-16, byte-order), because that is what players refuse.
6. **Detection is honest.** A language with no profile is reported as unknown and never used to claim a mismatch
   (`HONEST_SCOPE`); dual-language cues are only flagged across writing systems, because a Latin pair is
   indistinguishable from wrapped text without a language model.

## Data formats

- **Audit report** (JSON): `{"files": int, "files_with_issues": int, "issue_counts": {pathology: n},
  "reports": [{"path", "cues", "lang", "issues"}]}`; `--out` writes the full report, stdout prints the summary.
- **SARIF 2.1.0**: one result per issue, with a level map (`error` for structural damage, `warning`/`note` otherwise).
- **Normalize/split results** (JSON): counts plus `results[]` with per-file detail (`path`, `changed`, `written`;
  split: `src`, `parts[]`).
- **Verify result** (JSON): `src`, `target`, `ok`, `code`, `structural[]`, `content[]`, detected languages.

## Failure behaviour

- Unreadable file → `unreadable` issue (audit) or skipped (normalize/split), never a crash.
- Corrupt block → skipped by the parser; the rest of the file still works.
- Full disk / dropped mount → the atomic write fails and the original is untouched.
- Service: bad JSON/missing fields → 400; body over 1 MB → 413; unknown path → 404.
