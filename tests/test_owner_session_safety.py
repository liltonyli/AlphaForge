"""Synthetic regressions for Session transport ownership and clock interruption."""

from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from datetime import timedelta
from threading import Event
from types import SimpleNamespace

import pytest
import test_coordination as fixture
import test_http_coordination as http
from test_owner_session import OwnerSetup, successful
from test_pinned_execution import anchor

from alphaforge.paper.codec import loads
from alphaforge.paper.durable_execution import ExecutionBinding
from alphaforge.paper.fake_models import FakeError, Transmission
from alphaforge.paper.guarded_http import GuardedHTTPPaperCoordinator
from alphaforge.paper.http_coordination import FakePaperHTTP, HTTPPaperCoordinator
from alphaforge.paper.owner_session import OfflineOwnerSession
from alphaforge.paper.owner_session_models import OwnerSessionError
from alphaforge.paper.storage import StateStore, StorageError


@pytest.fixture(autouse=True)
def offline(monkeypatch):
    http.offline.__wrapped__(monkeypatch)


def detached(s):
    assert s.session.stop()
    shell = SimpleNamespace(core=s.session._coordinator, path=s.path, at=s.at)
    expected = anchor(shell)
    shell.core.close()
    return expected


def opening(s, expected, transport=None):
    return OfflineOwnerSession.open(
        expected,
        clock=lambda: s.at,
        transport=transport or s.transport,
        monotonic=lambda: int(s.at.timestamp() * 1_000_000) * 1000,
    )


@pytest.mark.parametrize("different_account", [False, True])
def test_active_session_transport_cannot_be_rebound(tmp_path, monkeypatch, different_account):
    a = OwnerSetup(tmp_path / "a.sqlite3")
    if different_account:
        with monkeypatch.context() as m:
            m.setattr(fixture, "ACCOUNT", "22222222-2222-4222-8222-222222222222")
            b = OwnerSetup(tmp_path / "b.sqlite3")
    else:
        b = OwnerSetup(tmp_path / "b.sqlite3")
    expected = detached(b)
    before = b.path.read_bytes()
    try:
        with pytest.raises(StorageError):
            opening(b, expected, a.transport)
        assert b.path.read_bytes() == before
        assert a.transport._host is a.session._coordinator._core
        _, permit = a.ready_owner()
        successful(monkeypatch, a)
        a.session.run_once(permit)
        assert len(a.transport.http_requests) == 1
        assert a.transport.http_requests[0].order.account_id == a.request.expected_account_id
    finally:
        a.session.close()


@pytest.mark.parametrize("sample", range(1, 7))
@pytest.mark.parametrize("failure", ["utc", "monotonic", "mono_error", "wall_rollback", "naive"])
def test_one_shot_dispatch_clock_failure_leaves_replayable_prefix(
    tmp_path, monkeypatch, failure, sample
):
    s = OwnerSetup(tmp_path / "clock.sqlite3")
    _, permit = s.ready_owner()
    successful(monkeypatch, s)
    original = GuardedHTTPPaperCoordinator.dispatch
    failed, calls = [], []

    def dispatch(self, *args):
        if failure in ("utc", "wall_rollback", "naive"):

            def clock():
                calls.append(True)
                if len(calls) == sample:
                    failed.append(True)
                    if failure == "utc":
                        raise OSError("synthetic unavailable UTC")
                    return (
                        s.at - timedelta(microseconds=1)
                        if failure == "wall_rollback"
                        else s.at.replace(tzinfo=None)
                    )
                return s.at

            s.session._clock = clock
        else:

            def mono():
                calls.append(True)
                if len(calls) == 2 * sample - 1:
                    failed.append(True)
                    if failure == "mono_error":
                        raise OSError("synthetic unavailable monotonic")
                    return 0
                return int(s.at.timestamp() * 1_000_000) * 1000

            s.session._mono = mono
        return original(self, *args)

    monkeypatch.setattr(GuardedHTTPPaperCoordinator, "dispatch", dispatch)
    with pytest.raises(OwnerSessionError):
        s.session.run_once(permit)
    assert failed
    rows = s.session._coordinator._core._store._expected[2]
    starts = [i for i, row in enumerate(rows) if row[1] == "START"]
    tail = rows[starts[-1] :]
    assert all(row[1] != "DONE" for row in tail)
    assert tail[0][1] == "START" and loads(tail[0][2])["command"] == "dispatch"
    binding = s.session._coordinator.binding
    sent = len(s.transport.requests)
    assert sent == (1 if sample >= 5 else 0)
    s.session._clock = lambda: s.at
    s.session._mono = lambda: int(s.at.timestamp() * 1_000_000) * 1000
    shell = SimpleNamespace(core=s.session._coordinator, path=s.path, at=s.at)
    for _ in range(3):
        expected = anchor(shell)
        shell.core.close()
        recovered = opening(s, expected)
        report = recovered.inspect()
        assert report.kill_switch
        http.held(report)
        assert recovered._coordinator.binding == binding
        if sample >= 2:
            assert report.transmission is Transmission.POTENTIALLY_SENT
        assert len(s.transport.requests) == sent
        with pytest.raises(OwnerSessionError):
            recovered.run_once(permit)
        shell.core = recovered._coordinator
    shell.core.close()


def pair(tmp_path, monkeypatch):
    a = OwnerSetup(tmp_path / "a.sqlite3")
    with monkeypatch.context() as m:
        m.setattr(fixture, "ACCOUNT", "22222222-2222-4222-8222-222222222222")
        b = OwnerSetup(tmp_path / "b.sqlite3")
    return a, b


def test_concurrent_initialization_claims_before_any_writer_mutation(tmp_path, monkeypatch):
    a, b = pair(tmp_path, monkeypatch)
    ea, eb = detached(a), detached(b)
    shared = FakePaperHTTP()
    entered, resume = Event(), Event()
    original = GuardedHTTPPaperCoordinator.open_pinned

    def paused(cls, expected, **kwargs):
        if expected == ea:
            entered.set()
            assert resume.wait(5)
        return original(expected, **kwargs)

    monkeypatch.setattr(GuardedHTTPPaperCoordinator, "open_pinned", classmethod(paused))
    before_a, before_b = a.path.read_bytes(), b.path.read_bytes()
    with ThreadPoolExecutor(1) as pool:
        opening_a = pool.submit(opening, a, ea, shared)
        assert entered.wait(5)
        try:
            with pytest.raises(StorageError):
                opening(b, eb, shared)
            assert a.path.read_bytes() == before_a and b.path.read_bytes() == before_b
        finally:
            resume.set()
        current = opening_a.result(5)
    assert shared._host is current._coordinator._core
    current.close()


@pytest.mark.parametrize("when", ["before_candidate", "after_binding"])
def test_failed_initialization_releases_only_its_own_attachment(tmp_path, monkeypatch, when):
    s = OwnerSetup(tmp_path / "p.sqlite3")
    expected = detached(s)
    if when == "before_candidate":
        with pytest.raises(StorageError):
            opening(s, replace(expected, journal_sha256="0" * 64))
    else:
        failed = []

        def clock():
            host = s.transport._host
            if host is not None and host._operating and not failed:
                failed.append(host)
                raise OSError("synthetic initialization clock failure")
            return s.at

        with pytest.raises(StorageError):
            OfflineOwnerSession.open(
                expected,
                clock=clock,
                transport=s.transport,
                monotonic=lambda: int(s.at.timestamp() * 1_000_000) * 1000,
            )
        assert failed
        expected = anchor(SimpleNamespace(core=failed[0], path=s.path, at=s.at))
    assert s.transport._session_lease is None
    recovered = opening(s, expected)
    assert recovered.inspect().kill_switch
    recovered.close()


@pytest.mark.parametrize("coordinator", [HTTPPaperCoordinator, GuardedHTTPPaperCoordinator])
def test_supported_create_cannot_steal_session_transport(tmp_path, coordinator):
    s = OwnerSetup(tmp_path / "a.sqlite3")
    destination = tmp_path / "unrelated.sqlite3"
    before = s.path.read_bytes()
    with pytest.raises(FakeError):
        coordinator.create(
            destination,
            transport=s.transport,
            binding=ExecutionBinding.new(destination, s.request.expected_account_id),
            account=s.account(),
            limits=s.policy.limits,
            policy_version="v1",
            session=s.session,
            operator_id="operator1",
            deployment_mode="trusted_mac_single_operator_canonical_db",
            clock=lambda: s.at,
        )
    assert not destination.exists() and s.path.read_bytes() == before
    s.session.close()


def test_supported_open_and_host_setter_cannot_steal_attachment(tmp_path, monkeypatch):
    a, b = pair(tmp_path, monkeypatch)
    foreign = b.session._coordinator._core
    eb = detached(b)
    before = b.path.read_bytes()
    with pytest.raises(FakeError):
        a.transport._host = foreign
    with pytest.raises(FakeError):
        GuardedHTTPPaperCoordinator.open_pinned(eb, clock=lambda: b.at, transport=a.transport)
    assert b.path.read_bytes() == before
    assert a.transport._host is a.session._coordinator._core
    a.session.close()


def test_sequential_account_reuse_and_old_close_do_not_revoke_new_owner(tmp_path, monkeypatch):
    # Distinct canonical databases can legitimately generate the same client ID
    # prefix. Account + lease + exact host, not client ID alone, separates them.
    original_new = ExecutionBinding.new
    ids = iter(("a" * 16 + "1" * 16, "a" * 16 + "2" * 16))

    def registration(cls, path, account):
        return replace(original_new(path, account), database_id=next(ids))

    with monkeypatch.context() as m:
        m.setattr(ExecutionBinding, "new", classmethod(registration))
        a, b = pair(tmp_path, m)
    eb = detached(b)
    _, pa = a.ready_owner()
    successful(monkeypatch, a)
    a.session.run_once(pa)
    a.session.close()
    ea = anchor(SimpleNamespace(core=a.session._coordinator, path=a.path, at=a.at))
    shared = a.transport
    b.transport = shared
    b.session = opening(b, eb, shared)
    _, pb = b.ready_owner()
    before = b.path.read_bytes()
    a.session.close()  # Stale owner must not release B's transport lease.
    assert b.path.read_bytes() == before and shared._host is b.session._coordinator._core
    successful(monkeypatch, b)
    b.session.run_once(pb)
    assert [r.order.account_id for r in shared.http_requests] == [
        a.request.expected_account_id,
        b.request.expected_account_id,
    ]
    assert (
        shared.http_requests[0].order.client_order_id
        == shared.http_requests[1].order.client_order_id
    )
    b.session.close()
    a.session = opening(a, ea, shared)
    with pytest.raises(OwnerSessionError):
        a.session.run_once(pa)
    assert len(shared.http_requests) == 2
    a.session.close()


@pytest.mark.parametrize("mutation", ["host", "transport", "account", "owner", "request"])
def test_host_corruption_at_actual_handoff_is_interrupted_not_misattributed(
    tmp_path, monkeypatch, mutation
):
    a, b = pair(tmp_path, monkeypatch)
    _, permit = a.ready_owner()
    successful(monkeypatch, a)
    original = FakePaperHTTP._send
    c = a.session._coordinator._core
    owner, binding = c._adapter._owner, c._binding

    def wrong_host(self, request):
        if self is a.transport:
            # Deliberate private corruption after the last clock sample. These
            # probes exercise the actual handoff guard, not a constructor check.
            if mutation == "host":
                self._host_value = b.session._coordinator._core
            elif mutation == "transport":
                c._adapter._transport = b.transport
            elif mutation == "account":
                c._binding = replace(binding, account_id=b.request.expected_account_id)
            elif mutation == "owner":
                impostor = replace(owner, owner_id="foreign-owner")
                c._adapter._owner = impostor
                c._adapter._authority._owners[owner.account_id] = impostor
            else:
                request = replace(request, account_id=b.request.expected_account_id)
        return original(self, request)

    monkeypatch.setattr(FakePaperHTTP, "_send", wrong_host)
    before_b = b.path.read_bytes()
    with pytest.raises(OwnerSessionError):
        a.session.run_once(permit)
    assert not a.transport.http_requests and not a.transport.requests
    assert b.path.read_bytes() == before_b
    assert c._failed and c._store._expected[2][-1][1] == "PREPARED"
    # Restore the deliberately bypassed property for synthetic repeated recovery.
    a.transport._host_value = c
    c._binding, c._adapter._transport, c._adapter._owner = binding, a.transport, owner
    c._adapter._authority._owners[owner.account_id] = owner
    shell = SimpleNamespace(core=a.session._coordinator, path=a.path, at=a.at)
    for _ in range(3):
        expected = anchor(shell)
        shell.core.close()
        current = opening(a, expected)
        assert current.inspect().transmission is Transmission.POTENTIALLY_SENT
        http.held(current.inspect())
        shell.core = current._coordinator
    shell.core.close()
    b.session.close()


def reopen_three(s, permit, sent):
    shell = SimpleNamespace(core=s.session._coordinator, path=s.path, at=s.at)
    for _ in range(3):
        expected = anchor(shell)
        shell.core.close()
        recovered = opening(s, expected)
        assert recovered.inspect().kill_switch
        http.held(recovered.inspect())
        with pytest.raises(OwnerSessionError):
            recovered.run_once(permit)
        assert len(s.transport.requests) == sent
        shell.core = recovered._coordinator
    shell.core.close()


@pytest.mark.parametrize("sample", [2, 5])
def test_stop_interleaves_with_clock_failure_without_deadlock(tmp_path, monkeypatch, sample):
    s = OwnerSetup(tmp_path / "stop.sqlite3")
    _, permit = s.ready_owner()
    successful(monkeypatch, s)
    entered, resume, registered = Event(), Event(), Event()
    original = GuardedHTTPPaperCoordinator.dispatch
    request_stop = s.session._coordinator._core._request_stop
    calls = []

    def stop():
        request_stop()
        registered.set()

    def dispatch(self, *args):
        def clock():
            calls.append(True)
            if len(calls) == sample:
                entered.set()
                assert resume.wait(5)
                raise OSError("synthetic one-shot clock failure")
            return s.at

        s.session._clock = clock
        return original(self, *args)

    monkeypatch.setattr(s.session._coordinator._core, "_request_stop", stop)
    monkeypatch.setattr(GuardedHTTPPaperCoordinator, "dispatch", dispatch)
    with ThreadPoolExecutor(2) as pool:
        running = pool.submit(s.session.run_once, permit)
        assert entered.wait(5)
        stopping = pool.submit(s.session.stop)
        try:
            assert registered.wait(5)
        finally:
            resume.set()
        with pytest.raises(OwnerSessionError):
            running.result(5)
        assert stopping.result(5) is False  # Interrupted, not durably completed Stop.
    assert s.session._coordinator._core._store._expected[2][-1][1] == "PREPARED"
    reopen_three(s, permit, 1 if sample == 5 else 0)


@pytest.mark.parametrize("failure", ["response_validation", "cleanup"])
def test_result_and_cleanup_exceptions_do_not_persist_incomplete_done(
    tmp_path, monkeypatch, failure
):
    from alphaforge.paper.http_coordination import _HTTPAdapter

    s = OwnerSetup(tmp_path / "cleanup.sqlite3")
    _, permit = s.ready_owner()
    successful(monkeypatch, s)

    def error(*args):
        raise OSError("synthetic post-response or cleanup failure")

    with monkeypatch.context() as m:
        if failure == "response_validation":
            m.setattr(_HTTPAdapter, "_apply_response", error)
        else:
            original = GuardedHTTPPaperCoordinator.dispatch
            used = []

            def dispatch(self, *args):
                def clock():
                    if not used:
                        used.append(True)
                        error()
                    return s.at

                s.session._clock = clock
                return original(self, *args)

            m.setattr(GuardedHTTPPaperCoordinator, "dispatch", dispatch)
            m.setattr(s.session, "stop", error)
        with pytest.raises(OwnerSessionError):
            s.session.run_once(permit)
    last = s.session._coordinator._core._store._expected[2][-1][1]
    assert last == ("BROKER" if failure == "response_validation" else "START")
    reopen_three(s, permit, 1 if failure == "response_validation" else 0)


@pytest.mark.parametrize(
    "kind,nth", [("START", 1), ("PREPARED", 1), ("PREPARED", 2), ("BROKER", 1), ("DONE", 1)]
)
@pytest.mark.parametrize("after", [False, True])
def test_io_failure_at_dispatch_barriers_keeps_canonical_recovery(
    tmp_path, monkeypatch, kind, nth, after
):
    s = OwnerSetup(tmp_path / "barrier.sqlite3")
    _, permit = s.ready_owner()
    successful(monkeypatch, s)
    original = StateStore.append
    command, count = [], []

    def append(self, marker, payload, state):
        if marker == "START":
            command[:] = [payload["command"]]
        if command == ["dispatch"] and marker == kind:
            count.append(True)
            if len(count) == nth:
                if after:
                    original(self, marker, payload, state)
                raise OSError("synthetic persistence interruption")
        return original(self, marker, payload, state)

    with monkeypatch.context() as m:
        m.setattr(StateStore, "append", append)
        with pytest.raises(OwnerSessionError):
            s.session.run_once(permit)
    assert len(count) >= nth
    reopen_three(s, permit, len(s.transport.requests))


@pytest.mark.parametrize("trace", ["clocks", "stops"])
def test_rehashed_invalid_done_is_still_rejected_without_recovery_writes(
    tmp_path, monkeypatch, trace
):
    from test_guarded_markers import rewrite
    from test_guarded_traces import command_frames, journal

    s, expected = journal(tmp_path, monkeypatch, "dispatch")

    def mutate(rows):
        for frame in command_frames(rows):
            frame[trace] = ()

    expected = rewrite(s, expected, mutate)
    before, requests = s.path.read_bytes(), s.transport.http_requests
    for _ in range(3):
        with pytest.raises(StorageError):
            opening(s, expected)
        assert s.path.read_bytes() == before
        assert s.transport.http_requests == requests
        assert s.transport._session_lease is None
