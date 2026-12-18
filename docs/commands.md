# Command reference

Global: `subtidy --version`, `subtidy --help`, `subtidy <command> --help`.

Exit codes (stable for 1.x): `0` clean · `1` audit above `--fail-on` / lock held / doctor unhealthy ·
`3` verify content problems · `4` verify structural problems.

## audit — read-only inventory

```bash
subtidy audit PATH... [--json] [--out FILE] [--format text|json|sarif]
                     [--jobs N] [--fail-on N]
```

| flag | meaning |
|---|---|
| `--format sarif` | SARIF 2.1.0 for GitHub code scanning |
| `--json` | summary JSON on stdout (full report with `--out`) |
| `--out FILE` | write the complete report (includes `reports[]`) |
| `--jobs N` | parallel readers; identical result, worth it on network mounts |
| `--fail-on N` | exit 1 only when more than N files have issues |

Pathologies: `crlf`, `markup`, `ass-override`, `html-entity`, `drawing-junk`, `empty-cue`, `no-letters-cue`,
`oversize`, `oversize-file`, `undersized`, `mostly-duplicate`, `duplicate-lines`, `bad-timing` (reversed or zero duration), `overlap`, `long-line`, `malformed-block`, `multilingual-cue`,
`foreign-script-cue`, `language-mismatch`, `webvtt-not-srt`, `no-cues`, `unreadable`.

## normalize — repair

```bash
subtidy normalize PATH... [--dry-run] [--jobs N] [--journal FILE] [--output-dir DIR]
                          [--no-backups] [--purge-backups] [--lock FILE]
```

Default is **in place with `.orig` backups**. Always start with `--dry-run`. JSON result:

```json
{"files": 3, "changed": 2, "fixes": {"markup": 2, "crlf": 1},
 "skipped_by_journal": 0, "dry_run": false,
 "results": [{"path": "...", "changed": ["markup"], "cues_before": 120, "cues_after": 120, "written": true}]}
```

`--purge-backups` deletes `*.orig` and exits. `--output-dir` never touches the original and keeps no backups;
it preserves relative subdirectories and adds `__2`, `__3`, … suffixes when two inputs would collide.
Files containing blocks without a parseable timing line are skipped with `skipped_malformed` and a per-file
`skipped: "malformed-block"` result; audit reports `malformed-block`.

## verify — translation sanity

```bash
subtidy verify SRC TARGET [--strict] [--json] [--diff] [--src-lang CODE] [--tgt-lang CODE]
```

- lenient (default): missing/incomplete target, empty cues, untranslated lines, same-language target, script leftovers.
- `--strict`: additionally cue count and start/end timing equality (only valid for output produced 1:1 from the source).
- `--diff`: cue-level `source`/`target` rows (up to 50).

JSON: `{"src", "target", "strict", "src_lang", "target_lang", "ok", "code", "structural": [...], "content": [...]}`.

## split — pipeline limits

```bash
subtidy split PATH... [--max-cues N] [--dry-run] [--retire]
```

Writes `name.partN.srt` beside each oversize file (never modifies the original unless `--retire`, which renames it
to `name.srt.split-source`). JSON result includes `results[]` with the written part paths.

## doctor — is this install able to work?

```bash
subtidy doctor [ROOT...]
```

Checks Python ≥ 3.10, version, cwd writability, language profile count, each root readable and containing `.srt`,
and notes dev tooling. `{"ok": bool, "checks": [{check, ok, detail, fatal}]}`; exit 1 when a fatal check fails.

## serve — HTTP service

```bash
subtidy serve [--root DIR ...] [--host 127.0.0.1] [--port 8765]
```

| endpoint | body / query | notes |
|---|---|---|
| `GET /health` | — | version + configured roots |
| `GET /doctor` | — | doctor JSON |
| `GET /audit` | `?root=PATH` | query root overrides configured roots; summary JSON |
| `POST /normalize` | `{"paths": [...], "dry_run": true}` | defaults to dry-run |
| `POST /verify` | `{"src", "target", "strict"}` | same result as the CLI |
| `POST /split` | `{"paths", "max_cues", "dry_run"}` | includes written part paths |

Bodies are JSON objects, capped at 1 MB (413 above); `paths` must be a list of strings, booleans must be JSON
booleans, and `max_cues` must be a positive integer — invalid shapes return 400. Unknown paths return 404. The
service has no authentication — bind localhost or put it behind a reverse proxy with auth.

CLI `audit`, `normalize` and `split` exit 1 with a JSON `path does not exist` error when any input path is missing,
so a typo cannot look like a clean zero-file run.
