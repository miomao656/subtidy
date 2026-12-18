# Onboarding — from install to a clean library

`subtidy` treats a subtitle **library** as the unit: audit what is wrong, repair what is safe, verify that a
translation really happened. Pick the track that matches the job.

```mermaid
flowchart LR
  A[install<br/>install.sh] --> B[doctor<br/>can it read the library?]
  B --> C[audit<br/>what is wrong]
  C --> D[normalize --dry-run<br/>what would change]
  D --> E[normalize<br/>backups + atomic writes]
  E --> F[verify<br/>translation sane?]
  F --> G[split<br/>pipeline limits]
```

The illustrated flow is in [docs/diagrams/onboarding.html](docs/diagrams/onboarding.html).

## Track A — first look (2 minutes, read-only)

```sh
./install.sh                     # latest release wheel, checksum-verified when gh is available
subtidy doctor ~/media           # python, cwd, language profiles, readable root
subtidy audit ~/media            # counts by pathology; nothing is modified
subtidy audit ~/media --format json --out report.json   # machine-readable, keep forever
```

Nothing on disk changes in this track.

## Track B — repair a library (safe, resumable)

```sh
subtidy normalize ~/media --dry-run                  # exactly what would change, per file
subtidy normalize ~/media --lock ~/media/.subtidy.lock --journal ~/media/.subtidy.journal
subtidy normalize ~/media --purge-backups            # later: drop the .orig files
```

- Every write is atomic (`.subtidy-tmp` + rename) and keeps `file.srt.orig` unless `--no-backups`.
- `--journal` makes a crashed run resumable; `--lock` refuses a second concurrent walk.
- `--output-dir cleaned/` writes copies instead of touching the library.
- A crashed run's lock is reclaimed automatically (its pid is gone).

## Track C — verify a translation

```sh
subtidy verify movie.en.srt movie.hr.srt            # lenient: empty cues, untranslated lines, script leftovers
subtidy verify movie.en.srt movie.hr.srt --strict   # + cue counts and timings must match
subtidy verify movie.en.srt movie.hr.srt --diff     # cue-level differences for the person fixing it
```

Exit codes: `0` ok, `3` content problems, `4` structural problems (missing file, `.incomplete` marker).

## Track D — serve it over HTTP

```sh
./install.sh --systemd ~/media    # systemd --user unit on 127.0.0.1:8765
curl -s 127.0.0.1:8765/health
subtidy serve --root ~/media --port 8765     # foreground alternative
```

The service is read-only by default: `POST /normalize` defaults to `dry_run: true`. It binds to localhost; put it
behind your own auth if you expose it.

## Verify checklist

| check | expected |
|---|---|
| `subtidy --version` | the version you installed |
| `subtidy doctor ~/media` | `"ok": true`, a real language count, root readable |
| `subtidy audit ~/media --format json` | `files`, `files_with_issues`, `issue_counts` |
| `subtidy normalize --dry-run` | `changed` counts, no files written |
| `subtidy normalize` twice | second run changes nothing (idempotent) |
| `subtidy verify` on a good pair | `ok`, exit 0 |

## Troubleshooting

| symptom | fix |
|---|---|
| `no-cues` on a `.srt` | it is probably WebVTT renamed — audit reports `webvtt-not-srt`; convert properly |
| `language-mismatch` on a clean file | the filename hint only breaks near-ties; rename the file or pass a language in `verify` |
| a repair you did not expect | `normalize --dry-run` first; every change is listed with its pathology |
| `.orig` files everywhere | `subtidy normalize … --purge-backups` |
| "another run holds the lock" | wait, or check the pid inside the lock file; a dead pid is reclaimed |
| service returns 400 | send JSON (`src`/`target`, `paths`) with `Content-Type: application/json` |
| huge file | `subtidy split --max-cues 2500`; the original is untouched unless `--retire` |
