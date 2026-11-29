"""Text-level repair helpers shared by audit, normalize and verify."""
from __future__ import annotations
import re

TAG = re.compile(r"</?(?:font|span|i|b|u|s|c|v|p|br|ruby|rt)\b[^>]*>", re.I)
OVERRIDE = re.compile(r"\{[^}]*\}")
DRAWING = re.compile(r"^[mbhvlcqstMBHVLCQST][mbhvlcqstMBHVLCQST0-9.,\- ]*$")
ENTITY = re.compile(r"&(?:amp|#38|lt|#60|gt|#62|quot|#34|apos|#39|nbsp);", re.I)
EMAP = {"&amp;": "&", "&#38;": "&", "&lt;": "<", "&#60;": "<", "&gt;": ">", "&#62;": ">",
        "&quot;": '"', "&#34;": '"', "&apos;": "'", "&#39;": "'", "&nbsp;": " "}


def decode(raw: bytes) -> str:
    """UTF-8 first, then cp1250 (the usual Windows-1250 rip), else lossy UTF-8."""
    if raw[:3] == b"\xef\xbb\xbf":
        raw = raw[3:]
    for enc in ("utf-8", "cp1250"):
        try:
            return raw.decode(enc)
        except UnicodeDecodeError:
            continue
    return raw.decode("utf-8", errors="replace")


def clean_text(text: str) -> str:
    """Plain dialogue: no markup, no ASS overrides, no entities, no repeated whitespace."""
    t = OVERRIDE.sub("", TAG.sub("", text))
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
