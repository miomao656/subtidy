# AGENTS.md — subtidy

Operational guide for AI agents working in this repository. Read this first, then the platform map
in [`.agents/profile.md`](.agents/profile.md).

## What this is

A zero-dependency Python CLI + HTTP service that audits, normalises, splits and verifies subtitle
libraries (`.srt`). It is deliberately small, stdlib-only, and 100 % covered — the value is in the
*edge cases it refuses to get wrong*, not in the line count.

```
src/subtidy/
  srt.py        parse / dump / wrap / split      (lossless: damaged cues are kept)
  text.py       decode (UTF-8/16/32, cp1250/1252), markup + entity cleaning, drawing test
  languages.py  script + stop-word + diacritic detection, families, names, inventory
  audit.py      classify files by pathology (read-only)
  normalize.py  repair in place (atomic, .orig backup, idempotent)
  verify.py     paired source↔translation checks, lenient and --strict
  split.py      break oversize files
  run.py        lock + resumable journal
  cli.py        argument parsing and dispatch
  service.py    HTTP endpoints (stdlib ThreadingHTTPServer)
tests/          unittest; fixtures per pathology
.agents/        rules, skills, commands (this file's companions)
```

## Read-first order

1. `.agents/profile.md` — layout, invariants, gates.
2. `.agents/rules/` — the rules that apply to whatever you touch (`shared/` always).
3. The skill for your task: `.agents/skills/<task>/SKILL.md`.
4. The command you will run: `.agents/commands/`.

## Gates (never weaken to make something pass)

| gate | command |
|---|---|
| tests | `PYTHONPATH=src python3 -m unittest discover -s tests -v` |
| coverage | `PYTHONPATH=src python3 -m coverage run -m unittest discover -s tests && python3 -m coverage report` |
| version smoke | `PYTHONPATH=src python3 -m subtidy.cli --version` |
| CI parity | the same as above on 3.10 / 3.12 / 3.13 |

Coverage is gated at 95 % in CI and sits at **100 % of statements and branches**. A change that drops
it below 100 % is incomplete, not "good enough". Do not add `# pragma: no cover` to real logic.

## Working rules

- **Read the exact region before editing it.** These files are small; read them whole.
- **One concern per commit.** Conventional-ish message: `area: what changed` plus a short body.
- **Tests come with the change.** Every behaviour change needs a test that fails before it. Every bug
  fix needs a test named after the bug.
- **Docs are part of done.** README + `.agents/` are updated in the same change when a command, flag,
  pattern name or design rule moves.
- **Never** commit media, `.srt` files from a real library, or anything from `~/.dsh`.
- **Performance budgets:** `audit` must stay read-only; `normalize` must stay atomic. A change that
  writes in place or drops a cue is rejected regardless of tests.

## Quick commands

```bash
/test            # unittest suite, verbose
/coverage        # coverage run + report, gate 95 %
/release 0.3.0   # bump, changelog, tag, publish workflow
```

## Where things go

| you are adding | file | test file |
|---|---|---|
| a new pathology detector | `audit.py` + `text.py` | `tests/test_subtidy.py` or `tests/test_formats.py` |
| a new repair rule | `normalize.py` | `tests/test_subtidy.py` |
| a new CLI command | `cli.py` (+ `.agents/skills/add-a-command/`) | `tests/test_cli.py` |
| an HTTP endpoint | `service.py` | `tests/test_service.py` |
| a language profile | `languages.py` `PROFILES` | `tests/test_languages.py` |
| a format edge case | `srt.py` / `text.py` | `tests/test_formats.py` |

## Escalate instead of guessing

If a change would alter the meaning of an existing pattern name or exit code, stop and ask: those are
public API for the homelab pipelines that consume this tool.
