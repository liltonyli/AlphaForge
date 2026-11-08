"""Synthetic crash windows and exact independent reservation assertions; no HTTP."""

import hashlib
import http.client
import json
import shutil
import socket
import sqlite3
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from decimal import Decimal as D
from pathlib import Path
from threading import Event

import pytest

from alphaforge.backtesting.models import OrderRequest, Side
from alphaforge.paper import AccountState, DurablePaperCore, OrderIntent, PaperLimits, Quote
from alphaforge.paper.codec import dumps, loads
from alphaforge.paper.durable_execution import DurableExecutionCore, ExecutionBinding
from alphaforge.paper.fake_execution import intent_digest
from alphaforge.paper.fake_models import (
    DispatchOutcome,
    FakeClockDomain,
    FakeError,
    FakeObservation,
    FakePermit,
    Lifecycle,
    OperatorApproval,
    SessionWindow,
    Transmission,
)
from alphaforge.paper.fake_transport import FakeExecutionTransport, FakeFailure, FakePause, FakeStep
from alphaforge.paper.storage import StateStore, StorageError
from alphaforge.verification import alpaca

T = datetime(2026, 11, 9, 15, tzinfo=UTC)  # Authored clock, not market observations.
ACCOUNT = "12345678-1234-4234-8234-123456789001"
BROKER = "12345678-1234-4234-8234-123456789002"


@pytest.fixture(autouse=True)
def offline(monkeypatch):
    def forbidden(*args, **kwargs):
        pytest.fail("network or credential access")

    monkeypatch.setattr(socket, "create_connection", forbidden)
    monkeypatch.setattr(socket.socket, "connect", forbidden)
    monkeypatch.setattr(http.client, "HTTPSConnection", forbidden)
    monkeypatch.setattr(alpaca, "load_credentials", forbidden)
    original = Path.read_text

    def read(path, *args, **kwargs):
        if path.name.startswith(".env"):
            forbidden()
        return original(path, *args, **kwargs)

    monkeypatch.setattr(Path, "read_text", read)


class Crash(BaseException):
    pass


def account(revision=1, sequence=0, cash="2000"):
    return AccountState(
        revision,
        sequence,
        T,
        D(cash),
        D(cash),
        (),
        (Quote("SPY", D(100), T), Quote("QQQ", D(100), T)),
    )


def intent(q=2, fee="1", symbol="SPY"):
    return OrderIntent(OrderRequest(symbol, Side.BUY, q), D(100), D(fee))


class Setup:
    def __init__(self, path, transport=None):
        self.path, self.at = path, T
        self.binding = ExecutionBinding.new(path, ACCOUNT)
        self.transport = transport or FakeExecutionTransport()
        self.core = DurableExecutionCore.create(
            path,
            binding=self.binding,
            account=account(),
            limits=PaperLimits(D(2000), D(2000), D(2000), ("SPY", "QQQ"), timedelta(seconds=30)),
            policy_version="v1",
            session=SessionWindow("regular", T - timedelta(minutes=1), T + timedelta(hours=1)),
            clock=lambda: self.at,
            transport=self.transport,
        )
        self.core.set_kill_switch(False)

    def approve(self, p, consent="approval"):
        return self.core.authorize(
            p,
            OperatorApproval(
                consent,
                ACCOUNT,
                p.order_id,
                intent_digest(p.intent),
                "v1",
                "regular",
                T + timedelta(seconds=20),
            ),
        )

    def ready(self, q=2):
        p = self.core.prepare(intent(q), "key")
        return p, self.approve(p)

    def reopen(self, transport=None):
        self.core.close()
        self.core = DurableExecutionCore.open(
            self.path,
            binding=self.binding,
            clock=lambda: self.at,
            transport=transport or self.transport,
        )
        return self.core

    def observation(self, p, status="accepted", q=0, total="0", fee="0", event="event", **kw):
        evidence = self.core._adapter._entry(self.core._order(p.order_id)).evidence
        broker_id = evidence[0].broker_order_id if evidence else BROKER
        return replace(
            FakeObservation(
                event,
                ACCOUNT,
                p.client_order_id,
                broker_id,
                "SPY",
                Side.BUY,
                p.intent.request.quantity,
                D(100),
                status,
                q,
                D(total),
                D(fee),
                self.at,
            ),
            **kw,
        )


def interrupt(monkeypatch, kind, *, after=False):
    original = StateStore.append
    fired = []

    def append(self, current, payload, state):
        if current == kind and not fired:
            fired.append(True)
            if after:
                original(self, current, payload, state)
            raise Crash()
        return original(self, current, payload, state)

    monkeypatch.setattr(StateStore, "append", append)


def test_restart_ids_reservations_old_permit_and_freshness(tmp_path):
    s = Setup(tmp_path / "execution.sqlite3")
    p, permit = s.ready()
    result = s.core.dispatch(p, permit)
    assert result.transmission is Transmission.BROKER_CONFIRMED
    core = s.reopen()
    assert core.orders == (p,) and core.kill_switch and core.recovery_required
    assert core.reservation(p).cash == D(200) and core.reservation(p).fees == D(1)
    assert core.prepare(intent(), "key") == p
    with pytest.raises(FakeError):
        core.dispatch(p, permit)
    with pytest.raises(FakeError):
        core.set_kill_switch(False)
    core.refresh_account(account(2, 1))
    core.set_kill_switch(False)
    with pytest.raises(FakeError):
        s.approve(p, "new")  # Previously dispatched key can never be sent again.
    assert len(s.transport.requests) == 1
    core.close()
    with sqlite3.connect(s.path) as db:
        assert db.execute("PRAGMA user_version").fetchone() == (2,)
        assert db.execute("SELECT reserved_cash,reserved_fees FROM orders").fetchone() == (
            "200",
            "1",
        )


@pytest.mark.parametrize(
    "kind,after,accepted",
    [
        ("START", False, False),
        ("START", True, False),
        ("PREPARED", False, False),
        ("PREPARED", True, True),
        ("DONE", False, True),
    ],
)
def test_crash_acceptance_boundaries(tmp_path, monkeypatch, kind, after, accepted):
    s = Setup(tmp_path / "execution.sqlite3")
    interrupt(monkeypatch, kind, after=after)
    with pytest.raises(Crash):
        s.core.prepare(intent(), "key")
    core = s.reopen()
    assert len(core.orders) == int(accepted)
    assert not s.transport.requests and core.kill_switch
    if accepted:
        assert core.reservation(core.orders[0]).cash == D(200)
    # Interrupted repair itself remains replayable on a second restart.
    s.reopen().close()


@pytest.mark.parametrize(
    "kind,after,sent,confirmed",
    [
        ("START", True, 0, False),
        ("PREPARED", False, 0, False),
        ("PREPARED", True, 0, False),
        ("BROKER", False, 1, False),
        ("BROKER", True, 1, True),
        ("DONE", False, 1, True),
        ("DONE", True, 1, True),
    ],
)
def test_crash_dispatch_boundaries(tmp_path, monkeypatch, kind, after, sent, confirmed):
    s = Setup(tmp_path / "execution.sqlite3")
    p, permit = s.ready()
    interrupt(monkeypatch, kind, after=after)
    with pytest.raises(Crash):
        s.core.dispatch(p, permit)
    core = s.reopen()
    assert len(s.transport.requests) == sent
    assert core.kill_switch and core.reservation(p).cash == D(200)
    assert core.reservation(p).fees == D(1)
    result = core.result(p)
    assert (
        result is not None and result.transmission is Transmission.BROKER_CONFIRMED
    ) == confirmed
    if result is not None and not confirmed:
        assert result.transmission is Transmission.POTENTIALLY_SENT
    with pytest.raises(FakeError):
        core.dispatch(p, permit)
    assert len(s.transport.requests) == sent
    s.reopen().close()


def test_fake_acceptance_then_process_interruption_and_query_recovery(tmp_path, monkeypatch):
    s = Setup(tmp_path / "execution.sqlite3")
    p, permit = s.ready()
    original = FakeExecutionTransport._send

    def send(self, request):
        original(self, request)
        raise Crash()

    monkeypatch.setattr(FakeExecutionTransport, "_send", send)
    with pytest.raises(Crash):
        s.core.dispatch(p, permit)
    monkeypatch.setattr(FakeExecutionTransport, "_send", original)
    core = s.reopen()
    assert core.result(p).transmission is Transmission.POTENTIALLY_SENT
    assert len(s.transport.requests) == 1 and core.recovery_required
    result = core.refresh(core.orders[0])
    assert result.transmission is Transmission.BROKER_CONFIRMED
    assert core.kill_switch and len(s.transport.requests) == 1
    core.refresh_account(account(2, 1))
    core.set_kill_switch(False)
    s.reopen().close()


def test_unknown_handoff_without_surviving_broker_evidence_never_queries_or_resends(
    tmp_path, monkeypatch
):
    s = Setup(tmp_path / "execution.sqlite3")
    p, permit = s.ready()
    interrupt(monkeypatch, "PREPARED", after=True)
    with pytest.raises(Crash):
        s.core.dispatch(p, permit)
    new_broker = FakeExecutionTransport()
    core = s.reopen(new_broker)
    result = core.refresh(core.orders[0])
    assert result.transmission is Transmission.POTENTIALLY_SENT
    assert core.recovery_required and not new_broker.requests
    with pytest.raises(FakeError):
        core.set_kill_switch(False)
    s.reopen(new_broker).close()


@pytest.mark.parametrize(
    "failure", [FakeFailure.TIMEOUT, FakeFailure.ACCEPT_THEN_TIMEOUT, FakeFailure.CONNECTION]
)
def test_uncertain_reservations_persist_and_never_retry(tmp_path, failure):
    s = Setup(tmp_path / "execution.sqlite3", FakeExecutionTransport((FakeStep(failure),)))
    p, permit = s.ready()
    assert s.core.dispatch(p, permit).transmission is Transmission.POTENTIALLY_SENT
    core = s.reopen()
    assert core.reservation(p).cash == D(200) and core.reservation(p).fees == D(1)
    assert core.kill_switch and len(s.transport.requests) == 1
    if failure is FakeFailure.ACCEPT_THEN_TIMEOUT:
        assert core.refresh(core.orders[0]).transmission is Transmission.BROKER_CONFIRMED
    else:
        assert core.refresh(core.orders[0]).transmission is Transmission.POTENTIALLY_SENT
    s.reopen().close()


@pytest.mark.parametrize(
    "status,q,total,fee",
    [
        ("partially_filled", 1, "99.123456", ".10"),
        ("pending_cancel", 1, "99.123456", ".10"),
        ("canceled", 1, "99.123456", ".10"),
        ("filled", 2, "198.123456", ".20"),
        ("pending_replace", 0, "0", "0"),
        ("unknown_state", 0, "0", "0"),
    ],
)
def test_observations_replayed_without_booking_or_releasing_money(tmp_path, status, q, total, fee):
    s = Setup(tmp_path / "execution.sqlite3")
    p, permit = s.ready()
    s.core.dispatch(p, permit)
    observation = s.observation(p, status, q, total, fee)
    s.transport._observations.append(FakeStep(observation))
    result = s.core.refresh(p)
    core = s.reopen()
    assert core.result(p) == result and core.kill_switch
    assert core.reservation(p).cash == D(200) and core.reservation(p).fees == D(1)
    with pytest.raises(FakeError):
        core.set_kill_switch(False)
    assert len(s.transport.requests) == 1
    core.close()


@pytest.mark.parametrize("kind,after", [("BROKER", False), ("BROKER", True), ("DONE", False)])
def test_crash_during_partial_or_cancel_persistence(tmp_path, monkeypatch, kind, after):
    s = Setup(tmp_path / "execution.sqlite3")
    p, permit = s.ready()
    s.core.dispatch(p, permit)
    s.transport._observations.append(FakeStep(s.observation(p, "canceled", 1, "99", ".10")))
    interrupt(monkeypatch, kind, after=after)
    with pytest.raises(Crash):
        s.core.refresh(p)
    core = s.reopen()
    assert core.kill_switch and core.reservation(p).cash == D(200)
    if kind == "BROKER" and not after:
        assert core.result(p).transmission is Transmission.POTENTIALLY_SENT
    assert len(s.transport.requests) == 1
    s.reopen().close()


def test_original_unverified_evidence_contradiction_survives_two_restarts(tmp_path):
    s = Setup(tmp_path / "execution.sqlite3")
    p, permit = s.ready()
    first = s.observation(p, "filled", 2, "198", ".10", clock_domain=FakeClockDomain.UNVERIFIED)
    s.transport._submissions.append(FakeStep(first))
    assert s.core.dispatch(p, permit).outcome is DispatchOutcome.UNCERTAIN
    core = s.reopen()
    s.transport._observations.append(FakeStep(s.observation(p, event="regression")))
    result = core.refresh(core.orders[0])
    assert result.outcome is DispatchOutcome.MALFORMED
    core = s.reopen()
    s.transport._observations.append(
        FakeStep(replace(first, event_id="plausible", clock_domain=FakeClockDomain.SHARED))
    )
    assert core.refresh(core.orders[0]).outcome is DispatchOutcome.MALFORMED
    assert core.reservation(p).cash == D(200) and len(s.transport.requests) == 1
    with pytest.raises(FakeError):
        core.set_kill_switch(False)
    core.close()


def test_concurrent_duplicate_submissions_exactly_one_fake_handoff(tmp_path):
    s = Setup(tmp_path / "execution.sqlite3")
    p, permit = s.ready()
    with ThreadPoolExecutor(max_workers=8) as pool:
        results = list(pool.map(lambda _: s.core.dispatch(p, permit), range(16)))
    assert all(r == results[0] for r in results) and len(s.transport.requests) == 1
    s.reopen().close()


def test_concurrent_distinct_orders_cannot_oversubscribe(tmp_path):
    s = Setup(tmp_path / "execution.sqlite3")

    def prepare(key):
        try:
            return s.core.prepare(intent(11), key)
        except FakeError:
            return None

    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(prepare, ("a", "b")))
    assert sum(r is not None for r in results) == 1
    core = s.reopen()
    assert core.reservation(core.orders[0]).cash == D(1100)
    core.close()


@pytest.mark.parametrize("control", ["expiry", "kill", "revoke", "policy", "owner"])
def test_delayed_dispatch_rechecks_controls(tmp_path, control):
    pause = FakePause()
    s = Setup(tmp_path / "execution.sqlite3", FakeExecutionTransport(before_handoff=pause))
    p, permit = s.ready()
    with ThreadPoolExecutor(max_workers=2) as pool:
        dispatch = pool.submit(s.core.dispatch, p, permit)
        assert pause.entered.wait(2)
        pending = None
        if control == "expiry":
            s.at += timedelta(seconds=21)
        else:
            started = Event()

            def stop():
                started.set()
                if control == "kill":
                    s.core.set_kill_switch(True)
                elif control == "revoke":
                    s.core.revoke(permit)
                elif control == "owner":
                    s.core.fence_owner()
                else:
                    s.core.change_context(
                        policy_version="v2",
                        session=SessionWindow(
                            "next", T - timedelta(minutes=1), T + timedelta(hours=1)
                        ),
                    )

            pending = pool.submit(stop)
            assert started.wait(2)
            assert s.core._stop.wait(2)
        pause.resume.set()
        result = dispatch.result(3)
        if pending:
            pending.result(3)
    assert result.outcome is DispatchOutcome.DENIED
    assert result.transmission is Transmission.NOT_SENT and not s.transport.requests
    assert result.reservation.cash == 0 and result.reservation.fees == 0
    s.reopen().close()


def test_schema_profile_isolation_and_copied_path_rejection(tmp_path):
    s = Setup(tmp_path / "execution.sqlite3")
    s.core.close()
    with pytest.raises(StorageError):
        DurablePaperCore.open(s.path, clock=lambda: T)
    copy = tmp_path / "copy.sqlite3"
    shutil.copyfile(s.path, copy)
    with pytest.raises(FakeError):
        DurableExecutionCore.open(copy, binding=s.binding, clock=lambda: T)
    forged = replace(s.binding, path=str(copy))
    with pytest.raises(StorageError):
        DurableExecutionCore.open(copy, binding=forged, clock=lambda: T)
    s.reopen().close()


@pytest.mark.parametrize(
    "sql",
    [
        "PRAGMA user_version=99",
        "UPDATE checkpoint SET payload='{}'",
        "DELETE FROM orders",
        "UPDATE journal SET payload='{}' WHERE sequence=1",
        "DELETE FROM journal WHERE sequence=1",
    ],
)
def test_corrupt_state_is_rejected(tmp_path, sql):
    s = Setup(tmp_path / "execution.sqlite3")
    s.ready()
    s.core.close()
    with sqlite3.connect(s.path) as db:
        db.execute(sql)
    with pytest.raises(StorageError):
        DurableExecutionCore.open(s.path, binding=s.binding, clock=lambda: T)


def test_sql_transaction_rollback_blocks_owner_and_preserves_committed_reservation(tmp_path):
    s = Setup(tmp_path / "execution.sqlite3")
    p, permit = s.ready()
    with sqlite3.connect(s.path) as db:
        db.execute("BEGIN EXCLUSIVE")
        with pytest.raises(StorageError):
            s.core.dispatch(p, permit)
        db.rollback()
    assert not s.transport.requests and s.core.kill_switch
    core = s.reopen()
    assert core.reservation(p).cash == D(200)
    core.close()


def test_database_exclusive_owner_and_symlink(tmp_path):
    s = Setup(tmp_path / "execution.sqlite3")
    with pytest.raises(StorageError):
        DurableExecutionCore.open(s.path, binding=s.binding, clock=lambda: T)
    link = tmp_path / "link.sqlite3"
    link.symlink_to(s.path)
    with pytest.raises(FakeError):
        DurableExecutionCore.open(link, binding=s.binding, clock=lambda: T)
    s.core.close()


def test_diagnostics_are_not_authorization_or_sensitive_identity_output(tmp_path):
    s = Setup(tmp_path / "execution.sqlite3")
    p, permit = s.ready()
    result = s.core.dispatch(p, permit)
    assert not result.trading_authorized
    with pytest.raises(FakeError):
        s.core.dispatch(p, FakePermit())
    report = s.core.audit_json()
    assert ACCOUNT not in report and p.client_order_id not in report and BROKER not in report
    assert json.loads(report)["durable"] and not json.loads(report)["trading_authorized"]
    s.core.close()


@pytest.mark.parametrize("window", ["acceptance", "dispatch", "response", "confirmation"])
def test_real_process_exit_recovers_without_resubmitting(tmp_path, window):
    path = tmp_path / "execution.sqlite3"
    binding = ExecutionBinding(ACCOUNT, "1" * 32, str(path))
    code = f"""
import os
from pathlib import Path
from test_durable_execution import Setup, ExecutionBinding, StateStore
binding = ExecutionBinding({ACCOUNT!r}, {"1" * 32!r}, {str(path)!r})
ExecutionBinding.new = classmethod(lambda cls, path, account: binding)
s = Setup(Path({str(path)!r}))
window = {window!r}
if window != "acceptance":
    p, permit = s.ready()
original = StateStore.append
def append(self, kind, payload, state):
    original(self, kind, payload, state)
    if (window == "acceptance" and kind == "PREPARED" or
        window == "dispatch" and kind == "PREPARED" or
        window == "response" and kind == "BROKER" or
        window == "confirmation" and kind == "DONE"):
        os._exit(77)
StateStore.append = append
if window == "acceptance":
    s.core.prepare(__import__('test_durable_execution').intent(), 'key')
else:
    s.core.dispatch(p, permit)
"""
    root = Path(__file__).resolve().parents[1]
    result = subprocess.run(
        [sys.executable, "-c", code],
        timeout=15,
        capture_output=True,
        env={"PYTHONPATH": f"{root / 'src'}:{root / 'tests'}", "PYTHONDONTWRITEBYTECODE": "1"},
    )
    assert result.returncode == 77, result.stderr.decode()
    broker = FakeExecutionTransport()
    with DurableExecutionCore.open(
        path, binding=binding, clock=lambda: T, transport=broker
    ) as core:
        assert len(core.orders) == 1 and core.kill_switch
        assert core.reservation(core.orders[0]).cash == D(200)
        if window == "dispatch":
            assert core.result(core.orders[0]).transmission is Transmission.POTENTIALLY_SENT
        if window in ("response", "confirmation"):
            assert core.result(core.orders[0]).transmission is Transmission.BROKER_CONFIRMED
        assert not broker.requests


def test_real_process_exit_rolls_back_incomplete_sql_transaction(tmp_path):
    s = Setup(tmp_path / "execution.sqlite3")
    p, _ = s.ready()
    s.core.close()
    code = f"""
import os, sqlite3
db = sqlite3.connect({str(s.path)!r})
db.execute("BEGIN IMMEDIATE")
db.execute("UPDATE checkpoint SET payload='broken'")
os._exit(77)
"""
    result = subprocess.run([sys.executable, "-c", code], timeout=10)
    assert result.returncode == 77
    with DurableExecutionCore.open(s.path, binding=s.binding, clock=lambda: T) as core:
        assert core.reservation(p).cash == D(200)
        assert core.kill_switch


def test_commit_latency_cannot_extend_authorization(tmp_path, monkeypatch):
    s = Setup(tmp_path / "execution.sqlite3")
    p, permit = s.ready()
    original = StateStore.append

    def append(self, kind, payload, state):
        original(self, kind, payload, state)
        if kind == "PREPARED":
            s.at += timedelta(seconds=21)

    monkeypatch.setattr(StateStore, "append", append)
    result = s.core.dispatch(p, permit)
    assert result.transmission is Transmission.NOT_SENT
    assert not s.transport.requests and result.reservation.cash == 0
    s.reopen().close()


@pytest.mark.parametrize("status", ["accepted", "filled"])
def test_handoff_chronology_is_not_weakened_by_persistence(tmp_path, status):
    s = Setup(tmp_path / "execution.sqlite3")
    p, permit = s.ready()
    reply = s.observation(
        p,
        status,
        2 if status == "filled" else 0,
        "198" if status == "filled" else "0",
        occurred_at=T + timedelta(seconds=1),
    )
    s.at += timedelta(seconds=5)
    s.transport._submissions.append(FakeStep(reply))
    assert s.core.dispatch(p, permit).outcome is DispatchOutcome.MALFORMED
    core = s.reopen()
    assert core.result(p).transmission is Transmission.POTENTIALLY_SENT
    assert core.reservation(p).cash == D(200)
    core.close()


@pytest.mark.parametrize("change", ["quantity", "amount", "fee", "broker", "event"])
def test_contradictory_history_remains_quarantined(tmp_path, change):
    s = Setup(tmp_path / "execution.sqlite3")
    p, permit = s.ready()
    first = s.observation(p, "partially_filled", 1, "99.123456", ".10")
    s.transport._submissions.append(FakeStep(first))
    s.core.dispatch(p, permit)
    changes = {
        "quantity": dict(status="accepted", filled_quantity=0, filled_notional=D(0), fees=D(0)),
        "amount": dict(filled_notional=D("99.123455")),
        "fee": dict(fees=D(".09")),
        "broker": dict(broker_order_id="12345678-1234-4234-8234-123456789003"),
        "event": dict(clock_domain=FakeClockDomain.UNVERIFIED),
    }[change]
    next_event = replace(first, event_id="next" if change != "event" else first.event_id, **changes)
    s.transport._observations.append(FakeStep(next_event))
    assert s.core.refresh(p).outcome is DispatchOutcome.MALFORMED
    core = s.reopen()
    assert core.result(p).outcome is DispatchOutcome.MALFORMED
    assert core.reservation(p).cash == D(200) and core.kill_switch
    core.close()


def test_valid_partial_cancel_duplicate_and_distinct_prices_across_restart(tmp_path):
    s = Setup(tmp_path / "execution.sqlite3")
    p, permit = s.ready(3)
    s.core.dispatch(p, permit)
    first = s.observation(p, "partially_filled", 1, "99.123456", ".10")
    second = replace(
        first, event_id="second", filled_quantity=2, filled_notional=D("198.888888"), fees=D(".20")
    )
    third = replace(second, event_id="cancel", status="canceled")
    for observation in (first, second, second, third):
        s.transport._observations.append(FakeStep(observation))
        s.core.refresh(s.core.orders[0])
        s.reopen()
    assert s.core.result(p).lifecycle is Lifecycle.CANCELED
    retained = s.core._adapter._entries["key"].evidence
    assert retained[-1].filled_notional == D("99.123456") + D("99.765432")
    assert retained[-1].fees == D(".10") + D(".10")
    assert len(retained) == 4  # Initial acceptance, partial, partial, cancel; duplicate is a no-op.
    assert s.core.reservation(p).cash == D(300) and s.core.reservation(p).fees == D(1)
    with pytest.raises(FakeError):
        s.core.refresh_account(account(2, 1, "1800.911112"))
    assert len(s.transport.requests) == 1
    s.core.close()


@pytest.mark.parametrize("bad", [None, {}, "bad", [1, 2]])
def test_malformed_response_persists_safe_fixed_marker(tmp_path, bad):
    s = Setup(tmp_path / "execution.sqlite3")
    p, permit = s.ready()
    # None is the transport's authored default acceptance; use a distinct object.
    s.transport._submissions.append(FakeStep(object() if bad is None else bad))
    result = s.core.dispatch(p, permit)
    assert result.outcome is DispatchOutcome.MALFORMED
    assert s.reopen().result(p).outcome is DispatchOutcome.MALFORMED
    s.core.close()


def test_idempotent_preparation_different_payload_conflicts_across_restart(tmp_path):
    s = Setup(tmp_path / "execution.sqlite3")
    p, _ = s.ready()
    core = s.reopen()
    assert core.prepare(intent(), "key") == p
    with pytest.raises(FakeError):
        core.prepare(intent(3), "key")
    assert len(core.orders) == 1 and core.reservation(p).cash == D(200)
    s.reopen().close()


def test_recovered_prepared_order_needs_new_consent_then_dispatches_once(tmp_path):
    s = Setup(tmp_path / "execution.sqlite3")
    p, old = s.ready()
    core = s.reopen()
    core.refresh_account(account(2, 1))
    core.set_kill_switch(False)
    with pytest.raises(FakeError):
        core.dispatch(p, old)
    with pytest.raises(FakeError):
        s.approve(p)  # Consumed consent identity remains durable across restart.
    permit = s.approve(core.orders[0], "fresh-consent")
    assert core.dispatch(core.orders[0], permit).transmission is Transmission.BROKER_CONFIRMED
    assert len(s.transport.requests) == 1
    s.reopen().close()


def test_pending_stop_cannot_be_cleared_by_rearm(tmp_path):
    s = Setup(tmp_path / "execution.sqlite3")
    # Deterministic point after a stop has latched, before its writer operation.
    s.core._request_stop()
    try:
        with pytest.raises(FakeError):
            s.core.set_kill_switch(False)
        with pytest.raises(FakeError):
            s.core.prepare(intent(), "blocked")
        assert s.core.kill_switch and not s.transport.requests
    finally:
        s.core._finish_stop()
    # Failed rearm decision is replayable; restart still requires fresh inputs.
    s.reopen().close()


@pytest.mark.parametrize("value", ["NaN", "Infinity", "-Infinity", "-1", "0", "1e9999"])
def test_invalid_financial_values_never_create_acceptance(tmp_path, value):
    s = Setup(tmp_path / "execution.sqlite3")
    with pytest.raises(ValueError):
        bad = OrderIntent(OrderRequest("SPY", Side.BUY, 1), D(value), D(0))
        s.core.prepare(bad, "invalid")
    assert s.core.orders == () and not s.transport.requests
    s.core.close()


@pytest.mark.parametrize("qty", [0, -1, D(".5"), True])
def test_invalid_quantities_never_create_acceptance(tmp_path, qty):
    s = Setup(tmp_path / "execution.sqlite3")
    with pytest.raises(ValueError):
        s.core.prepare(intent(qty), "invalid")
    assert s.core.orders == () and not s.transport.requests
    s.core.close()


def test_changed_balances_and_stale_snapshots_do_not_clear_restart_fence(tmp_path):
    s = Setup(tmp_path / "execution.sqlite3")
    s.ready()
    core = s.reopen()
    with pytest.raises(FakeError):
        core.refresh_account(account(2, 1, "2001"))
    assert core.recovery_required and core.kill_switch
    s.at += timedelta(seconds=31)
    with pytest.raises(StorageError):
        core.refresh_account(account(2, 1))
    assert core.recovery_required and not s.transport.requests
    core.close()


def test_restart_clock_rollback_fails_closed(tmp_path):
    s = Setup(tmp_path / "execution.sqlite3")
    s.ready()
    s.at -= timedelta(microseconds=1)
    with pytest.raises(StorageError):
        s.reopen()
    assert not s.transport.requests


def test_interrupted_unverified_response_is_retained_before_followup(tmp_path, monkeypatch):
    s = Setup(tmp_path / "execution.sqlite3")
    p, permit = s.ready()
    first = s.observation(p, "filled", 2, "198", ".10", clock_domain=FakeClockDomain.UNVERIFIED)
    s.transport._submissions.append(FakeStep(first))
    interrupt(monkeypatch, "BROKER", after=True)
    with pytest.raises(Crash):
        s.core.dispatch(p, permit)
    core = s.reopen()
    assert core.result(p).outcome is DispatchOutcome.UNCERTAIN
    s.transport._observations.append(FakeStep(s.observation(p, event="regression")))
    assert core.refresh(core.orders[0]).outcome is DispatchOutcome.MALFORMED
    assert core.reservation(p).cash == D(200) and core.reservation(p).fees == D(1)
    assert len(s.transport.requests) == 1
    s.reopen().close()


def test_interrupted_quarantined_query_preserves_fault_and_clock(tmp_path, monkeypatch):
    s = Setup(tmp_path / "execution.sqlite3")
    p, permit = s.ready()
    s.transport._submissions.append(FakeStep({"malformed": "dummy"}))
    s.core.dispatch(p, permit)
    s.at += timedelta(seconds=1)
    s.transport._observations.append(FakeStep(s.observation(p)))
    interrupt(monkeypatch, "BROKER", after=True)
    with pytest.raises(Crash):
        s.core.refresh(p)
    core = s.reopen()
    assert core.result(p).outcome is DispatchOutcome.MALFORMED
    assert core._validation_at is None
    assert core.reservation(p).cash == D(200) and core.kill_switch
    s.at += timedelta(seconds=1)
    core.set_kill_switch(True)
    assert core._adapter._last_at == s.at
    s.reopen().close()


@pytest.mark.parametrize("command", ["dispatch", "refresh"])
@pytest.mark.parametrize("window", ["response", "confirmation"])
@pytest.mark.parametrize("bad", ["mapping", "object", "invalid_typed"])
def test_interrupted_first_malformed_response_recovers_quarantined(
    tmp_path, monkeypatch, command, window, bad
):
    s = Setup(tmp_path / "execution.sqlite3")
    p, permit = s.ready()
    response = {"malformed": "synthetic"} if bad == "mapping" else object()
    if bad == "invalid_typed":
        response = s.observation(p)
        object.__setattr__(response, "filled_quantity", -1)
    if command == "refresh":
        s.core.dispatch(p, permit)
        s.transport._observations.append(FakeStep(response))
    else:
        s.transport._submissions.append(FakeStep(response))
    interrupt(monkeypatch, "BROKER" if window == "response" else "DONE", after=window == "response")
    with pytest.raises(Crash):
        if command == "dispatch":
            s.core.dispatch(p, permit)
        else:
            s.core.refresh(p)
    for _ in range(3):
        core = s.reopen()
        assert core.orders == (p,) and core.orders[0].idempotency_key == "key"
        result = core.result(p)
        assert result.outcome is DispatchOutcome.MALFORMED
        assert result.transmission is Transmission.POTENTIALLY_SENT
        assert core.kill_switch and core.recovery_required
        assert core.reservation(p).cash == D(200) and core.reservation(p).fees == D(1)
        assert len(s.transport.requests) == 1
        with pytest.raises(FakeError):
            core.set_kill_switch(False)
        with pytest.raises(FakeError):
            core.dispatch(p, permit)
    core.close()
    with sqlite3.connect(s.path) as db:
        payloads = db.execute("SELECT payload FROM journal WHERE kind='BROKER'").fetchall()
        assert loads(payloads[-1][0])["response"] == {
            "kind": "malformed-response",
            "version": 1,
        }
        assert "synthetic" not in payloads[-1][0]  # The arbitrary body was not persisted.


@pytest.mark.parametrize("command", ["dispatch", "refresh"])
@pytest.mark.parametrize("interrupted", [False, True])
def test_legacy_v2_none_response_preserves_original_bytes_and_hashes(
    tmp_path, monkeypatch, command, interrupted
):
    s = Setup(tmp_path / "execution.sqlite3")
    p, permit = s.ready()
    if command == "refresh":
        s.core.dispatch(p, permit)
        s.transport._observations.append(FakeStep({"bad": "synthetic"}))
    else:
        s.transport._submissions.append(FakeStep({"bad": "synthetic"}))
    original = StateStore.append

    def legacy_append(store, kind, payload, state):
        if kind == "BROKER":
            payload = {**payload, "response": None}  # Original schema-v2 wire representation.
        original(store, kind, payload, state)
        if kind == "BROKER" and interrupted:
            raise Crash()

    with monkeypatch.context() as patch:
        patch.setattr(StateStore, "append", legacy_append)
        if interrupted:
            with pytest.raises(Crash):
                s.core.dispatch(p, permit) if command == "dispatch" else s.core.refresh(p)
        else:
            s.core.dispatch(p, permit) if command == "dispatch" else s.core.refresh(p)
    s.core.close()
    with sqlite3.connect(s.path) as db:
        prefix = db.execute("SELECT * FROM journal ORDER BY sequence").fetchall()
        header = db.execute("SELECT payload FROM header").fetchone()
        assert loads(prefix[-1 if interrupted else -2][2])["response"] is None
    for _ in range(3):
        core = s.reopen()
        assert core.result(p).outcome is DispatchOutcome.MALFORMED
        assert core.result(p).transmission is Transmission.POTENTIALLY_SENT
        assert core.kill_switch and core.reservation(p).cash == D(200)
        assert core.reservation(p).fees == D(1) and len(s.transport.requests) == 1
    core.close()
    with sqlite3.connect(s.path) as db:
        assert db.execute("PRAGMA user_version").fetchone() == (2,)
        assert db.execute("SELECT payload FROM header").fetchone() == header
        assert (
            db.execute("SELECT * FROM journal ORDER BY sequence LIMIT ?", (len(prefix),)).fetchall()
            == prefix
        )


@pytest.mark.parametrize("command", ["dispatch", "refresh"])
@pytest.mark.parametrize("status", ["accepted", "rejected", "pending_replace"])
def test_interrupted_typed_outcomes_preserve_confirmation_or_quarantine(
    tmp_path, monkeypatch, command, status
):
    s = Setup(tmp_path / "execution.sqlite3")
    p, permit = s.ready()
    if command == "refresh":
        s.core.dispatch(p, permit)
        s.transport._observations.append(FakeStep(s.observation(p, status)))
    else:
        s.transport._submissions.append(FakeStep(s.observation(p, status)))
    interrupt(monkeypatch, "BROKER", after=True)
    with pytest.raises(Crash):
        s.core.dispatch(p, permit) if command == "dispatch" else s.core.refresh(p)
    for _ in range(2):
        core = s.reopen()
        result = core.result(p)
        assert result.transmission is (
            Transmission.POTENTIALLY_SENT
            if status == "pending_replace"
            else Transmission.BROKER_CONFIRMED
        )
        assert (
            result.lifecycle
            is {
                "accepted": Lifecycle.OPEN,
                "rejected": Lifecycle.REJECTED,
                "pending_replace": Lifecycle.REPLACEMENT,
            }[status]
        )
        assert core.reservation(p).cash == D(200) and core.reservation(p).fees == D(1)
        assert core.kill_switch and len(s.transport.requests) == 1
    core.close()


def rewrite_response(path, response):
    """Alter the wire outcome and rehash independently, leaving all checkpoints alone."""
    with sqlite3.connect(path) as db:
        header = db.execute("SELECT payload FROM header").fetchone()[0]
        previous = hashlib.sha256(header.encode("ascii")).hexdigest()
        rows = db.execute("SELECT sequence,kind,payload FROM journal ORDER BY sequence").fetchall()
        for sequence, kind, payload in rows:
            if kind == "BROKER":
                value = loads(payload)
                value["response"] = response
                payload = dumps(value)
            digest = hashlib.sha256(
                dumps((previous, sequence, kind, payload)).encode("ascii")
            ).hexdigest()
            db.execute(
                "UPDATE journal SET payload=?,digest=? WHERE sequence=?",
                (payload, digest, sequence),
            )
            previous = digest


@pytest.mark.parametrize("interrupted", [False, True])
@pytest.mark.parametrize(
    "response",
    [
        {},
        "malformed-response",
        0,
        False,
        {"kind": "unknown", "version": 1},
        {"kind": "malformed-response", "version": 2},
        {"kind": "malformed-response", "version": True},
        {"kind": "malformed-response", "version": 1, "body": "unexpected"},
    ],
)
def test_unknown_broker_encoding_is_corruption_even_with_matching_hashes(
    tmp_path, monkeypatch, interrupted, response
):
    s = Setup(tmp_path / "execution.sqlite3")
    p, permit = s.ready()
    s.transport._submissions.append(FakeStep({"malformed": "synthetic"}))
    if interrupted:
        interrupt(monkeypatch, "BROKER", after=True)
        with pytest.raises(Crash):
            s.core.dispatch(p, permit)
    else:
        s.core.dispatch(p, permit)
    s.core.close()
    rewrite_response(s.path, response)
    before = s.path.read_bytes()
    for _ in range(2):
        with pytest.raises(StorageError):
            DurableExecutionCore.open(s.path, binding=s.binding, clock=lambda: T)
    assert s.path.read_bytes() == before and len(s.transport.requests) == 1


@pytest.mark.parametrize("after", [False, True])
def test_malformed_repair_commit_failure_remains_recoverable(tmp_path, monkeypatch, after):
    s = Setup(tmp_path / "execution.sqlite3")
    p, permit = s.ready()
    s.transport._submissions.append(FakeStep({"malformed": "synthetic"}))
    with monkeypatch.context() as patch:
        interrupt(patch, "BROKER", after=True)
        with pytest.raises(Crash):
            s.core.dispatch(p, permit)
    s.core.close()
    original = StateStore.append

    def fail(store, kind, payload, state):
        if kind == "INTERRUPTED":
            if after:
                original(store, kind, payload, state)
            raise sqlite3.OperationalError("synthetic confirmation commit failure")
        original(store, kind, payload, state)

    with monkeypatch.context() as patch:
        patch.setattr(StateStore, "append", fail)
        with pytest.raises(StorageError):
            DurableExecutionCore.open(s.path, binding=s.binding, clock=lambda: T)
    for _ in range(2):
        core = s.reopen()
        assert core.result(p).outcome is DispatchOutcome.MALFORMED
        assert core.kill_switch and core.recovery_required
        assert core.reservation(p).cash == D(200) and core.reservation(p).fees == D(1)
        assert len(s.transport.requests) == 1
    core.close()
