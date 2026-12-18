"""Text-level repair helpers shared by audit, normalize and verify."""
from __future__ import annotations
import re

# bidi controls and zero-width marks leak in from RTL sources and make Latin target text render
# in the wrong order; they carry no dialogue
BIDI = re.compile("[\u200e\u200f\u202a-\u202e\u2066-\u2069\u200b\u200c\u200d\ufeff]")
TAG = re.compile(r"</?(?:font|span|i|b|u|s|c|v|p|br|ruby|rt)\b[^>]*>", re.I)
OVERRIDE = re.compile(r"\{[^}]*\}")
DRAWING = re.compile(r"^[mbhvlcqstMBHVLCQST][mbhvlcqstMBHVLCQST0-9.,\- ]*$")
ENTITY = re.compile(r"&(?:amp|#38|lt|#60|gt|#62|quot|#34|apos|#39|nbsp);", re.I)
EMAP = {"&amp;": "&", "&#38;": "&", "&lt;": "<", "&#60;": "<", "&gt;": ">", "&#62;": ">",
        "&quot;": '"', "&#34;": '"', "&apos;": "'", "&#39;": "'", "&nbsp;": " "}


def decode(raw: bytes) -> str:
    """Bytes -> text, for every encoding a subtitle tool actually emits.

    Order matters: BOMs first (they are unambiguous), then the NUL-heavy UTF-16 pattern that some
    Windows tools write without a BOM, then UTF-8, then cp1250 (the usual Eastern-European rip),
    then cp1252 (the usual Western-European one), then lossy UTF-8.
    """
    if raw[:4] == b"\xff\xfe\x00\x00":
        return raw[4:].decode("utf-32-le", errors="replace")
    if raw[:4] == b"\x00\x00\xfe\xff":
        return raw[4:].decode("utf-32-be", errors="replace")
    if raw[:2] == b"\xff\xfe":
        return raw[2:].decode("utf-16-le", errors="replace")
    if raw[:2] == b"\xfe\xff":
        return raw[2:].decode("utf-16-be", errors="replace")
    if raw[:3] == b"\xef\xbb\xbf":
        raw = raw[3:]
    elif raw[:2] and b"\x00" in raw[:40]:
        # no BOM but half the bytes are NUL: a UTF-16 file. LE when the NULs sit on odd offsets.
        sample = raw[:40]
        if sample[1::2].count(0) > sample[0::2].count(0):
            return raw.decode("utf-16-le", errors="replace")
        return raw.decode("utf-16-be", errors="replace")
    for enc in ("utf-8", "cp1250", "cp1252"):
        try:
            return raw.decode(enc)
        except UnicodeDecodeError:
            continue
    return raw.decode("utf-8", errors="replace")


def clean_text(text: str) -> str:
    """Plain dialogue: no markup, no ASS overrides, no entities, no bidi controls, no runs of space."""
    t = OVERRIDE.sub("", TAG.sub("", text))
    t = BIDI.sub("", t)
    for k, v in EMAP.items():
        t = t.replace(k, v)
    return re.sub(r"\s+", " ", t).strip()


def is_drawing(text: str) -> bool:
    """An ASS vector path has command letters interleaved with many coordinates.

    The coordinate count matters: a looser test ate real captions like "CQ493.".
    """
    if not DRAWING.match(text):
        return False
    return len(re.findall(r"\d+(?:\.\d+)?", text)) >= 6


DEFAULT_MAX_BYTES = 64 * 1024 * 1024


def read_bytes(path, max_bytes: int | None = None) -> bytes:
    """Read bytes with a size guard: a 2 GB file is a bug upstream, not a subtitle."""
    raw = path.read_bytes()
    limit = DEFAULT_MAX_BYTES if max_bytes is None else max_bytes
    if len(raw) > limit:
        raise ValueError("%s is %d bytes, over the %d byte limit" % (path, len(raw), limit))
    return raw


def read_text(path, max_bytes: int | None = None) -> str:
    """Read a subtitle with a size guard."""
    return decode(read_bytes(path, max_bytes))
