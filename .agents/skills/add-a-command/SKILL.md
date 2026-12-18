---
name: add-a-command
description: Add a CLI subcommand plus its HTTP endpoint, help text and tests.
---

# Add a command

## 1. Decide the contract first

Write down: name, arguments, exit codes, JSON output shape. Check
`.agents/rules/shared/api-compat.md` — exit codes and JSON keys are public.

## 2. Implementation module

Create `src/subtidy/<command>.py` exporting one pure function per concern, e.g.

```python
def plan_paths(paths, ...) -> dict:      # aggregation + counts, no printing
```

Rules: no `print` in modules (CLI owns output), no `sys.exit` (CLI owns exit codes), atomic writes
only, and `Path` in / `dict` out.

## 3. CLI — `src/subtidy/cli.py`

- Add the parser with `sub.add_parser(...)` and a one-line `help=`.
- Dispatch inside `main()`; keep the if-chain flat and ordered like the README.
- JSON output: `json.dumps(..., indent=1)` for humans, compact for `--json`.
- Exit codes: reuse `0/1/3/4`; a new code needs a README entry.

## 4. HTTP — `src/subtidy/service.py`

- `GET` for read-only, `POST` for anything that could write.
- Mutating endpoints default to `dry_run: true`.
- Validate input and return `400` with `{"error": …}`; unknown paths stay `404`.

## 5. Tests

- `tests/test_cli.py` — happy path, flags, exit code, `--json` shape.
- `tests/test_service.py` — endpoint happy path + one bad-input case.
- `tests/test_upgrades.py` — aggregation logic with a temp directory.

## 6. Docs

`README.md` “Commands” + “HTTP service”; this skill if the flow is non-obvious.
