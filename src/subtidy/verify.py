"""verify: is this translation trustworthy?

Two levels, because the strict invariants only hold for output produced 1:1 from the same source:
  * default (lenient) — checks that are true for every pair: empty cues, untranslated lines, marker
  * --strict         — adds cue-count and timing equality (fresh output only)
Assuming strict everywhere flags 63% of legitimate files; that mistake is why this module exists.
"""
from __future__ import annotations
import re
from pathlib import Path

from . import languages, srt
from .text import read_text

def _hint(path: Path) -> str | None:
    """".hr.srt" -> "hr": the language the filename claims."""
    parts = path.name.split(".")
    return languages.canonical(parts[-2].lower()) if len(parts) >= 3 else None


def verify(src: Path, target: Path, strict: bool = False,
           src_lang: str | None = None, tgt_lang: str | None = None) -> dict:
    """src_lang / tgt_lang accept "auto" (detect from the files) or an ISO code."""
    problems: dict[str, list[str]] = {"structural": [], "content": []}
    want_src: str | None = (None if (src_lang in (None, "auto"))
                            else languages.canonical(src_lang))
    detected_tgt = ""
    if not src.exists():
        problems["structural"].append("source missing")
    if not target.exists():
        problems["structural"].append("target missing")
    if target.with_name(target.name + ".incomplete").exists():
        problems["structural"].append("incomplete marker present")
    if target.exists():
        try:
            src_text = read_text(src) if src.exists() else ""
            target_text = read_text(target)
        except (OSError, ValueError) as exc:
            problems["content"].append("input unreadable or over size limit: %s" % exc)
            src_text = target_text = ""
        a = srt.parse(src_text) if src_text else []
        b = srt.parse(target_text) if target_text else []
        want_tgt = (None if (tgt_lang in (None, "auto"))
                    else languages.canonical(tgt_lang))
        if not want_src:
            want_src = languages.detect(src_text, hint=_hint(src))[0] if src_text else None
        detected_tgt, _conf = languages.detect(target_text, hint=want_tgt or _hint(target))
        fam = languages.FAMILIES
        if want_src and (detected_tgt == want_src or
                         (fam.get(detected_tgt) and fam.get(detected_tgt) == fam.get(want_src))):
            problems["content"].append("target still looks like %s, not a translation" % want_src)
        if not b:
            problems["content"].append("no cues in target")
        else:
            empty = sum(1 for c in b if not c.text.strip())
            if empty:
                problems["content"].append("%d empty cue(s)" % empty)
            if want_src:
                untouched = sum(1 for c in b if languages.looks_like(c.text, want_src))
                if untouched > max(3, len(b) // 50):
                    problems["content"].append("%d line(s) still look like %s" % (untouched, want_src))
            # SCRIPT_LEFTOVER: looks_like() is stop-word based and the CJK profiles carry no stop
            # words, so a Japanese line left in a Croatian file was invisible to every content
            # check. Measured on a ja->hr episode: 61 of 256 cues still Japanese, verify said ok.
            src_script = languages.script_of(src_text) if src_text else "latin"
            if src_script != "latin" and b:
                leftover = sum(1 for c in b if languages.script_of(c.text) == src_script)
                if leftover > max(3, len(b) // 50):
                    problems["content"].append("%d line(s) still in %s script"
                                               % (leftover, src_script))
            if strict and a:
                if len(a) != len(b):
                    problems["content"].append("cue count %d != source %d" % (len(b), len(a)))
                drift = sum(1 for x, y in zip(a, b)
                            if abs(x.start - y.start) > 0.05 or abs(x.end - y.end) > 0.05)
                if drift > max(2, len(a) // 100):
                    problems["content"].append("%d timing(s) differ from source" % drift)
    code = 0 if not problems["structural"] and not problems["content"] else (
        4 if problems["structural"] else 3)
    return {"src": str(src), "target": str(target), "strict": strict,
            "src_lang": want_src, "target_lang": detected_tgt,
            "ok": code == 0, "code": code, **problems}


def diff(src: Path, target: Path, limit: int = 50) -> list[dict]:
    """Cue-level differences, for the person who has to fix them."""
    try:
        a = srt.parse(read_text(src)) if src.exists() else []
        b = srt.parse(read_text(target)) if target.exists() else []
    except (OSError, ValueError):
        return []
    out: list[dict] = []
    for i in range(max(len(a), len(b))):
        left = a[i].text if i < len(a) else None
        right = b[i].text if i < len(b) else None
        if left != right:
            out.append({"cue": i + 1, "source": left, "target": right})
        if len(out) >= limit:
            break
    return out
