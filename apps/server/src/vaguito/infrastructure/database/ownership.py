"""Local SQLite execution ownership, independent of business transactions."""

import sys
from collections.abc import Generator
from contextlib import contextmanager
from pathlib import Path
from uuid import UUID

from sqlalchemy.engine import URL

if sys.platform == "win32":
    import msvcrt
else:
    import fcntl


class ExecutionBusyError(Exception):
    """Ownership unavailable or unsupported. Never assume inactivity."""


@contextmanager
def execution_guard(url: URL, identity: UUID) -> Generator[None]:
    if (
        url.get_backend_name() != "sqlite"
        or not url.database
        or url.database == ":memory:"
        or "uri" in url.query
    ):
        raise ExecutionBusyError
    # Fixed stripes bound file count. A collision only denies concurrent work.
    # Never unlink these files: a new inode would defeat an existing lock.
    try:
        path = Path(url.database).resolve(strict=True)
        lock = path.with_name(f"{path.name}.{identity.int % 256:02x}.turn-lock")
        stream = lock.open("a+b")
    except OSError:
        raise ExecutionBusyError from None
    with stream:
        try:
            if sys.platform == "win32":
                stream.seek(0)
                msvcrt.locking(stream.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                fcntl.flock(stream.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            raise ExecutionBusyError from None
        yield  # Closing the handle releases ownership, including on process exit.
