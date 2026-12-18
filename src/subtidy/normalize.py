"""normalize: make a file safe to read, idempotently, without losing dialogue."""
from __future__ import annotations
import os
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from pathlib import Path

from . import srt
from .run import Journal
from .text import clean_text, is_drawing, decode, read_bytes

MAX_LINE = 250          # longer than this and the cue is wrapped, never cut


@dataclass
class Outcome:
    path: str
    changed: list[str] = field(default_factory=list)
    cues_before: int = 0
    cues_after: int = 0
    written: bool = False
    skipped: str = ""

    def to_dict(self) -> dict:
        return self.__dict__ | {"changed": sorted(self.changed)}


def normalize_text(text: str) -> tuple[str, set[str], int, int]:
    cues, malformed = srt.parse_diagnostics(text)
    if malformed:
        # Never drop a block we could not parse; leave the original bytes to the caller.
        return text, set(), len(cues), len(cues)
    changed: set[str] = set()
    if "\r\n" in text or "\r" in text:
        text = text.replace("\r\n", "\n").replace("\r", "\n")
        changed.add("crlf")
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
        lines_now = list(cue.lines or [cue.text])
        if any(len(line) > MAX_LINE for line in lines_now):
            wrapped = srt.wrap_text(cue.text, 84).split("\n")
            if wrapped != lines_now:          # already wrapped: stay idempotent
                cue.lines = wrapped
                cue.text = " ".join(wrapped)
                changed.add("long-line")
    return srt.dump(merged), changed, before, len(merged)


def purge_backups(paths) -> int:
    """Delete `.orig` files. For libraries that keep months of them by accident."""
    removed = 0
    for p in map(Path, paths):
        files = [p] if p.is_file() else list(p.rglob("*.orig"))
        for f in files:
            if f.name.endswith(".orig"):
                try:
                    f.unlink()
                    removed += 1
                except OSError:
                    continue
    return removed


def normalize_file(path: Path, dry_run: bool = False, backup_suffix: str = ".orig",
                   output_dir: Path | None = None, keep_backups: bool = True,
                   target_path: Path | None = None) -> Outcome:
    raw = read_bytes(path)
    text = decode(raw)
    cues, malformed = srt.parse_diagnostics(text)
    if malformed:
        return Outcome(path=str(path), cues_before=len(cues), cues_after=len(cues),
                       skipped="malformed-block")
    body, changed, before, after = normalize_text(text)
    # BYTES: a file can decode to text that needs no edit while its bytes are still wrong (BOM,
    # UTF-16, cp1250, bare CR). Those are exactly the files a player may refuse, so rewrite them.
    # An empty file is left alone: rewriting it to a lone newline is noise, not a repair.
    if before and raw != body.encode("utf-8"):
        changed.add("encoding")
    outcome = Outcome(path=str(path), changed=sorted(changed), cues_before=before, cues_after=after)
    if not changed or (body == text and "encoding" not in changed):
        return outcome
    if not dry_run:
        # OUTPUT_DIR mode: write a cleaned copy and never touch the original (and no backup to keep)
        target = path
        if target_path is not None:
            target = Path(target_path)
            target.parent.mkdir(parents=True, exist_ok=True)
        elif output_dir is not None:
            target = Path(output_dir) / path.name
            target.parent.mkdir(parents=True, exist_ok=True)
        elif keep_backups:
            backup = path.with_name(path.name + backup_suffix)
            if not backup.exists():
                backup.write_bytes(raw)
        # atomic: a crash, a full disk or a dropped network mount must not leave a half-written file
        tmp = target.with_name(target.name + ".subtidy-tmp")
        tmp.write_text(body, encoding="utf-8")
        os.replace(tmp, target)
        outcome.written = True
    return outcome


def normalize_paths(paths, dry_run: bool = False, jobs: int = 1,
                    journal: Path | None = None, output_dir: Path | None = None,
                    keep_backups: bool = True) -> dict:
    files = []
    relpaths: dict[Path, Path] = {}
    for p in map(Path, paths):
        if p.is_file():
            files.append(p)
            relpaths[p] = Path(p.name)
        else:
            for f in sorted(p.rglob("*.srt")):
                files.append(f)
                relpaths[f] = f.relative_to(p)
    targets: dict[Path, Path] = {}
    if output_dir is not None:
        used: set[Path] = set()
        for f in files:
            rel = relpaths[f]
            candidate = rel
            n = 2
            while candidate in used:
                candidate = rel.with_name("%s__%d%s" % (rel.stem, n, rel.suffix))
                n += 1
            used.add(candidate)
            targets[f] = Path(output_dir) / candidate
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
            return normalize_file(f, dry_run=dry_run, output_dir=output_dir,
                                  keep_backups=keep_backups, target_path=targets.get(f))
        except (OSError, ValueError):
            return None

    if jobs > 1 and len(files) > 1:
        with ThreadPoolExecutor(max_workers=jobs) as pool:
            outcomes = [o for o in pool.map(one, files) if o is not None]
    else:
        outcomes = [o for o in (one(f) for f in files) if o is not None]
    counts: dict[str, int] = {}
    changed = 0
    skipped_malformed = 0
    results = []
    for o in outcomes:
        if o.skipped:
            skipped_malformed += 1
        if j is not None and not dry_run:
            j.mark(o.path)
        if o.changed:
            changed += 1
            for c in o.changed:
                counts[c] = counts.get(c, 0) + 1
            results.append(o.to_dict())
        elif o.skipped:
            results.append(o.to_dict())
    return {"files": len(files), "changed": changed, "fixes": counts,
            "skipped_by_journal": skipped, "skipped_malformed": skipped_malformed,
            "dry_run": dry_run, "results": results}
