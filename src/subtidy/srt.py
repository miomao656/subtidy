"""SRT model: parse and serialise without surprises.

Deliberately strict about the block shape (index, timing, text) and lenient about everything else,
because the files this tool exists for are exactly the ones written by a chain of converters.
"""
from __future__ import annotations
import re
from dataclasses import dataclass

TS = r"(\d+):(\d\d):(\d\d)[,.](\d{1,3})"
TIMING = re.compile(TS + r"\s*-->\s*" + TS)


@dataclass
class Cue:
    index: str
    start: float
    end: float
    text: str

    @property
    def timing(self) -> str:
        return "%s --> %s" % (stamp(self.start), stamp(self.end))


def stamp(seconds: float) -> str:
    if seconds < 0:
        seconds = 0.0
    h = int(seconds // 3600)
    seconds -= h * 3600
    m = int(seconds // 60)
    s = seconds - m * 60
    return ("%02d:%02d:%06.3f" % (h, m, s)).replace(".", ",")


def parse_time(text: str) -> float | None:
    m = TIMING.match(text.strip())
    if not m:
        return None
    h, m1, s1, ms1, h2, m2, s2, ms2 = m.groups()
    return (int(h) * 3600 + int(m1) * 60 + int(s1) + int(ms1.ljust(3, "0")) / 1000,
            int(h2) * 3600 + int(m2) * 60 + int(s2) + int(ms2.ljust(3, "0")) / 1000)


def parse(text: str) -> list[Cue]:
    """Tolerant parser: skips blocks it cannot understand instead of raising."""
    cues: list[Cue] = []
    for block in re.split(r"\n\s*\n", text.strip()):
        lines = block.splitlines()
        if len(lines) < 2 or "-->" not in lines[1]:
            continue
        times = parse_time(lines[1])
        if times is None:
            continue
        cues.append(Cue(index=lines[0].strip(), start=times[0], end=times[1],
                        text=" ".join(l.strip() for l in lines[2:])))
    return cues


def dump(cues: list[Cue], wrap: int = 84) -> str:
    out = []
    for i, c in enumerate(cues, 1):
        out.append("%d\n%s\n%s" % (i, c.timing, wrap_text(c.text, wrap)))
    return "\n\n".join(out) + "\n"


def wrap_text(text: str, width: int = 84) -> str:
    """Wrap into at most two lines. Never truncates: a long line loses nothing."""
    if len(text) <= width:
        return text
    words, first, second = text.split(), [], []
    for w in words:
        if not second and len(" ".join(first + [w])) <= width:
            first.append(w)
        else:
            second.append(w)
    if not first:                    # one word wider than the limit: a word cannot be broken
        return text
    return " ".join(first) + ("\n" + " ".join(second) if second else "")


def split(cues: list[Cue], max_cues: int) -> list[list[Cue]]:
    """Split a cue list into chunks of at most max_cues, keeping index/timing intact.

    Exists because a 2 700-cue file is refused by most pipelines (including ours); splitting it is
    better than silently skipping it for years.
    """
    if max_cues <= 0:
        raise ValueError("max_cues must be positive")
    return [cues[i:i + max_cues] for i in range(0, len(cues), max_cues)]
