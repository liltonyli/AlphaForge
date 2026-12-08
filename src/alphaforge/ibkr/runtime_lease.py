"""Cooperative, local per-client ownership across AlphaForge processes."""

import fcntl
import os
import stat
import uuid
from contextlib import suppress
from pathlib import Path
from typing import Self

from alphaforge.ibkr.observations import integer, require
from alphaforge.paper.storage import release_after

# A canonical location across worktrees/processes; no environment override.
LEASE_ROOT = Path("/tmp") / f"alphaforge-ibkr-runtime-{os.getuid()}"


class LocalClientLease:
    """One persistent inode, flock and random epoch; never a broker identity."""

    def __init__(self, client_id: int) -> None:
        integer(client_id, 1)
        self.client_id = client_id
        self.epoch = uuid.uuid4().hex
        self._pid = os.getpid()
        self._fd: int | None = None
        self._entered = False
        try:
            LEASE_ROOT.mkdir(mode=0o700)
        except FileExistsError:
            pass
        root_stat = LEASE_ROOT.lstat()
        require(
            stat.S_ISDIR(root_stat.st_mode)
            and root_stat.st_uid == os.getuid()
            and stat.S_IMODE(root_stat.st_mode) == 0o700,
            "unsafe_lease_directory",
        )
        try:
            self._acquire(root_stat)
        except BaseException:
            fd, self._fd = self._fd, None
            if fd is not None:
                # Closing this open description also rolls back its flock, if acquired.
                with suppress(BaseException):
                    os.close(fd)
            raise

    def _acquire(self, root_stat):
        root_fd = os.open(LEASE_ROOT, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
        with release_after(os.close, root_fd):
            opened = os.fstat(root_fd)
            require(
                (opened.st_dev, opened.st_ino) == (root_stat.st_dev, root_stat.st_ino),
                "lease_directory_changed",
            )
            name = f"client-{self.client_id}.lock"
            flags = os.O_RDWR | os.O_NOFOLLOW | os.O_CLOEXEC
            try:
                self._fd = os.open(name, flags | os.O_CREAT | os.O_EXCL, 0o600, dir_fd=root_fd)
            except FileExistsError:
                # Releases never unlink. Both paths validate and flock the same
                # inode, avoiding a nonexclusive create/open race on this Mac.
                self._fd = os.open(name, flags, dir_fd=root_fd)
            fd = self._fd
            info = os.fstat(fd)
            require(
                stat.S_ISREG(info.st_mode)
                and info.st_uid == os.getuid()
                and stat.S_IMODE(info.st_mode) == 0o600
                and info.st_nlink == 1,
                "unsafe_lease_file",
            )
            try:
                fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError:
                raise ValueError("client_id_already_owned") from None
            self._identity = info.st_dev, info.st_ino
            self._path = LEASE_ROOT / name
            self.check()

    def check(self) -> None:
        require(os.getpid() == self._pid and self._fd is not None, "lease_not_owned")
        root = LEASE_ROOT.lstat()
        require(
            stat.S_ISDIR(root.st_mode)
            and root.st_uid == os.getuid()
            and stat.S_IMODE(root.st_mode) == 0o700,
            "unsafe_lease_directory",
        )
        info = os.fstat(self._fd)
        current = self._path.lstat()
        require(
            (info.st_dev, info.st_ino) == self._identity == (current.st_dev, current.st_ino)
            and stat.S_ISREG(current.st_mode)
            and current.st_uid == os.getuid()
            and stat.S_IMODE(current.st_mode) == 0o600
            and current.st_nlink == 1,
            "lease_inode_changed",
        )

    def close(self) -> None:
        fd, self._fd = self._fd, None
        if fd is not None:
            # A forked child must not explicitly unlock the parent's flock.
            try:
                if os.getpid() == self._pid:
                    fcntl.flock(fd, fcntl.LOCK_UN)
            finally:
                os.close(fd)

    def __enter__(self) -> Self:
        require(not self._entered, "lease_already_entered")
        try:
            self.check()
            self._entered = True
        except BaseException:
            with suppress(BaseException):
                self.close()
            raise
        return self

    def __exit__(self, *_exc: object) -> None:
        self.close()
