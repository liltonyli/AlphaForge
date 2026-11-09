"""Synthetic captured Paper evidence; no real acquisition or execution."""

import copy
import hashlib
import http.client
import json
import socket
import sqlite3
from dataclasses import FrozenInstanceError, fields, is_dataclass, replace
from datetime import UTC, datetime, timedelta
from decimal import Decimal as D
from enum import Enum
from pathlib import Path

import pytest
import test_readiness as fixture

from alphaforge.paper import order_http
from alphaforge.paper.alpaca_readonly import AlpacaPaperReadOnly, PaperHTTPTransport
from alphaforge.paper.codec import dumps, loads
from alphaforge.paper.durable_execution import DurableExecutionCore
from alphaforge.paper.evidence_bridge import (
    PaperEvidenceInputs,
    bridge_paper_observations,
    observation_fingerprint,
    paper_evidence_is_current,
)
from alphaforge.paper.fake_execution import FakeExecutionAdapter
from alphaforge.paper.readiness_models import (
    EvidenceKind,
    EvidenceStamp,
    SessionClockBasis,
)
from alphaforge.paper.readiness_models import (
    ReadinessCode as C,
)
from alphaforge.paper.readiness_models import (
    ReadinessOutcome as O,
)
from alphaforge.paper.readonly_models import (
    Endpoint,
    OrderSelection,
    OrdersQuery,
    PaperReadConfig,
    PositionView,
    ReadErrorCode,
    RemoteOrderStatus,
)
from alphaforge.paper.reconciliation_models import EndpointFailure, RemoteSnapshot
from alphaforge.verification import alpaca


@pytest.fixture(autouse=True)
def isolation(monkeypatch):
    def forbidden(*args, **kwargs):
        pytest.fail("network, credentials, storage or authorization touched")

    for obj, name in (
        (socket, "create_connection"),
        (socket.socket, "connect"),
        (socket.socket, "connect_ex"),
        (http.client, "HTTPSConnection"),
        (PaperHTTPTransport, "get"),
        (order_http, "_wire_exchange"),
        (order_http.PaperOrderHTTPTransport, "exchange"),
        (alpaca, "load_credentials"),
        (sqlite3, "connect"),
        (FakeExecutionAdapter, "authorize"),
        (FakeExecutionAdapter, "dispatch"),
        (FakeExecutionAdapter, "set_kill_switch"),
        (DurableExecutionCore, "authorize"),
        (DurableExecutionCore, "dispatch"),
    ):
        monkeypatch.setattr(obj, name, forbidden)
    original = Path.open

    def safe_open(path, *args, **kwargs):
        if path.name.startswith(".env"):
            forbidden()
        return original(path, *args, **kwargs)

    monkeypatch.setattr(Path, "open", safe_open)


@pytest.fixture
def case():
    request, evidence, policy = fixture.inputs.__wrapped__()
    remote = RemoteSnapshot(
        evidence.account.observation,
        evidence.orders.observation,
        evidence.positions.observation,
        True,
    )
    kind = EvidenceKind.IMPORTED_UNVERIFIED
    # Explicitly authored captures, marked imported to exercise the future real
    # observation path without claiming an actual authenticated API acquisition.
    supplied = {
        name: replace(value, stamp=replace(value.stamp, kind=kind))
        for name in ("asset", "quotation", "session", "fees", "funds", "local")
        if (value := getattr(evidence, name)) is not None
    }
    source = EvidenceStamp(
        kind,
        "alpaca-paper",
        fixture.PAPER,
        fixture.START,
        fixture.END,
        observation_fingerprint(remote),
    )
    return request, PaperEvidenceInputs(remote, source, **supplied), policy


def evaluate(case, at=fixture.NOW):
    return bridge_paper_observations(*case, evaluated_at=at)


def updated(case, name, **changes):
    request, inputs, policy = case
    return request, replace(inputs, **{name: replace(getattr(inputs, name), **changes)}), policy


def remote_changed(case, **changes):
    request, inputs, policy = case
    remote = replace(inputs.remote, **changes)
    observations = [o for o in (remote.account, remote.orders, remote.positions) if o is not None]
    source = replace(
        inputs.source,
        artifact_sha256=observation_fingerprint(remote),
        started_at=min(o.started_at for o in observations),
        completed_at=max(o.completed_at for o in observations),
    )
    return request, replace(inputs, remote=remote, source=source), policy


def oracle(value):
    """Test-side wire fingerprint encoder; never calls the production hash helper."""
    if isinstance(value, Enum):
        return [type(value).__name__, value.value]
    if value is None or type(value) in (str, int, bool):
        return value
    if type(value) is D:
        return ["decimal", str(value)]
    if type(value) is datetime:
        return ["datetime", value.astimezone(UTC).isoformat()]
    if type(value) is timedelta:
        return ["timedelta_microseconds", value // timedelta(microseconds=1)]
    if type(value) is tuple:
        return list(map(oracle, value))
    assert is_dataclass(value)
    return [type(value).__name__, {f.name: oracle(getattr(value, f.name)) for f in fields(value)}]


def test_valid_mapping_preserves_exact_facts_and_is_not_permission(case):
    request, inputs, policy = case
    before = copy.deepcopy(case)
    report = evaluate(case)
    assert report.outcome is O.READY_FOR_FUTURE_AUTHORIZATION
    assert report.readiness.evidence_kind is EvidenceKind.IMPORTED_UNVERIFIED
    assert case == before
    for name in ("account", "orders", "positions"):
        capture = getattr(report.evidence, name)
        original = getattr(inputs.remote, name)
        assert capture.observation is original
        assert capture.stamp.started_at == original.started_at
        assert capture.stamp.completed_at == original.completed_at
        assert capture.observation.page_hashes == original.page_hashes
        assert capture.complete is True
    for name in ("asset", "quotation", "session", "fees", "funds", "local"):
        assert getattr(report.evidence, name) is getattr(inputs, name)
    assert report.evidence.account.observation.records[0].buying_power == D(4000)
    assert report.evidence.funds.spendable_cash == D(2000)
    assert report.evidence.fees.total_upper_bound == D(".75")
    assert not report.trading_authorized and not report.readiness.atomic
    assert paper_evidence_is_current(report, request, inputs, policy, evaluated_at=fixture.NOW)
    with pytest.raises(TypeError):
        bool(report)
    with pytest.raises(FrozenInstanceError):
        report.evidence = None


def test_fingerprint_replay_and_safe_serialization(case):
    request, inputs, policy = case
    normalized = json.dumps(
        oracle(("paper-observation-bundle-v1", inputs.remote)),
        sort_keys=True,
        separators=(",", ":"),
    ).encode("ascii")
    assert observation_fingerprint(inputs.remote) == hashlib.sha256(normalized).hexdigest()
    result = evaluate(case)
    assert result == evaluate(copy.deepcopy(case))
    expected = json.dumps(
        oracle(("paper-evidence-bridge-v1", request, inputs, policy)),
        sort_keys=True,
        separators=(",", ":"),
    ).encode("ascii")
    assert result.input_fingerprint == hashlib.sha256(expected).hexdigest()
    encoded = result.to_json()
    for private in (fixture.ACCOUNT, fixture.ASSET, "2000", "4000", "99.99"):
        assert private not in encoded and private not in repr(result)
    assert json.loads(encoded)["trading_authorized"] is False
    # The bridge adds no journal tag/schema. Existing readiness records round-trip.
    assert loads(dumps(result.evidence)) == result.evidence
    assert result.readiness.context_fingerprint == evaluate(case).readiness.context_fingerprint


@pytest.mark.parametrize("endpoint", ["account", "orders", "positions"])
def test_account_identity_mismatch(case, endpoint):
    observation = replace(getattr(case[1].remote, endpoint), account_id=fixture.OTHER)
    if endpoint == "account":
        observation = replace(
            observation, records=(replace(observation.records[0], account_id=fixture.OTHER),)
        )
    report = evaluate(remote_changed(case, **{endpoint: observation}))
    assert report.outcome is O.BLOCKED
    assert any(f.code is C.IDENTITY for f in report.readiness.findings)


@pytest.mark.parametrize(
    "field,value",
    [
        ("status", "INACTIVE"),
        ("trading_blocked", True),
        ("transfers_blocked", True),
        ("account_blocked", True),
        ("trade_suspended_by_user", True),
    ],
)
def test_account_restrictions(case, field, value):
    a = case[1].remote.account
    changed = replace(a, records=(replace(a.records[0], **{field: value}),))
    result = evaluate(remote_changed(case, account=changed))
    assert result.outcome is O.BLOCKED
    assert any(f.code is C.RESTRICTED for f in result.readiness.findings)


@pytest.mark.parametrize("field", ["account", "orders", "positions"])
def test_missing_observations_never_assume_empty(case, field):
    report = evaluate(remote_changed(case, **{field: None}))
    assert report.outcome is O.INDETERMINATE
    assert any(f.subject == field and f.code is C.MISSING for f in report.readiness.findings)


@pytest.mark.parametrize(
    "field", ["asset", "quotation", "session", "fees", "funds", "local", "source"]
)
def test_missing_supporting_evidence_never_invents_defaults(case, field):
    request, inputs, policy = case
    report = evaluate((request, replace(inputs, **{field: None}), policy))
    assert report.outcome is O.INDETERMINATE
    assert not report.trading_authorized


def test_completeness_is_explicit_not_convenience_property(case):
    assert case[1].remote.orders.pagination_exhausted is True
    report = evaluate(remote_changed(case, orders_complete=False))
    assert report.outcome is O.BLOCKED
    assert any(f.code is C.INCOMPLETE for f in report.readiness.findings)


@pytest.mark.parametrize("endpoint", list(Endpoint))
def test_failed_or_partial_capture_never_becomes_success(case, endpoint):
    failure = EndpointFailure(endpoint, ReadErrorCode.PAGINATION)
    report = evaluate(remote_changed(case, failures=(failure,)))
    assert report.outcome is O.ERROR and report.evidence is None
    assert not any(f.code is C.PREREQUISITES_MET for f in report.readiness.findings)
    assert "incomplete_acquisition" in report.to_json()


def test_duplicate_failure_records_are_explicit(case):
    failure = EndpointFailure(Endpoint.ORDERS, ReadErrorCode.TIMEOUT)
    report = evaluate(remote_changed(case, failures=(failure, failure)))
    assert report.outcome is O.ERROR
    assert any(f.code is C.DUPLICATE for f in report.readiness.findings)


@pytest.mark.parametrize(
    "query",
    [
        OrdersQuery(status=OrderSelection.ALL),
        OrdersQuery(status=OrderSelection.CLOSED),
        OrdersQuery(status=OrderSelection.OPEN, symbols=("SPY",)),
        OrdersQuery(status=OrderSelection.OPEN, side="buy"),
        OrdersQuery(status=OrderSelection.OPEN, after=fixture.START),
        OrdersQuery(status=OrderSelection.OPEN, until=fixture.END),
    ],
)
def test_filtered_or_bounded_order_scope_cannot_prove_quiescence(case, query):
    result = evaluate(remote_changed(case, orders=replace(case[1].remote.orders, query=query)))
    assert result.outcome is O.BLOCKED


@pytest.mark.parametrize(
    "status",
    [
        RemoteOrderStatus.ACCEPTED,
        RemoteOrderStatus.PENDING_CANCEL,
        RemoteOrderStatus.PENDING_REPLACE,
    ],
)
def test_existing_orders_block_and_preserve_lifecycle_and_broker_time(case, status):
    order = fixture.remote_order(status=status)
    changed = remote_changed(case, orders=replace(case[1].remote.orders, records=(order,)))
    result = evaluate(changed)
    assert result.outcome is O.BLOCKED
    retained = result.evidence.orders.observation.records[0]
    assert retained is order and retained.status is status
    assert retained.timestamps == order.timestamps
    assert retained.submitted_at < retained.retrieved_at  # Receipt is not broker event time.


def test_existing_position_and_duplicate_orders(case):
    pos = PositionView(fixture.ASSET, "SPY", D(1), D("99.999999999"), D(100), fixture.END)
    result = evaluate(
        remote_changed(case, positions=replace(case[1].remote.positions, records=(pos,)))
    )
    assert result.outcome is O.BLOCKED
    assert result.evidence.positions.observation.records[0] is pos
    order = fixture.remote_order()
    result = evaluate(
        remote_changed(case, orders=replace(case[1].remote.orders, records=(order, order)))
    )
    assert result.outcome is O.ERROR
    assert any(f.code is C.DUPLICATE for f in result.readiness.findings)


@pytest.mark.parametrize(
    "changes",
    [
        {"outstanding_order_ids": ("local-order",)},
        {"unresolved_order_ids": ("unresolved",)},
        {"reserved_cash": D(".01")},
        {"reserved_fees": D(".01")},
        {"reserved_shares": (("SPY", 1),)},
        {"pending_adjustments": ("adjustment",)},
        {"recovery_complete": False},
        {"kill_switch_enabled": False},
        {"inventory_complete": None, "reserved_cash": D(100)},
        {"reserved_cash": None, "unresolved_order_ids": ("uncertain",)},
    ],
)
def test_local_activity_and_overlap_never_net_broker_holds(case, changes):
    result = evaluate(updated(case, "local", **changes))
    assert result.outcome is O.BLOCKED
    assert any(f.code in (C.ACTIVITY, C.OVERLAP, C.LOCAL) for f in result.readiness.findings)
    if any(v is None for v in changes.values()):
        assert any(f.code is C.MISSING for f in result.readiness.findings)


@pytest.mark.parametrize("balance,ready", [(D(200), False), (D(201), True), (D(202), True)])
def test_independent_risk_bound_no_double_subtraction(case, balance, ready):
    # Two shares * $100 + explicit $1 fee budget. Neither $4000 margin BP nor
    # asserted cash can replace this bound; no remote/local reservation is netted.
    account = case[1].remote.account
    observation = replace(account, records=(replace(account.records[0], buying_power=balance),))
    result = evaluate(remote_changed(case, account=observation))
    assert (result.outcome is O.READY_FOR_FUTURE_AUTHORIZATION) == ready
    if not ready:
        assert any(f.code is C.RISK for f in result.readiness.findings)


@pytest.mark.parametrize(
    "field,changes",
    [
        ("asset", {"asset_class": "crypto"}),
        ("asset", {"currency": "EUR"}),
        ("asset", {"asset_id": None, "tradable": False}),
        ("quotation", {"feed": "iex"}),
        ("quotation", {"delayed": True}),
        ("quotation", {"price_basis": "split_adjusted"}),
        ("quotation", {"quoted_at": fixture.NOW - timedelta(seconds=11)}),
        ("quotation", {"stamp": None}),
        ("fees", {"currency": "EUR"}),
        ("fees", {"total_upper_bound": D("1.01")}),
        ("fees", {"semantics": "net_after_rebates"}),
        ("fees", {"total_upper_bound": None}),
        ("funds", {"semantics": "margin_buying_power"}),
        ("funds", {"spendable_cash": D(2001)}),
    ],
)
def test_unsupported_or_missing_financial_evidence_never_ready(case, field, changes):
    assert evaluate(updated(case, field, **changes)).outcome is not O.READY_FOR_FUTURE_AUTHORIZATION


@pytest.mark.parametrize(
    "field,value",
    [
        ("provider", "unknown-provider"),
        ("reference", "https://api.alpaca.markets"),
        ("reference", "https://paper-api.alpaca.markets.evil.test"),
        ("artifact_sha256", "0" * 64),
        ("provider", None),
        ("artifact_sha256", None),
    ],
)
def test_source_claims_and_bound_snapshot(case, field, value):
    result = evaluate(updated(case, "source", **{field: value}))
    assert result.outcome is not O.READY_FOR_FUTURE_AUTHORIZATION
    assert result.evidence is None


def test_changed_normalized_facts_or_pagination_require_new_fingerprint(case):
    request, inputs, policy = case
    changed = replace(inputs.remote, orders_complete=False)
    # Original stamp cannot bind modified normalized facts, even with unchanged raw hashes.
    result = evaluate((request, replace(inputs, remote=changed), policy))
    assert result.outcome is O.ERROR
    assert result.evidence is None


@pytest.mark.parametrize("subject", ["account", "orders", "positions"])
def test_changed_account_brackets_or_endpoint_binding(case, subject):
    observed = getattr(case[1].remote, subject)
    if subject == "account":
        changed = replace(observed, endpoint=Endpoint.ORDERS)
    else:
        changed = replace(observed, identity_hashes=("b" * 64, "b" * 64))
    result = evaluate(remote_changed(case, **{subject: changed}))
    assert result.outcome in (O.ERROR, O.BLOCKED)


def test_non_atomic_policy_and_collection_span(case):
    request, inputs, policy = case
    result = evaluate((request, inputs, replace(policy, accept_quiescent_non_atomic=False)))
    assert result.outcome is O.INDETERMINATE
    positions = replace(inputs.remote.positions, started_at=fixture.NOW - timedelta(seconds=7))
    assert evaluate(remote_changed(case, positions=positions)).outcome is O.BLOCKED


@pytest.mark.parametrize("subject", ["asset", "quotation", "session", "fees", "funds", "local"])
def test_stale_supporting_observation_and_mixed_provenance(case, subject):
    stamp = getattr(case[1], subject).stamp
    old = replace(stamp, started_at=fixture.NOW - timedelta(seconds=31))
    assert evaluate(updated(case, subject, stamp=old)).outcome is O.BLOCKED
    assert (
        evaluate(updated(case, subject, stamp=replace(stamp, kind=EvidenceKind.SYNTHETIC))).outcome
        is O.ERROR
    )


@pytest.mark.parametrize("change", ["policy", "order", "source", "expiry"])
def test_currentness_reassesses_all_bindings(case, change):
    report = evaluate(case)
    request, inputs, policy = case
    at = fixture.NOW
    if change == "policy":
        policy = replace(policy, version="v2")
    elif change == "order":
        request = replace(request, intent=replace(request.intent, limit_price=D("99.99")))
    elif change == "source":
        inputs = replace(inputs, source=replace(inputs.source, artifact_sha256="b" * 64))
    else:
        at = report.readiness.expires_at
    assert not paper_evidence_is_current(report, request, inputs, policy, evaluated_at=at)


def move(case, at, opens, closes):
    request, inputs, policy = case
    delta = at - fixture.NOW

    def stamp(value):
        return replace(
            value, started_at=value.started_at + delta, completed_at=value.completed_at + delta
        )

    changed = {}
    for field in ("account", "orders", "positions"):
        old = getattr(inputs.remote, field)
        changed[field] = replace(
            old,
            started_at=old.started_at + delta,
            completed_at=old.completed_at + delta,
            records=tuple(replace(r, retrieved_at=r.retrieved_at + delta) for r in old.records),
        )
    request = replace(request, deadline=at + timedelta(seconds=20))
    inputs = replace(
        inputs,
        **{
            name: replace(getattr(inputs, name), stamp=stamp(getattr(inputs, name).stamp))
            for name in ("asset", "quotation", "session", "fees", "funds", "local")
        },
    )
    inputs = replace(
        inputs,
        quotation=replace(inputs.quotation, quoted_at=at - timedelta(seconds=2)),
        session=replace(
            inputs.session,
            session_date=at.date().isoformat(),
            opens_at=opens,
            closes_at=closes,
            observed_at=at - timedelta(seconds=1),
        ),
    )
    return remote_changed((request, inputs, policy), **changed)


@pytest.mark.parametrize(
    "day,opens,closes,ready",
    [
        ("2026-10-30", "13:30", "20:00", True),
        ("2026-11-02", "14:30", "21:00", True),
        ("2026-11-27", "14:30", "18:00", True),
        ("2026-11-26", "14:30", "21:00", False),
    ],
)
def test_dst_early_close_and_holiday(case, day, opens, closes, ready):
    at = datetime.fromisoformat(day + "T16:00:00+00:00")
    opened = datetime.fromisoformat(day + "T" + opens + ":00+00:00")
    closed = datetime.fromisoformat(day + "T" + closes + ":00+00:00")
    result = evaluate(move(case, at, opened, closed), at=at)
    assert (result.outcome is O.READY_FOR_FUTURE_AUTHORIZATION) is ready


@pytest.mark.parametrize("ambiguous", [False, True])
def test_preopen_capture_cannot_be_promoted_by_evaluation_time(case, ambiguous):
    opens = datetime(2026, 11, 12, 14, 30, tzinfo=UTC)
    at = opens + timedelta(seconds=2)
    shifted = move(case, at, opens, opens.replace(hour=21, minute=0))
    old = shifted[1].session
    stamp = replace(
        old.stamp,
        started_at=opens - timedelta(seconds=2),
        completed_at=opens + timedelta(seconds=1) if ambiguous else opens - timedelta(seconds=1),
    )
    altered = updated(
        shifted,
        "session",
        stamp=stamp,
        observed_at=opens if ambiguous else opens - timedelta(seconds=1),
    )
    result = evaluate(altered, at=at)
    assert result.outcome is (O.INDETERMINATE if ambiguous else O.BLOCKED)
    assert not paper_evidence_is_current(result, *altered, evaluated_at=at)


@pytest.mark.parametrize(
    "changes", [{"observed_at": None}, {"clock_basis": SessionClockBasis.UNVERIFIED}]
)
def test_ambiguous_session_clock_never_becomes_acquisition_time(case, changes):
    assert evaluate(updated(case, "session", **changes)).outcome is O.INDETERMINATE


@pytest.mark.parametrize("early", [False, True])
def test_close_or_early_close_capture_cannot_support_open_readiness(case, early):
    day = "2026-11-27" if early else "2026-11-12"
    closed = datetime.fromisoformat(day + ("T18:00:00+00:00" if early else "T21:00:00+00:00"))
    opens = closed.replace(hour=14, minute=30)
    at = closed + timedelta(seconds=2)
    shifted = move(case, at, opens, closed)
    session = shifted[1].session
    crossing = replace(
        session.stamp,
        started_at=closed - timedelta(seconds=1),
        completed_at=closed + timedelta(seconds=1),
    )
    result = evaluate(updated(shifted, "session", stamp=crossing, observed_at=closed), at=at)
    assert result.outcome is O.BLOCKED  # Closed evaluation/session deadline dominates ambiguity.
    assert any(f.code is C.SESSION_TIME for f in result.readiness.findings)


def test_equivalent_aware_timezones_preserve_evidence_fingerprint(case):
    request, inputs, policy = case
    zone = datetime.fromisoformat("2026-11-10T08:00:00-08:00").tzinfo
    remote = replace(
        inputs.remote,
        **{
            name: replace(
                observation,
                started_at=observation.started_at.astimezone(zone),
                completed_at=observation.completed_at.astimezone(zone),
                records=tuple(
                    replace(r, retrieved_at=r.retrieved_at.astimezone(zone))
                    for r in observation.records
                ),
            )
            for name in ("account", "orders", "positions")
            if (observation := getattr(inputs.remote, name)) is not None
        },
    )
    changed = request, replace(inputs, remote=remote), policy
    assert observation_fingerprint(remote) == observation_fingerprint(inputs.remote)
    assert evaluate(changed).input_fingerprint == evaluate(case).input_fingerprint
    assert evaluate(changed).outcome is O.READY_FOR_FUTURE_AUTHORIZATION


@pytest.mark.parametrize("change", ["future", "wrong_interval", "naive"])
def test_source_timestamp_claims_fail_closed(case, change):
    if change == "future":
        result = evaluate(updated(case, "source", completed_at=fixture.NOW + timedelta(seconds=1)))
    elif change == "wrong_interval":
        result = evaluate(updated(case, "source", started_at=fixture.START - timedelta(seconds=1)))
    else:
        request, inputs, policy = copy.deepcopy(case)
        object.__setattr__(inputs.remote.account, "started_at", fixture.START.replace(tzinfo=None))
        result = evaluate((request, inputs, policy))
    assert result.outcome is O.ERROR and result.evidence is None


def test_unknown_lifecycle_and_malformed_broker_timestamps_are_not_repaired(case):
    for field, value in (("status", "unknown-vendor-state"), ("timestamps", ())):
        order = fixture.remote_order()
        object.__setattr__(order, field, value)
        altered = remote_changed(case, orders=replace(case[1].remote.orders, records=(order,)))
        report = evaluate(altered)
        assert report.outcome is O.ERROR
        assert not report.trading_authorized


@pytest.mark.parametrize("bad", [D("NaN"), D("Infinity"), D("-1"), 1.0])
def test_forged_numeric_mutation_returns_safe_error(case, bad):
    request, inputs, policy = copy.deepcopy(case)
    object.__setattr__(inputs.remote.account.records[0], "cash", bad)
    report = evaluate((request, inputs, policy))
    assert report.outcome is O.ERROR and report.evidence is None
    assert fixture.ACCOUNT not in report.to_json()


def test_existing_adapter_can_supply_all_three_captures_offline(case):
    account = {
        "id": fixture.ACCOUNT,
        "status": "ACTIVE",
        "currency": "USD",
        "cash": "2000.00",
        "buying_power": "4000.00",
        "trading_blocked": False,
        "transfers_blocked": False,
        "account_blocked": False,
        "trade_suspended_by_user": False,
    }

    class SyntheticGET:
        def __init__(self):
            self.endpoints = []

        def get(self, request, config):
            self.endpoints.append(request.endpoint)
            return 200, json.dumps(account if request.endpoint is Endpoint.ACCOUNT else []).encode()

    transport = SyntheticGET()
    adapter = AlpacaPaperReadOnly(
        PaperReadConfig(
            enabled=True,
            account_id=fixture.ACCOUNT,
            credentials=alpaca.Credentials("B3E1-DUMMY-KEY", "B3E1-DUMMY-SECRET"),
        ),
        transport=transport,
        clock=lambda: fixture.END,
    )
    remote = RemoteSnapshot(
        adapter.read_account(),
        adapter.read_orders(OrdersQuery(status=OrderSelection.OPEN)),
        adapter.read_positions(),
        True,
    )
    result = evaluate(
        remote_changed(
            case, account=remote.account, orders=remote.orders, positions=remote.positions
        )
    )
    assert result.outcome is O.READY_FOR_FUTURE_AUTHORIZATION
    assert transport.endpoints.count(Endpoint.ACCOUNT) == 5
    assert len(transport.endpoints) == 7
    assert result.evidence.account.observation.records[0].cash.as_tuple().exponent == -2
    assert not result.trading_authorized
