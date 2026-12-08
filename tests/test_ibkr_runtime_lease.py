"""Real local OS-lock races; explicitly synthetic ownership, no TWS or sockets."""

import errno
import json
import os
import select
import subprocess
import sys
from pathlib import Path

import pytest

from alphaforge.ibkr import runtime_lease as leases

WORKER = r"""
import json, os, sys
from pathlib import Path
def deny(event, args):
    if event.startswith("socket."):
        raise PermissionError("no sockets")
sys.addaudithook(deny)
from alphaforge.ibkr import runtime_lease as leases
leases.LEASE_ROOT = Path(sys.argv[1])
print("ready", flush=True)
sys.stdin.read(1)
lease = None
try:
    lease = leases.LocalClientLease(int(sys.argv[2]))
    print(json.dumps({"owned": True, "epoch": lease.epoch}), flush=True)
except ValueError as exc:
    print(json.dumps({"owned": False, "code": str(exc)}), flush=True)
sys.stdin.read(1)
if sys.argv[3] == "crash":
    os._exit(0)
if lease:
    lease.close()
"""


@pytest.fixture
def root(tmp_path, monkeypatch):
    root = tmp_path / "leases"
    monkeypatch.setattr(leases, "LEASE_ROOT", root)
    return root


def worker(root, client=5, mode="normal"):
    process = subprocess.Popen(
        [sys.executable, "-c", WORKER, str(root), str(client), mode],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        env={**os.environ, "PYTHONPATH": str(Path("src").resolve())},
    )
    assert read_line(process).strip() == "ready"
    return process


def read_line(process):
    ready, _, _ = select.select([process.stdout], [], [], 10)
    if not ready:
        process.kill()
        process.wait(timeout=5)
        pytest.fail("Synthetic lease worker exceeded bounded wait")
    line = process.stdout.readline()
    assert line, process.stderr.read()
    return line


def signal(process):
    process.stdin.write("x")
    process.stdin.flush()


def finish(process):
    try:
        signal(process)
    except BrokenPipeError:
        pass
    process.wait(timeout=10)
    assert process.returncode == 0, process.stderr.read()


def test_same_client_rejected_across_actual_processes_then_released(root):
    owner = leases.LocalClientLease(5)
    child = worker(root)
    try:
        signal(child)
        result = json.loads(read_line(child))
        assert result == {"owned": False, "code": "client_id_already_owned"}
    finally:
        finish(child)
        owner.close()
    with leases.LocalClientLease(5) as replacement:
        assert replacement.epoch != owner.epoch


def test_overlapping_processes_have_exactly_one_owner(root):
    children = [worker(root), worker(root)]
    try:
        for child in children:
            signal(child)
        outcomes = [json.loads(read_line(child)) for child in children]
        assert sum(result["owned"] for result in outcomes) == 1
        assert next(r for r in outcomes if not r["owned"])["code"] == "client_id_already_owned"
    finally:
        for child in children:
            finish(child)


def test_kernel_release_after_process_death_and_no_pidfile_authority(root):
    child = worker(root, mode="crash")
    signal(child)
    old = json.loads(read_line(child))
    assert old["owned"]
    inode = (root / "client-5.lock").stat().st_ino
    with pytest.raises(ValueError, match="client_id_already_owned"):
        leases.LocalClientLease(5)
    finish(child)
    with leases.LocalClientLease(5) as new:
        assert new.epoch != old["epoch"]
        assert (root / "client-5.lock").stat().st_ino == inode


def test_distinct_client_namespaces_and_old_close_cannot_release_new_owner(root):
    old = leases.LocalClientLease(5)
    old.close()
    new = leases.LocalClientLease(5)
    different = leases.LocalClientLease(6)
    try:
        old.close()
        with pytest.raises(ValueError, match="client_id_already_owned"):
            leases.LocalClientLease(5)
        new.check()
        different.check()
    finally:
        new.close()
        different.close()


@pytest.mark.parametrize(
    "kind", ["directory_symlink", "file_symlink", "hardlink", "directory_mode", "file_mode"]
)
def test_unsafe_filesystem_ownership_fails_closed(root, tmp_path, kind):
    if kind == "directory_symlink":
        target = tmp_path / "target"
        target.mkdir(mode=0o700)
        root.symlink_to(target, target_is_directory=True)
    else:
        root.mkdir(mode=0o700)
        path = root / "client-5.lock"
        if kind == "file_symlink":
            target = tmp_path / "target"
            target.touch(mode=0o600)
            path.symlink_to(target)
        elif kind == "hardlink":
            path.touch(mode=0o600)
            os.link(path, tmp_path / "other-link")
        elif kind == "directory_mode":
            root.chmod(0o755)
        else:
            path.touch(mode=0o644)
            path.chmod(0o644)
    with pytest.raises((ValueError, OSError)):
        leases.LocalClientLease(5)


def test_replaced_inode_or_lost_permissions_invalidates_existing_owner(root):
    lease = leases.LocalClientLease(5)
    path = root / "client-5.lock"
    path.rename(root / "original.lock")  # Private synthetic adversarial directory.
    path.touch(mode=0o600)
    try:
        with pytest.raises(ValueError, match="lease_inode_changed"):
            lease.check()
    finally:
        lease.close()
    with leases.LocalClientLease(5) as fresh:
        root.chmod(0o755)
        with pytest.raises(ValueError, match="unsafe_lease_directory"):
            fresh.check()
        root.chmod(0o700)


@pytest.mark.skipif(not hasattr(os, "fork"), reason="POSIX fork ownership fence")
def test_forked_child_cannot_dispatch_or_unlock_parent(root):
    lease = leases.LocalClientLease(5)
    pid = os.fork()
    if pid == 0:
        try:
            try:
                lease.check()
            except ValueError as exc:
                if str(exc) != "lease_not_owned":
                    os._exit(2)
            else:
                os._exit(3)
            lease.close()
            os._exit(0)
        except BaseException:
            os._exit(4)
    _, status = os.waitpid(pid, 0)
    try:
        assert os.waitstatus_to_exitcode(status) == 0
        lease.check()
        with pytest.raises(ValueError, match="client_id_already_owned"):
            leases.LocalClientLease(5)
    finally:
        lease.close()


@pytest.mark.parametrize("phase", ["constructor", "entry"])
def test_lease_setup_interrupt_releases_only_its_fd(root, monkeypatch, phase):
    primary = KeyboardInterrupt()
    check = leases.LocalClientLease.check
    calls = []
    with leases.LocalClientLease(6) as other:

        def interrupt(lease):
            calls.append((lease, lease._fd))
            if len(calls) == (1 if phase == "constructor" else 2):
                raise primary
            check(lease)

        with monkeypatch.context() as m:
            m.setattr(leases.LocalClientLease, "check", interrupt)
            with pytest.raises(KeyboardInterrupt) as caught:
                with leases.LocalClientLease(5):
                    pytest.fail("interrupted lease entered")
        lease, fd = calls[0]
        assert caught.value is primary and lease._fd is None
        with pytest.raises(OSError) as closed:
            os.fstat(fd)
        assert closed.value.errno == errno.EBADF
        with leases.LocalClientLease(5) as reacquired:
            reacquired.check()
            other.check()
            with pytest.raises(ValueError, match="client_id_already_owned"):
                leases.LocalClientLease(6)


def test_entry_cleanup_failure_cannot_replace_entry_interrupt(root, monkeypatch):
    first = KeyboardInterrupt()
    lease = leases.LocalClientLease(5)
    cleanup = lease.close

    def fail_check():
        raise first

    def close_then_fail():
        cleanup()
        raise OSError("synthetic cleanup failure")

    monkeypatch.setattr(lease, "check", fail_check)
    monkeypatch.setattr(lease, "close", close_then_fail)
    with pytest.raises(KeyboardInterrupt) as caught:
        with lease:
            pytest.fail("interrupted lease entered")
    assert caught.value is first and lease._fd is None
    with leases.LocalClientLease(5) as replacement:
        replacement.check()
