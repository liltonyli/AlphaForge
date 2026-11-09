"""Synthetic readiness-to-durable-fake coordination; never authenticated requests."""

import http.client
import json
import shutil
import socket
import sqlite3
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from dataclasses import fields, replace
from datetime import UTC, datetime, timedelta
from decimal import Decimal as D
from pathlib import Path
from threading import Event

import pytest

from alphaforge.backtesting.models import OrderRequest, Side
from alphaforge.paper.codec import loads
from alphaforge.paper.coordination import PaperCoordinator
from alphaforge.paper.coordination_models import CoordinationApproval
from alphaforge.paper.coordination_models import CoordinationOutcome as O
from alphaforge.paper.durable_execution import DurableExecutionCore, ExecutionBinding
from alphaforge.paper.fake_models import (
    FakeClockDomain,
    FakeObservation,
    FakePermit,
    SessionWindow,
    Transmission,
)
from alphaforge.paper.fake_transport import FakeExecutionTransport, FakeFailure, FakePause, FakeStep
from alphaforge.paper.models import AccountState, OrderIntent, PaperLimits, Quote
from alphaforge.paper.readiness import assess_readiness
from alphaforge.paper.readiness_models import (
    AssetEvidence,
    BrokerCapture,
    EvidenceKind,
    EvidenceStamp,
    FeeEvidence,
    FundsEvidence,
    LocalReadinessEvidence,
    QuotationEvidence,
    ReadinessEvidence,
    ReadinessPolicy,
    ReadinessRequest,
    SessionClockBasis,
    SessionEvidence,
)
from alphaforge.paper.readonly_models import (
    AccountView,
    Endpoint,
    Observation,
    OrderSelection,
    OrdersQuery,
)
from alphaforge.paper.storage import StateStore, StorageError
from alphaforge.verification import alpaca

T = datetime(2026, 11, 12, 16, tzinfo=UTC)
ACCOUNT = "11111111-1111-4111-8111-111111111111"
ASSET = "22222222-2222-4222-8222-222222222222"
BROKER = "33333333-3333-4333-8333-333333333333"
HASH = "a" * 64
ORIGIN = "https://paper-api.alpaca.markets"


@pytest.fixture(autouse=True)
def no_network_or_credentials(monkeypatch):
    def forbidden(*args, **kwargs):
        pytest.fail("network/credential access forbidden")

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


def evidence():
    start, end = T - timedelta(seconds=2), T - timedelta(seconds=1)

    def stamp(provider, reference):
        return EvidenceStamp(EvidenceKind.SYNTHETIC, provider, reference, start, end, HASH)

    def cap(endpoint, rows, query=None):
        return BrokerCapture(
            Observation(
                rows,
                ACCOUNT,
                endpoint,
                start,
                end,
                (HASH,),
                query,
                () if endpoint is Endpoint.ACCOUNT else (HASH, HASH),
            ),
            stamp("alpaca-paper", ORIGIN + endpoint.value),
            True,
        )

    return ReadinessEvidence(
        cap(
            Endpoint.ACCOUNT,
            (
                AccountView(
                    ACCOUNT, "ACTIVE", "USD", D(2000), D(4000), False, False, False, False, end
                ),
            ),
        ),
        cap(Endpoint.ORDERS, (), OrdersQuery(status=OrderSelection.OPEN)),
        cap(Endpoint.POSITIONS, ()),
        AssetEvidence(
            "SPY",
            ASSET,
            "us_equity",
            "USD",
            "active",
            True,
            D(".01"),
            stamp("alpaca-paper", ORIGIN + "/v2/assets/SPY"),
        ),
        QuotationEvidence(
            "SPY",
            D("99.99"),
            D(100),
            start,
            "sip",
            False,
            "unadjusted_current_quote",
            stamp("alpaca-market-data", "https://data.alpaca.markets/v2/stocks/SPY/quotes/latest"),
        ),
        SessionEvidence(
            "2026-11-12",
            T.replace(hour=14, minute=30),
            T.replace(hour=21),
            True,
            stamp("alpaca-paper", ORIGIN + "/v2/clock"),
            end,
            SessionClockBasis.ACQUISITION_UTC,
        ),
        FeeEvidence(
            D(".75"),
            "USD",
            "nonnegative_total_charge_upper_bound",
            stamp("approved-fee-policy", "fee-v1"),
        ),
        FundsEvidence(
            ACCOUNT,
            D(2000),
            "USD",
            "settled_unlevered_available_cash",
            stamp("reviewed-cash-evidence", "cash-v1"),
        ),
        LocalReadinessEvidence(
            ACCOUNT,
            1,
            True,
            True,
            True,
            (),
            (),
            D(0),
            D(0),
            (),
            (),
            stamp("local-inventory", "offline-local-inventory"),
        ),
    )


class Setup:
    def __init__(self, path, transport=None, *, budget=D(2000)):
        self.path, self.at = path, T
        self.evidence = evidence()
        self.request = ReadinessRequest(
            ACCOUNT,
            OrderIntent(OrderRequest("SPY", Side.BUY, 2), D(100), D(1)),
            "limit",
            "day",
            "simple",
            False,
            T + timedelta(seconds=25),
        )
        self.policy = ReadinessPolicy(
            "v1",
            PaperLimits(D(500), D(500), D(1000), ("SPY",), timedelta(seconds=30)),
            budget,
            timedelta(seconds=25),
            timedelta(seconds=5),
            timedelta(seconds=20),
            timedelta(minutes=2),
            "alpaca-market-data",
            "sip",
            "fee-v1",
            "cash-v1",
            True,
        )
        self.session = SessionWindow(
            "XNYS-20261112", T.replace(hour=14, minute=30), T.replace(hour=20, minute=58)
        )
        self.registration = ExecutionBinding.new(path, ACCOUNT)
        self.transport = transport or FakeExecutionTransport()
        self.core = PaperCoordinator.create(
            path,
            operator_id="operator1",
            deployment_mode="trusted_mac_single_operator_canonical_db",
            binding=self.registration,
            account=self.account(),
            limits=self.policy.limits,
            policy_version="v1",
            session=self.session,
            clock=lambda: self.at,
            transport=self.transport,
        )

    def account(self, revision=1, sequence=0):
        return AccountState(
            revision,
            sequence,
            self.at - timedelta(seconds=1) if revision == 1 else self.at,
            D(2000),
            min(D(2000), self.policy.cash_budget),
            (),
            (Quote("SPY", D(100), T - timedelta(seconds=2)),),
        )

    def prepare(self):
        assert self.core.set_kill_switch(False).outcome is O.COMPLETED
        result = self.core.prepare(self.request, self.evidence, self.policy, "key")
        assert result.report.outcome is O.COMPLETED, result.report.to_json()
        assert result.binding is not None
        return result.binding

    def approval(self, binding, nonce="consent1"):
        return CoordinationApproval(
            "operator1",
            nonce,
            binding.fingerprint,
            self.core.owner_epoch,
            self.at,
            self.at + timedelta(seconds=10),
            "offline_single_limit_day_buy",
        )

    def ready(self):
        binding = self.prepare()
        result = self.core.authorize(binding, self.approval(binding))
        assert result.permit is not None, result.report.to_json()
        return binding, result.permit

    def reopen(self, transport=None):
        self.core.close()
        self.core = PaperCoordinator.open(
            self.path,
            binding=self.registration,
            clock=lambda: self.at,
            transport=transport or self.transport,
        )
        return self.core

    def observation(self, binding, status="accepted", qty=0, total="0", fee="0", event="query1"):
        order = binding.order
        entries = self.core._core._adapter._entry(self.core._core._order(order.order_id)).evidence
        broker_id = entries[0].broker_order_id if entries else BROKER
        return FakeObservation(
            event,
            ACCOUNT,
            order.client_order_id,
            broker_id,
            "SPY",
            Side.BUY,
            2,
            D(100),
            status,
            qty,
            D(total),
            D(fee),
            self.at,
        )


def test_separate_rearm_readiness_and_scoped_permit(tmp_path):
    s = Setup(tmp_path / "coord.sqlite3")
    assert s.core.inspect().kill_switch
    failed = s.core.prepare(s.request, s.evidence, s.policy, "key")
    assert failed.binding is None and not s.transport.requests
    binding, permit = s.ready()
    assert s.core.inspect().reservation.cash == D(200)
    assert s.core.inspect().reservation.fees == D(1)
    ready = assess_readiness(s.request, s.evidence, s.policy, evaluated_at=T)
    assert s.core.dispatch(binding, ready).outcome is O.BLOCKED
    assert s.core.dispatch(binding, FakePermit()).outcome is O.BLOCKED
    report = s.core.dispatch(binding, permit)
    assert report.transmission is Transmission.BROKER_CONFIRMED
    assert report.transport_reached and len(s.transport.requests) == 1
    assert s.core.dispatch(binding, permit).transmission is Transmission.BROKER_CONFIRMED
    assert len(s.transport.requests) == 1
    for secret in (ACCOUNT, ASSET, binding.order.client_order_id, "operator1", "consent1"):
        assert secret not in report.to_json()
    assert not report.trading_authorized
    s.core.close()


def test_restart_binding_reservation_and_old_permit(tmp_path):
    s = Setup(tmp_path / "coord.sqlite3")
    binding, permit = s.ready()
    s.core.dispatch(binding, permit)
    s.reopen()
    assert s.core.binding == binding
    report = s.core.inspect()
    assert report.kill_switch and report.recovery_required
    assert report.reservation.cash == D(200) and report.reservation.fees == D(1)
    assert s.core.dispatch(binding, permit).outcome is O.BLOCKED
    s.reopen()
    assert len(s.transport.requests) == 1
    s.core.close()


class Crash(BaseException):
    pass


def interrupt(monkeypatch, kind, after=False):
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
def test_acceptance_crash_windows(tmp_path, monkeypatch, kind, after, accepted):
    s = Setup(tmp_path / "coord.sqlite3")
    s.core.set_kill_switch(False)
    interrupt(monkeypatch, kind, after)
    with pytest.raises(Crash):
        s.core.prepare(s.request, s.evidence, s.policy, "key")
    s.reopen()
    assert (s.core.binding is not None) == accepted
    assert s.core.inspect().kill_switch and not s.transport.requests
    if accepted:
        assert s.core.inspect().reservation.cash == D(200)
    s.reopen().close()


@pytest.mark.parametrize(
    "kind,after,sent",
    [
        ("START", True, 0),
        ("PREPARED", False, 0),
        ("PREPARED", True, 0),
        ("BROKER", False, 1),
        ("BROKER", True, 1),
        ("DONE", False, 1),
    ],
)
def test_dispatch_crash_windows(tmp_path, monkeypatch, kind, after, sent):
    s = Setup(tmp_path / "coord.sqlite3")
    binding, permit = s.ready()
    interrupt(monkeypatch, kind, after)
    with pytest.raises(Crash):
        s.core.dispatch(binding, permit)
    s.reopen()
    assert s.core.binding == binding and s.core.inspect().kill_switch
    assert s.core.inspect().reservation.cash == D(200) and s.core.inspect().reservation.fees == D(1)
    assert len(s.transport.requests) == sent
    assert s.core.dispatch(binding, permit).outcome is O.BLOCKED
    s.reopen().close()


@pytest.mark.parametrize("field", [f.name for f in fields(ReadinessEvidence)])
def test_missing_prerequisite_never_accepts_an_order(tmp_path, field):
    s = Setup(tmp_path / "coord.sqlite3")
    s.core.set_kill_switch(False)
    result = s.core.prepare(s.request, replace(s.evidence, **{field: None}), s.policy, "key")
    assert result.binding is None and result.report.outcome is O.BLOCKED
    assert not s.core._core.orders and not s.transport.requests
    s.reopen().close()


@pytest.mark.parametrize(
    "field,changes",
    [
        ("local", {"reserved_cash": D(1)}),
        ("local", {"unresolved_order_ids": ("lost",)}),
        ("local", {"outstanding_order_ids": ("foreign",)}),
        ("local", {"inventory_complete": None}),
        ("local", {"kill_switch_enabled": False}),
        ("asset", {"tradable": False}),
        ("asset", {"asset_class": "crypto"}),
        ("fees", {"total_upper_bound": None}),
        ("fees", {"total_upper_bound": D("1.01")}),
        ("quotation", {"quoted_at": T - timedelta(seconds=26)}),
        ("session", {"market_open": False}),
        ("session", {"clock_basis": SessionClockBasis.UNVERIFIED}),
        ("orders", {"complete": False}),
    ],
)
def test_unsupported_or_stale_evidence_never_accepts(tmp_path, field, changes):
    s = Setup(tmp_path / "coord.sqlite3")
    s.core.set_kill_switch(False)
    e = replace(s.evidence, **{field: replace(getattr(s.evidence, field), **changes)})
    assert s.core.prepare(s.request, e, s.policy, "key").binding is None
    assert not s.transport.requests
    s.core.close()


def test_imported_labels_cannot_promote_a_synthetic_balance_to_verified_broker_state(tmp_path):
    s = Setup(tmp_path / "coord.sqlite3")
    s.core.set_kill_switch(False)
    e = replace(
        s.evidence,
        **{
            f.name: replace(
                getattr(s.evidence, f.name),
                stamp=replace(
                    getattr(s.evidence, f.name).stamp, kind=EvidenceKind.IMPORTED_UNVERIFIED
                ),
            )
            for f in fields(s.evidence)
        },
    )
    assert s.core.prepare(s.request, e, s.policy, "key").binding is None
    assert not s.transport.requests
    s.core.close()


@pytest.mark.parametrize("budget,accepted", [(D(201), True), (D("200.99"), False)])
def test_cash_fee_boundary_and_known_own_reservation_is_not_deducted_twice(
    tmp_path, budget, accepted
):
    s = Setup(tmp_path / "coord.sqlite3", budget=budget)
    s.core.set_kill_switch(False)
    result = s.core.prepare(s.request, s.evidence, s.policy, "key")
    assert (result.binding is not None) == accepted
    if accepted:
        binding = result.binding
        permit = s.core.authorize(binding, s.approval(binding)).permit
        report = s.core.dispatch(binding, permit)
        assert report.transmission is Transmission.BROKER_CONFIRMED
        assert report.reservation.cash == D(200) and report.reservation.fees == D(1)
    assert len(s.transport.requests) == int(accepted)
    s.core.close()


@pytest.mark.parametrize("change", ["account", "policy", "quote", "cash"])
def test_readiness_must_match_actual_risk_context(tmp_path, change):
    s = Setup(tmp_path / "coord.sqlite3")
    s.core.set_kill_switch(False)
    r, e, p = s.request, s.evidence, s.policy
    if change == "account":
        r = replace(r, expected_account_id=BROKER)
    elif change == "policy":
        p = replace(p, limits=replace(p.limits, max_order_notional=D(400)))
    elif change == "quote":
        e = replace(e, quotation=replace(e.quotation, ask=D(101)))
    else:
        e = replace(e, funds=replace(e.funds, spendable_cash=D(1500)))
    assert s.core.prepare(r, e, p, "key").binding is None
    assert not s.transport.requests
    s.core.close()


@pytest.mark.parametrize(
    "change",
    [
        {"operator_id": "someone-else"},
        {"binding_fingerprint": "f" * 64},
        {"owner_epoch": 2},
        {"issued_at": T + timedelta(seconds=1)},
        {"expires_at": T + timedelta(seconds=21)},
    ],
)
def test_operator_scope_cannot_be_rebound(tmp_path, change):
    s = Setup(tmp_path / "coord.sqlite3")
    binding = s.prepare()
    result = s.core.authorize(binding, replace(s.approval(binding), **change))
    assert result.permit is None and result.report.outcome is O.BLOCKED
    assert not s.transport.requests
    s.core.close()


def test_nonce_consumption_revocation_and_restart_invalidation(tmp_path):
    s = Setup(tmp_path / "coord.sqlite3")
    binding, permit = s.ready()
    assert s.core.authorize(binding, s.approval(binding, "another")).permit is None
    s.core.revoke(permit)
    assert s.core.inspect().kill_switch
    s.core.set_kill_switch(False)
    assert s.core.authorize(binding, s.approval(binding)).permit is None  # consumed nonce
    fresh = s.core.authorize(binding, s.approval(binding, "fresh")).permit
    assert fresh is not None
    s.reopen()
    assert s.core.dispatch(binding, fresh).outcome is O.BLOCKED
    assert (
        s.core.authorize(binding, replace(s.approval(binding, "new-owner"), owner_epoch=1)).permit
        is None
    )
    assert s.core.set_kill_switch(False).outcome is O.BLOCKED
    assert not s.transport.requests
    s.core.close()


def test_prepared_restart_requires_fresh_baseline_new_owner_and_new_consent(tmp_path):
    s = Setup(tmp_path / "coord.sqlite3")
    binding, old = s.ready()
    s.reopen()
    assert s.core.inspect().kill_switch and s.core.inspect().recovery_required
    assert s.core.refresh_account(s.account(2, 1)).outcome is O.COMPLETED
    assert s.core.inspect().kill_switch  # Query/renewal is not consent or rearm.
    s.core.set_kill_switch(False)
    assert s.core.dispatch(binding, old).outcome is O.BLOCKED
    result = s.core.authorize(binding, s.approval(binding, "new-epoch"))
    assert result.permit is not None, result.report.to_json()
    assert s.core.dispatch(binding, result.permit).transmission is Transmission.BROKER_CONFIRMED
    assert len(s.transport.requests) == 1
    s.core.close()


@pytest.mark.parametrize("mode", ["same", "conflicting-key", "different-key"])
def test_concurrent_preparation_has_one_durable_slot(tmp_path, mode):
    s = Setup(tmp_path / "coord.sqlite3")
    s.core.set_kill_switch(False)
    other = (
        s.request
        if mode != "conflicting-key"
        else replace(
            s.request, intent=replace(s.request.intent, request=OrderRequest("SPY", Side.BUY, 3))
        )
    )
    with ThreadPoolExecutor(2) as pool:
        a = pool.submit(s.core.prepare, s.request, s.evidence, s.policy, "key")
        b = pool.submit(
            s.core.prepare,
            other,
            s.evidence,
            s.policy,
            "different" if mode == "different-key" else "key",
        )
        values = [a.result(timeout=3), b.result(timeout=3)]
    assert sum(v.binding is not None for v in values) == (2 if mode == "same" else 1)
    assert len(s.core._core.orders) == 1 and not s.transport.requests
    s.reopen().close()


def test_concurrent_dispatch_and_uncertain_duplicate_never_resend(tmp_path):
    s = Setup(
        tmp_path / "coord.sqlite3",
        FakeExecutionTransport((FakeStep(FakeFailure.ACCEPT_THEN_TIMEOUT),)),
    )
    binding, permit = s.ready()
    with ThreadPoolExecutor(2) as pool:
        results = list(pool.map(lambda _: s.core.dispatch(binding, permit), range(2)))
    assert all(r.transmission is Transmission.POTENTIALLY_SENT for r in results)
    assert len(s.transport.requests) == 1 and s.core.inspect().kill_switch
    s.reopen()
    assert s.core.inspect().reservation.cash == D(200)
    report = s.core.refresh(binding)
    assert report.transmission is Transmission.BROKER_CONFIRMED
    assert report.kill_switch and len(s.transport.requests) == 1
    s.core.close()


@pytest.mark.parametrize("control", ["expiry", "revoke", "kill", "owner", "policy", "session"])
def test_controls_during_dispatch_pause_prevent_handoff(tmp_path, control):
    pause = FakePause()
    s = Setup(tmp_path / "coord.sqlite3", FakeExecutionTransport(before_handoff=pause))
    binding, permit = s.ready()
    with ThreadPoolExecutor(2) as pool:
        sent = pool.submit(s.core.dispatch, binding, permit)
        assert pause.entered.wait(2)
        stop = None
        if control == "expiry":
            s.at = T + timedelta(seconds=21)
        else:
            action = {
                "revoke": lambda: s.core.revoke(permit),
                "kill": lambda: s.core.set_kill_switch(True),
                "owner": s.core.fence_owner,
                "policy": lambda: s.core.change_context(policy_version="v2", session=s.session),
                "session": lambda: s.core.change_context(
                    policy_version="v1", session=replace(s.session, session_id="changed")
                ),
            }[control]
            stop = pool.submit(action)
            assert s.core._core._stop.wait(2)
        pause.resume.set()
        report = sent.result(timeout=3)
        if stop is not None:
            stop.result(timeout=3)
    assert report.transmission is Transmission.NOT_SENT
    assert not s.transport.requests
    s.reopen().close()


def test_transport_lock_expiry_and_readiness_computation_latency(tmp_path, monkeypatch):
    s = Setup(tmp_path / "lock.sqlite3")
    binding, permit = s.ready()
    entered = Event()
    original = FakeExecutionTransport._setup

    def setup(self):
        original(self)
        entered.set()

    monkeypatch.setattr(FakeExecutionTransport, "_setup", setup)
    with ThreadPoolExecutor(1) as pool:
        with s.transport._lock:
            future = pool.submit(s.core.dispatch, binding, permit)
            assert entered.wait(2)
            s.at = T + timedelta(seconds=21)
        report = future.result(timeout=3)
    assert report.transmission is Transmission.NOT_SENT and not s.transport.requests
    s.core.close()
    import alphaforge.paper.coordination as coordination

    s = Setup(tmp_path / "calculation.sqlite3")
    binding, permit = s.ready()
    original_assess = coordination.assess_readiness

    def delayed(*args, **kwargs):
        result = original_assess(*args, **kwargs)
        s.at = T + timedelta(seconds=21)
        return result

    monkeypatch.setattr(coordination, "assess_readiness", delayed)
    report = s.core.dispatch(binding, permit)
    assert report.transmission is Transmission.NOT_SENT and not s.transport.requests
    s.core.close()


@pytest.mark.parametrize(
    "status,qty,total,fee",
    [
        ("partially_filled", 1, "99.123456", ".10"),
        ("pending_cancel", 1, "99.123456", ".10"),
        ("canceled", 1, "99.123456", ".10"),
        ("filled", 2, "198.123456", ".20"),
        ("pending_replace", 0, "0", "0"),
        ("unknown_status", 0, "0", "0"),
    ],
)
def test_observations_and_duplicates_preserve_full_shadow_reservation(
    tmp_path, status, qty, total, fee
):
    s = Setup(tmp_path / "coord.sqlite3")
    binding, permit = s.ready()
    s.core.dispatch(binding, permit)
    obs = s.observation(binding, status, qty, total, fee)
    s.transport._observations.extend((FakeStep(obs), FakeStep(obs)))
    a = s.core.refresh(binding)
    b = s.core.refresh(binding)
    assert a.result == b.result
    assert b.reservation.cash == D(200) and b.reservation.fees == D(1)
    s.reopen()
    assert s.core.inspect().result == b.result and s.core.inspect().kill_switch
    assert len(s.transport.requests) == 1
    s.core.close()


def test_unverified_fill_cannot_be_erased_by_later_open_observation(tmp_path):
    s = Setup(tmp_path / "coord.sqlite3")
    binding, permit = s.ready()
    s.core.dispatch(binding, permit)
    filled = replace(
        s.observation(binding, "filled", 2, "198", ".10"), clock_domain=FakeClockDomain.UNVERIFIED
    )
    s.transport._observations.append(FakeStep(filled))
    assert s.core.refresh(binding).transmission is Transmission.POTENTIALLY_SENT
    s.transport._observations.append(FakeStep(s.observation(binding, event="regression")))
    report = s.core.refresh(binding)
    assert report.transmission is Transmission.POTENTIALLY_SENT and report.kill_switch
    assert report.reservation.cash == D(200) and report.reservation.fees == D(1)
    assert s.core.set_kill_switch(False).outcome is O.BLOCKED
    s.reopen().close()


@pytest.mark.parametrize("kind,after", [("BROKER", False), ("BROKER", True), ("DONE", False)])
def test_partial_fill_cancellation_interruption(tmp_path, monkeypatch, kind, after):
    s = Setup(tmp_path / "coord.sqlite3")
    binding, permit = s.ready()
    s.core.dispatch(binding, permit)
    s.transport._observations.append(FakeStep(s.observation(binding, "canceled", 1, "99", ".10")))
    interrupt(monkeypatch, kind, after)
    with pytest.raises(Crash):
        s.core.refresh(binding)
    s.reopen()
    assert s.core.inspect().kill_switch and s.core.inspect().reservation.cash == D(200)
    assert len(s.transport.requests) == 1
    s.reopen().close()


@pytest.mark.parametrize("refresh", [False, True])
def test_interrupted_malformed_response_recovers_quarantined(tmp_path, monkeypatch, refresh):
    s = Setup(
        tmp_path / "coord.sqlite3",
        FakeExecutionTransport(() if refresh else (FakeStep(object()),), (FakeStep(object()),)),
    )
    binding, permit = s.ready()
    if refresh:
        s.core.dispatch(binding, permit)
    interrupt(monkeypatch, "BROKER", True)
    with pytest.raises(Crash):
        s.core.refresh(binding) if refresh else s.core.dispatch(binding, permit)
    for _ in range(2):
        s.reopen()
        report = s.core.inspect()
        assert report.evidence_quarantined and report.transmission is Transmission.POTENTIALLY_SENT
        assert (
            report.reservation.cash == D(200)
            and report.reservation.fees == D(1)
            and report.kill_switch
        )
    assert len(s.transport.requests) == 1
    s.core.close()


def test_profile_isolation_copy_path_and_exclusive_owner(tmp_path):
    s = Setup(tmp_path / "coord.sqlite3")
    with pytest.raises(StorageError):
        PaperCoordinator.open(s.path, binding=s.registration, clock=lambda: T)
    s.core.close()
    with pytest.raises(StorageError):
        DurableExecutionCore.open(s.path, binding=s.registration, clock=lambda: T)
    clone = tmp_path / "clone.sqlite3"
    shutil.copy2(s.path, clone)
    with pytest.raises(StorageError):
        PaperCoordinator.open(
            clone, binding=replace(s.registration, path=str(clone)), clock=lambda: T
        )
    base = tmp_path / "base.sqlite3"
    core = DurableExecutionCore.create(
        base,
        binding=ExecutionBinding.new(base, ACCOUNT),
        account=s.account(),
        limits=s.policy.limits,
        policy_version="v1",
        session=s.session,
        clock=lambda: T,
    )
    registration = core._binding
    core.close()
    with pytest.raises(StorageError):
        PaperCoordinator.open(base, binding=registration, clock=lambda: T)


@pytest.mark.parametrize(
    "sql",
    [
        "PRAGMA user_version=3",
        "UPDATE checkpoint SET payload='{}'",
        "UPDATE journal SET payload='broken' WHERE sequence=1",
    ],
)
def test_corruption_is_rejected(tmp_path, sql):
    s = Setup(tmp_path / "coord.sqlite3")
    s.ready()
    s.core.close()
    with sqlite3.connect(s.path) as db:
        db.execute(sql)
    with pytest.raises(StorageError):
        PaperCoordinator.open(s.path, binding=s.registration, clock=lambda: T)


def test_commit_failure_does_not_report_volatile_confirmation(tmp_path, monkeypatch):
    s = Setup(tmp_path / "coord.sqlite3")
    binding, permit = s.ready()
    original = StateStore.append

    def append(self, kind, payload, state):
        if kind == "DONE" and payload.get("state", {}).get("entries", ()):
            raise StorageError()
        return original(self, kind, payload, state)

    monkeypatch.setattr(StateStore, "append", append)
    report = s.core.dispatch(binding, permit)
    assert report.outcome is O.ERROR and report.prepared is None
    assert report.transmission is Transmission.POTENTIALLY_SENT and report.result is None
    assert report.reservation.cash == D(200) and report.kill_switch
    monkeypatch.setattr(StateStore, "append", original)
    s.reopen()
    assert s.core.inspect().transmission is Transmission.BROKER_CONFIRMED
    assert len(s.transport.requests) == 1
    s.core.close()


@pytest.mark.parametrize("window", ["A", "B", "C", "D", "E", "F"])
def test_real_process_exit_and_repeated_restart(tmp_path, window):
    path = tmp_path / "process.sqlite3"
    script = r"""
import json, os, sys, socket
sys.path.insert(0,"tests")
from test_coordination import Setup
from alphaforge.paper.storage import StateStore
from alphaforge.paper.fake_transport import FakeExecutionTransport, FakeStep
def forbidden(*args,**kwargs): raise RuntimeError("offline only")
socket.create_connection=forbidden
socket.socket.connect=forbidden
s=Setup(__import__("pathlib").Path(sys.argv[1]))
print(json.dumps({"account_id":s.registration.account_id,"database_id":s.registration.database_id,
                  "path":s.registration.path}),flush=True)
window=sys.argv[2]
original=StateStore.append
if window in ("A","B"):
    def append(self,kind,payload,state):
        original(self,kind,payload,state)
        if kind==("START" if window=="A" else "PREPARED"):
            os._exit(27)
    s.core.set_kill_switch(False)
    StateStore.append=append
    s.core.prepare(s.request,s.evidence,s.policy,"key")
binding,permit=s.ready()
if window in ("C","E"):
    def append(self,kind,payload,state):
        original(self,kind,payload,state)
        if kind==("PREPARED" if window=="C" else "BROKER"):
            os._exit(27)
    StateStore.append=append
if window=="D":
    send=FakeExecutionTransport._send
    def interrupted(self,request):
        send(self,request)
        os._exit(27)
    FakeExecutionTransport._send=interrupted
s.core.dispatch(binding,permit)
if window=="F":
    def append(self,kind,payload,state):
        original(self,kind,payload,state)
        if kind=="BROKER": os._exit(27)
    StateStore.append=append
    s.transport._observations.append(FakeStep(s.observation(binding,"canceled",1,"99",".10")))
    s.core.refresh(binding)
raise RuntimeError("crash point was not reached")
"""
    child = subprocess.run(
        [sys.executable, "-c", script, str(path), window],
        cwd=Path(__file__).resolve().parents[1],
        capture_output=True,
        text=True,
        timeout=10,
    )
    assert child.returncode == 27, child.stderr
    registration = ExecutionBinding(**json.loads(child.stdout))
    for _ in range(2):
        broker = FakeExecutionTransport()
        core = PaperCoordinator.open(path, binding=registration, clock=lambda: T, transport=broker)
        report = core.inspect()
        assert report.kill_switch and report.recovery_required and not broker.requests
        if window == "A":
            assert core.binding is None and report.transmission is Transmission.NOT_SENT
        else:
            assert core.binding.order.idempotency_key == "key"
            assert report.reservation.cash == D(200) and report.reservation.fees == D(1)
            expected = (
                Transmission.NOT_SENT
                if window == "B"
                else Transmission.BROKER_CONFIRMED
                if window in ("E", "F")
                else Transmission.POTENTIALLY_SENT
            )
            assert report.transmission is expected
            assert core.dispatch(core.binding, FakePermit()).outcome is O.BLOCKED
        core.close()
    with sqlite3.connect(path) as db:
        assert db.execute("PRAGMA user_version").fetchone() == (2,)
        if window != "A":
            assert db.execute(
                "SELECT client_key,reserved_cash,reserved_fees FROM orders"
            ).fetchall() == [("key", "200", "1")]
            checkpoint = loads(db.execute("SELECT payload FROM checkpoint").fetchone()[0])
            assert checkpoint["coordination"]["binding"].order.idempotency_key == "key"


def test_actual_sql_rollback_preserves_orders_and_consumed_attempt(tmp_path):
    s = Setup(tmp_path / "coord.sqlite3")
    binding, permit = s.ready()
    # START commits, but a real SQLite trigger aborts the dispatch declaration.
    connection = s.core._core._store._connection
    connection.execute(
        "CREATE TEMP TRIGGER reject_barrier BEFORE INSERT ON journal "
        "WHEN NEW.kind='PREPARED' BEGIN SELECT RAISE(ABORT,'injected'); END"
    )
    report = s.core.dispatch(binding, permit)
    assert report.outcome is O.ERROR and report.kill_switch
    assert not s.transport.requests
    s.reopen()
    assert s.core.inspect().transmission is Transmission.NOT_SENT
    assert s.core.inspect().reservation.cash == D(200)
    assert s.core.dispatch(binding, permit).outcome is O.BLOCKED
    s.core.close()


def test_stop_after_handoff_cannot_revoke_an_already_sent_order(tmp_path):
    pause = FakePause()
    s = Setup(tmp_path / "coord.sqlite3", FakeExecutionTransport(during_emission=pause))
    binding, permit = s.ready()
    with ThreadPoolExecutor(2) as pool:
        send = pool.submit(s.core.dispatch, binding, permit)
        assert pause.entered.wait(2)
        stop = pool.submit(s.core.set_kill_switch, True)
        assert s.core._core._stop.wait(2)
        pause.resume.set()
        report = send.result(timeout=3)
        stop.result(timeout=3)
    assert report.transmission is Transmission.BROKER_CONFIRMED
    assert s.core.inspect().kill_switch and len(s.transport.requests) == 1
    assert s.core.inspect().reservation.cash == D(200)
    s.reopen().close()


@pytest.mark.parametrize("change", ["policy", "evidence", "identity"])
def test_changed_captured_context_cannot_reuse_old_readiness(tmp_path, change):
    s = Setup(tmp_path / "coord.sqlite3")
    binding, permit = s.ready()
    if change == "policy":
        object.__setattr__(s.policy, "cash_budget", D(1500))
    elif change == "evidence":
        object.__setattr__(s.evidence.quotation, "ask", D(101))
    else:
        binding = replace(binding, account_id=BROKER)
    report = s.core.dispatch(binding, permit)
    assert report.transmission is Transmission.NOT_SENT and not s.transport.requests
    s.core.close()  # Malicious in-process mutation is not a supported recovery source.


def test_fake_transport_only_and_unsupported_deployments_are_rejected(tmp_path):
    s = Setup(tmp_path / "baseline.sqlite3")
    s.core.close()

    class Hostile:
        def __getattr__(self, name):
            pytest.fail("hostile transport was invoked")

    path = tmp_path / "hostile.sqlite3"
    with pytest.raises(ValueError):
        PaperCoordinator.create(
            path,
            operator_id="operator1",
            deployment_mode="trusted_mac_single_operator_canonical_db",
            binding=ExecutionBinding.new(path, ACCOUNT),
            account=s.account(),
            limits=s.policy.limits,
            policy_version="v1",
            session=s.session,
            clock=lambda: T,
            transport=Hostile(),
        )
    for mode in ("distributed", "copied_database", "automatic_takeover"):
        with pytest.raises(ValueError):
            PaperCoordinator.create(
                path,
                operator_id="operator1",
                deployment_mode=mode,
                binding=ExecutionBinding.new(path, ACCOUNT),
                account=s.account(),
                limits=s.policy.limits,
                policy_version="v1",
                session=s.session,
                clock=lambda: T,
            )


def test_forged_binding_and_terminal_order_cannot_create_a_second_attempt(tmp_path):
    s = Setup(tmp_path / "coord.sqlite3", FakeExecutionTransport((FakeStep(FakeFailure.REJECT),)))
    binding, permit = s.ready()
    forged = replace(binding, order=replace(binding.order, client_order_id="foreign"))
    assert s.core.dispatch(forged, permit).outcome is O.BLOCKED
    report = s.core.dispatch(binding, permit)
    assert report.reservation.cash == D(200) and report.reservation.fees == D(1)
    assert s.core.prepare(s.request, s.evidence, s.policy, "second").binding is None
    assert s.core.prepare(s.request, s.evidence, s.policy, "key").binding == binding
    assert len(s.transport.requests) == 1
    s.reopen().close()


@pytest.mark.parametrize("bad", [D("NaN"), D("Infinity"), D(-1), 0, True])
def test_invalid_nested_values_cannot_poison_the_durable_journal(tmp_path, bad):
    s = Setup(tmp_path / "coord.sqlite3")
    s.core.set_kill_switch(False)
    before = s.path.read_bytes()
    object.__setattr__(s.request.intent, "limit_price", bad)
    result = s.core.prepare(s.request, s.evidence, s.policy, "bad")
    assert result.binding is None and result.report.outcome is O.ERROR
    assert s.path.read_bytes() == before and not s.transport.requests
    s.reopen().close()


def test_readiness_and_matched_reports_are_not_operator_consent(tmp_path):
    from alphaforge.paper.reconciliation_models import (
        Finding,
        FindingCode,
        Outcome,
        ReconciliationReport,
        Scope,
    )

    s = Setup(tmp_path / "coord.sqlite3")
    binding = s.prepare()
    reports = (
        assess_readiness(s.request, s.evidence, s.policy, evaluated_at=T),
        ReconciliationReport(
            T,
            Scope.IDENTITY,
            (Finding("account", "identity", Outcome.MATCHED, FindingCode.CONSISTENT),),
        ),
    )
    for report in reports:
        before = s.path.read_bytes()
        assert s.core.authorize(binding, report).permit is None
        assert s.core.dispatch(binding, report).outcome is O.BLOCKED
        assert s.path.read_bytes() == before
    assert not s.transport.requests
    s.reopen().close()


def test_expiry_while_preparation_waits_cannot_leave_an_orphan_reservation(tmp_path, monkeypatch):
    from alphaforge.paper.fake_execution import FakeExecutionAdapter

    s = Setup(tmp_path / "coord.sqlite3")
    s.core.set_kill_switch(False)
    original = FakeExecutionAdapter.prepare

    def delayed(self, *args):
        s.at = T + timedelta(seconds=21)
        return original(self, *args)

    monkeypatch.setattr(FakeExecutionAdapter, "prepare", delayed)
    result = s.core.prepare(s.request, s.evidence, s.policy, "key")
    assert result.binding is None and result.report.outcome is O.BLOCKED
    assert not s.core._core.orders and not s.transport.requests
    s.reopen().close()


def test_storage_error_reservation_diagnostic_uses_exact_decimal_context(tmp_path, monkeypatch):
    from decimal import localcontext

    s = Setup(tmp_path / "coord.sqlite3")
    s.request = replace(s.request, intent=replace(s.request.intent, limit_price=D("100.12")))
    binding, permit = s.ready()
    original = StateStore.append

    def append(self, kind, payload, state):
        if kind == "DONE":
            raise StorageError()
        return original(self, kind, payload, state)

    monkeypatch.setattr(StateStore, "append", append)
    with localcontext() as context:
        context.prec = 2
        report = s.core.dispatch(binding, permit)
    assert report.reservation.cash == D("200.24") and report.reservation.fees == D(1)
    assert report.outcome is O.ERROR and report.transmission is Transmission.POTENTIALLY_SENT
    s.core.close()


@pytest.mark.parametrize("seconds", [11, 21])
def test_operator_and_readiness_expiry_never_start_a_new_handoff(tmp_path, seconds):
    s = Setup(tmp_path / "coord.sqlite3")
    binding, permit = s.ready()
    s.at = T + timedelta(seconds=seconds)
    report = s.core.dispatch(binding, permit)
    assert report.outcome is O.BLOCKED and report.transmission is Transmission.NOT_SENT
    assert not s.transport.requests
    assert s.core.dispatch(binding, permit).transmission is Transmission.NOT_SENT
    s.reopen().close()


def test_valid_partial_fill_then_cancellation_and_duplicate_survives_restart(tmp_path):
    s = Setup(tmp_path / "coord.sqlite3")
    binding, permit = s.ready()
    s.core.dispatch(binding, permit)
    partial = s.observation(binding, "partially_filled", 1, "99.123456", ".10", event="partial")
    cancel = s.observation(binding, "canceled", 1, "99.123456", ".10", event="cancel")
    s.transport._observations.extend((FakeStep(partial), FakeStep(partial), FakeStep(cancel)))
    for _ in range(3):
        report = s.core.refresh(binding)
        assert report.transmission is Transmission.BROKER_CONFIRMED
        assert report.reservation.cash == D(200) and report.reservation.fees == D(1)
    s.reopen()
    assert s.core.inspect().result == report.result
    assert s.core.set_kill_switch(False).outcome is O.BLOCKED
    s.core.close()
