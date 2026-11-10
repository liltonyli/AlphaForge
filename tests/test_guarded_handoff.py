"""Deterministic stop/admission races and crash replay; exclusively synthetic HTTP."""

import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from pathlib import Path
from threading import Event

import pytest
import test_coordination as fixture
import test_http_coordination as http
from test_pinned_execution import Setup, anchor, open_pinned

from alphaforge.paper.codec import loads
from alphaforge.paper.fake_models import Transmission
from alphaforge.paper.guarded_http import _decision, _GuardedAdapter
from alphaforge.paper.http_coordination import FakePaperHTTP
from alphaforge.paper.order_http_models import HTTPCode, HTTPFault
from alphaforge.paper.storage import StateStore, StorageError


@pytest.fixture(autouse=True)
def offline(monkeypatch):
    http.offline.__wrapped__(monkeypatch)


@pytest.mark.parametrize("stop", ["kill", "revoke", "context", "owner"])
def test_stop_registration_wins_before_admission(tmp_path, monkeypatch, stop):
    s = Setup(tmp_path / "stop.sqlite3")
    binding, permit = s.ready()
    s.transport.script(submissions=(s.reply(binding),))
    entered, resume, registered = Event(), Event(), Event()
    original = _GuardedAdapter._admit_handoff
    request_stop = s.core._core._request_stop

    def pause(self, entry, request):
        entered.set()
        assert resume.wait(5)
        return original(self, entry, request)

    def register():
        request_stop()
        registered.set()

    def stopping():
        if stop == "kill":
            return s.core.set_kill_switch(True)
        if stop == "revoke":
            return s.core.revoke(permit)
        if stop == "owner":
            return s.core.fence_owner()
        return s.core.change_context(
            policy_version="policy-next", session=s.core._core._adapter._session
        )

    monkeypatch.setattr(_GuardedAdapter, "_admit_handoff", pause)
    monkeypatch.setattr(s.core._core, "_request_stop", register)
    with ThreadPoolExecutor(2) as pool:
        dispatch = pool.submit(s.core.dispatch, binding, permit)
        assert entered.wait(5)
        stopping_future = pool.submit(stopping)
        assert registered.wait(5)
        assert s.core.control_status[1:3] == (True, 1)
        assert not s.transport._sent
        resume.set()
        report = dispatch.result(5)
        stopping_future.result(5)
    assert report.transmission is Transmission.NOT_SENT
    assert not s.transport.http_requests
    assert s.core.control_status[1:3] == (True, 0)
    http.held(s.core.inspect())
    for _ in range(2):
        s.reopen()
        assert s.core.inspect().kill_switch
        http.held(s.core.inspect())
    s.core.close()


def test_admission_wins_stop_cannot_claim_unsent(tmp_path, monkeypatch):
    s = Setup(tmp_path / "admitted.sqlite3")
    binding, permit = s.ready()
    s.transport.script(submissions=(HTTPFault(HTTPCode.TIMEOUT, True),))
    entered, resume, registered = Event(), Event(), Event()
    original, request_stop = FakePaperHTTP._send, s.core._core._request_stop

    def pause(self, request):
        entered.set()
        assert resume.wait(5)
        return original(self, request)

    def register():
        request_stop()
        registered.set()

    monkeypatch.setattr(FakePaperHTTP, "_send", pause)
    monkeypatch.setattr(s.core._core, "_request_stop", register)
    with ThreadPoolExecutor(3) as pool:
        dispatch = pool.submit(s.core.dispatch, binding, permit)
        assert entered.wait(5)
        stop = pool.submit(s.core.set_kill_switch, True)
        assert registered.wait(5)
        duplicate = pool.submit(s.core.dispatch, binding, permit)
        assert s.core.control_status[2] == 1
        resume.set()
        report = dispatch.result(5)
        stop.result(5)
        duplicate.result(5)
    assert report.transmission is Transmission.POTENTIALLY_SENT
    assert len(s.transport.http_requests) == 1
    assert s.core.control_status[2] == 0
    for _ in range(3):
        s.reopen()
        assert s.core.inspect().kill_switch and s.core.inspect().recovery_required
        http.held(s.core.inspect())
        s.core.dispatch(binding, permit)
    assert len(s.transport.http_requests) == 1
    s.core.close()


@pytest.mark.parametrize(
    "marker,nth,after,sent",
    [
        ("PREPARED", 1, True, 0),
        ("PREPARED", 2, False, 0),
        ("PREPARED", 2, True, 0),
        ("BROKER", 1, False, 1),
        ("BROKER", 1, True, 1),
        ("DONE", 1, False, 1),
        ("DONE", 1, True, 1),
    ],
)
def test_interrupted_decisions_recover_without_resending(
    tmp_path, monkeypatch, marker, nth, after, sent
):
    s = Setup(tmp_path / "crash.sqlite3")
    binding, permit = s.ready()
    s.transport.script(submissions=(s.reply(binding),))
    original, count = StateStore.append, []

    def crash(self, kind, payload, state):
        if kind == marker:
            count.append(True)
            if len(count) == nth:
                if after:
                    original(self, kind, payload, state)
                raise fixture.Crash()
        return original(self, kind, payload, state)

    with monkeypatch.context() as m:
        m.setattr(StateStore, "append", crash)
        with pytest.raises(fixture.Crash):
            s.core.dispatch(binding, permit)
    assert len(s.transport.http_requests) == sent
    for _ in range(3):
        s.reopen()
        report = s.core.inspect()
        assert report.kill_switch
        http.held(report)
        assert s.core.binding == binding
        s.core.dispatch(binding, permit)
    assert len(s.transport.http_requests) == sent
    s.core.close()


def test_stop_failure_never_completes_ticket(tmp_path, monkeypatch):
    s = Setup(tmp_path / "stop-fail.sqlite3")
    s.ready()
    original = StateStore.append

    def fail(self, kind, payload, state):
        if kind == "DONE":
            raise StorageError()
        return original(self, kind, payload, state)

    with monkeypatch.context() as m:
        m.setattr(StateStore, "append", fail)
        report = s.core.set_kill_switch(True)
    assert report.kill_switch
    assert s.core.control_status[1:] == (True, 1, True)
    assert report.outcome.value == "ERROR"
    s.reopen()
    assert s.core.inspect().kill_switch
    assert s.core.control_status[1:] == (True, 0, False)
    s.core.close()


def test_new_stop_during_rearm_cannot_be_cleared(tmp_path, monkeypatch):
    s = Setup(tmp_path / "rearm.sqlite3")
    s.ready()
    s.core.set_kill_switch(True)
    entered, resume, registered = Event(), Event(), Event()
    adapter = s.core._core._adapter
    original, request_stop = adapter.set_kill_switch, s.core._core._request_stop

    def pause(enabled):
        if not enabled:
            entered.set()
            assert resume.wait(5)
        return original(enabled)

    def register():
        # Signal immediately after G, before legacy C (which rearm holds).
        core = s.core._core
        ticket = core._dispatch_control.register_stop()
        core._tickets.stack = [ticket]
        core._tickets.persisted = False
        registered.set()
        super(type(core), core)._request_stop()

    monkeypatch.setattr(adapter, "set_kill_switch", pause)
    monkeypatch.setattr(s.core._core, "_request_stop", register)
    with ThreadPoolExecutor(2) as pool:
        rearm = pool.submit(s.core.set_kill_switch, False)
        assert entered.wait(5)
        stopping = pool.submit(s.core.set_kill_switch, True)
        assert registered.wait(5)
        resume.set()
        assert rearm.result(5).kill_switch
        stopping.result(5)
    assert s.core.inspect().kill_switch and s.core.control_status[1]
    monkeypatch.setattr(s.core._core, "_request_stop", request_stop)
    s.reopen()
    assert s.core.inspect().kill_switch
    s.core.close()


def test_reentrant_clock_command_fences_without_nested_journal(tmp_path):
    s = Setup(tmp_path / "reentrant.sqlite3")
    binding, permit = s.ready()
    fired = []

    def clock():
        if not fired:
            fired.append(True)
            s.core.set_kill_switch(True)
        return s.at

    s.core._core._clock = clock
    report = s.core.dispatch(binding, permit)
    assert report.kill_switch
    assert not s.transport.http_requests
    assert s.core.control_status[3]
    s.core.close()


def test_cross_process_contention_and_interruption_before_acceptance(tmp_path):
    s = Setup(tmp_path / "process.sqlite3")
    expected = anchor(s)
    s.core.close()
    before = s.path.read_bytes()
    script = """
import fcntl, os, sys
fd = os.open(sys.argv[1], os.O_RDONLY)
fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
print('locked', flush=True)
sys.stdin.readline()
os._exit(0)
"""
    child = subprocess.Popen(
        [sys.executable, "-c", script, str(s.path) + ".lock"],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        text=True,
    )
    try:
        assert child.stdout.readline().strip() == "locked"
        with pytest.raises(StorageError):
            StateStore.acquire_pinned(expected, clock=lambda: s.at)
    finally:
        child.communicate("exit\n", timeout=5)
    # A real process dies holding its independent pinned preflight lease.
    from alphaforge.paper.codec import dumps

    script = """
import os, sys
from alphaforge.paper.codec import loads
from alphaforge.paper.pinned_storage import ExecutionOpenAnchor
from alphaforge.paper.storage import StateStore
data = loads(sys.stdin.read())
anchor = ExecutionOpenAnchor(**data)
store = StateStore.acquire_pinned(anchor, clock=lambda: anchor.verified_at)
store.read_candidate()
os._exit(0)
"""
    from dataclasses import asdict

    result = subprocess.run(
        [sys.executable, "-c", script],
        input=dumps(asdict(expected)),
        text=True,
        capture_output=True,
        timeout=10,
    )
    assert result.returncode == 0, result.stderr
    assert s.path.read_bytes() == before
    core = open_pinned(s, expected)
    assert core.inspect().kill_switch
    core.close()


@pytest.mark.parametrize("advance", [timedelta(seconds=10), timedelta(seconds=11)])
def test_exact_anchor_expiry_is_rejected_without_writes(tmp_path, advance):
    s = Setup(tmp_path / "expire.sqlite3")
    expected = anchor(s)
    s.core.close()
    before = s.path.read_bytes()
    with pytest.raises(StorageError):
        open_pinned(s, expected, clock=lambda: s.at + advance)
    assert s.path.read_bytes() == before


def test_control_lock_contains_no_callbacks_clocks_or_storage(tmp_path, monkeypatch):
    s = Setup(tmp_path / "short.sqlite3")
    binding, permit = s.ready()
    core = s.core._core
    original_clock, original_append = core._clock, StateStore.append

    def check_unlocked():
        lock = core._dispatch_control._lock
        assert lock.acquire(blocking=False)
        lock.release()

    def clock():
        check_unlocked()
        return original_clock()

    def append(self, *args):
        check_unlocked()
        return original_append(self, *args)

    core._clock = clock
    monkeypatch.setattr(StateStore, "append", append)
    s.transport.script(submissions=(s.reply(binding),))
    s.core.dispatch(binding, permit)
    s.core.set_kill_switch(True)
    assert loads(core._store._expected[1])["killed"]
    s.core.close()


@pytest.mark.parametrize(
    "value",
    [
        None,
        {},
        (),
        (2, "order", 1, True),
        (True, "order", 1, True),
        (1, "other", 1, True),
        (1, "order", -1, True),
        (1, "order", True, True),
        (1, "order", 1, 1),
        [1, "order", 1, True],
    ],
)
def test_unknown_and_malformed_decisions_fail_closed(value):
    from alphaforge.paper.fake_models import FakeError

    with pytest.raises(FakeError):
        _decision(value, "order")


@pytest.mark.parametrize("boundary", ["PREPARED", "BROKER", "DONE"])
def test_actual_process_exit_after_committed_decision_or_response(tmp_path, boundary):
    from types import SimpleNamespace

    from alphaforge.paper.guarded_http import GuardedHTTPPaperCoordinator
    from alphaforge.paper.pinned_storage import ExecutionOpenAnchor

    path = tmp_path / "process-crash.sqlite3"
    script = """
import os, sys
from dataclasses import asdict
from pathlib import Path
sys.path.insert(0, sys.argv[1])
from test_pinned_execution import Setup, anchor
from alphaforge.paper.codec import dumps
from alphaforge.paper.storage import StateStore
s = Setup(Path(sys.argv[2]))
binding, permit = s.ready()
s.transport.script(submissions=(s.reply(binding),))
append = StateStore.append
def interrupted(self, kind, payload, state):
    result = append(self, kind, payload, state)
    hit = kind == sys.argv[3] and (kind != 'PREPARED' or 'decision' in payload)
    if hit:
        facts = {'anchor': asdict(anchor(s)), 'sent': len(s.transport._http_requests)}
        print(dumps(facts), flush=True)
        os._exit(47)
    return result
StateStore.append = interrupted
s.core.dispatch(binding, permit)
raise RuntimeError('crash boundary not reached')
"""
    child = subprocess.run(
        [sys.executable, "-c", script, str(Path(__file__).parent), str(path), boundary],
        capture_output=True,
        text=True,
        timeout=15,
    )
    assert child.returncode == 47, child.stderr
    values = loads(child.stdout.strip())
    expected = ExecutionOpenAnchor(**values["anchor"])
    assert values["sent"] == (0 if boundary == "PREPARED" else 1)
    transport = FakePaperHTTP()
    for _ in range(3):
        core = GuardedHTTPPaperCoordinator.open_pinned(
            expected, transport=transport, clock=lambda: fixture.T
        )
        assert core.inspect().kill_switch
        http.held(core.inspect())
        expected = anchor(SimpleNamespace(core=core, at=fixture.T, path=path))
        core.close()
    assert not transport.http_requests


def test_new_profile_observer_preserves_memory_only_nonmutation(tmp_path):
    import test_local_inventory as inventory

    s = Setup(tmp_path / "observe.sqlite3")
    binding, permit = s.ready()
    s.transport.script(submissions=(s.reply(binding),))
    s.core.dispatch(binding, permit)
    expected = inventory.pin(s)
    s.core.close()
    for _ in range(3):
        report = inventory.observe(s, expected)
        assert report.evidence is not None
        assert not report.trading_authorized


def test_replay_ignores_current_control_decisions(tmp_path, monkeypatch):
    from alphaforge.paper.dispatch_control import DispatchControl

    s = Setup(tmp_path / "replay.sqlite3")
    binding, permit = s.ready()
    s.transport.script(submissions=(s.reply(binding),))
    s.core.dispatch(binding, permit)

    def forbidden(*args, **kwargs):
        pytest.fail("historical replay consulted live G arbitration")

    monkeypatch.setattr(DispatchControl, "admit", forbidden)
    monkeypatch.setattr(DispatchControl, "rearm", forbidden)
    for _ in range(3):
        s.reopen()
        assert s.core.inspect().transmission is Transmission.BROKER_CONFIRMED
        assert s.core.inspect().kill_switch
    assert len(s.transport.http_requests) == 1
    s.core.close()


@pytest.mark.parametrize("case", ["expired", "kill", "revoke"])
def test_transport_lock_wait_still_revalidates_before_admission(tmp_path, monkeypatch, case):
    s = Setup(tmp_path / "wait.sqlite3")
    binding, permit = s.ready()
    started, registered = Event(), Event()
    original = s.transport._setup

    def setup():
        original()
        started.set()

    monkeypatch.setattr(s.transport, "_setup", setup)
    request_stop = s.core._core._request_stop

    def register():
        request_stop()
        registered.set()

    monkeypatch.setattr(s.core._core, "_request_stop", register)
    with ThreadPoolExecutor(2) as pool:
        with s.transport._lock:
            future = pool.submit(s.core.dispatch, binding, permit)
            assert started.wait(5)
            if case == "expired":
                s.at += timedelta(seconds=11)
                stop = None
            else:
                stop = (
                    pool.submit(s.core.revoke, permit)
                    if case == "revoke"
                    else pool.submit(s.core.set_kill_switch, True)
                )
                assert registered.wait(5)
        report = future.result(5)
        if stop:
            stop.result(5)
    assert report.transmission is Transmission.NOT_SENT
    assert not s.transport.http_requests
    s.core.close()


@pytest.mark.parametrize("response", ["malformed", "unknown", "timeout"])
def test_untrusted_responses_never_release_or_retry(tmp_path, response):
    from alphaforge.paper.order_http_models import HTTPReply

    s = Setup(tmp_path / "unknown.sqlite3")
    binding, permit = s.ready()
    value = {
        "malformed": HTTPReply(200, b"{}"),
        "unknown": s.reply(binding, status="future_status"),
        "timeout": HTTPFault(HTTPCode.TIMEOUT, True),
    }[response]
    s.transport.script(submissions=(value,))
    s.core.dispatch(binding, permit)
    for _ in range(3):
        s.reopen()
        report = s.core.inspect()
        assert report.kill_switch and report.recovery_required
        assert report.transmission is not Transmission.BROKER_CONFIRMED
        http.held(report)
        s.core.dispatch(binding, permit)
    assert len(s.transport.http_requests) == 1
    s.core.close()


@pytest.mark.parametrize("boundary", ["INTERRUPTED", "DONE"])
def test_interruption_during_recovery_or_restart_remains_replayable(
    tmp_path, monkeypatch, boundary
):
    import hashlib
    from dataclasses import replace

    s = Setup(tmp_path / "restart.sqlite3")
    binding, permit = s.ready()
    with monkeypatch.context() as m:
        fixture.interrupt(m, "PREPARED", after=True)
        with pytest.raises(fixture.Crash):
            s.core.dispatch(binding, permit)
    expected = anchor(s)
    s.core.close()
    original, retained = StateStore.append, []

    def interrupted(self, kind, payload, state):
        value = original(self, kind, payload, state)
        if kind == boundary:
            rows = self._expected
            retained.append(
                replace(
                    expected,
                    owner_epoch=state["epoch"],
                    owner_id=f"incarnation-{state['epoch']}",
                    journal_sequence=len(rows[2]),
                    journal_sha256=self._head,
                    checkpoint_sha256=hashlib.sha256(rows[1].encode("ascii")).hexdigest(),
                )
            )
            raise fixture.Crash()
        return value

    with monkeypatch.context() as m:
        m.setattr(StateStore, "append", interrupted)
        with pytest.raises(fixture.Crash):
            open_pinned(s, expected)
    assert retained
    s.core = open_pinned(s, retained[0])
    for _ in range(3):
        assert s.core.inspect().kill_switch
        http.held(s.core.inspect())
        s.reopen()
    assert not s.transport.http_requests
    s.core.close()
