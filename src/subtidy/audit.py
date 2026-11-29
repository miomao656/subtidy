"""audit: classify subtitle files by pathology. Read-only."""
from __future__ import annotations
import re
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from pathlib import Path

from . import languages, srt
from .text import clean_text, is_drawing, decode

TAG = re.compile(r"</?(?:font|span|i|b|u|s|c|v|p|br|ruby|rt)\b[^>]*>", re.I)
ASS_OVR = re.compile(r"\{[^}]*\}")
ENTITY = re.compile(r"&(?:[a-z]+|#\d+|#x[0-9a-f]+);", re.I)


@dataclass
class Report:
    path: str
    cues: int = 0
    lang: str = ""
    issues: list[str] = field(default_factory=list)

    def to_dict(self) -> dict:
        return {"path": self.path, "cues": self.cues, "lang": self.lang, "issues": self.issues}


def _hinted_lang(path: str) -> str | None:
    parts = path.split(".") if path else []
    return parts[-2].lower() if len(parts) >= 3 else None


def audit_text(text: str, path: str = "") -> Report:
    cues = srt.parse(text)
    r = Report(path=path, cues=len(cues))
    if not cues:
        r.issues.append("no-cues")
        return r
    bodies = [c.text for c in cues]
    if any(TAG.search(b) for b in bodies): r.issues.append("markup")
    if any(ASS_OVR.search(b) for b in bodies): r.issues.append("ass-override")
    if any(ENTITY.search(b) for b in bodies): r.issues.append("html-entity")
    if any(is_drawing(clean_text(b)) for b in bodies if b.strip()): r.issues.append("drawing-junk")
    if any(not clean_text(b) for b in bodies): r.issues.append("empty-cue")
    if any(not any(ch.isalpha() for ch in b) for b in bodies): r.issues.append("no-letters-cue")
    if len(cues) > 2500: r.issues.append("oversize")
    if len(cues) < 20: r.issues.append("undersized")     # stub/trailer file, not a real subtitle
    if len({b.strip() for b in bodies if b.strip()}) < len(cues) / 2:
        r.issues.append("mostly-duplicate")
    zero = sum(1 for c in cues if c.end < c.start)
    if zero: r.issues.append("bad-timing")
    overlaps = sum(1 for a, b in zip(cues, cues[1:]) if b.start < a.end - 0.5)
    if overlaps > 2: r.issues.append("overlap")
    if any(len(b) > 250 for b in bodies): r.issues.append("long-line")
    hint = _hinted_lang(path)
    r.lang, _conf = languages.detect(text, hint=hint)
    if hint and r.lang not in ("unknown", "latin-unknown"):
        fam = languages.FAMILIES
        same = r.lang == hint or (fam.get(r.lang) and fam.get(r.lang) == fam.get(hint))
        if not same:
            r.issues.append("language-mismatch")
    return r


def audit_file(path: Path) -> Report:
    try:
        return audit_text(decode(path.read_bytes()), str(path))
    except OSError:
        return Report(path=str(path), issues=["unreadable"])


def audit_paths(paths, jobs: int = 1) -> dict:
    """jobs > 1 is worth it on network mounts: the work is dominated by reading files."""
    files = []
    for p in map(Path, paths):
        files.extend([p] if p.is_file() else sorted(p.rglob("*.srt")))
    if jobs > 1 and len(files) > 1:
        with ThreadPoolExecutor(max_workers=jobs) as pool:
            reports = list(pool.map(audit_file, files))
    else:
        reports = [audit_file(f) for f in files]
    bad = [r for r in reports if r.issues]
    counts = Counter(i for r in bad for i in r.issues)
    return {"files": len(files), "files_with_issues": len(bad),
            "issue_counts": dict(counts.most_common()),
            "reports": [r.to_dict() for r in bad]}
