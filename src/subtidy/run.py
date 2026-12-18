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
                if self._stale():
                    self._break_stale()
                    continue
                if time.time() >= deadline:
                    return False
                time.sleep(0.2)

    def _stale(self) -> bool:
        """A lock whose recorded pid is gone belongs to a crashed run."""
        try:
            pid = int(self.path.read_text().strip() or "0")
        except (OSError, ValueError):
            return False
        if pid <= 0:
            return False
        try:
            os.kill(pid, 0)
        except ProcessLookupError:
            return True
        except PermissionError:
            return False                      # alive, owned by another user
        return False

    def _break_stale(self) -> None:
        try:
            self.path.unlink()
        except FileNotFoundError:
            pass

    def release(self) -> None:
        owned = self.fd is not None
        if owned:
            os.close(self.fd)
            self.fd = None
        if owned:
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
