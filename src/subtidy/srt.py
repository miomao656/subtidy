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
    """Format seconds as HH:MM:SS,mmm.

    Rounds to whole milliseconds first: formatting the float seconds in place can produce
    "00:00:60,000" for 59.9996 s, which is not a valid timestamp and breaks strict parsers.
    """
    total_ms = int(round(max(0.0, seconds) * 1000))
    h, rest = divmod(total_ms, 3_600_000)
    m, rest = divmod(rest, 60_000)
    s, ms = divmod(rest, 1000)
    return "%02d:%02d:%02d,%03d" % (h, m, s, ms)


def _one_time(h: str, mi: str, se: str, frac: str | None) -> float:
    ms = float("0." + (frac or "0")) * 1000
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


def parse_diagnostics(text: str) -> tuple[list[Cue], list[str]]:
    """Return parsed cues plus blocks that had no parseable timing line."""
    cues: list[Cue] = []
    skipped: list[str] = []
    for block in re.split(r"\n\s*\n", text.strip()):
        lines = [l for l in block.splitlines() if l.strip()]
        if not lines:
            continue
        # most files: index, timing, text. Some have no index at all, so try the first line too.
        offset = 1 if len(lines) > 1 and "-->" in lines[1] else 0
        if "-->" not in lines[offset]:
            skipped.append(block)
            continue
        times = parse_time(lines[offset])
        if times is None:
            skipped.append(block)
            continue
        index = lines[0].strip() if offset == 1 else ""
        body = [l.strip() for l in lines[offset + 1:]]
        cues.append(Cue(index=index, start=times[0], end=times[1],
                        text=" ".join(body), lines=body))
    return cues, skipped


def parse(text: str) -> list[Cue]:
    """Tolerant parser: skips blocks it cannot understand instead of raising."""
    return parse_diagnostics(text)[0]


def dump(cues: list[Cue], wrap: int = 84, keep_lines: bool = True) -> str:
    out = []
    for i, c in enumerate(cues, 1):
        if keep_lines and len(c.lines) > 1:
            body = "\n".join(c.lines)
        else:
            body = wrap_text(c.text, wrap)
        out.append("%d\n%s\n%s" % (i, c.timing, body))
    return "\n\n".join(out) + "\n"


def wrap_text(text: str, width: int = 84, hard_limit: int = 250) -> str:
    """Wrap into lines of at most `width`, never truncating.

    Two-line subtitles read best, so when the whole text can be balanced into two lines that are
    each within `hard_limit` characters, that is preferred (this is what makes a 359-char cue a
    *fixed* long line instead of a 84/275 split that audit keeps flagging). Longer text falls back
    to as many lines as needed; a single word wider than the width stays whole.
    """
    words = text.split()
    if not words:
        return ""
    if len(text) <= width:
        return text
    lines: list[str] = []
    cur = ""
    for word in words:
        if not cur:
            cur = word
        elif len(cur) + 1 + len(word) <= width:
            cur += " " + word
        else:
            lines.append(cur)
            cur = word
    lines.append(cur)                 # words is non-empty and cur always holds the last word
    if len(lines) <= 2:
        return "\n".join(lines)
    best = None
    for i in range(1, len(words)):
        left, right = " ".join(words[:i]), " ".join(words[i:])
        worst = max(len(left), len(right))
        if best is None or worst < best[0]:
            best = (worst, left, right)
    if best and best[0] <= hard_limit:
        return best[1] + "\n" + best[2]
    return "\n".join(lines)


def split(cues: list[Cue], max_cues: int) -> list[list[Cue]]:
    """Split a cue list into chunks of at most max_cues, keeping index/timing intact.

    Exists because a 2 700-cue file is refused by most pipelines (including ours); splitting it is
    better than silently skipping it for years.
    """
    if max_cues <= 0:
        raise ValueError("max_cues must be positive")
    return [cues[i:i + max_cues] for i in range(0, len(cues), max_cues)]
