"""SRT model: parse and serialise without surprises.

Deliberately strict about the block shape (index, timing, text) and lenient about everything else,
because the files this tool exists for are exactly the ones written by a chain of converters.
"""
from __future__ import annotations
import re
from dataclasses import dataclass, field

TS = r"(\d+):(\d\d):(\d\d)[,.](\d{1,3})"
# hours may exceed 99 and the milliseconds may be missing entirely ("00:00:01 --> 00:00:02"),
# both of which appear in files written by hand or by old converters
TIMING = re.compile(r"(\d+):(\d\d):(\d\d)(?:[,.](\d{1,4}))?\s*-->\s*"
                    r"(\d+):(\d\d):(\d\d)(?:[,.](\d{1,4}))?")


@dataclass
class Cue:
    index: str
    start: float
    end: float
    text: str
    lines: list[str] = field(default_factory=list)     # kept: dual-language files need them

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


def _one_time(h: str, mi: str, se: str, frac: str | None) -> float:
    ms = int((frac or "0").ljust(3, "0")[:3])
    return int(h) * 3600 + int(mi) * 60 + int(se) + ms / 1000


def parse_time(text: str) -> tuple[float, float] | None:
    m = TIMING.search(text.strip())
    if not m:
        return None
    g = m.groups()
    stripped = text.strip()
    if stripped.startswith("-"):          # a negative timestamp is damage, not a time
        return None
    start = _one_time(g[0], g[1], g[2], g[3])
    end = _one_time(g[4], g[5], g[6], g[7])
    # reversed timings are kept on purpose: the parser must be lossless, `audit` reports them and
    # `normalize` repairs them. Dropping them here hid the damage and silently lost dialogue.
    return (start, end)


def parse(text: str) -> list[Cue]:
    """Tolerant parser: skips blocks it cannot understand instead of raising."""
    cues: list[Cue] = []
    for block in re.split(r"\n\s*\n", text.strip()):
        lines = [l for l in block.splitlines() if l.strip()]
        if not lines:
            continue
        # most files: index, timing, text. Some have no index at all, so try the first line too.
        offset = 1 if len(lines) > 1 and "-->" in lines[1] else 0
        if "-->" not in lines[offset]:
            continue
        times = parse_time(lines[offset])
        if times is None:
            continue
        index = lines[0].strip() if offset == 1 else ""
        body = [l.strip() for l in lines[offset + 1:]]
        cues.append(Cue(index=index, start=times[0], end=times[1],
                        text=" ".join(body), lines=body))
    return cues


def dump(cues: list[Cue], wrap: int = 84, keep_lines: bool = True) -> str:
    out = []
    for i, c in enumerate(cues, 1):
        if keep_lines and len(c.lines) > 1:
            body = "\n".join(c.lines)
        else:
            body = wrap_text(c.text, wrap)
        out.append("%d\n%s\n%s" % (i, c.timing, body))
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
