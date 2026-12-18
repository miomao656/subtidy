"""audit: classify subtitle files by pathology. Read-only."""
from __future__ import annotations
import re
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from pathlib import Path

from . import __version__, languages, srt
from .text import clean_text, is_drawing, decode, read_text

TAG = re.compile(r"</?(?:font|span|i|b|u|s|c|v|p|br|ruby|rt)\b[^>]*>", re.I)
ASS_OVR = re.compile(r"\{[^}]*\}")
ENTITY = re.compile(r"&(?:[a-z]+|#\d+|#x[0-9a-f]+);", re.I)


VTT_MARKERS = ("WEBVTT", "Kind:", "Language:", "NOTE ")


def foreign_script_cues(cues) -> int:
    """Cues whose writing system differs from the file's dominant one.

    FOREIGN_SCRIPT: an English episode that keeps the odd Japanese attack name ("5分も血を吸われ
    続ければ、あの世行きだ。") is not a dual-language cue — the cue is entirely in another script.
    That shape broke a translation pipeline for a night: 2 such cues rejected whole 222-cue files.
    """
    total = {}
    per_cue = []
    for cue in cues:
        script = languages.script_of(cue.text)
        per_cue.append(script)
        total[script] = total.get(script, 0) + sum(1 for ch in cue.text if ch.isalpha())
    if not total:
        return 0
    dominant = max(total, key=total.get)
    if dominant == "latin" and len(total) == 1:
        return 0
    return sum(1 for script in per_cue if script != dominant)


def looks_like_vtt(text: str) -> bool:
    """A .vtt renamed to .srt parses to zero cues and then looks like an empty file."""
    head = text.lstrip()[:200]
    return head.startswith("WEBVTT") or any(m in head for m in VTT_MARKERS[1:])


def dual_language(cue) -> bool:
    """True when the cue carries two writing systems or two language families on separate lines.

    Anime releases ship "English / Croatian" in one cue; translating that produces garbage in both.
    """
    lines = [l for l in (cue.lines or []) if l.strip()]
    if len(lines) < 2:
        return False
    # Wrapped text is the overwhelmingly common case, and per-line detection on a short fragment is
    # unreliable (measured: six of six "multilingual" flags on a real library were false positives).
    # So the only evidence trusted here is a different WRITING SYSTEM across the lines, which is both
    # precise and the case that actually breaks translation (Latin + Cyrillic/CJK/Arabic cues).
    # A Latin-script pair (for example English + Croatian dual subtitles) is not flagged: telling it
    # apart from wrapped text needs a sentence-level language model, not a stop-word test.
    scripts = [languages.script_of(line) for line in lines]
    return len(set(scripts)) > 1


@dataclass
class Report:
    path: str
    cues: int = 0
    lang: str = ""
    issues: list[str] = field(default_factory=list)

    def to_dict(self) -> dict:
        return {"path": self.path, "cues": self.cues, "lang": self.lang, "issues": self.issues}


# suffixes that are not languages, even when they look like one
LABEL_FLAGS = {"sdh", "hi", "cc", "forced", "commentary", "comment", "default", "full", "dub",
               "multisub", "multi", "signs", "songs", "karaoke", "alt", "orig", "v2", "v3"}


def _hinted_lang(path: str) -> str | None:
    """The language a filename claims, ignoring flags: "clip.en.sdh.srt" -> "en", not "sdh"."""
    parts = path.split(".") if path else []
    # walk back from the last part before ".srt" and skip flag suffixes
    for candidate in reversed(parts[1:-1]):
        low = candidate.lower().split("-")[0]
        if low in LABEL_FLAGS:
            continue
        if low in languages.NAMES or low in languages.ISO3 or len(low) in (2, 3):
            return languages.canonical(low)
        return None
    return None


def audit_text(text: str, path: str = "") -> Report:
    cues, malformed = srt.parse_diagnostics(text)
    r = Report(path=path, cues=len(cues))
    if "\r" in text:
        r.issues.append("crlf")
    if not cues:
        r.issues.append("webvtt-not-srt" if looks_like_vtt(text) else "no-cues")
        return r
    if malformed:
        r.issues.append("malformed-block")
    bodies = [c.text for c in cues]
    if any(TAG.search(b) for b in bodies): r.issues.append("markup")
    if any(ASS_OVR.search(b) for b in bodies): r.issues.append("ass-override")
    if any(ENTITY.search(b) for b in bodies): r.issues.append("html-entity")
    if any(is_drawing(clean_text(b)) for b in bodies if b.strip()): r.issues.append("drawing-junk")
    if any(not clean_text(b) for b in bodies): r.issues.append("empty-cue")
    if any(not any(ch.isalpha() for ch in b) for b in bodies): r.issues.append("no-letters-cue")
    if any(a.text == b.text and a.text for a, b in zip(cues, cues[1:])):
        r.issues.append("duplicate-lines")
    if len(cues) > 2500: r.issues.append("oversize")
    if len(cues) < 20: r.issues.append("undersized")     # stub/trailer file, not a real subtitle
    if len({b.strip() for b in bodies if b.strip()}) < len(cues) / 2:
        r.issues.append("mostly-duplicate")
    if any(c.end <= c.start for c in cues):
        r.issues.append("bad-timing")
    overlaps = sum(1 for a, b in zip(cues, cues[1:]) if b.start < a.end - 0.5)
    if overlaps > 2: r.issues.append("overlap")
    if any(len(line) > 250 for cue in cues for line in (cue.lines or [cue.text])):
        r.issues.append("long-line")
    if any(dual_language(c) for c in cues): r.issues.append("multilingual-cue")
    if foreign_script_cues(cues): r.issues.append("foreign-script-cue")
    hint = _hinted_lang(path)
    r.lang, _conf = languages.detect(text, hint=hint)
    # HONEST_SCOPE: a language with no profile cannot be verified, so claiming a mismatch would be
    # a guess. Report only what this package can actually check.
    verifiable = hint in languages.PROFILES
    if hint and verifiable and r.lang not in ("unknown", "latin-unknown"):
        fam = languages.FAMILIES
        same = r.lang == hint or (fam.get(r.lang) and fam.get(r.lang) == fam.get(hint))
        if not same:
            r.issues.append("language-mismatch")
    return r


def audit_file(path: Path) -> Report:
    try:
        return audit_text(read_text(path), str(path))
    except OSError:
        return Report(path=str(path), issues=["unreadable"])
    except ValueError:
        return Report(path=str(path), issues=["oversize-file"])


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


SARIF_LEVEL = {
    "unreadable": "error", "no-cues": "error", "webvtt-not-srt": "error",
    "bad-timing": "error", "empty-cue": "warning", "language-mismatch": "warning",
}


def to_sarif(reports: list[dict]) -> dict:
    """SARIF 2.1.0 for GitHub code scanning and CI dashboards."""
    rules, results = {}, []
    for rep in reports:
        for issue in rep.get("issues", []):
            rules.setdefault(issue, {"id": issue, "name": issue,
                                     "shortDescription": {"text": "subtitle: " + issue}})
            results.append({
                "ruleId": issue,
                "level": SARIF_LEVEL.get(issue, "note"),
                "message": {"text": "%s (%d cues)" % (issue, rep.get("cues", 0))},
                "locations": [{"physicalLocation": {"artifactLocation": {"uri": rep.get("path", "")},
                                                    "region": {"startLine": 1}}}],
            })
    return {"$schema": "https://json.schemastore.org/sarif-2.1.0.json", "version": "2.1.0",
            "runs": [{"tool": {"driver": {"name": "subtidy", "version": __version__}},
                      "rules": [rules[k] for k in sorted(rules)],
                      "results": results}]}
