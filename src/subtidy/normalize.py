"""normalize: make a file safe to read, idempotently, without losing dialogue."""
from __future__ import annotations
import os
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from pathlib import Path

from . import srt
from .run import Journal
from .text import clean_text, is_drawing, decode

MAX_LINE = 250          # longer than this and the cue is wrapped, never cut


@dataclass
class Outcome:
    path: str
    changed: list[str] = field(default_factory=list)
    cues_before: int = 0
    cues_after: int = 0
    written: bool = False

    def to_dict(self) -> dict:
        return self.__dict__ | {"changed": sorted(self.changed)}


def normalize_text(text: str) -> tuple[str, set[str], int, int]:
    changed: set[str] = set()
    if "\r\n" in text or "\r" in text:
        text = text.replace("\r\n", "\n").replace("\r", "\n")
        changed.add("crlf")
    cues = srt.parse(text)
    before = len(cues)
    cleaned: list[srt.Cue] = []
    for cue in cues:
        # clean each source line on its own: joining first would weld two languages into one line
        parts = [clean_text(l) for l in (cue.lines or [cue.text])]
        parts = [p for p in parts if p]
        body = " ".join(parts)
        if body != cue.text:
            if not body:
                changed.add("empty-cue")
                continue
            changed.add("markup")
        if is_drawing(body):
            changed.add("drawing-junk")
            continue
        cleaned.append(srt.Cue(cue.index, cue.start, cue.end, body, parts))

    merged: list[srt.Cue] = []
    for cue in cleaned:
        if merged and cue.text == merged[-1].text and cue.text and len(cue.lines) == 1:
            merged[-1].end = max(merged[-1].end, cue.end)   # keep the span, drop the repeat
            changed.add("duplicate-lines")
        else:
            merged.append(cue)

    prev_end = None
    for cue in merged:
        if cue.end <= cue.start:
            cue.end = cue.start + 0.5
            changed.add("zero-duration")
        if prev_end is not None and cue.start < prev_end - 0.005:
            cue.start = prev_end
            cue.end = max(cue.end, cue.start + 0.5)
            changed.add("overlap")
        prev_end = cue.end
        if len(cue.text) > MAX_LINE:
            changed.add("long-line")
    return srt.dump(merged), changed, before, len(merged)


def normalize_file(path: Path, dry_run: bool = False, backup_suffix: str = ".orig") -> Outcome:
    raw = path.read_bytes()
    text = decode(raw)
    body, changed, before, after = normalize_text(text)
    outcome = Outcome(path=str(path), changed=sorted(changed), cues_before=before, cues_after=after)
    if not changed or body == text:
        return outcome
    if not dry_run:
        backup = path.with_name(path.name + backup_suffix)
        if not backup.exists():
            backup.write_bytes(raw)
        # atomic: a crash, a full disk or a dropped network mount must not leave a half-written file
        tmp = path.with_name(path.name + ".subtidy-tmp")
        tmp.write_text(body, encoding="utf-8")
        os.replace(tmp, path)
        outcome.written = True
    return outcome


def normalize_paths(paths, dry_run: bool = False, jobs: int = 1,
                    journal: Path | None = None) -> dict:
    files = []
    for p in map(Path, paths):
        files.extend([p] if p.is_file() else sorted(p.rglob("*.srt")))
    skipped = 0
    if journal is not None:
        j = Journal(journal)
        pending = j.pending(files)
        skipped = len(files) - len(pending)
        files = pending
    else:
        j = None

    def one(f: Path):
        try:
            return normalize_file(f, dry_run=dry_run)
        except OSError:
            return None

    if jobs > 1 and len(files) > 1:
        with ThreadPoolExecutor(max_workers=jobs) as pool:
            outcomes = [o for o in pool.map(one, files) if o is not None]
    else:
        outcomes = [o for o in (one(f) for f in files) if o is not None]
    counts: dict[str, int] = {}
    changed = 0
    for o in outcomes:
        if j is not None:
            j.mark(o.path)
        if o.changed:
            changed += 1
            for c in o.changed:
                counts[c] = counts.get(c, 0) + 1
    return {"files": len(files), "changed": changed, "fixes": counts,
            "skipped_by_journal": skipped, "dry_run": dry_run}
