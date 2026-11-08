"""Private local operator identity pin. Not a broker credential or authorization token."""

import fcntl
import json
import os
import stat
import subprocess
from collections.abc import Iterator
from contextlib import contextmanager
from uuid import UUID, uuid4

from alphaforge.paper.alpaca_readonly import PAPER_HOST
from alphaforge.paper.readonly_models import ReadErrorCode, ReadOnlyError, check, identity

DIRECTORY = ".paper-identity"
FILENAME = "account.json"
LOCK_NAME = ".identity.lock"


def _private(info: os.stat_result, *, directory: bool) -> None:
    check(info.st_uid == os.getuid(), ReadErrorCode.CONFIGURATION)
    check(stat.S_IMODE(info.st_mode) == (0o700 if directory else 0o600))
    check(stat.S_ISDIR(info.st_mode) if directory else stat.S_ISREG(info.st_mode))
    if not directory:
        check(info.st_nlink == 1)


@contextmanager
def identity_directory(*, create: bool = False) -> Iterator[int]:
    """Hold one exclusive process lock for the complete read/publish/cleanup operation."""
    fd = lock_fd = None
    try:
        ignored = subprocess.run(
            ["git", "check-ignore", "-q", "--", f"{DIRECTORY}/{FILENAME}"],
            capture_output=True,
            timeout=5,
        )
        check(ignored.returncode == 0, ReadErrorCode.CONFIGURATION)
        if create:
            try:
                os.mkdir(DIRECTORY, 0o700)
            except FileExistsError:
                pass
        fd = os.open(DIRECTORY, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
        _private(os.fstat(fd), directory=True)
        lock_fd = os.open(
            LOCK_NAME,
            os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW | os.O_NONBLOCK,
            0o600,
            dir_fd=fd,
        )
        _private(os.fstat(lock_fd), directory=False)
        fcntl.flock(lock_fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        leased = os.fstat(lock_fd)
        named = os.stat(LOCK_NAME, dir_fd=fd, follow_symlinks=False)
        _private(named, directory=False)
        check((leased.st_dev, leased.st_ino) == (named.st_dev, named.st_ino))
        yield fd
    except (OSError, subprocess.SubprocessError):
        raise ReadOnlyError(ReadErrorCode.CONFIGURATION) from None
    finally:
        if lock_fd is not None:
            os.close(lock_fd)  # Closing/crashing releases flock; never unlink the lock pathname.
        if fd is not None:
            os.close(fd)


def require_absent(fd: int) -> None:
    try:
        os.stat(FILENAME, dir_fd=fd, follow_symlinks=False)
    except FileNotFoundError:
        return
    raise ReadOnlyError(ReadErrorCode.CONFIGURATION)


def publish_identity(fd: int, account_id: str) -> None:
    """Atomic, exclusive name publication. Existing operator pins are never replaced."""
    identity(account_id)
    check(UUID(account_id).int != 0)
    payload = json.dumps(
        {
            "schema_version": 1,
            "paper_host": PAPER_HOST,
            "account_id": account_id,
            "identity_check": "operator_account_number_match",
        },
        sort_keys=True,
    ).encode("ascii")
    temporary = f".pending-{uuid4().hex}"
    linked = False
    created = False
    try:
        handle = os.open(
            temporary, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600, dir_fd=fd
        )
        created = True
        with os.fdopen(handle, "wb") as stream:
            _private(os.fstat(stream.fileno()), directory=False)
            stream.write(payload)
            stream.flush()
            os.fsync(stream.fileno())
        os.link(temporary, FILENAME, src_dir_fd=fd, dst_dir_fd=fd, follow_symlinks=False)
        linked = True
        os.unlink(temporary, dir_fd=fd)
        os.fsync(fd)
    except Exception:
        if linked:
            os.unlink(FILENAME, dir_fd=fd)
        raise
    finally:
        if created:
            try:
                os.unlink(temporary, dir_fd=fd)
            except FileNotFoundError:
                pass


def _read(fd: int) -> bytes:
    handle = os.open(FILENAME, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=fd)
    with os.fdopen(handle, "rb") as stream:
        _private(os.fstat(stream.fileno()), directory=False)
        payload = stream.read(1025)
    check(len(payload) <= 1024)
    return payload


def load_identity() -> str:
    try:
        with identity_directory() as fd:
            payload = _read(fd)

        def pairs(items):
            result = {}
            for key, value in items:
                check(key not in result)
                result[key] = value
            return result

        data = json.loads(payload, object_pairs_hook=pairs)
        check(
            type(data) is dict
            and set(data) == {"schema_version", "paper_host", "account_id", "identity_check"}
        )
        check(type(data["schema_version"]) is int and data["schema_version"] == 1)
        check(data["paper_host"] == PAPER_HOST)
        check(data["identity_check"] == "operator_account_number_match")
        result = identity(data["account_id"])
        check(UUID(result).int != 0)
        return result
    except (OSError, ValueError, TypeError, UnicodeError, RecursionError):
        raise ReadOnlyError(ReadErrorCode.CONFIGURATION) from None


def forget_identity() -> None:
    """Explicit local cleanup; never contacts a broker or repairs an unsafe path."""
    with identity_directory() as fd:
        _read(fd)  # Check ownership/type/permissions before unlinking the fixed filename.
        os.unlink(FILENAME, dir_fd=fd)
        os.fsync(fd)
