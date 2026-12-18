"""split: break oversize subtitle files into parts a pipeline will accept."""
from __future__ import annotations
import os
import re
from pathlib import Path

from . import srt
from .text import decode, read_bytes


def split_file(path: Path, max_cues: int = 2500, dry_run: bool = False) -> list[Path]:
    """Write `name.partN.srt` beside the original when it exceeds max_cues. Returns written paths."""
    cues = srt.parse(decode(read_bytes(path)))
    if len(cues) <= max_cues:
        return []
    written: list[Path] = []
    stem = path.name[:-len(".srt")] if path.name.endswith(".srt") else path.name
    for n, chunk in enumerate(srt.split(cues, max_cues), 1):
        out = path.with_name("%s.part%d.srt" % (stem, n))
        written.append(out)
        if not dry_run:
            tmp = out.with_name(out.name + ".subtidy-tmp")
            tmp.write_text(srt.dump(chunk), encoding="utf-8")
            os.replace(tmp, out)
    return written


def split_paths(paths, max_cues: int = 2500, dry_run: bool = False, retire: bool = False) -> dict:
    files = []
    for p in map(Path, paths):
        files.extend([p] if p.is_file() else sorted(p.rglob("*.srt")))
    split_files = []
    for f in files:
        try:
            parts = split_file(f, max_cues=max_cues, dry_run=dry_run)
        except (OSError, ValueError):
            continue
        if parts:
            split_files.append({"src": str(f), "parts": [str(p) for p in parts]})
            if retire and not dry_run:
                # a *.split-source suffix stops the glob for *.srt, so the oversize original is no
                # longer offered to pipelines that cannot handle it (and nothing is lost)
                f.rename(f.with_name(f.name + ".split-source"))
    return {"files": len(files), "split": len(split_files), "dry_run": dry_run, "results": split_files}
