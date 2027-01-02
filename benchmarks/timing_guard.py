"""Refuse competing edit timing jobs in a checkout. Never touch product locks."""

from contextlib import contextmanager
import os
from pathlib import Path


@contextmanager
def exclusive(root: Path):
    folder = root / ".build"
    folder.mkdir(exist_ok=True)
    # Keep one inode across invocations. Closing releases the OS lock on
    # every exit, including a failed experiment. Never unlink a live lock.
    with (folder / "edit-timing.lock").open("a+b") as lock:
        try:
            if os.name == "nt":
                import msvcrt

                lock.seek(0)
                msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl

                fcntl.flock(lock.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError as exc:
            raise SystemExit(f"cannot reserve exclusive edit timing: {exc}") from exc
        yield
