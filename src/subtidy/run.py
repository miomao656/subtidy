"""Run safety: a resumable journal and a lock, for libraries that take an hour to walk."""
from __future__ import annotations
import json
import os
import pathlib
import time


class Lock:
    """Exclusive advisory lock: two runs on one tree are wasteful, not dangerous."""

    def __init__(self, path: pathlib.Path):
        self.path = pathlib.Path(path)
        self.fd: int | None = None

    def acquire(self, wait: float = 0.0) -> bool:
        deadline = time.time() + wait
        while True:
            try:
                self.fd = os.open(self.path, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
                os.write(self.fd, str(os.getpid()).encode())
                return True
            except FileExistsError:
                if time.time() >= deadline:
                    return False
                time.sleep(0.2)

    def release(self) -> None:
        if self.fd is not None:
            os.close(self.fd)
            self.fd = None
        try:
            self.path.unlink()
        except FileNotFoundError:
            pass

    def __enter__(self):
        if not self.acquire():
            raise RuntimeError("another run holds %s" % self.path)
        return self

    def __exit__(self, *exc):
        self.release()
        return False


class Journal:
    """Append-only record of finished files, so an interrupted run resumes instead of restarting."""

    def __init__(self, path: pathlib.Path):
        self.path = pathlib.Path(path)
        self.done: set[str] = set()
        if self.path.exists():
            for line in self.path.read_text(errors="replace").splitlines():
                try:
                    self.done.add(json.loads(line)["path"])
                except Exception:
                    continue

    def mark(self, path) -> None:
        p = str(path)
        if p in self.done:
            return
        self.done.add(p)
        with self.path.open("a") as fh:
            fh.write(json.dumps({"path": p}) + "\n")

    def pending(self, files):
        return [f for f in files if str(f) not in self.done]
