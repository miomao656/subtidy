---
name: add-a-pathology
description: Add a new subtitle pathology (detector + optional repair + tests) end to end.
---

# Add a pathology

Use when a real file broke a pipeline and the class of damage is not yet detected.

## 1. Reproduce it with the smallest possible input

Write the cue(s) that trigger the problem. If it came from a real file, reduce it — a two-line
fixture is better than a 900-cue sample.

## 2. Detect it — `src/subtidy/audit.py`

- Add the check inside `audit_text()`, after the cheap ones (markup, entities) and before the
  statistical ones (`mostly-duplicate`).
- Name it as a pattern in the report: lowercase, hyphenated (`multilingual-cue`).
- Only report what is true for the file as a whole; per-cue detail belongs to `normalize`.

```python
if any(condition(c) for c in cues):
    r.issues.append("my-pattern")
```

## 3. Repair it — `src/subtidy/normalize.py` (only if the repair is unambiguous)

- Repairs must be **lossless or explicit**: wrapping yes, truncating never.
- Record the fix name in the `changed` set (`changed.add("my-pattern")`) so counters move.
- Keep the function pure over text; file writing stays in `normalize_file` (atomic replace).

## 4. Test it — `tests/test_formats.py` or `tests/test_subtidy.py`

```python
def test_my_pattern_detected(self):
    rep = audit.audit_text(FIXTURE, "x.en.srt")
    self.assertIn("my-pattern", rep.issues)

def test_my_pattern_repaired(self):
    body, changed, before, after = normalize.normalize_text(FIXTURE)
    self.assertIn("my-pattern", changed)
    self.assertEqual(after, 1)
```

Add a **negative** test too: the same-looking but legitimate input must not be flagged. That is how the
drawing-junk test (`CQ493.` must survive) was earned.

## 5. Document

- `README.md` → pattern list.
- If the rule exists because of an incident, add it to “Design rules” with one line of context.
- `.agents/rules/shared/api-compat.md` applies: adding a pattern is safe, renaming is not.

## 6. Verify

```bash
PYTHONPATH=src python3 -m unittest discover -s tests -v
PYTHONPATH=src python3 -m coverage run -m unittest discover -s tests && python3 -m coverage report
```

Coverage must be back at 100 %. If the new branch is unreachable, the code is wrong, not the gate.
