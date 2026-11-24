"""Bounded descriptor-relative reads; no symlinks, special files or reference following."""

import hashlib
import json
import os
import re
import stat
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

MAX_FILE = 2_097_152
MAX_TOTAL = 16_777_216
NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,95}\Z")


class Rejected(ValueError):
    """Fixed public failure; never attach private input to this exception."""


def require(condition: object) -> None:
    if not condition:
        raise Rejected("INVALID_DATA")


def decode_json(data: bytes) -> object:
    """Strict JSON for object and sequence publication artifacts alike."""

    def pairs(items: list) -> dict:
        result = {}
        for key, value in items:
            require(key not in result)
            result[key] = value
        return result

    try:
        return json.loads(data, object_pairs_hook=pairs, parse_constant=lambda _: require(False))
    except (ValueError, UnicodeError, RecursionError):
        raise Rejected("INVALID_DATA") from None


def decode(data: bytes) -> dict:
    result = decode_json(data)
    require(type(result) is dict)
    return result


def encode(value: dict) -> bytes:
    data = (
        json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False) + "\n"
    ).encode()
    require(len(data) <= MAX_FILE)
    return data


def stamp(s: os.stat_result) -> tuple:
    return (s.st_dev, s.st_ino, s.st_mode, s.st_size, s.st_mtime_ns, s.st_ctime_ns)


@contextmanager
def directory(path: Path, *, private: bool = False) -> Iterator[int]:
    require(path.is_absolute() and ".." not in path.parts)
    fd = os.open("/", os.O_RDONLY | os.O_DIRECTORY)
    try:
        for part in path.parts[1:]:
            child = os.open(part, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=fd)
            os.close(fd)
            fd = child
        if private:
            s = os.fstat(fd)
            require(s.st_uid == os.getuid() and stat.S_IMODE(s.st_mode) == 0o700)
        yield fd
    finally:
        os.close(fd)


def read_file(fd: int, name: str, *, private: bool = False) -> bytes:
    require(type(name) is str and NAME.fullmatch(name))
    handle = os.open(name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=fd)
    try:
        before = os.fstat(handle)
        require(stat.S_ISREG(before.st_mode) and before.st_nlink == 1)
        require(0 < before.st_size <= MAX_FILE)
        if private:
            require(before.st_uid == os.getuid() and stat.S_IMODE(before.st_mode) == 0o600)
        chunks, total = [], 0
        while True:
            chunk = os.read(handle, min(65536, MAX_FILE + 1 - total))
            if not chunk:
                break
            chunks.append(chunk)
            total += len(chunk)
            require(total <= MAX_FILE)
        require(total == before.st_size)
        require(stamp(before) == stamp(os.fstat(handle)))
        require(stamp(before) == stamp(os.stat(name, dir_fd=fd, follow_symlinks=False)))
        return b"".join(chunks)
    finally:
        os.close(handle)


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def entries(fd: int, limit: int = 64) -> list[str]:
    result = []
    with os.scandir(fd) as iterator:
        for entry in iterator:
            result.append(entry.name)
            require(len(result) <= limit)
    return result
