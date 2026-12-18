<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="assets/logo-dark.svg">
    <img src="assets/logo.svg" alt="subtidy" width="150">
  </picture>
</p>

# subtidy

**Find, fix and verify subtitle libraries — in any language, without losing dialogue.**
Zero dependencies · Python ≥ 3.10 · stdlib only · MIT.

```bash
subtidy audit /library                      # what is wrong, across thousands of files
subtidy normalize /library --dry-run        # what would change (nothing is written)
subtidy normalize /library                  # repair atomically, keep .orig backups
subtidy verify movie.en.srt movie.hr.srt    # did the translation actually happen?
```

[![ci](https://github.com/miomao656/subtidy/actions/workflows/ci.yml/badge.svg)](https://github.com/miomao656/subtidy/actions/workflows/ci.yml)
![coverage](https://img.shields.io/badge/coverage-100%25%20statements%20%2B%20branches-brightgreen)
![python](https://img.shields.io/badge/python-3.10%20%7C%203.12%20%7C%203.13-blue)
![license](https://img.shields.io/badge/license-MIT-green)

Most subtitle tools fix one file at a time. **subtidy treats the library as the unit**: it inventories what is wrong,
repairs what can be repaired safely, and verifies that a translation really happened — over thousands of files.

## Install

One command, no package index:

```bash
./install.sh                 # latest GitHub release wheel; checksum-verified when `gh` is available
./install.sh v1.1.5          # pin a release
./install.sh --systemd /library   # also serve it over HTTP on 127.0.0.1:8765
```

Or install directly:

```bash
pip install https://github.com/miomao656/subtidy/releases/download/v1.1.5/subtidy-1.1.5-py3-none-any.whl
pip install "git+https://github.com/miomao656/subtidy.git@v1.1.5"
```

Every release ships `subtidy-X.Y.Z-py3-none-any.whl`, `subtidy-X.Y.Z.tar.gz` and `SHA256SUMS.txt`. Verify offline
installs with `gh release download v1.1.5 --repo miomao656/subtidy --pattern "*"` and `sha256sum -c SHA256SUMS.txt`
(plain `curl` on the download URL is CDN-backed and can briefly serve previous bytes after a re-upload).

Check that the installation can do its job:

```console
$ subtidy doctor /library
{"ok": true, "checks": [
  {"check": "python", "ok": true, "detail": "3.13.18", "fatal": true},
  {"check": "version", "ok": true, "detail": "1.1.5", "fatal": false},
  {"check": "language profiles", "ok": true, "detail": "31 languages", "fatal": false},
  {"check": "root /library", "ok": true, "detail": "readable", "fatal": false}]}
```

## What you get

- **`audit`** — one pass over a library: markup, ASS overrides, CRLF, duplicate runs, broken/overlapping timings,
  empty cues, stub and oversize files, WebVTT-masquerading-as-SRT, language mismatches, foreign-script and
  dual-language cues. Text, JSON or **SARIF** (GitHub code scanning).
- **`normalize`** — atomic repairs with `.orig` backups, idempotent, resumable (`--journal`) and exclusive
  (`--lock`, stale locks reclaimed). Markup/entities/bidi stripped, CRLF fixed, drawings dropped, duplicates merged,
  long lines wrapped (never cut), zero/overlap timing repaired, wrong encodings rewritten as UTF-8.
- **`verify`** — lenient by default (empty cues, untranslated lines, same-language target, script leftovers);
  `--strict` adds cue-count and start/end timing equality. Cue-level `--diff` for the person fixing it.
- **`split`** — break files a pipeline refuses into `name.partN.srt`, optionally retiring the original.
- **HTTP service** — the same operations over `GET /health|/doctor|/audit` and `POST /normalize|/verify|/split`,
  read-only by default, 1 MB body cap, no auth (bind localhost).

## Commands

| command | does | key flags |
|---|---|---|
| `audit PATH...` | read-only pathology inventory | `--json`, `--out FILE`, `--format sarif`, `--jobs N`, `--fail-on N` |
| `normalize PATH...` | repair in place | `--dry-run`, `--journal`, `--lock`, `--output-dir`, `--no-backups`, `--purge-backups`, `--jobs` |
| `verify SRC TGT` | translation sanity | `--strict`, `--json`, `--diff`, `--src-lang`, `--tgt-lang` |
| `split PATH...` | part an oversize file | `--max-cues`, `--dry-run`, `--retire` |
| `doctor [ROOT...]` | installation sanity | — |
| `serve` | HTTP API | `--root` (repeatable), `--host`, `--port` |

Exit codes: `0` clean · `1` audit above `--fail-on` / lock held / doctor unhealthy · `3` verify content problems ·
`4` verify structural problems.

## Language agnostic

Detection is script + stop-word + diacritic based (no models, no downloads): 31 language profiles, Latin/Cyrillic/Arabic/
CJK scripts, ISO-2/ISO-3 names, filename hints. A language with no profile is reported as unknown instead of guessed,
and comparison is family-aware (a Croatian file is never "actually French"). Dual-language cues are flagged only
across writing systems — a Latin pair is indistinguishable from wrapped text without a language model.

## Docs

| doc | contents |
|---|---|
| [ONBOARDING.md](ONBOARDING.md) | five-minute paths (first look, repair, verify, serve) + verify checklist |
| [docs/diagrams/onboarding.html](docs/diagrams/onboarding.html) | illustrated flow: install → doctor → audit → normalize → verify → split |
| [USE-CASES.md](USE-CASES.md) | supported contract: 65 use cases → the test proving each |
| [docs/commands.md](docs/commands.md) | every command, flag, exit code and JSON shape |
| [docs/architecture.md](docs/architecture.md) | modules, invariants, encodings, failure behaviour |
| [docs/operations.md](docs/operations.md) | large libraries, network mounts, backups, CI, service, troubleshooting |
| [docs/design.md](docs/design.md) | pathologies, design rules, why not Subtitle Edit/srt-linter/srtool, 1.x stability |
| [CHANGELOG.md](CHANGELOG.md) | version history |

## Development

```bash
python3 -m venv .venv && .venv/bin/pip install coverage
PYTHONPATH=src .venv/bin/python -m coverage run -m unittest discover -s tests
.venv/bin/python -m coverage report        # gate 95 % · actual 100 %
```

**239 tests, 100 % statements and branches**, CI on Python 3.10/3.12/3.13. Repository conventions for agents live in
[AGENTS.md](AGENTS.md) and [`.agents/`](.agents/). No runtime dependencies.

MIT licensed.
