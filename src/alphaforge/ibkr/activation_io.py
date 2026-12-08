"""Private bounded input/evidence and a real controlling-terminal human gate."""

import json
import os
import select
import stat
import termios
from pathlib import Path
from time import monotonic_ns

from alphaforge.ibkr.observations import require


def _outside_git(path: Path) -> None:
    require(
        not any((p / ".git").exists() for p in (path, *path.parents)),
        "private_evidence_outside_git_required",
    )


def _private_directory(path: Path) -> int:
    _outside_git(path.resolve(strict=True))
    require(not path.is_symlink(), "private_directory_symlink")
    fd = os.open(path, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC)
    try:
        info = os.fstat(fd)
        require(
            info.st_uid == os.getuid() and stat.S_IMODE(info.st_mode) == 0o700,
            "private_directory_mode",
        )
        return fd
    except BaseException:
        os.close(fd)
        raise


def read_preflight(path: Path) -> bytes:
    require(path.suffix == ".json", "preflight_json_required")
    directory = _private_directory(path.parent)
    fd = None
    try:
        fd = os.open(
            path.name, os.O_RDONLY | os.O_NONBLOCK | os.O_NOFOLLOW | os.O_CLOEXEC, dir_fd=directory
        )
        info = os.fstat(fd)
        require(
            stat.S_ISREG(info.st_mode)
            and info.st_uid == os.getuid()
            and stat.S_IMODE(info.st_mode) == 0o600
            and info.st_nlink == 1,
            "private_preflight_file",
        )
        data = os.read(fd, 16_385)
        require(0 < len(data) <= 16_384, "preflight_size")
        return data
    finally:
        if fd is not None:
            os.close(fd)
        os.close(directory)


class PrivateEvidence:
    """Exclusive per-attempt 0700 directory, exclusive 0600 durable files."""

    def __init__(self, root: Path, attempt_id: str) -> None:
        require(
            len(attempt_id) == 32 and all(c in "0123456789abcdef" for c in attempt_id), "attempt_id"
        )
        parent = _private_directory(root)
        try:
            os.mkdir(attempt_id, mode=0o700, dir_fd=parent)
            self._fd = os.open(
                attempt_id, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=parent
            )
            os.fsync(parent)
        finally:
            os.close(parent)
        self._bytes = 0

    def write(self, name: str, value: object) -> None:
        require(
            name in {"intent.json", "approval.json", "raw.json", "result.json"}, "evidence_filename"
        )
        data = (json.dumps(value, sort_keys=True, separators=(",", ":")) + "\n").encode()
        require(self._bytes + len(data) <= 16_777_216, "private_evidence_bound")
        fd = os.open(
            name,
            os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW | os.O_CLOEXEC,
            0o600,
            dir_fd=self._fd,
        )
        self._bytes += len(data)
        try:
            offset = 0
            while offset < len(data):
                written = os.write(fd, data[offset:])
                require(written > 0, "private_evidence_write")
                offset += written
            os.fsync(fd)
        finally:
            os.close(fd)
        os.fsync(self._fd)

    def close(self) -> None:
        os.close(self._fd)


class OperatorTerminal:
    """No stdin/env/file approval. Secret account input never enables echo."""

    def __init__(self) -> None:
        self._fd = os.open("/dev/tty", os.O_RDWR | os.O_NOFOLLOW | os.O_CLOEXEC)
        if not os.isatty(self._fd):
            os.close(self._fd)
            raise ValueError("operator_terminal_required")

    def require_foreground(self) -> None:
        """Operational decisions use the controlling terminal of the foreground group."""
        require(type(self) is OperatorTerminal, "owner_tty_required")
        fd = getattr(self, "_fd", None)
        require(type(fd) is int and fd >= 0 and os.isatty(fd), "owner_tty_required")
        current = os.open("/dev/tty", os.O_RDWR | os.O_NOFOLLOW | os.O_CLOEXEC)
        try:
            require(
                os.path.samestat(os.fstat(fd), os.fstat(current))
                and os.tcgetpgrp(fd) == os.tcgetpgrp(current) == os.getpgrp(),
                "owner_foreground_tty_required",
            )
        finally:
            os.close(current)

    def read(
        self,
        prompt: str,
        *,
        secret: bool,
        deadline_ns: int,
        accepted_clock=None,
        prompt_start_ns=None,
    ):
        original = termios.tcgetattr(self._fd)
        current = original.copy()
        current[3] &= ~termios.ECHO
        termios.tcsetattr(self._fd, termios.TCSAFLUSH, current)
        try:
            data = prompt.encode()
            offset = 0
            while offset < len(data):
                require(monotonic_ns() < deadline_ns, "operator_approval_expired")
                if offset == 0 and prompt_start_ns is not None:
                    require(monotonic_ns() < prompt_start_ns, "paper_admission_expired")
                written = os.write(self._fd, data[offset:])
                require(written > 0, "operator_prompt_incomplete")
                offset += written
            result = bytearray()
            while True:
                remaining = (deadline_ns - monotonic_ns()) / 1_000_000_000
                require(0 < remaining <= 120, "operator_approval_expired")
                require(
                    select.select([self._fd], [], [], remaining)[0], "operator_approval_expired"
                )
                char = os.read(self._fd, 1)
                require(bool(char), "operator_approval_missing")
                if char in {b"\n", b"\r"}:
                    accepted = accepted_clock() if accepted_clock is not None else None
                    break
                result.extend(char)
                require(len(result) <= 256, "operator_input_bound")
            answer = result.decode("ascii")
            return (answer, accepted) if accepted_clock is not None else answer
        finally:
            termios.tcsetattr(self._fd, termios.TCSAFLUSH, original)
            os.write(self._fd, b"\n")

    def close(self) -> None:
        os.close(self._fd)
