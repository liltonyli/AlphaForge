"""Adversarial authored scenarios, independent amounts and real network traps."""

import ast
import http.client
import json
import socket
import sqlite3
from concurrent.futures import ThreadPoolExecutor
from dataclasses import FrozenInstanceError, replace
from datetime import UTC, datetime, timedelta
from decimal import Decimal, Inexact, localcontext
from pathlib import Path
from threading import Barrier, Event, get_ident

import pytest

from alphaforge.backtesting.models import OrderRequest, Side
from alphaforge.paper import AccountState, Holding, OrderIntent, PaperLimits, Quote
from alphaforge.paper.fake_execution import (
    FakeExecutionAdapter,
    FakeOwnershipAuthority,
    intent_digest,
)
from alphaforge.paper.fake_models import (
    DispatchOutcome,
    FakeClockDomain,
    FakeCode,
    FakeError,
    FakeObservation,
    FakePermit,
    Lifecycle,
    OperatorApproval,
    SessionWindow,
    Transmission,
)
from alphaforge.paper.fake_transport import (
    FakeExecutionTransport,
    FakeFailure,
    FakePause,
    FakeStep,
)
from alphaforge.verification import alpaca as market_verification

D = Decimal
NOW = datetime(2026, 11, 9, 15, tzinfo=UTC)  # Authored, not a live session observation.
ACCOUNT = "12345678-1234-4234-8234-123456789001"
OTHER = "12345678-1234-4234-8234-123456789002"
BROKER = "12345678-1234-4234-8234-123456789003"


@pytest.fixture(autouse=True)
def no_network_or_credentials(monkeypatch):
    def forbidden(*args, **kwargs):
        pytest.fail("network or credential access attempted")

    monkeypatch.setattr(socket, "create_connection", forbidden)
    monkeypatch.setattr(socket.socket, "connect", forbidden)
    monkeypatch.setattr(http.client, "HTTPSConnection", forbidden)
    monkeypatch.setattr(market_verification, "load_credentials", forbidden)
    monkeypatch.setattr(sqlite3, "connect", forbidden)
    original = Path.read_text

    def read(path, *args, **kwargs):
        if path.name.startswith(".env"):
            forbidden()
        return original(path, *args, **kwargs)

    monkeypatch.setattr(Path, "read_text", read)


class Clock:
    def __init__(self):
        self.at = NOW

    def __call__(self):
        return self.at


def intent(qty=2, symbol="SPY", side=Side.BUY, limit="100", fee="1"):
    return OrderIntent(OrderRequest(symbol, side, qty), D(limit), D(fee))


class Harness:
    def __init__(self, transport=None, *, owner_lifetime=timedelta(hours=1), **limit_changes):
        self.clock = Clock()
        self.authority = FakeOwnershipAuthority()
        self.owner = self.authority.claim(
            ACCOUNT, "fixture-db", "operator", 1, NOW + owner_lifetime
        )
        self.account = AccountState(
            1,
            0,
            NOW,
            D("2000"),
            D("2000"),
            (Holding("SPY", 5),),
            tuple(Quote(s, D("100"), NOW) for s in ("SPY", "QQQ", "NVDA", "AMD", "MSFT")),
        )
        self.limits = PaperLimits(
            **(
                dict(
                    max_order_notional=D("1000"),
                    max_position_exposure=D("1500"),
                    max_gross_exposure=D("2000"),
                    allowed_symbols=("SPY", "QQQ", "NVDA", "AMD", "MSFT"),
                    max_state_age=timedelta(seconds=30),
                )
                | limit_changes
            )
        )
        self.session = SessionWindow(
            "session-1", NOW - timedelta(minutes=30), NOW + timedelta(hours=6)
        )
        self.transport = transport or FakeExecutionTransport()
        self.adapter = FakeExecutionAdapter(
            authority=self.authority,
            owner=self.owner,
            account=self.account,
            limits=self.limits,
            namespace="test",
            policy_version="v1",
            session=self.session,
            clock=self.clock,
            transport=self.transport,
        )

    def ready(self, request=None, key="key"):
        self.adapter.set_kill_switch(False)
        p = self.adapter.prepare(request or intent(), key)
        return p, self.approve(p)

    def approve(self, p, **changes):
        args = dict(
            consent_id="consent-" + p.idempotency_key,
            account_id=ACCOUNT,
            order_id=p.order_id,
            intent_digest=intent_digest(p.intent),
            policy_version="v1",
            session_id="session-1",
            expires_at=NOW + timedelta(seconds=20),
        )
        return self.adapter.authorize(p, OperatorApproval(**(args | changes)))


def observation(
    status="accepted", qty=0, notional="0", fee=None, *, event="e1", client=None, **changes
):
    args = dict(
        event_id=event,
        account_id=ACCOUNT,
        client_order_id=client or "af-fake-test-00000001",
        broker_order_id=BROKER,
        symbol="SPY",
        side=Side.BUY,
        quantity=2,
        limit_price=D("100"),
        status=status,
        filled_quantity=qty,
        filled_notional=D(notional) if notional is not None else None,
        fees=D(fee) if fee is not None else None,
        occurred_at=NOW,
    )
    return FakeObservation(**(args | changes))


def test_offline_acceptance_reservation_and_idempotency():
    h = Harness()
    assert h.adapter.kill_switch
    p, permit = h.ready()
    assert h.adapter.reservation(p).cash == D("200")
    assert h.adapter.reservation(p).fees == D("1")
    result = h.adapter.dispatch(p, permit)
    assert result.outcome is DispatchOutcome.ACCEPTED
    assert result.transmission is Transmission.BROKER_CONFIRMED
    assert result.lifecycle is Lifecycle.OPEN
    assert not result.trading_authorized
    assert h.adapter.prepare(intent(), "key") is p
    for _ in range(3):
        assert h.adapter.dispatch(p, permit) is result
    assert len(h.transport.requests) == 1
    assert result.reservation.cash == D("200")
    with pytest.raises(FakeError):
        h.adapter.prepare(intent(3), "key")
    with pytest.raises(FrozenInstanceError):
        result.code = FakeCode.INVALID


@pytest.mark.parametrize(
    "change", ["expiry", "revoke", "kill", "policy", "session", "owner", "clock"]
)
def test_pause_before_handoff_revalidates_every_authority(change):
    pause = FakePause()
    h = Harness(FakeExecutionTransport(before_handoff=pause))
    p, permit = h.ready()
    with ThreadPoolExecutor() as pool:
        work = pool.submit(h.adapter.dispatch, p, permit)
        assert pause.entered.wait(2)
        if change == "expiry":
            h.clock.at += timedelta(seconds=21)
        elif change == "revoke":
            h.adapter.revoke(permit)
        elif change == "kill":
            h.adapter.set_kill_switch(True)
        elif change == "policy":
            h.adapter.change_context(policy_version="v2", session=h.session)
        elif change == "session":
            h.adapter.change_context(
                policy_version="v1", session=replace(h.session, session_id="new")
            )
        elif change == "owner":
            h.authority.revoke(ACCOUNT)
        else:
            h.clock.at -= timedelta(seconds=1)
        pause.resume.set()
        result = work.result(timeout=2)
    assert result.outcome is DispatchOutcome.DENIED
    assert result.transmission is Transmission.NOT_SENT
    assert not h.transport.requests
    assert h.adapter.dispatch(p, permit) is result


def test_handoff_wins_stop_cannot_recall_and_stop_waiters_take_priority():
    pause = FakePause()
    h = Harness(FakeExecutionTransport(during_emission=pause))
    p, permit = h.ready()
    q = h.adapter.prepare(intent(symbol="QQQ"), "other")
    # Preparing another order invalidates earlier reservation-revision approval.
    permit = h.approve(p, consent_id="fresh")
    other = h.approve(q)
    with ThreadPoolExecutor() as pool:
        sent = pool.submit(h.adapter.dispatch, p, permit)
        assert pause.entered.wait(2)
        entered = Event()

        def stop():
            entered.set()
            h.adapter.set_kill_switch(True)

        stopped = pool.submit(stop)
        assert entered.wait(2)
        # Wait for the actual stop priority latch, without arbitrary sleeps.
        assert h.adapter._stops.wait(2)
        another = pool.submit(h.adapter.dispatch, q, other)
        pause.resume.set()
        assert sent.result(timeout=2).outcome is DispatchOutcome.ACCEPTED
        stopped.result(timeout=2)
        assert another.result(timeout=2).transmission is Transmission.NOT_SENT
    assert h.adapter.kill_switch
    assert len(h.transport.requests) == 1


def test_simultaneous_duplicate_dispatch_never_emits_twice():
    h = Harness()
    p, permit = h.ready()
    barrier = Barrier(8)

    def run():
        barrier.wait(timeout=2)
        try:
            return h.adapter.dispatch(p, permit)
        except FakeError as error:
            assert error.code is FakeCode.CONFLICT

    with ThreadPoolExecutor(max_workers=8) as pool:
        results = tuple(pool.map(lambda _: run(), range(8)))
    assert any(r is not None for r in results)
    assert len(h.transport.requests) == 1


@pytest.mark.parametrize(
    "field,value",
    [
        ("account_id", OTHER),
        ("order_id", "wrong"),
        ("intent_digest", "0" * 64),
        ("policy_version", "v2"),
        ("session_id", "other"),
        ("expires_at", NOW),
    ],
)
def test_operator_approval_is_explicit_and_bound(field, value):
    h = Harness()
    h.adapter.set_kill_switch(False)
    p = h.adapter.prepare(intent(), "key")
    with pytest.raises(FakeError):
        h.approve(p, **{field: value})
    assert not h.transport.requests


def test_forged_handles_orders_cross_order_reuse_and_reused_consents_fail():
    h = Harness()
    p, token = h.ready()
    q = h.adapter.prepare(intent(symbol="QQQ"), "q")
    for order, permit in ((replace(p), token), (q, token), (p, FakePermit())):
        with pytest.raises(FakeError):
            h.adapter.dispatch(order, permit)
    with pytest.raises(FakeError):
        h.approve(q, consent_id="consent-key")
    assert h.adapter.dispatch(p, token).outcome is DispatchOutcome.DENIED
    assert not h.transport.requests


@pytest.mark.parametrize(
    "mode", ["copied_database", "restored_backup", "multi_host", "live", "paper"]
)
def test_unsupported_ownership_modes_fence_existing_owner(mode):
    h = Harness()
    p, token = h.ready()
    with pytest.raises(FakeError):
        h.authority.claim(ACCOUNT, "copy", "other", 2, NOW + timedelta(hours=1), mode=mode)
    assert h.adapter.dispatch(p, token).transmission is Transmission.NOT_SENT
    assert not h.transport.requests


def test_conflicting_owners_same_authority_and_forged_stale_epoch():
    h = Harness()
    stale = replace(h.owner, epoch=0)
    with pytest.raises(FakeError), h.authority._guard(stale, NOW):
        pass
    p, token = h.ready()
    with pytest.raises(FakeError):
        h.authority.claim(ACCOUNT, "copy", "second", 1, NOW + timedelta(hours=1))
    assert h.adapter.dispatch(p, token).transmission is Transmission.NOT_SENT


@pytest.mark.parametrize("which", ["order", "position", "gross", "cash", "symbol", "sell"])
def test_existing_risk_rules_and_pending_reservations_are_reused(which):
    if which == "order":
        h = Harness(max_order_notional=D("199"))
        request = intent()
    elif which == "position":
        h = Harness(max_position_exposure=D("699"))
        request = intent()
    elif which == "gross":
        h = Harness(max_gross_exposure=D("699"))
        request = intent()
    elif which == "cash":
        h = Harness()
        request = intent(10, fee="1001")
    elif which == "symbol":
        h = Harness(allowed_symbols=("QQQ",))
        request = intent()
    else:
        h = Harness()
        request = intent(6, side=Side.SELL)
    h.adapter.set_kill_switch(False)
    with pytest.raises(FakeError):
        h.adapter.prepare(request, "key")
    assert not h.transport.requests


def test_concurrent_distinct_orders_compete_for_pending_capacity():
    h = Harness(max_gross_exposure=D("800"))
    h.adapter.set_kill_switch(False)
    barrier = Barrier(2)

    def prepare(key):
        barrier.wait(timeout=2)
        try:
            return h.adapter.prepare(intent(), key)
        except FakeError:
            return None

    with ThreadPoolExecutor() as pool:
        results = tuple(pool.map(prepare, ("one", "two")))
    assert sum(r is not None for r in results) == 1
    assert not h.transport.requests


@pytest.mark.parametrize("failure", list(FakeFailure))
def test_transport_failures_never_release_or_retry(failure):
    h = Harness(FakeExecutionTransport((FakeStep(failure),)))
    p, token = h.ready()
    result = h.adapter.dispatch(p, token)
    assert result.transmission is (
        Transmission.BROKER_CONFIRMED
        if failure is FakeFailure.REJECT
        else Transmission.POTENTIALLY_SENT
    )
    assert result.reservation.cash == D("200") and result.reservation.fees == D("1")
    for _ in range(3):
        assert h.adapter.dispatch(p, token) is result
    assert len(h.transport.requests) == 1
    if failure is FakeFailure.ACCEPT_THEN_TIMEOUT:
        recovered = h.adapter.refresh(p)
        assert recovered.lifecycle is Lifecycle.OPEN
        assert h.adapter.kill_switch
        assert len(h.transport.requests) == 1
    elif failure is not FakeFailure.REJECT:
        assert h.adapter.refresh(p).outcome is DispatchOutcome.UNCERTAIN


@pytest.mark.parametrize(
    "status,qty,total,lifecycle",
    [
        ("new", 0, "0", Lifecycle.OPEN),
        ("accepted", 0, "0", Lifecycle.OPEN),
        ("partially_filled", 1, "99", Lifecycle.PARTIAL),
        ("filled", 2, "198", Lifecycle.FILLED),
        ("pending_cancel", 1, "99", Lifecycle.CANCEL_PENDING),
        ("canceled", 1, "99", Lifecycle.CANCELED),
        ("expired", 1, "99", Lifecycle.EXPIRED),
        ("rejected", 0, "0", Lifecycle.REJECTED),
        ("pending_replace", 0, "0", Lifecycle.REPLACEMENT),
        ("replaced", 0, "0", Lifecycle.REPLACEMENT),
        ("vendor_new_status", 0, "0", Lifecycle.UNKNOWN),
    ],
)
def test_all_lifecycle_projections_retain_conservative_reservations(status, qty, total, lifecycle):
    response = observation(status, qty, total)
    h = Harness(FakeExecutionTransport((FakeStep(response),)))
    p, t = h.ready()
    result = h.adapter.dispatch(p, t)
    assert result.lifecycle is lifecycle
    assert result.reservation.cash == D("200") and result.reservation.fees == D("1")
    if lifecycle in (Lifecycle.UNKNOWN, Lifecycle.REPLACEMENT):
        assert result.outcome is DispatchOutcome.UNCERTAIN
        with pytest.raises(FakeError):
            h.adapter.set_kill_switch(False)


def test_partial_cancel_progressions_duplicates_and_late_fill():
    first = observation("partially_filled", 1, "99", fee="0.10")
    cancel = replace(first, event_id="e2", status="pending_cancel")
    update = replace(first, event_id="e3")
    another = replace(first, event_id="e4")
    terminal = replace(first, event_id="e5", status="canceled")
    late = replace(
        first, event_id="e6", status="filled", filled_quantity=2, filled_notional=D("198")
    )
    h = Harness(
        FakeExecutionTransport(
            (FakeStep(first),),
            tuple(FakeStep(o) for o in (first, cancel, update, another, terminal, late)),
        )
    )
    p, t = h.ready()
    original = h.adapter.dispatch(p, t)
    assert h.adapter.refresh(p) is original
    for _ in range(3):
        assert h.adapter.refresh(p).lifecycle is Lifecycle.CANCEL_PENDING
    assert h.adapter.refresh(p).lifecycle is Lifecycle.CANCELED
    assert h.adapter.refresh(p).outcome is DispatchOutcome.MALFORMED
    assert h.adapter.reservation(p).cash == D("200")
    assert len(h.transport.requests) == 1


@pytest.mark.parametrize(
    "changes",
    [
        {"account_id": OTHER},
        {"client_order_id": "wrong"},
        {"symbol": "QQQ"},
        {"side": Side.SELL},
        {"quantity": 3},
        {"limit_price": D("99")},
        {"occurred_at": NOW - timedelta(seconds=1)},
        {"occurred_at": NOW + timedelta(seconds=1)},
        {"status": "filled"},
        {"status": "partially_filled"},
        {"fees": D("2")},
    ],
)
def test_conflicting_or_inconsistent_responses_are_malformed(changes):
    response = replace(observation(), **changes)
    h = Harness(FakeExecutionTransport((FakeStep(response),)))
    p, t = h.ready()
    result = h.adapter.dispatch(p, t)
    assert result.outcome is DispatchOutcome.MALFORMED
    assert result.reservation.cash == D("200")
    assert h.adapter.kill_switch


@pytest.mark.parametrize(
    "payload", [None, {}, [], b'{"secret":"dummy-credential"}', "dummy-credential", 123]
)
def test_malformed_response_diagnostics_do_not_echo_payload(payload, capsys):
    # None is acceptance in the send script; use an invalid typed object for this case.
    step = FakeStep(object() if payload is None else payload)
    h = Harness(FakeExecutionTransport((step,)))
    p, t = h.ready()
    result = h.adapter.dispatch(p, t)
    assert result.outcome is DispatchOutcome.MALFORMED
    output = h.adapter.audit_json() + repr(result) + repr(h.transport.requests)
    assert "dummy-credential" not in output and ACCOUNT not in output
    assert capsys.readouterr().out == ""


@pytest.mark.parametrize("number", ["NaN", "Infinity", "-1", "0", "0.0000001", "1e100000"])
def test_invalid_price_values_never_enter_adapter(number):
    with pytest.raises(ValueError):
        intent(limit=number)


@pytest.mark.parametrize("qty", [0, -1, True, 1.5, 10**10])
def test_invalid_quantities(qty):
    with pytest.raises(ValueError):
        intent(qty)


def test_decimal_context_and_exact_reservations():
    h = Harness()
    p, t = h.ready(intent(limit="99.123456", fee="0.01"))
    with localcontext() as c:
        c.prec = 2
        c.traps[Inexact] = True
        result = h.adapter.dispatch(p, t)
    assert result.reservation.cash == D("198.246912")
    assert result.reservation.fees == D("0.01")


def test_duplicate_broker_ids_and_changed_event_payload_fail_closed():
    h = Harness(
        FakeExecutionTransport(
            (
                FakeStep(observation()),
                FakeStep(observation(client="af-fake-test-00000002", event="e2")),
            )
        )
    )
    p, t = h.ready()
    assert h.adapter.dispatch(p, t).outcome is DispatchOutcome.ACCEPTED
    q = h.adapter.prepare(intent(), "q")
    other = h.approve(q)
    assert h.adapter.dispatch(q, other).outcome is DispatchOutcome.MALFORMED
    assert h.adapter.reservation(q).cash == D("200")


def test_no_http_configuration_or_network_transport_substitution():
    for kwargs in (
        {"url": "https://paper-api.alpaca.markets"},
        {"credentials": "dummy"},
        {"host": "api.alpaca.markets"},
    ):
        with pytest.raises(TypeError):
            FakeExecutionTransport(**kwargs)
    h = Harness()

    class HostileTransport(FakeExecutionTransport):
        def _send(self, *args):
            pytest.fail("substitute transport reached")

    with pytest.raises(FakeError):
        FakeExecutionAdapter(
            authority=h.authority,
            owner=h.owner,
            account=h.account,
            limits=h.limits,
            namespace="bad",
            policy_version="v1",
            session=h.session,
            clock=h.clock,
            transport=HostileTransport(),
        )
    for name in ("fake_models.py", "fake_transport.py", "fake_execution.py"):
        source = Path("src/alphaforge/paper", name).read_text()
        tree = ast.parse(source)
        imports = [n.module for n in ast.walk(tree) if isinstance(n, ast.ImportFrom)]
        imports += [a.name for n in ast.walk(tree) if isinstance(n, ast.Import) for a in n.names]
        assert not any(
            i and i.startswith(("socket", "http", "urllib", "requests", "sqlite3")) for i in imports
        )
    assert json.loads(h.adapter.audit_json())["trading_authorized"] is False


def test_reconciliation_report_is_not_operator_authority():
    from alphaforge.paper.reconciliation_models import ReconciliationReport, Scope

    h = Harness()
    h.adapter.set_kill_switch(False)
    p = h.adapter.prepare(intent(), "key")
    report = ReconciliationReport(NOW, Scope.IDENTITY, ())
    with pytest.raises(FakeError):
        h.adapter.authorize(p, report)
    assert not h.transport.requests


def test_default_session_is_killed_and_absent_authorization_never_sends():
    h = Harness()
    with pytest.raises(FakeError):
        h.adapter.prepare(intent(), "key")
    h.adapter.set_kill_switch(False)
    p = h.adapter.prepare(intent(), "key")
    for authority in (None, True, {}, "MATCHED", FakePermit()):
        with pytest.raises(FakeError):
            h.adapter.dispatch(p, authority)
    assert not h.transport.requests


def test_simultaneous_duplicate_preparations_reserve_once():
    h = Harness()
    h.adapter.set_kill_switch(False)
    barrier = Barrier(8)

    def prepare(_):
        barrier.wait(timeout=2)
        return h.adapter.prepare(intent(), "same")

    with ThreadPoolExecutor(max_workers=8) as pool:
        results = tuple(pool.map(prepare, range(8)))
    assert all(p is results[0] for p in results)
    assert len(h.adapter._risk.orders) == 1
    assert h.adapter.reservation(results[0]).cash == D("200")


@pytest.mark.parametrize("reason", ["snapshot", "owner", "session"])
def test_freshness_and_expiry_fail_closed_at_dispatch(reason):
    h = Harness()
    p, _ = h.ready()
    token = h.approve(p, consent_id="long", expires_at=h.session.cutoff_at)
    h.clock.at = {
        "snapshot": NOW + timedelta(seconds=31),
        "owner": NOW + timedelta(hours=2),
        "session": h.session.cutoff_at,
    }[reason]
    assert h.adapter.dispatch(p, token).transmission is Transmission.NOT_SENT
    assert not h.transport.requests


def test_owner_expiration_while_snapshot_and_approval_are_fresh():
    h = Harness()
    p, token = h.ready()
    # Independent authority expiry, not a caller-supplied safe label.
    object.__setattr__(h.owner, "expires_at", NOW + timedelta(seconds=1))
    h.clock.at += timedelta(seconds=2)
    assert h.adapter.dispatch(p, token).code is FakeCode.OWNERSHIP
    assert not h.transport.requests


def test_restart_reattachment_and_transport_reuse_are_rejected():
    h = Harness()
    p, token = h.ready()
    with pytest.raises(FakeError):
        FakeExecutionAdapter(
            authority=h.authority,
            owner=h.owner,
            account=h.account,
            limits=h.limits,
            namespace="restart",
            policy_version="v1",
            session=h.session,
            clock=h.clock,
            transport=FakeExecutionTransport(),
        )
    assert h.adapter.dispatch(p, token).transmission is Transmission.NOT_SENT
    with pytest.raises(FakeError):
        Harness(h.transport)  # Already attached concrete fake transport.


def test_exception_after_fake_acceptance_cannot_take_not_sent_release_path(monkeypatch):
    h = Harness()
    p, token = h.ready()
    original = FakeExecutionTransport._send

    def accepted_then_failed(transport, request):
        original(transport, request)
        raise FakeError(FakeCode.INVALID)

    monkeypatch.setattr(FakeExecutionTransport, "_send", accepted_then_failed)
    result = h.adapter.dispatch(p, token)
    assert result.transmission is Transmission.POTENTIALLY_SENT
    assert result.reservation.cash == D("200")
    assert len(h.transport.requests) == 1
    assert h.adapter.refresh(p).lifecycle is Lifecycle.OPEN
    assert h.adapter.kill_switch


@pytest.mark.parametrize(
    "field,value",
    [
        ("filled_quantity", 0),
        ("filled_notional", D("98")),
        ("fees", D("0.05")),
        ("filled_notional", None),
        ("occurred_at", NOW - timedelta(microseconds=1)),
        ("broker_order_id", OTHER),
    ],
)
def test_historical_observation_regression_never_releases(field, value):
    first = observation("partially_filled", 1, "99", "0.10")
    later = replace(first, event_id="later")
    # Deliberately mutate after construction to exercise boundary revalidation.
    object.__setattr__(later, field, value)
    h = Harness(FakeExecutionTransport((FakeStep(first),), (FakeStep(later),)))
    p, token = h.ready()
    h.adapter.dispatch(p, token)
    assert h.adapter.refresh(p).outcome is DispatchOutcome.MALFORMED
    assert h.adapter.reservation(p).cash == D("200")


@pytest.mark.parametrize("total,valid", [("100", False), ("200", True), ("201", False)])
def test_incremental_fill_cost_must_be_positive_and_respect_limit(total, valid):
    first = observation("partially_filled", 1, "100", "0.10")
    second = replace(
        first,
        event_id="second",
        status="filled",
        filled_quantity=2,
        filled_notional=D(total),
        fees=D("0.20"),
    )
    h = Harness(FakeExecutionTransport((FakeStep(first),), (FakeStep(second),)))
    p, token = h.ready()
    h.adapter.dispatch(p, token)
    result = h.adapter.refresh(p)
    assert (result.outcome is DispatchOutcome.MALFORMED) is (not valid)
    assert result.reservation.cash == D("200")


def test_changed_payload_under_existing_event_id_is_not_a_duplicate():
    first = observation()
    changed = replace(first, status="pending_cancel")
    h = Harness(FakeExecutionTransport((FakeStep(first),), (FakeStep(changed),)))
    p, token = h.ready()
    h.adapter.dispatch(p, token)
    assert h.adapter.refresh(p).outcome is DispatchOutcome.MALFORMED


@pytest.mark.parametrize("status", ["canceled", "expired", "filled"])
def test_late_fill_after_terminal_is_quarantined_with_full_reservation(status):
    first = observation(
        status, 2 if status == "filled" else 1, "198" if status == "filled" else "99", "0.10"
    )
    late = replace(
        first,
        event_id="late",
        status="partially_filled",
        filled_quantity=1,
        filled_notional=D("99"),
    )
    h = Harness(FakeExecutionTransport((FakeStep(first),), (FakeStep(late),)))
    p, token = h.ready()
    h.adapter.dispatch(p, token)
    assert h.adapter.refresh(p).outcome is DispatchOutcome.MALFORMED
    assert h.adapter.reservation(p).cash == D("200")


def test_sell_reservations_and_missing_financial_evidence_are_not_fabricated():
    response = observation("partially_filled", 1, None, None, side=Side.SELL)
    h = Harness(FakeExecutionTransport((FakeStep(response),)))
    p, token = h.ready(intent(side=Side.SELL))
    result = h.adapter.dispatch(p, token)
    assert result.lifecycle is Lifecycle.PARTIAL
    assert result.reservation.cash == 0 and result.reservation.shares == 2
    assert result.reservation.fees == D("1")
    with pytest.raises(FakeError):
        h.adapter.set_kill_switch(False)
    assert h.adapter._entries["key"].observation.fees is None


@pytest.mark.parametrize(
    "field,value",
    [
        ("filled_notional", D("NaN")),
        ("fees", D("Infinity")),
        ("fees", D("-0.01")),
        ("filled_quantity", True),
        ("extended_hours", True),
        ("order_type", "market"),
        ("time_in_force", "gtc"),
        ("status", "\ud800"),
    ],
)
def test_mutated_invalid_response_fields_are_revalidated(field, value):
    response = observation()
    object.__setattr__(response, field, value)
    h = Harness(FakeExecutionTransport((FakeStep(response),)))
    p, token = h.ready()
    assert h.adapter.dispatch(p, token).outcome is DispatchOutcome.MALFORMED


def test_cancel_rejection_does_not_release_and_unknown_state_never_rearms():
    first = observation("pending_cancel")
    refused = replace(first, event_id="refused", status="new", cancel_rejected=True)
    h = Harness(FakeExecutionTransport((FakeStep(first),), (FakeStep(refused),)))
    p, token = h.ready()
    h.adapter.dispatch(p, token)
    assert h.adapter.refresh(p).lifecycle is Lifecycle.OPEN
    assert h.adapter.reservation(p).cash == D("200")
    assert h.adapter.kill_switch
    h = Harness(
        FakeExecutionTransport(
            (FakeStep(observation("unknown")),), (FakeStep(observation(event="good")),)
        )
    )
    p, token = h.ready()
    h.adapter.dispatch(p, token)
    h.adapter.refresh(p)
    with pytest.raises(FakeError):
        h.adapter.set_kill_switch(False)


def test_final_clock_is_read_after_waiting_for_authority_lock():
    h = Harness()
    p, token = h.ready()
    sampled = Event()

    def observed_clock():
        at = h.clock.at
        sampled.set()
        return at

    h.adapter._clock = observed_clock
    with ThreadPoolExecutor() as pool:
        with h.authority._lock:
            work = pool.submit(h.adapter.dispatch, p, token)
            assert sampled.wait(2)
            h.clock.at += timedelta(seconds=21)
        result = work.result(timeout=2)
    assert result.transmission is Transmission.NOT_SENT
    assert not h.transport.requests


def test_queued_stop_cannot_be_erased_by_concurrent_rearming(monkeypatch):
    h = Harness()
    reached, resume, stop_queued = Event(), Event(), Event()
    original = h.adapter._risk.set_kill_switch
    original_latch = h.adapter._stops.set

    def paused_rearm(enabled):
        original(enabled)
        if not enabled:
            reached.set()
            assert resume.wait(2)

    def latch():
        original_latch()
        stop_queued.set()

    monkeypatch.setattr(h.adapter._risk, "set_kill_switch", paused_rearm)
    monkeypatch.setattr(h.adapter._stops, "set", latch)
    with ThreadPoolExecutor() as pool:
        rearm = pool.submit(h.adapter.set_kill_switch, False)
        assert reached.wait(2)
        stop = pool.submit(h.adapter.set_kill_switch, True)
        assert stop_queued.wait(2)
        resume.set()
        with pytest.raises(FakeError):
            rearm.result(timeout=2)
        stop.result(timeout=2)
    assert h.adapter.kill_switch and not h.adapter.stop_pending
    assert not h.transport.requests


def test_partial_fill_can_complete_while_cancellation_is_pending():
    first = observation("partially_filled", 1, "99", "0.10")
    pending = replace(first, event_id="cancel", status="pending_cancel")
    filled = replace(
        first,
        event_id="filled",
        status="filled",
        filled_quantity=2,
        filled_notional=D("198"),
        fees=D("0.20"),
    )
    h = Harness(FakeExecutionTransport((FakeStep(first),), (FakeStep(pending), FakeStep(filled))))
    p, token = h.ready()
    h.adapter.dispatch(p, token)
    assert h.adapter.refresh(p).lifecycle is Lifecycle.CANCEL_PENDING
    result = h.adapter.refresh(p)
    assert result.lifecycle is Lifecycle.FILLED
    assert result.reservation.cash == D("200") and result.reservation.fees == D("1")
    assert h.adapter.kill_switch


def test_safe_not_sent_abort_releases_only_its_own_shadow_reservation():
    h = Harness()
    p, token = h.ready()
    h.adapter.revoke(token)
    result = h.adapter.dispatch(p, token)
    assert result.transmission is Transmission.NOT_SENT
    assert result.reservation.cash == 0 and result.reservation.fees == 0
    assert h.adapter.prepare(intent(), "key") is p
    assert h.adapter.dispatch(p, token) is result
    assert not h.transport.requests


def observe_transport_wait(monkeypatch, transport):
    """Expose an actual lock attempt without pausing inside business validation."""
    original = transport._lock
    main_thread = get_ident()
    waiting = Event()

    class ObservedLock:
        def __enter__(self):
            if get_ident() != main_thread:
                waiting.set()
            return original.__enter__()

        def __exit__(self, *args):
            return original.__exit__(*args)

    monkeypatch.setattr(transport, "_lock", ObservedLock())
    return waiting


def test_transport_lock_wait_cannot_outlive_authorization(monkeypatch):
    h = Harness()
    p, token = h.ready()
    waiting = observe_transport_wait(monkeypatch, h.transport)
    with ThreadPoolExecutor() as pool:
        with h.transport._lock:
            work = pool.submit(h.adapter.dispatch, p, token)
            assert waiting.wait(2)
            h.clock.at = NOW + timedelta(seconds=21)
        result = work.result(timeout=2)
    assert result.transmission is Transmission.NOT_SENT
    assert result.outcome is DispatchOutcome.DENIED
    assert result.reservation.cash == 0 and result.reservation.fees == 0
    assert not h.transport.requests
    assert h.adapter.dispatch(p, token) is result
    assert json.loads(h.adapter.audit_json())["events"][-1]["code"] == FakeCode.AUTHORIZATION


@pytest.mark.parametrize("status,qty,total", [("accepted", 0, "0"), ("filled", 2, "198")])
def test_initial_broker_event_cannot_precede_actual_handoff(status, qty, total):
    response = observation(status, qty, total, occurred_at=NOW + timedelta(seconds=1))
    h = Harness(FakeExecutionTransport((FakeStep(response),)))
    p, token = h.ready()
    h.clock.at = NOW + timedelta(seconds=5)
    result = h.adapter.dispatch(p, token)
    assert h.transport.requests[0].at == h.clock.at
    assert result.outcome is DispatchOutcome.MALFORMED
    assert result.transmission is Transmission.POTENTIALLY_SENT
    assert result.reservation.cash == D("200") and result.reservation.fees == D("1")
    assert h.adapter.kill_switch
    assert h.adapter.dispatch(p, token) is result
    assert len(h.transport.requests) == 1
    with pytest.raises(FakeError):
        h.adapter.set_kill_switch(False)


@pytest.mark.parametrize("change", ["kill", "revoke", "owner", "policy", "session"])
def test_control_changes_complete_while_dispatch_waits_for_transport(monkeypatch, change):
    h = Harness()
    p, token = h.ready()
    waiting = observe_transport_wait(monkeypatch, h.transport)
    actions = {
        "kill": lambda: h.adapter.set_kill_switch(True),
        "revoke": lambda: h.adapter.revoke(token),
        "owner": lambda: h.authority.revoke(ACCOUNT),
        "policy": lambda: h.adapter.change_context(policy_version="v2", session=h.session),
        "session": lambda: h.adapter.change_context(
            policy_version="v1", session=replace(h.session, session_id="changed")
        ),
    }
    with ThreadPoolExecutor() as pool:
        with h.transport._lock:
            work = pool.submit(h.adapter.dispatch, p, token)
            assert waiting.wait(2)
            # Completion before releasing transport proves there is no gate inversion.
            pool.submit(actions[change]).result(timeout=2)
        result = work.result(timeout=2)
    assert result.transmission is Transmission.NOT_SENT
    assert result.reservation.cash == 0 and not h.transport.requests
    assert h.adapter.dispatch(p, token) is result


@pytest.mark.parametrize("changed", ["owner_expiry", "snapshot", "session_cutoff"])
def test_transport_wait_rechecks_all_time_bounds(monkeypatch, changed):
    lifetime = timedelta(seconds=10) if changed == "owner_expiry" else timedelta(hours=1)
    h = Harness(owner_lifetime=lifetime)
    p, token = h.ready()
    if changed == "session_cutoff":
        h.adapter.change_context(
            policy_version="v1", session=replace(h.session, cutoff_at=NOW + timedelta(seconds=10))
        )
        token = h.approve(p, consent_id="short", expires_at=NOW + timedelta(seconds=9))
    waiting = observe_transport_wait(monkeypatch, h.transport)
    with ThreadPoolExecutor() as pool:
        with h.transport._lock:
            work = pool.submit(h.adapter.dispatch, p, token)
            assert waiting.wait(2)
            h.clock.at += timedelta(seconds=31 if changed == "snapshot" else 11)
        result = work.result(timeout=2)
    assert result.transmission is Transmission.NOT_SENT and not h.transport.requests


def test_query_lock_wait_does_not_block_stop_or_invert_dispatch_locks(monkeypatch):
    h = Harness()
    p, token = h.ready()
    h.adapter.dispatch(p, token)
    waiting = observe_transport_wait(monkeypatch, h.transport)
    with ThreadPoolExecutor() as pool:
        with h.transport._lock:
            query = pool.submit(h.adapter.refresh, p)
            assert waiting.wait(2)
            pool.submit(h.adapter.set_kill_switch, True).result(timeout=2)
        assert query.result(timeout=2).lifecycle is Lifecycle.OPEN
    assert h.adapter.kill_switch and len(h.transport.requests) == 1
    assert h.adapter.reservation(p).cash == D("200")


def test_two_dispatches_waiting_for_transport_still_emit_once_each(monkeypatch):
    h = Harness()
    h.adapter.set_kill_switch(False)
    p = h.adapter.prepare(intent(), "p")
    q = h.adapter.prepare(intent(symbol="QQQ"), "q")
    a, b = h.approve(p), h.approve(q)
    waiting = observe_transport_wait(monkeypatch, h.transport)
    with ThreadPoolExecutor() as pool:
        with h.transport._lock:
            first = pool.submit(h.adapter.dispatch, p, a)
            assert waiting.wait(2)
            second = pool.submit(h.adapter.dispatch, q, b)
        assert first.result(timeout=2).outcome is DispatchOutcome.ACCEPTED
        assert second.result(timeout=2).outcome is DispatchOutcome.ACCEPTED
    assert len({r.order.client_order_id for r in h.transport.requests}) == 2
    assert h.adapter.dispatch(p, a).outcome is DispatchOutcome.ACCEPTED
    assert len(h.transport.requests) == 2


def test_revocation_after_handoff_does_not_claim_rollback():
    pause = FakePause()
    h = Harness(FakeExecutionTransport(during_emission=pause))
    p, token = h.ready()
    with ThreadPoolExecutor() as pool:
        work = pool.submit(h.adapter.dispatch, p, token)
        assert pause.entered.wait(2)
        revoked = pool.submit(h.adapter.revoke, token)
        # Expiry after admission does not prove the already handed-off attempt was unsent.
        h.clock.at += timedelta(seconds=21)
        pause.resume.set()
        result = work.result(timeout=2)
        revoked.result(timeout=2)
    assert result.transmission is Transmission.BROKER_CONFIRMED
    assert result.reservation.cash == D("200")
    assert h.adapter.dispatch(p, token) is result and len(h.transport.requests) == 1


@pytest.mark.parametrize("status,qty,total", [("accepted", 0, "0"), ("filled", 2, "198")])
@pytest.mark.parametrize("offset", [timedelta(0), timedelta(microseconds=1), timedelta(seconds=1)])
def test_same_boundary_and_later_shared_clock_events(status, qty, total, offset):
    handoff = NOW + timedelta(seconds=5)
    response = observation(status, qty, total, occurred_at=handoff + offset)
    pause = FakePause()
    h = Harness(FakeExecutionTransport((FakeStep(response),), during_emission=pause))
    p, token = h.ready()
    h.clock.at = handoff
    with ThreadPoolExecutor() as pool:
        work = pool.submit(h.adapter.dispatch, p, token)
        assert pause.entered.wait(2)
        h.clock.at += offset
        pause.resume.set()
        result = work.result(timeout=2)
    assert result.transmission is Transmission.BROKER_CONFIRMED
    assert h.transport.requests[0].at == handoff
    assert result.reservation.cash == D("200")


@pytest.mark.parametrize("domain", [FakeClockDomain.SHARED, FakeClockDomain.UNVERIFIED])
def test_timestamp_precision_is_not_silently_rounded_or_assumed(domain):
    # This second-resolution observation cannot locate the event after a .000001 handoff.
    response = observation(occurred_at=NOW + timedelta(seconds=5), clock_domain=domain)
    h = Harness(FakeExecutionTransport((FakeStep(response),)))
    p, token = h.ready()
    h.clock.at = NOW + timedelta(seconds=5, microseconds=1)
    result = h.adapter.dispatch(p, token)
    expected = (
        DispatchOutcome.MALFORMED if domain is FakeClockDomain.SHARED else DispatchOutcome.UNCERTAIN
    )
    assert result.outcome is expected
    assert result.transmission is Transmission.POTENTIALLY_SENT
    assert result.reservation.cash == D("200") and result.reservation.fees == D("1")
    assert h.adapter.kill_switch
    assert h.adapter.dispatch(p, token) is result and len(h.transport.requests) == 1
    with pytest.raises(FakeError):
        h.adapter.set_kill_switch(False)


@pytest.mark.parametrize("earlier", [True, False])
def test_refresh_cannot_confirm_pre_handoff_or_unverified_chronology(earlier):
    domain = FakeClockDomain.SHARED if earlier else FakeClockDomain.UNVERIFIED
    response = observation(
        occurred_at=NOW + timedelta(seconds=1 if earlier else 6), clock_domain=domain
    )
    h = Harness(FakeExecutionTransport((FakeStep(FakeFailure.TIMEOUT),), (FakeStep(response),)))
    p, token = h.ready()
    h.clock.at = NOW + timedelta(seconds=5)
    assert h.adapter.dispatch(p, token).outcome is DispatchOutcome.UNCERTAIN
    h.clock.at += timedelta(seconds=1)
    result = h.adapter.refresh(p)
    assert result.outcome is (DispatchOutcome.MALFORMED if earlier else DispatchOutcome.UNCERTAIN)
    assert result.reservation.cash == D("200") and len(h.transport.requests) == 1
    assert h.adapter.kill_switch


def test_later_valid_lifecycle_event_uses_original_handoff_without_resubmit():
    initial = observation(occurred_at=NOW + timedelta(seconds=5))
    response = observation(
        "partially_filled", 1, "99", event="later", occurred_at=NOW + timedelta(seconds=6)
    )
    h = Harness(FakeExecutionTransport((FakeStep(initial),), (FakeStep(response),)))
    p, token = h.ready()
    h.clock.at += timedelta(seconds=5)
    h.adapter.dispatch(p, token)
    h.clock.at += timedelta(seconds=1)
    result = h.adapter.refresh(p)
    assert result.lifecycle is Lifecycle.PARTIAL
    assert result.transmission is Transmission.BROKER_CONFIRMED
    assert result.reservation.cash == D("200") and len(h.transport.requests) == 1


@pytest.mark.parametrize("domain", ["shared_simulated_utc", None])
def test_untyped_clock_domain_is_not_trusted_after_boundary_revalidation(domain):
    response = observation()
    object.__setattr__(response, "clock_domain", domain)
    h = Harness(FakeExecutionTransport((FakeStep(response),)))
    p, token = h.ready()
    result = h.adapter.dispatch(p, token)
    assert result.outcome is DispatchOutcome.MALFORMED
    assert result.transmission is Transmission.POTENTIALLY_SENT
    assert result.reservation.cash == D("200") and h.adapter.kill_switch


@pytest.mark.parametrize("changes", [{"status": "filled"}, {"fees": D("2")}, {"account_id": OTHER}])
def test_unknown_clock_does_not_excuse_other_response_contradictions(changes):
    response = observation(clock_domain=FakeClockDomain.UNVERIFIED, **changes)
    h = Harness(FakeExecutionTransport((FakeStep(response),)))
    p, token = h.ready()
    result = h.adapter.dispatch(p, token)
    assert result.outcome is DispatchOutcome.MALFORMED
    assert result.reservation.cash == D("200") and h.adapter.kill_switch


def test_uncertain_clock_can_be_resolved_by_query_without_rearming_or_retry():
    ambiguous = observation(
        occurred_at=NOW + timedelta(seconds=4), clock_domain=FakeClockDomain.UNVERIFIED
    )
    verified = replace(
        ambiguous,
        event_id="aligned",
        occurred_at=NOW + timedelta(seconds=6),
        clock_domain=FakeClockDomain.SHARED,
    )
    h = Harness(FakeExecutionTransport((FakeStep(ambiguous),), (FakeStep(verified),)))
    p, token = h.ready()
    h.clock.at += timedelta(seconds=5)
    assert h.adapter.dispatch(p, token).outcome is DispatchOutcome.UNCERTAIN
    h.clock.at += timedelta(seconds=1)
    result = h.adapter.refresh(p)
    assert result.transmission is Transmission.BROKER_CONFIRMED
    assert result.reservation.cash == D("200") and result.reservation.fees == D("1")
    assert h.adapter.kill_switch and len(h.transport.requests) == 1
    assert h.adapter.dispatch(p, token) is result


def test_unverified_filled_evidence_cannot_be_erased_by_zero_fill_query():
    first = observation("filled", 2, "198", "0.10", clock_domain=FakeClockDomain.UNVERIFIED)
    second = observation(event="second", fee="0")
    h = Harness(FakeExecutionTransport((FakeStep(first),), (FakeStep(second),)))
    p, token = h.ready()
    assert h.adapter.dispatch(p, token).outcome is DispatchOutcome.UNCERTAIN
    result = h.adapter.refresh(p)
    assert result.outcome is DispatchOutcome.MALFORMED
    assert result.transmission is Transmission.POTENTIALLY_SENT
    assert result.reservation.cash == D("200") and result.reservation.fees == D("1")
    assert h.adapter.kill_switch and len(h.transport.requests) == 1
    with pytest.raises(FakeError):
        h.adapter.set_kill_switch(False)
    with pytest.raises(FakeError):
        h.adapter.prepare(intent(symbol="QQQ"), "new-order")
    assert h.adapter.dispatch(p, token) is result
    assert len(h.transport.requests) == 1


@pytest.mark.parametrize("status", ["pending_replace", "replaced", "unknown_state"])
def test_unverified_unsupported_state_cannot_be_cleared_by_query(status):
    first = observation(status=status, clock_domain=FakeClockDomain.UNVERIFIED)
    second = observation(event="second")
    h = Harness(FakeExecutionTransport((FakeStep(first),), (FakeStep(second),)))
    p, token = h.ready()
    assert h.adapter.dispatch(p, token).outcome is DispatchOutcome.UNCERTAIN
    result = h.adapter.refresh(p)
    assert result.transmission is Transmission.POTENTIALLY_SENT
    assert result.code is FakeCode.UNSUPPORTED
    assert result.reservation.cash == D("200") and h.adapter.kill_switch
    with pytest.raises(FakeError):
        h.adapter.set_kill_switch(False)
    assert len(h.transport.requests) == 1


def test_duplicate_unverified_evidence_is_retained_once_and_never_relabelled():
    first = observation(clock_domain=FakeClockDomain.UNVERIFIED)
    aligned = replace(first, event_id="aligned", clock_domain=FakeClockDomain.SHARED)
    h = Harness(FakeExecutionTransport((FakeStep(first),), (FakeStep(first), FakeStep(aligned))))
    p, token = h.ready()
    uncertain = h.adapter.dispatch(p, token)
    assert h.adapter.refresh(p) is uncertain
    assert len(h.adapter._entries["key"].evidence) == 1
    result = h.adapter.refresh(p)
    assert result.transmission is Transmission.BROKER_CONFIRMED
    retained = h.adapter._entries["key"].evidence
    assert retained == (first, aligned)
    assert retained[0].clock_domain is FakeClockDomain.UNVERIFIED
    assert h.adapter.kill_switch and result.reservation.cash == D("200")
    # Only an explicit action after resolution can rearm. The old key never resends.
    h.adapter.set_kill_switch(False)
    assert h.adapter.dispatch(p, token) is result and len(h.transport.requests) == 1
    q = h.adapter.prepare(intent(symbol="QQQ"), "next")
    assert h.adapter.dispatch(q, h.approve(q)).outcome is DispatchOutcome.ACCEPTED
    assert len(h.transport.requests) == 2


def test_changing_clock_label_under_same_event_identity_is_not_stronger_evidence():
    first = observation(clock_domain=FakeClockDomain.UNVERIFIED)
    forged = replace(first, clock_domain=FakeClockDomain.SHARED)
    h = Harness(FakeExecutionTransport((FakeStep(first),), (FakeStep(forged),)))
    p, token = h.ready()
    h.adapter.dispatch(p, token)
    assert h.adapter.refresh(p).outcome is DispatchOutcome.MALFORMED
    assert h.adapter._entries["key"].evidence == (first,)
    assert first.clock_domain is FakeClockDomain.UNVERIFIED
    assert h.adapter.reservation(p).cash == D("200")


@pytest.mark.parametrize("status", ["partially_filled", "filled"])
def test_coherent_clock_resolution_keeps_possible_fills_blocking_new_work(status):
    qty, total = (1, "99") if status == "partially_filled" else (2, "198")
    first = observation(status, qty, total, "0.10", clock_domain=FakeClockDomain.UNVERIFIED)
    aligned = replace(first, event_id="aligned", clock_domain=FakeClockDomain.SHARED)
    h = Harness(FakeExecutionTransport((FakeStep(first),), (FakeStep(aligned),)))
    p, token = h.ready()
    assert h.adapter.dispatch(p, token).outcome is DispatchOutcome.UNCERTAIN
    with pytest.raises(FakeError):
        h.adapter.set_kill_switch(False)
    result = h.adapter.refresh(p)
    assert result.transmission is Transmission.BROKER_CONFIRMED
    assert result.reservation.cash == D("200") and result.reservation.fees == D("1")
    with pytest.raises(FakeError):
        h.adapter.set_kill_switch(False)  # A status query is not a new balance baseline.
    with pytest.raises(FakeError):
        h.adapter.prepare(intent(symbol="QQQ"), "blocked")
    assert len(h.transport.requests) == 1


def test_increasing_unverified_fills_can_receive_coherent_shared_confirmation():
    first = observation(
        "partially_filled", 1, "99", "0.10", clock_domain=FakeClockDomain.UNVERIFIED
    )
    second = replace(
        first,
        event_id="second",
        status="filled",
        filled_quantity=2,
        filled_notional=D("198.123456"),
        fees=D("0.25"),
    )
    aligned = replace(second, event_id="aligned", clock_domain=FakeClockDomain.SHARED)
    h = Harness(FakeExecutionTransport((FakeStep(first),), (FakeStep(second), FakeStep(aligned))))
    p, token = h.ready()
    assert h.adapter.dispatch(p, token).outcome is DispatchOutcome.UNCERTAIN
    assert h.adapter.refresh(p).outcome is DispatchOutcome.UNCERTAIN
    result = h.adapter.refresh(p)
    assert (
        result.lifecycle is Lifecycle.FILLED
        and result.transmission is Transmission.BROKER_CONFIRMED
    )
    assert h.adapter._entries["key"].evidence[-1].filled_notional == D("198.123456")
    assert h.adapter._entries["key"].evidence[-1].fees == D("0.25")
    assert result.reservation.cash == D("200") and h.adapter.kill_switch
    assert len(h.transport.requests) == 1


@pytest.mark.parametrize(
    "changes",
    [
        {"broker_order_id": OTHER},
        {"client_order_id": "different-order"},
        {"account_id": OTHER},
        {"filled_notional": D("98")},
        {"fees": D("0.09")},
        {"filled_notional": None},
        {"fees": None},
    ],
)
def test_unverified_identity_money_and_fee_constraints_survive_queries(changes):
    first = observation(
        "partially_filled", 1, "99", "0.10", clock_domain=FakeClockDomain.UNVERIFIED
    )
    later = replace(
        first,
        event_id="later",
        status="filled",
        filled_quantity=2,
        filled_notional=D("198"),
        fees=D("0.20"),
        clock_domain=FakeClockDomain.SHARED,
    )
    later = replace(later, **changes)
    h = Harness(FakeExecutionTransport((FakeStep(first),), (FakeStep(later),)))
    p, token = h.ready()
    h.adapter.dispatch(p, token)
    result = h.adapter.refresh(p)
    assert result.outcome is DispatchOutcome.MALFORMED
    assert h.adapter._entries["key"].evidence == (first,)
    assert h.adapter.reservation(p).cash == D("200") and h.adapter.kill_switch
    with pytest.raises(FakeError):
        h.adapter.set_kill_switch(False)


def test_unverified_terminal_state_cannot_return_to_partial():
    first = observation("canceled", 1, "99", "0.10", clock_domain=FakeClockDomain.UNVERIFIED)
    later = replace(
        first, event_id="later", status="partially_filled", clock_domain=FakeClockDomain.SHARED
    )
    h = Harness(FakeExecutionTransport((FakeStep(first),), (FakeStep(later),)))
    p, token = h.ready()
    h.adapter.dispatch(p, token)
    assert h.adapter.refresh(p).outcome is DispatchOutcome.MALFORMED
    assert h.adapter.reservation(p).cash == D("200")


def test_pending_cancel_needs_explicit_rejection_even_after_clock_resolution():
    first = observation("pending_cancel", clock_domain=FakeClockDomain.UNVERIFIED)
    open_query = replace(
        first, event_id="open", status="accepted", clock_domain=FakeClockDomain.SHARED
    )
    rejected = replace(open_query, event_id="rejected", cancel_rejected=True)
    h = Harness(
        FakeExecutionTransport((FakeStep(first),), (FakeStep(open_query), FakeStep(rejected)))
    )
    p, token = h.ready()
    h.adapter.dispatch(p, token)
    assert h.adapter.refresh(p).lifecycle is Lifecycle.CANCEL_PENDING
    with pytest.raises(FakeError):
        h.adapter.set_kill_switch(False)
    result = h.adapter.refresh(p)
    assert result.lifecycle is Lifecycle.OPEN and h.adapter.kill_switch
    h.adapter.set_kill_switch(False)
    assert result.reservation.cash == D("200") and len(h.transport.requests) == 1


def test_unrelated_clock_does_not_invent_ordering_or_hide_last_shared_anchor():
    first = observation()
    later_shared = replace(first, event_id="shared", occurred_at=NOW + timedelta(seconds=7))
    unrelated = replace(
        first,
        event_id="unrelated",
        occurred_at=NOW + timedelta(days=1),
        clock_domain=FakeClockDomain.UNVERIFIED,
    )
    regression = replace(first, event_id="regression", occurred_at=NOW + timedelta(seconds=6))
    h = Harness(
        FakeExecutionTransport(
            (FakeStep(first),), tuple(FakeStep(r) for r in (later_shared, unrelated, regression))
        )
    )
    p, token = h.ready()
    h.adapter.dispatch(p, token)
    h.clock.at += timedelta(seconds=9)
    assert h.adapter.refresh(p).transmission is Transmission.BROKER_CONFIRMED
    assert h.adapter.refresh(p).outcome is DispatchOutcome.UNCERTAIN
    assert h.adapter.refresh(p).outcome is DispatchOutcome.MALFORMED
    assert h.adapter._entries["key"].evidence == (first, later_shared, unrelated)


def test_coherent_shared_query_does_not_compare_against_unrelated_wall_clock():
    first = observation(
        occurred_at=NOW + timedelta(days=1), clock_domain=FakeClockDomain.UNVERIFIED
    )
    aligned = replace(
        first, event_id="aligned", occurred_at=NOW, clock_domain=FakeClockDomain.SHARED
    )
    h = Harness(FakeExecutionTransport((FakeStep(first),), (FakeStep(aligned),)))
    p, token = h.ready()
    h.adapter.dispatch(p, token)
    assert h.adapter.refresh(p).transmission is Transmission.BROKER_CONFIRMED
    assert h.adapter._entries["key"].evidence[0].occurred_at == NOW + timedelta(days=1)
    assert h.adapter.kill_switch


def test_protocol_contradiction_remains_quarantined_after_plausible_queries():
    first = observation("filled", 2, "198", "0.10", clock_domain=FakeClockDomain.UNVERIFIED)
    contradiction = observation(event="contradiction", fee="0")
    plausible = replace(first, event_id="plausible", clock_domain=FakeClockDomain.SHARED)
    h = Harness(
        FakeExecutionTransport(
            (FakeStep(first),), tuple(FakeStep(r) for r in (contradiction, None, plausible))
        )
    )
    p, token = h.ready()
    h.adapter.dispatch(p, token)
    for _ in range(3):
        result = h.adapter.refresh(p)
        assert result.outcome is DispatchOutcome.MALFORMED
        assert result.code is FakeCode.MALFORMED
        assert result.transmission is Transmission.POTENTIALLY_SENT
        assert h.adapter.dispatch(p, token) is result
    assert h.adapter._entries["key"].evidence == (first,)
    assert result.reservation.cash == D("200") and result.reservation.fees == D("1")
    assert len(h.transport.requests) == 1


def test_clock_resolution_can_add_previously_missing_execution_values():
    first = observation("partially_filled", 1, None, None, clock_domain=FakeClockDomain.UNVERIFIED)
    known = replace(
        first,
        event_id="known",
        filled_notional=D("99.123456"),
        fees=D("0.15"),
        clock_domain=FakeClockDomain.SHARED,
    )
    h = Harness(FakeExecutionTransport((FakeStep(first),), (FakeStep(known),)))
    p, token = h.ready()
    h.adapter.dispatch(p, token)
    result = h.adapter.refresh(p)
    assert result.transmission is Transmission.BROKER_CONFIRMED
    assert h.adapter._entries["key"].evidence[0].filled_notional is None
    assert h.adapter._entries["key"].evidence[0].fees is None
    assert h.adapter._entries["key"].observation.filled_notional == D("99.123456")
    assert result.reservation.cash == D("200") and h.adapter.kill_switch
