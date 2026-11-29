"""doctor: is this installation able to do its job?

Answers the questions a bug report needs before anything else: which version, which Python, can it
read the library, does it have enough language profiles, and is a dev toolchain present.
"""
from __future__ import annotations
import os
import pathlib
import platform
import sys

from . import __version__, languages


def check(roots=None) -> dict:
    checks: list[dict] = []

    def add(name: str, ok: bool, detail: str, fatal: bool = False) -> None:
        checks.append({"check": name, "ok": ok, "detail": detail, "fatal": fatal})

    add("python", sys.version_info >= (3, 10), platform.python_version(), fatal=True)
    add("version", True, __version__)

    try:
        cwd = pathlib.Path.cwd()
        writable = os.access(cwd, os.W_OK)
        add("working directory", writable, str(cwd), fatal=not writable)
    except OSError as exc:
        add("working directory", False, str(exc), fatal=True)

    profiles = len(languages.PROFILES)
    add("language profiles", profiles >= 10, "%d languages" % profiles)

    if roots:
        for root in roots:
            p = pathlib.Path(root)
            readable = p.is_dir() and os.access(p, os.R_OK)
            add("root %s" % root, readable, "readable" if readable else "missing or unreadable")
            if readable:
                try:
                    first = next(p.rglob("*.srt"), None)
                    add("root %s has subtitles" % root, first is not None,
                        str(first) if first else "no .srt found")
                except OSError as exc:
                    add("root %s has subtitles" % root, False, str(exc)[:80])

    try:
        import coverage  # noqa: F401
        add("coverage (dev)", True, "installed")
    except Exception:
        add("coverage (dev)", True, "not installed (only needed for development)")

    ok = all(c["ok"] or not c["fatal"] for c in checks)
    return {"ok": ok, "checks": checks}
