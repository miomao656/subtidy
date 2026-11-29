# Project profile — subtidy

## Identity

| | |
|---|---|
| package | `subtidy` **1.0.0** — stable surface promised for the 1.x series |
| runtime | Python ≥ 3.10, **no runtime dependencies** |
| entry points | `subtidy` console script (`subtidy.cli:main`), `python -m subtidy.cli` |
| consumers | the homelab subtitle pipeline (`/usr/local/bin/subs-plan`), CI, humans |

## Layout

- `src/subtidy/` — one module per concern (see AGENTS.md for the map)
- `tests/` — `unittest`, no pytest; fixtures live in `tests/fixtures/`
- `.agents/` — agent-facing docs: rules, skills, commands
- `.github/workflows/ci.yml` — tests + coverage gate on 3 Pythons
- `.github/workflows/publish.yml` — trusted publishing on release

## Invariants

1. **Zero runtime dependencies.** stdlib only. A dependency needs a strong argument and a replacement.
2. **Lossless parsing.** `srt.parse` never silently drops a cue; damaged timings are represented.
3. **Atomic writes.** `normalize`/`split` write `*.subtidy-tmp` and `os.replace()`.
4. **Idempotence.** A second run of `normalize` is a no-op.
5. **Read-only commands.** Only `normalize`, `split` and the service's mutating endpoints write.
6. **Stable public surface.** Pattern names and exit codes (0/1/3/4) are API for consumers.
7. **100 % coverage** of `src/subtidy` (statements and branches).

## Release state

`1.0.0` is the first stable release: commands, flags, exit codes, pathology pattern names
and the JSON report shape are frozen for 1.x (README §Stability). A change to any of them needs a
minor deprecation cycle, not a patch.

## Gates

```bash
PYTHONPATH=src python3 -m unittest discover -s tests -v
PYTHONPATH=src python3 -m coverage run -m unittest discover -s tests && python3 -m coverage report
PYTHONPATH=src python3 -m subtidy.cli --version
```

## Assets

- `assets/logo*.svg` — the mark and wordmark (light/dark variants); `assets/logo-mark.png` for
  package metadata. Always edit the SVG and re-render, never the PNG.

## Tooling

- Python 3.10–3.13 (CI matrix), `unittest`, `coverage` (dev extra only)
- No linter in CI yet; `python -m compileall src` and the tests must pass
- Release: `pyproject.toml` version + `.agents/skills/release/SKILL.md`
