"""Actual caller attribution across synthetic HTTP attachment lifetimes."""

from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from threading import Event
from unittest.mock import patch

import pytest
import test_coordination as fixture
import test_http_coordination as http
from test_owner_session import OwnerSetup, successful
from test_owner_session_safety import detached, opening, reopen_three

from alphaforge.paper.coordination_models import CoordinationOutcome as O
from alphaforge.paper.durable_execution import ExecutionBinding
from alphaforge.paper.fake_models import FakeError, Transmission
from alphaforge.paper.http_coordination import FakePaperHTTP, HTTPPaperCoordinator, _HTTPAdapter
from alphaforge.paper.order_http_models import Operation
from alphaforge.paper.owner_session_models import OwnerSessionError
from alphaforge.paper.storage import StateStore, StorageError


@pytest.fixture(autouse=True)
def offline(monkeypatch):
    http.offline.__wrapped__(monkeypatch)


def scenario(tmp_path, mode):
    original = ExecutionBinding.new
    ids = iter(range(1, 5))

    def registration(cls, path, account):
        return replace(original(path, account), database_id="a" * 16 + f"{next(ids):016x}")

    with patch.object(ExecutionBinding, "new", classmethod(registration)):
        x = http.Setup(tmp_path / "x.sqlite3")
        y = http.Setup(tmp_path / "y.sqlite3")
        with patch.object(
            fixture,
            "ACCOUNT",
            ("33333333-3333-4333-8333-333333333333" if mode == "get" else fixture.ACCOUNT),
        ):
            a = OwnerSetup(tmp_path / "a.sqlite3")
    xb, xp = x.ready()
    shared = x.transport
    if mode == "get":
        shared.script(submissions=(x.reply(xb),))
        x.core.dispatch(xb, xp)
    y.core.close()
    y.core = HTTPPaperCoordinator.open(
        y.path, binding=y.registration, clock=lambda: y.at, transport=shared
    )
    y.core.close()
    ea = detached(a)
    return x, xb, xp, y, a, ea, shared


@pytest.mark.parametrize("mode", ["get", "post"])
def test_closed_last_host_does_not_hide_live_legacy_attachment(tmp_path, monkeypatch, mode):
    x, xb, xp, y, a, ea, shared = scenario(tmp_path, mode)
    before, opened = a.path.read_bytes(), None
    try:
        try:
            opened = opening(a, ea, shared)
        except StorageError:
            pass
        if opened is not None:
            # Before-fix probe exercises the actual misrouted request, rather
            # than inferring exploitability just from an accepted initialization.
            a.transport, a.session = shared, opened
            _, permit = a.ready_owner()
            with monkeypatch.context() as m:
                successful(m, a)
                a.session.run_once(permit)
            ab = a.session._coordinator.binding
            assert ab.order.client_order_id == xb.order.client_order_id
            shared.script(submissions=(a.reply(ab),), lookups=(a.reply(ab),))
            n = len(shared.http_requests)
            if mode == "get":
                x.core.refresh(xb)
            else:
                x.core.dispatch(xb, xp)
            print(
                "incorrectly accepted",
                mode,
                [(r.operation.value, r.order.account_id) for r in shared.http_requests[n:]],
                "POST count",
                sum(r.operation is Operation.SUBMIT for r in shared.http_requests),
            )
        assert opened is None, "live X must exclude Session A before any write"
        assert a.path.read_bytes() == before
        shared.script(submissions=(x.reply(xb),), lookups=(x.reply(xb),))
        if mode == "get":
            x.core.refresh(xb)
        else:
            x.core.dispatch(xb, xp)
        assert all(r.order.account_id == x.registration.account_id for r in shared.http_requests)
        assert sum(r.operation is Operation.SUBMIT for r in shared.http_requests) == 1
    finally:
        if opened is not None:
            opened.close()
        x.core.close()
        y.core.close()


def shared_pair(tmp_path, monkeypatch, different_account=True):
    """Valid legacy sharing, including deliberately colliding client ID prefixes."""
    original = ExecutionBinding.new
    ids = iter(range(1, 3))

    def registration(cls, path, account):
        return replace(original(path, account), database_id="a" * 16 + f"{next(ids):016x}")

    with monkeypatch.context() as m:
        m.setattr(ExecutionBinding, "new", classmethod(registration))
        x = http.Setup(tmp_path / "x.sqlite3")
        if different_account:
            m.setattr(fixture, "ACCOUNT", "44444444-4444-4444-8444-444444444444")
        y = http.Setup(tmp_path / "y.sqlite3")
    y.reopen(x.transport)
    assert y.core.refresh_account(y.account(2, 0)).outcome is O.COMPLETED
    return x, y


@pytest.mark.parametrize("different_account", [False, True])
@pytest.mark.parametrize("diagnostic_host", ["x", "y"])
def test_live_legacy_routes_and_response_evidence_are_caller_bound(
    tmp_path, monkeypatch, different_account, diagnostic_host
):
    x, y = shared_pair(tmp_path, monkeypatch, different_account)
    shared = x.transport
    try:
        xb, xp = x.ready()
        yb, yp = y.ready()
        assert xb.order.client_order_id == yb.order.client_order_id
        shared._host = (x if diagnostic_host == "x" else y).core._core
        for s, b, p, broker in (
            (x, xb, xp, "11111111-1111-4111-8111-111111111111"),
            (y, yb, yp, "55555555-5555-4555-8555-555555555555"),
        ):
            shared.script(submissions=(s.reply(b, id=broker),))
            assert s.core.dispatch(b, p).outcome is O.COMPLETED
            assert s.core.http_evidence[-1].order.account_id == s.registration.account_id
            assert s.core.http_evidence[-1].result.evidence.order.order_id == broker
        for s, b in ((x, xb), (y, yb), (x, xb)):
            broker = s.core.http_evidence[-1].result.evidence.order.order_id
            shared.script(lookups=(s.reply(b, id=broker),))
            assert s.core.refresh(b).outcome is O.COMPLETED
            assert s.core.http_evidence[-1].order.account_id == s.registration.account_id
        assert [r.order.account_id for r in shared.http_requests] == [
            s.registration.account_id for s in (x, y, x, y, x)
        ]
        # Exactly one POST per explicitly approved legacy database, never a
        # duplicate caused by changing the diagnostic last-host pointer.
        assert sum(r.operation is Operation.SUBMIT for r in shared.http_requests) == 2
        for s, b, p in ((x, xb, xp), (y, yb, yp)):
            s.core.dispatch(b, p)
        assert len(shared.http_requests) == 5
        http.held(x.core.inspect())
        http.held(y.core.inspect())
    finally:
        x.core.close()
        y.core.close()
    assert not shared._attachments


@pytest.mark.parametrize("operation", ["get", "post"])
def test_raw_transport_cannot_use_last_host_without_caller_context(tmp_path, operation):
    s = http.Setup(tmp_path / "raw.sqlite3")
    try:
        binding, permit = s.ready()
        s.transport.script(submissions=(s.reply(binding),))
        s.core.dispatch(binding, permit)
        before = s.transport.http_requests
        with pytest.raises(FakeError):
            if operation == "get":
                s.transport._query(binding.order.client_order_id)
            else:
                s.transport._send(s.transport.requests[0])
        assert s.transport.http_requests == before
    finally:
        s.core.close()


@pytest.mark.parametrize("bad_token", ["foreign", "new", "closed"])
def test_stale_or_foreign_attachment_identity_cannot_route(tmp_path, monkeypatch, bad_token):
    x, y = shared_pair(tmp_path, monkeypatch)
    try:
        xb, xp = x.ready()
        xa, ya = x.core._core._adapter, y.core._core._adapter
        token = xa._http_attachment
        foreign = ya._http_attachment
        if bad_token == "closed":
            y.core.close()
        xa._http_attachment = object() if bad_token == "new" else foreign
        result = x.core.dispatch(xb, xp)
        assert result.outcome is not O.COMPLETED
        assert not x.transport.http_requests
        assert x.core._core._failed
        xa._http_attachment = token  # Restore deliberately corrupted test object for close.
    finally:
        x.core.close()
        y.core.close()
    assert not x.transport._attachments


@pytest.mark.parametrize("closed", ["x", "y"])
def test_closing_one_legacy_attachment_preserves_other_and_excludes_session(
    tmp_path, monkeypatch, closed
):
    x, y = shared_pair(tmp_path, monkeypatch)
    a = OwnerSetup(tmp_path / "session.sqlite3")
    expected = detached(a)
    survivor, retiring = (y, x) if closed == "x" else (x, y)
    before = a.path.read_bytes()
    try:
        retiring.core.close()
        retiring.core.close()
        with pytest.raises(StorageError):
            opening(a, expected, x.transport)
        assert a.path.read_bytes() == before
        b, p = survivor.ready()
        x.transport.script(submissions=(survivor.reply(b),))
        assert survivor.core.dispatch(b, p).outcome is O.COMPLETED
        survivor.core.close()
        active = opening(a, expected, x.transport)
        try:
            retiring.core.close()  # Old closes cannot revoke the new Session.
            assert x.transport._session_lease is active._transport_lease
            assert len(x.transport._attachments) == 1
        finally:
            active.close()
    finally:
        x.core.close()
        y.core.close()
    assert not x.transport._attachments and x.transport._session_lease is None


def test_failed_legacy_initialization_removes_only_new_attachment(tmp_path, monkeypatch):
    x, y = shared_pair(tmp_path, monkeypatch)
    y.core.close()
    original = StateStore.append

    def fail_restart(self, marker, payload, state):
        if marker == "START" and payload["command"] == "restart":
            raise OSError("synthetic restart write failure")
        return original(self, marker, payload, state)

    try:
        with monkeypatch.context() as m:
            m.setattr(StateStore, "append", fail_restart)
            with pytest.raises(StorageError):
                y.reopen(x.transport)
        assert len(x.transport._attachments) == 1
        xb, xp = x.ready()
        x.transport.script(submissions=(x.reply(xb),))
        assert x.core.dispatch(xb, xp).outcome is O.COMPLETED
        y.reopen(x.transport)
        assert len(x.transport._attachments) == 2
    finally:
        x.core.close()
        y.core.close()
    assert not x.transport._attachments


def test_inflight_legacy_open_excludes_session_even_before_attachment(tmp_path, monkeypatch):
    x = http.Setup(tmp_path / "legacy.sqlite3")
    x.core.close()
    a = OwnerSetup(tmp_path / "session.sqlite3")
    expected = detached(a)
    entered, resume = Event(), Event()
    original = StateStore.read

    def pause(self):
        entered.set()
        assert resume.wait(5)
        return original(self)

    before = a.path.read_bytes()
    with monkeypatch.context() as m:
        m.setattr(StateStore, "read", pause)
        with ThreadPoolExecutor(1) as pool:
            opening_x = pool.submit(x.reopen)
            assert entered.wait(5)
            try:
                assert not x.transport._attachments
                with pytest.raises(StorageError):
                    opening(a, expected, x.transport)
                assert a.path.read_bytes() == before
            finally:
                resume.set()
            opening_x.result(5)
    assert len(x.transport._attachments) == 1
    x.core.close()


def test_concurrent_close_waits_for_own_query_not_other_attachment(tmp_path, monkeypatch):
    x, y = shared_pair(tmp_path, monkeypatch)
    xb, xp = x.ready()
    x.transport.script(submissions=(x.reply(xb),), lookups=(x.reply(xb),))
    x.core.dispatch(xb, xp)
    entered, resume = Event(), Event()
    original = FakePaperHTTP._query

    def pause(self, client):
        entered.set()
        assert resume.wait(5)
        return original(self, client)

    try:
        with monkeypatch.context() as m:
            m.setattr(FakePaperHTTP, "_query", pause)
            with ThreadPoolExecutor(2) as pool:
                querying = pool.submit(x.core.refresh, xb)
                assert entered.wait(5)
                closing = pool.submit(x.core.close)
                try:
                    y.core.close()
                    assert len(x.transport._attachments) == 1
                    assert not closing.done()
                finally:
                    resume.set()
                assert querying.result(5).outcome is O.COMPLETED
                closing.result(5)
        assert not x.transport._attachments
        before = x.transport.http_requests
        assert x.core.refresh(xb).outcome is not O.COMPLETED
        assert x.transport.http_requests == before
    finally:
        x.core.close()
        y.core.close()


def test_concurrent_queries_serialize_and_retain_separate_evidence(tmp_path, monkeypatch):
    x, y = shared_pair(tmp_path, monkeypatch)
    xb, xp = x.ready()
    yb, yp = y.ready()
    x.transport.script(submissions=(x.reply(xb), y.reply(yb)))
    x.core.dispatch(xb, xp)
    y.core.dispatch(yb, yp)
    x.transport.script(lookups=(x.reply(xb), y.reply(yb)))
    entered, resume = Event(), Event()
    original = _HTTPAdapter._observe

    def pause(self, entry, response):
        if self is x.core._core._adapter:
            entered.set()
            assert resume.wait(5)
        return original(self, entry, response)

    try:
        with monkeypatch.context() as m:
            m.setattr(_HTTPAdapter, "_observe", pause)
            with ThreadPoolExecutor(2) as pool:
                querying = pool.submit(x.core.refresh, xb)
                assert entered.wait(5)
                other = pool.submit(y.core.refresh, yb)
                try:
                    # The inherited T lock covers observation processing too.
                    # Do not invent an unsupported simultaneous response path.
                    assert not other.done()
                finally:
                    resume.set()
                assert querying.result(5).outcome is O.COMPLETED
                assert other.result(5).outcome is O.COMPLETED
        for s in (x, y):
            assert s.core.http_evidence[-1].order.account_id == s.registration.account_id
            assert len(s.core.http_evidence) == 2
    finally:
        x.core.close()
        y.core.close()


def test_metadata_contention_after_admission_does_not_wait_or_emit(tmp_path, monkeypatch):
    s = OwnerSetup(tmp_path / "contended.sqlite3")
    _, permit = s.ready_owner()
    successful(monkeypatch, s)
    entered, resume = Event(), Event()
    original = FakePaperHTTP._send

    def hold():
        with s.transport._session_guard:
            entered.set()
            assert resume.wait(5)

    with ThreadPoolExecutor(1) as pool:
        workers = []

        def contended(self, request):
            workers.append(pool.submit(hold))
            assert entered.wait(5)
            try:
                return original(self, request)
            finally:
                resume.set()

        with monkeypatch.context() as m:
            m.setattr(FakePaperHTTP, "_send", contended)
            with pytest.raises(OwnerSessionError):
                s.session.run_once(permit)
        for worker in workers:
            worker.result(5)
    assert not s.transport.requests and not s.transport.http_requests
    assert s.session._coordinator._core._failed
    reopen_three(s, permit, 0)


def test_closing_flag_does_not_release_attachment_before_writer_close(tmp_path, monkeypatch):
    x = http.Setup(tmp_path / "legacy.sqlite3")
    a = OwnerSetup(tmp_path / "session.sqlite3")
    expected = detached(a)
    entered, resume = Event(), Event()
    original = StateStore.close

    def pause(self):
        if self is x.core._core._store:
            entered.set()
            assert resume.wait(5)
        return original(self)

    before = a.path.read_bytes()
    with monkeypatch.context() as m:
        m.setattr(StateStore, "close", pause)
        with ThreadPoolExecutor(1) as pool:
            closing = pool.submit(x.core.close)
            assert entered.wait(5)
            try:
                assert x.core._core._closed
                with pytest.raises(StorageError):
                    opening(a, expected, x.transport)
                assert a.path.read_bytes() == before
                assert len(x.transport._attachments) == 1
            finally:
                resume.set()
            closing.result(5)
    active = opening(a, expected, x.transport)
    x.core.close()
    assert x.transport._session_lease is active._transport_lease
    active.close()
    assert not x.transport._attachments


def test_shared_legacy_restart_preserves_only_exact_database_receipts(tmp_path, monkeypatch):
    x, y = shared_pair(tmp_path, monkeypatch, different_account=False)
    try:
        xb, xp = x.ready()
        yb, yp = y.ready()
        assert xb.order.client_order_id == yb.order.client_order_id
        x.transport.script(submissions=(x.reply(xb), y.reply(yb)))
        assert x.core.dispatch(xb, xp).outcome is O.COMPLETED
        assert y.core.dispatch(yb, yp).outcome is O.COMPLETED
        for _ in range(3):
            x.reopen()
            y.reopen(x.transport)
            assert len(x.transport._attachments) == 2
            for s, b, p in ((x, xb, xp), (y, yb, yp)):
                x.transport.script(lookups=(s.reply(b),))
                report = s.core.refresh(b)
                # A GET does not satisfy restart's separate fresh-account gate.
                assert report.outcome is O.INDETERMINATE
                assert report.transmission is Transmission.BROKER_CONFIRMED
                assert s.core.http_evidence[-1].order.account_id == s.registration.account_id
                http.held(s.core.inspect())
                assert s.core.inspect().kill_switch
                assert s.core.dispatch(b, p).outcome is not O.COMPLETED
        assert sum(r.operation is Operation.SUBMIT for r in x.transport.http_requests) == 2
    finally:
        x.core.close()
        y.core.close()
    assert not x.transport._attachments


def test_failed_close_keeps_attachment_until_explicit_successful_close(tmp_path, monkeypatch):
    x = http.Setup(tmp_path / "legacy.sqlite3")
    a = OwnerSetup(tmp_path / "session.sqlite3")
    expected = detached(a)
    original = StateStore.close

    def fail(self):
        if self is x.core._core._store:
            raise OSError("synthetic close failure")
        return original(self)

    with monkeypatch.context() as m:
        m.setattr(StateStore, "close", fail)
        with pytest.raises(OSError):
            x.core.close()
    assert len(x.transport._attachments) == 1
    before = a.path.read_bytes()
    with pytest.raises(StorageError):
        opening(a, expected, x.transport)
    assert a.path.read_bytes() == before
    x.core.close()
    assert not x.transport._attachments
    active = opening(a, expected, x.transport)
    active.close()
