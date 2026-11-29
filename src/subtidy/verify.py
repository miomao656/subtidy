"""verify: is this translation trustworthy?

Two levels, because the strict invariants only hold for output produced 1:1 from the same source:
  * default (lenient) — checks that are true for every pair: empty cues, untranslated lines, marker
  * --strict         — adds cue-count and timing equality (fresh output only)
Assuming strict everywhere flags 63% of legitimate files; that mistake is why this module exists.
"""
from __future__ import annotations
import re
from pathlib import Path

from . import srt
from .text import decode

EN_STOPWORDS = {"the", "and", "you", "that", "with", "have", "this", "what", "from", "your",
                "they", "would", "there", "about", "which", "when", "them", "were", "been",
                "could", "should", "don't", "isn't", "wasn't"}


def _words(text: str) -> set[str]:
    return set(re.findall(r"[a-z']+", text.lower()))


def verify(src: Path, target: Path, strict: bool = False) -> dict:
    problems: dict[str, list[str]] = {"structural": [], "content": []}
    if not target.exists():
        problems["structural"].append("target missing")
    if target.with_name(target.name + ".incomplete").exists():
        problems["structural"].append("incomplete marker present")
    if target.exists():
        a = srt.parse(decode(src.read_bytes())) if src.exists() else []
        b = srt.parse(decode(target.read_bytes()))
        if not b:
            problems["content"].append("no cues in target")
        else:
            empty = sum(1 for c in b if not c.text.strip())
            if empty:
                problems["content"].append("%d empty cue(s)" % empty)
            english = sum(1 for c in b if len(EN_STOPWORDS & _words(c.text)) >= 2)
            if english > max(3, len(b) // 50):
                problems["content"].append("%d line(s) look untranslated" % english)
            if strict and a:
                if len(a) != len(b):
                    problems["content"].append("cue count %d != source %d" % (len(b), len(a)))
                drift = sum(1 for x, y in zip(a, b) if abs(x.start - y.start) > 0.05)
                if drift > max(2, len(a) // 100):
                    problems["content"].append("%d timing(s) differ from source" % drift)
    code = 0 if not problems["structural"] and not problems["content"] else (
        4 if problems["structural"] else 3)
    return {"src": str(src), "target": str(target), "strict": strict,
            "ok": code == 0, "code": code, **problems}
