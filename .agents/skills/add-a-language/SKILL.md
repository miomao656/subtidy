---
name: add-a-language
description: Add or improve a language profile for detection and verification.
---

# Add a language

Detection scores stop words by length (`len(w) ** 1.5`) so that `und`/`the` count and a bare `i`/`o`
does not. Diacritics add a bounded bonus; a profile written in a non-Latin script sets `"script"`.

## 1. Profile — `src/subtidy/languages.py`

```python
"xx": {"words": {"the", "most", "frequent", "function", "words"}, "letters": "àé", "script": None},
```

- 20–40 **high-frequency function words**, not content words.
- `letters`: only characters characteristic of the language **and not shared** with neighbours.
  ASCII digraphs go in `"digraphs": ("ij",)` — a bare `i` must never match.
- `"script"` only when the language uses one (`cyrillic`, `greek`, `arabic`, …).
- Add a `NAMES["xx"]` entry: it goes into translation prompts (“Translate from English to …”).
- If the language is mutually intelligible with another, add both to `FAMILIES` — mislabels inside a
  family are not reported.

## 2. Tests — `tests/test_languages.py`

- One positive sentence in the new language and one **near-miss** that must not be classified as it.
- A short-fragment case: a five-word line is allowed to come back `latin-unknown`; that is the honest
  answer, not a bug.

## 3. Reality check

Run detection over real files of that language if you have them and report the accuracy in the commit
message (the current bar: 180/180 for en/hr/sr with no filename hint).
