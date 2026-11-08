"""Cross-process local identity races. No credentials or network requests."""

import multiprocessing
import os
import socket
import stat
import subprocess
from pathlib import Path

import pytest

from alphaforge.paper import paper_identity as pins
from alphaforge.paper.readonly_models import ReadErrorCode, ReadOnlyError

IDS = tuple(f"00000000-0000-0000-0000-{value:012d}" for value in range(1, 5))
LOCK_NAME = ".identity.lock"


def _worker(root, action, result, ready=None, release=None, gate=None, value=IDS[0]):
    """Spawned workers use real OS locks and private synthetic files only."""
    os.chdir(root)

    def forbidden(*args, **kwargs):
        raise AssertionError("network forbidden")

    socket.create_connection = forbidden
    socket.socket.connect = forbidden
    try:
        if gate is not None:
            gate.wait(timeout=20)
        if action == "paused_cleanup":
            original_read = pins._read

            def paused(fd):
                payload = original_read(fd)
                ready.set()
                assert release.wait(20)
                return payload

            pins._read = paused
            pins.forget_identity()
        elif action == "paused_publish":
            original_fsync = os.fsync

            def paused_fsync(fd):
                if stat.S_ISDIR(os.fstat(fd).st_mode):
                    ready.set()
                    assert release.wait(20)
                return original_fsync(fd)

            os.fsync = paused_fsync
            with pins.identity_directory(create=True) as fd:
                pins.publish_identity(fd, value)
        elif action == "cleanup":
            pins.forget_identity()
        elif action == "publish":
            with pins.identity_directory(create=True) as fd:
                pins.publish_identity(fd, value)
        elif action == "crash":
            with pins.identity_directory(create=True):
                ready.set()
                assert release.wait(20)
                os._exit(0)
        else:
            raise AssertionError("unknown action")
        result.put(("ok", value))
    except ReadOnlyError as exc:
        result.put(("error", exc.code.value))
    except FileExistsError:
        result.put(("error", "exists"))


@pytest.fixture
def private_repo(monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)
    subprocess.run(["git", "init", "-q"], check=True, capture_output=True)
    (tmp_path / ".gitignore").write_text(".paper-identity/\n")
    return tmp_path


def _start(ctx, root, action, **kwargs):
    result = ctx.Queue()
    process = ctx.Process(target=_worker, args=(str(root), action, result), kwargs=kwargs)
    process.start()
    return process, result


def _finish(worker):
    process, result = worker
    process.join(10)
    if process.is_alive():
        process.terminate()
        process.join(5)
        pytest.fail("identity operation blocked instead of failing closed")
    assert process.exitcode == 0
    return result.get(timeout=5)


def test_stale_cleanup_cannot_delete_a_new_publication(private_repo):
    ctx = multiprocessing.get_context("spawn")
    with pins.identity_directory(create=True) as fd:
        pins.publish_identity(fd, IDS[0])
    ready, release = ctx.Event(), ctx.Event()
    stale = _start(ctx, private_repo, "paused_cleanup", ready=ready, release=release)
    try:
        assert ready.wait(10)
        # Both operations run while stale cleanup is between read and unlink.
        cleanup = _finish(_start(ctx, private_repo, "cleanup"))
        publisher = _finish(_start(ctx, private_repo, "publish", value=IDS[1]))
    finally:
        release.set()
        finished = _finish(stale)
    assert cleanup == ("error", ReadErrorCode.CONFIGURATION.value)
    assert publisher == ("error", ReadErrorCode.CONFIGURATION.value)
    assert finished[0] == "ok"
    # A later explicit attempt can publish; the completed cleanup cannot delete it.
    assert _finish(_start(ctx, private_repo, "publish", value=IDS[1]))[0] == "ok"
    assert pins.load_identity() == IDS[1]


def test_cleanup_cannot_unlink_a_publisher_before_commit_finishes(private_repo):
    ctx = multiprocessing.get_context("spawn")
    ready, release = ctx.Event(), ctx.Event()
    publisher = _start(ctx, private_repo, "paused_publish", ready=ready, release=release)
    try:
        assert ready.wait(10)
        outcome = _finish(_start(ctx, private_repo, "cleanup"))
    finally:
        release.set()
        completed = _finish(publisher)
    assert outcome == ("error", ReadErrorCode.CONFIGURATION.value)
    assert completed[0] == "ok" and pins.load_identity() == IDS[0]


def test_four_simultaneous_publishers_preserve_exactly_one_record(private_repo):
    ctx = multiprocessing.get_context("spawn")
    gate = ctx.Barrier(4)
    workers = [_start(ctx, private_repo, "publish", gate=gate, value=value) for value in IDS]
    results = [_finish(worker) for worker in workers]
    winners = [value for outcome, value in results if outcome == "ok"]
    assert len(winners) == 1
    assert pins.load_identity() == winners[0]
    assert not list(Path(pins.DIRECTORY).glob(".pending-*"))


def test_process_exit_releases_lock_without_removing_stable_file(private_repo):
    ctx = multiprocessing.get_context("spawn")
    ready, release = ctx.Event(), ctx.Event()
    worker = _start(ctx, private_repo, "crash", ready=ready, release=release)
    try:
        assert ready.wait(10)
        locked = _finish(_start(ctx, private_repo, "publish"))
        lock = Path(pins.DIRECTORY, LOCK_NAME)
        inode = lock.stat().st_ino
    finally:
        release.set()
        worker[0].join(10)
        if worker[0].is_alive():
            worker[0].terminate()
            worker[0].join(5)
    assert worker[0].exitcode == 0
    assert locked == ("error", ReadErrorCode.CONFIGURATION.value)
    assert _finish(_start(ctx, private_repo, "publish"))[0] == "ok"
    assert lock.stat().st_ino == inode


def test_normal_cleanup_keeps_private_stable_lock(private_repo):
    with pins.identity_directory(create=True) as fd:
        pins.publish_identity(fd, IDS[0])
    lock = Path(pins.DIRECTORY, LOCK_NAME)
    inode = lock.stat().st_ino
    pins.forget_identity()
    assert not Path(pins.DIRECTORY, pins.FILENAME).exists()
    assert lock.stat().st_ino == inode and stat.S_IMODE(lock.stat().st_mode) == 0o600
    with pins.identity_directory() as fd:
        pins.publish_identity(fd, IDS[1])
    assert pins.load_identity() == IDS[1] and lock.stat().st_ino == inode


@pytest.mark.parametrize("unsafe", ["symlink", "hardlink", "fifo", "permissions"])
def test_unsafe_lock_file_is_rejected(private_repo, unsafe):
    directory = Path(pins.DIRECTORY)
    directory.mkdir(mode=0o700)
    lock = directory / LOCK_NAME
    other = private_repo / "other"
    other.touch(mode=0o600)
    if unsafe == "symlink":
        lock.symlink_to(other)
    elif unsafe == "hardlink":
        os.link(other, lock)
    elif unsafe == "fifo":
        os.mkfifo(lock, 0o600)
    else:
        lock.touch(mode=0o644)
    with pytest.raises(ReadOnlyError):
        with pins.identity_directory():
            pytest.fail("unsafe lock accepted")


def test_lock_syscall_failure_preserves_identity_and_fixed_diagnostics(private_repo, monkeypatch):
    with pins.identity_directory(create=True) as fd:
        pins.publish_identity(fd, IDS[0])

    def failed_lock(*args):
        raise OSError("PRIVATE-LOCK-DETAIL")

    with monkeypatch.context() as patch:
        patch.setattr(pins.fcntl, "flock", failed_lock)
        with pytest.raises(ReadOnlyError) as exc:
            pins.forget_identity()
        assert exc.value.code is ReadErrorCode.CONFIGURATION
        assert "PRIVATE-LOCK-DETAIL" not in str(exc.value)
    assert pins.load_identity() == IDS[0]


def test_replaced_lock_inode_is_rejected(private_repo, monkeypatch):
    with pins.identity_directory(create=True) as fd:
        pins.publish_identity(fd, IDS[0])
    real_flock = pins.fcntl.flock

    def replace_after_lock(fd, operation):
        real_flock(fd, operation)
        lock = Path(pins.DIRECTORY, LOCK_NAME)
        lock.unlink()
        lock.touch(mode=0o600)

    with monkeypatch.context() as patch:
        patch.setattr(pins.fcntl, "flock", replace_after_lock)
        with pytest.raises(ReadOnlyError):
            pins.forget_identity()
    assert pins.load_identity() == IDS[0]
