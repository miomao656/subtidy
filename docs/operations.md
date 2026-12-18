# Operating subtidy on a real library

## The safe loop

```bash
subtidy audit /library --out baseline.json          # 1. measure, change nothing
subtidy normalize /library --dry-run                # 2. see exactly what would change
subtidy normalize /library --lock /library/.subtidy.lock \
                            --journal /library/.subtidy.journal   # 3. repair, resumable
subtidy normalize /library --purge-backups          # 4. drop .orig files once you are happy
subtidy audit /library --out after.json             # 5. prove the delta
```

Everything in step 2–3 is atomic; a killed run leaves originals intact and resumes from the journal.

## Large libraries and network mounts

- `--jobs 4` parallelises readers/writers. Results are identical to serial runs; the win is on NFS/SMB.
- Use `--journal` for hour-long walks: a re-run skips finished paths (dry runs never consume the journal).
- Use `--lock` so a cron run and a manual run cannot overlap. A lock whose recorded pid is gone is reclaimed
  automatically — a crashed run does not block the tree forever.
- `--output-dir cleaned/` is the low-risk mode: originals untouched, no backups, easy to diff and discard.

## Backups and disk use

`normalize` keeps the **first** original as `file.srt.orig` and never overwrites an older backup. That means a repair
can be reverted (`mv file.srt.orig file.srt`) and repeated runs do not grow the library. Backups are typically
~1× the library size; `--purge-backups` removes them when the result is accepted. `--no-backups` skips them for
read-only media or when you already snapshot the tree.

## Pipelines and CI

- `subtidy audit lib --format sarif > subtidy.sarif` uploads to GitHub code scanning.
- Gate a job with `subtidy audit lib --fail-on 0` (any issue) or a budget (e.g. `--fail-on 50`).
- `subtidy verify src tgt` returns `3` for content problems and `4` for structural ones — branch on the code, and
  read the JSON (`--json`) for the list.
- Translation pipelines: call `verify --json` after a translation step and reject the file when `ok` is false;
  use `--diff` only for the human fixing it.

## HTTP service

```bash
./install.sh --systemd /library          # systemd --user, 127.0.0.1:8765
curl -s 127.0.0.1:8765/health
curl -s '127.0.0.1:8765/audit?root=/library'
curl -s -X POST 127.0.0.1:8765/normalize -H 'content-type: application/json' \
     -d '{"paths":["/library"], "dry_run": true}'
```

- Defaults are read-only: normalize defaults to `dry_run: true`.
- Body limit 1 MB; JSON only; unknown paths 404.
- No auth: bind `127.0.0.1`, use a reverse proxy (or an SSH tunnel) for remote access.
- Do not point two hosts at one library over a network mount and write to it simultaneously; use one owner host.

## Performance notes

- Auditing is dominated by file reads; `--jobs` scales nearly linearly on network mounts.
- The language detector is stop-word/script based (no models), so detection cost is negligible per file.
- All readers enforce a 64 MB per-file byte guard: `audit` reports `oversize-file`, `normalize`/`split` skip the file,
  and `verify`/`diff` report an unreadable/oversized input. Override the limit in direct library calls with
  `text.read_text(path, max_bytes=...)`; split oversize *cue counts* with `subtidy split --max-cues 2500`.

## Troubleshooting

| symptom | cause / fix |
|---|---|
| `webvtt-not-srt` | a `.vtt` renamed to `.srt`; convert it properly, subtidy will not guess the VTT format |
| `language-mismatch` on a good file | the filename suffix is a hint only; rename, or pass `--src-lang/--tgt-lang` to verify |
| normalize changes nothing but audit reports `long-line` | the line fits after wrapping, or it is a single word wider than the limit (never cut) |
| `another run holds the lock` | a live pid owns it; wait, or remove the file if you know the process is gone (stale pids are reclaimed automatically) |
| service 400 | send JSON with the documented fields; check the path matches an endpoint |
| service 413 | request body over 1 MB — pass a path, not file contents |
| `.orig` files everywhere | `subtidy normalize … --purge-backups` |
| verify says "target still looks like X" | the translation did not happen (or the target really is the source language) |
