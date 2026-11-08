"""Authored synthetic observations only; no real accounts, credentials or network IO."""

import hashlib
import json
import socket
from dataclasses import FrozenInstanceError, replace
from datetime import UTC, datetime, timedelta
from decimal import Decimal, localcontext

import pytest

from alphaforge.backtesting.models import OrderRequest, Side
from alphaforge.paper.broker import FailureMode
from alphaforge.paper.codec import dumps
from alphaforge.paper.durable import DurablePaperCore
from alphaforge.paper.models import (
    AccountState,
    BrokerEvent,
    Code,
    Holding,
    OrderIntent,
    OrderRecord,
    OrderState,
    PaperLimits,
    Quote,
)
from alphaforge.paper.readonly_models import (
    ORDER_TIMESTAMPS,
    AccountView,
    Endpoint,
    Observation,
    OrdersQuery,
    OrderView,
    PositionView,
    ReadErrorCode,
    RemoteOrderStatus,
)
from alphaforge.paper.reconciliation import capture_local, reconcile
from alphaforge.paper.reconciliation_models import (
    EndpointFailure,
    FindingCode,
    LocalSnapshot,
    OrderBinding,
    Outcome,
    ReconciliationPolicy,
    RemoteSnapshot,
    Scope,
)

D = Decimal
NOW = datetime(2026, 11, 10, 16, tzinfo=UTC)  # Authored test time, not market evidence.
AT = NOW - timedelta(seconds=2)
ACCOUNT = "00000000-0000-0000-0000-000000000001"
OTHER = "00000000-0000-0000-0000-000000000002"
BROKER_ID = "00000000-0000-0000-0000-000000000003"
ASSET_ID = "00000000-0000-0000-0000-000000000004"
HASH = "a" * 64


@pytest.fixture(autouse=True)
def no_network(monkeypatch):
    def forbidden(*args, **kwargs):
        pytest.fail("network forbidden")

    monkeypatch.setattr(socket, "create_connection", forbidden)
    monkeypatch.setattr(socket.socket, "connect", forbidden)


def record(state=OrderState.SUBMITTED, *, filled=0, notional="0", ack=True, reason=Code.SUBMITTED):
    return OrderRecord(
        "paper-demo-00000001",
        "local-key",
        OrderIntent(OrderRequest("SPY", Side.BUY, 4), D("100"), D("2")),
        state,
        AT,
        filled,
        D(notional),
        D("0"),
        ack,
        reason,
    )


def local(order=None, **kwargs):
    order = record() if order is None else order
    defaults = dict(
        account_id=ACCOUNT,
        captured_at=NOW,
        orders=(order,),
        bindings=(OrderBinding(order.order_id, "explicit-client", BROKER_ID),),
        recovery_complete=True,
    )
    return LocalSnapshot(**(defaults | kwargs))


def remote_order(status=RemoteOrderStatus.NEW, *, filled="0", average=None, **kwargs):
    times = tuple(
        (name, AT.isoformat() if i < 3 else None) for i, name in enumerate(ORDER_TIMESTAMPS)
    )
    return OrderView(
        **(
            dict(
                order_id=BROKER_ID,
                client_order_id="explicit-client",
                asset_id=ASSET_ID,
                symbol="SPY",
                side="buy",
                order_type="limit",
                quantity=D("4"),
                filled_quantity=D(filled),
                status=status,
                timestamps=times,
                retrieved_at=NOW,
                filled_average_price=D(average) if average is not None else None,
            )
            | kwargs
        )
    )


def remote(orders=None, **kwargs):
    account = AccountView(
        ACCOUNT, "ACTIVE", "USD", D("2000"), D("1900"), False, False, False, False, NOW
    )
    query = OrdersQuery()
    defaults = dict(
        account=Observation(
            (account,), ACCOUNT, Endpoint.ACCOUNT, NOW - timedelta(seconds=1), NOW, (HASH,)
        ),
        orders=Observation(
            (remote_order(),) if orders is None else orders,
            ACCOUNT,
            Endpoint.ORDERS,
            NOW - timedelta(seconds=1),
            NOW,
            (HASH,),
            query,
            (HASH, HASH),
        ),
        positions=Observation(
            (),
            ACCOUNT,
            Endpoint.POSITIONS,
            NOW - timedelta(seconds=1),
            NOW,
            (HASH,),
            identity_hashes=(HASH, HASH),
        ),
        orders_complete=True,
    )
    return RemoteSnapshot(**(defaults | kwargs))


def run(loc=None, rem=None, scope=Scope.ORDERS):
    return reconcile(
        local() if loc is None else loc,
        remote() if rem is None else rem,
        evaluated_at=NOW,
        policy=ReconciliationPolicy(scope=scope),
    )


def has(report, fact, outcome=None, code=None):
    return any(
        f.fact == fact
        and (outcome is None or f.outcome is outcome)
        and (code is None or f.code is code)
        for f in report.findings
    )


def test_matching_specific_facts_are_not_complete_reconciliation():
    report = run()
    for fact in (
        "identity",
        "symbol",
        "side",
        "order_type",
        "quantity",
        "lifecycle",
        "filled_quantity",
    ):
        assert has(report, fact, Outcome.MATCHED)
    assert (
        report.outcome is Outcome.INDETERMINATE
    )  # No observed limit, fee or event-clock evidence.
    assert (
        not report.trading_authorized and not report.atomic and not report.account_wide_reconciled
    )
    assert run(scope=Scope.FULL).outcome is Outcome.INDETERMINATE


@pytest.mark.parametrize(
    "changes,fact",
    [
        ({"symbol": "QQQ"}, "symbol"),
        ({"side": "sell"}, "side"),
        ({"order_type": "market"}, "order_type"),
        ({"quantity": D("5")}, "quantity"),
        ({"client_order_id": "wrong-client"}, "identity"),
        ({"order_id": OTHER}, "identity"),
    ],
)
def test_verified_bound_order_contradictions(changes, fact):
    report = run(rem=remote((remote_order(**changes),)))
    assert report.outcome is Outcome.MISMATCH and has(report, fact, Outcome.MISMATCH)


def test_missing_order_is_not_proof_of_nonexistence():
    rem = remote(())
    assert has(run(rem=rem), "presence", Outcome.INDETERMINATE, FindingCode.ABSENT_ORDER)
    narrow = replace(rem.orders, query=OrdersQuery(after=NOW - timedelta(seconds=1)))
    assert run(rem=replace(rem, orders=narrow)).outcome is Outcome.INDETERMINATE


def test_extra_remote_activity_is_explicit():
    extra = remote_order(order_id=OTHER, client_order_id="other-client")
    report = run(rem=remote((remote_order(), extra)))
    assert has(report, "presence", Outcome.INDETERMINATE, FindingCode.EXTRA_ORDER)


def test_empty_order_sets_are_not_positive_order_reconciliation_evidence():
    report = run(local(orders=(), bindings=()), remote(()))
    assert report.outcome is Outcome.INDETERMINATE
    assert has(report, "comparison", Outcome.INDETERMINATE, FindingCode.NO_ORDERS)


def test_known_acquisition_failure_is_not_hidden_by_stale_local_state():
    loc = local(orders=(), bindings=(), captured_at=NOW - timedelta(seconds=31))
    rem = remote(failures=(EndpointFailure(Endpoint.ORDERS, ReadErrorCode.AUTHENTICATION),))
    report = run(loc, rem)
    assert report.outcome is Outcome.ERROR
    assert has(report, "acquisition", Outcome.ERROR, FindingCode.READ_FAILED)
    assert has(report, "freshness", Outcome.INDETERMINATE, FindingCode.STALE)


@pytest.mark.parametrize(
    "state,status,filled,notional,average",
    [
        (OrderState.PARTIALLY_FILLED, RemoteOrderStatus.PARTIALLY_FILLED, 2, "199.01", "99.505"),
        (OrderState.FILLED, RemoteOrderStatus.FILLED, 4, "398.02", "99.505"),
        (OrderState.CANCELED, RemoteOrderStatus.CANCELED, 2, "199.01", "99.505"),
        (OrderState.REJECTED, RemoteOrderStatus.REJECTED, 0, "0", None),
    ],
)
def test_hand_calculated_partial_final_canceled_and_rejected(
    state, status, filled, notional, average
):
    # Independent arithmetic: two shares * 99.505 = 199.010; four = 398.020, fees separate.
    report = run(
        local(record(state, filled=filled, notional=notional)),
        remote((remote_order(status, filled=str(filled), average=average),)),
    )
    assert has(report, "lifecycle", Outcome.MATCHED)
    assert has(report, "filled_quantity", Outcome.MATCHED)
    assert has(report, "fill_average", Outcome.MATCHED)
    assert not any(f.outcome is Outcome.MISMATCH for f in report.findings)
    assert has(report, "fees", Outcome.INDETERMINATE)


def test_average_discrepancy_does_not_invent_rounding_convention():
    report = run(
        local(record(OrderState.FILLED, filled=4, notional="398.02")),
        remote((remote_order(RemoteOrderStatus.FILLED, filled="4", average="99.50"),)),
    )
    assert has(report, "fill_average", Outcome.INDETERMINATE, FindingCode.AVERAGE)


def test_exact_fill_comparison_is_independent_of_decimal_context():
    loc = local(record(OrderState.PARTIALLY_FILLED, filled=2, notional="199.01"))
    rem = remote((remote_order(RemoteOrderStatus.PARTIALLY_FILLED, filled="2", average="99.505"),))
    expected = run(loc, rem)
    with localcontext() as ctx:
        ctx.prec = 2
        observed = run(loc, rem)
    assert has(observed, "fill_average", Outcome.MATCHED)
    assert observed.to_json() == expected.to_json()


@pytest.mark.parametrize(
    "local_state,status,lf,rf",
    [
        (OrderState.SUBMITTED, RemoteOrderStatus.FILLED, 0, 4),
        (OrderState.FILLED, RemoteOrderStatus.PARTIALLY_FILLED, 4, 2),
        (OrderState.PARTIALLY_FILLED, RemoteOrderStatus.PARTIALLY_FILLED, 1, 2),
    ],
)
def test_progress_between_non_atomic_reads_is_indeterminate(local_state, status, lf, rf):
    report = run(
        local(record(local_state, filled=lf, notional=str(lf * 99))),
        remote((remote_order(status, filled=str(rf), average="99"),)),
    )
    assert has(report, "lifecycle", Outcome.INDETERMINATE) or has(
        report, "filled_quantity", Outcome.INDETERMINATE
    )
    assert not any(f.outcome is Outcome.MISMATCH for f in report.findings)


def test_conflicting_terminal_outcomes_are_mismatch():
    report = run(
        local(record(OrderState.CANCELED)),
        remote((remote_order(RemoteOrderStatus.FILLED, filled="4", average="99"),)),
    )
    assert has(report, "lifecycle", Outcome.MISMATCH)


@pytest.mark.parametrize(
    "status",
    [
        RemoteOrderStatus.REPLACED,
        RemoteOrderStatus.EXPIRED,
        RemoteOrderStatus.PENDING_CANCEL,
        RemoteOrderStatus.PENDING_REPLACE,
        RemoteOrderStatus.DONE_FOR_DAY,
    ],
)
def test_replacement_expiry_and_transitions_not_falsely_translated(status):
    report = run(rem=remote((remote_order(status),)))
    assert has(report, "lifecycle", Outcome.INDETERMINATE)
    if status is RemoteOrderStatus.REPLACED:
        assert has(report, "lifecycle", code=FindingCode.REPLACEMENT)


@pytest.mark.parametrize(
    "changes",
    [
        {"status": RemoteOrderStatus.REPLACED, "quantity": D("5"), "order_type": "market"},
        {"status": RemoteOrderStatus.REPLACED, "order_id": OTHER},
        {"status": RemoteOrderStatus.PENDING_REPLACE, "quantity": D("5")},
    ],
)
def test_replacement_without_lineage_does_not_claim_terms_contradict(changes):
    report = run(rem=remote((remote_order(**changes),)))
    assert report.outcome is Outcome.INDETERMINATE
    assert has(report, "lifecycle", Outcome.INDETERMINATE, FindingCode.REPLACEMENT)
    assert not any(f.outcome is Outcome.MISMATCH for f in report.findings)


def test_unknown_broker_outcome_never_resubmits_or_changes_input():
    loc = local(record(ack=False, reason=Code.BROKER_UNCERTAIN))
    before = dumps(loc.orders)
    report = run(loc, remote((remote_order(RemoteOrderStatus.FILLED, filled="4", average="99"),)))
    assert has(report, "lifecycle", Outcome.INDETERMINATE, FindingCode.UNRESOLVED)
    assert dumps(loc.orders) == before


@pytest.mark.parametrize("kind", ["remote_id", "client_id", "local_id", "binding", "position"])
def test_duplicate_records_quarantine_input(kind):
    loc, rem = local(), remote()
    if kind == "remote_id":
        rem = remote((remote_order(), remote_order(client_order_id="another")))
    if kind == "client_id":
        rem = remote((remote_order(), remote_order(order_id=OTHER)))
    if kind == "local_id":
        loc = replace(loc, orders=loc.orders * 2)
    if kind == "binding":
        loc = replace(loc, bindings=loc.bindings * 2)
    if kind == "position":
        pos = PositionView(ASSET_ID, "SPY", D("1"), D("99"), D("99"), NOW)
        rem = replace(rem, positions=replace(rem.positions, records=(pos, pos)))
    assert run(loc, rem).outcome is Outcome.ERROR


@pytest.mark.parametrize("kind", ["local", "account", "orders", "positions"])
def test_freshness_uses_start_of_acquisition_not_only_completion(kind):
    loc, rem = local(), remote()
    if kind == "local":
        loc = replace(loc, captured_at=NOW - timedelta(seconds=31), orders=(), bindings=())
    else:
        obs = getattr(rem, kind)
        rem = replace(rem, **{kind: replace(obs, started_at=NOW - timedelta(seconds=31))})
    report = run(loc, rem, Scope.FULL)
    assert report.outcome is Outcome.INDETERMINATE
    assert has(report, "freshness", code=FindingCode.STALE)


def test_identity_mismatch_quarantines_all_order_comparisons():
    rem = remote()
    wrong = replace(
        rem.account, account_id=OTHER, records=(replace(rem.account.records[0], account_id=OTHER),)
    )
    report = run(rem=replace(rem, account=wrong))
    assert report.outcome is Outcome.MISMATCH
    assert has(report, "identity", code=FindingCode.ACCOUNT)
    assert not has(report, "quantity")


@pytest.mark.parametrize("kind", ["pagination", "query", "failure", "missing", "bracket"])
def test_explicit_acquisition_evidence_required(kind):
    rem = remote()
    if kind == "pagination":
        rem = replace(rem, orders_complete=False)
    if kind == "query":
        rem = replace(rem, orders=replace(rem.orders, query=None))
    if kind == "failure":
        rem = replace(rem, failures=(EndpointFailure(Endpoint.ORDERS, ReadErrorCode.RATE_LIMIT),))
    if kind == "missing":
        rem = replace(rem, orders=None)
    if kind == "bracket":
        rem = replace(rem, orders=replace(rem.orders, identity_hashes=(HASH, "b" * 64)))
    report = run(rem=rem)
    assert report.outcome is (Outcome.ERROR if kind == "failure" else Outcome.INDETERMINATE)
    if kind in ("pagination", "query", "failure", "missing"):
        assert not has(report, "quantity", Outcome.MATCHED)


@pytest.mark.parametrize(
    "field,value",
    [
        ("filled_quantity", D("NaN")),
        ("quantity", D("Infinity")),
        ("quantity", D("-1")),
        ("filled_average_price", D("-1")),
        ("status", "future-status"),
        ("symbol", "UNSUPPORTED"),
    ],
)
def test_mutated_invalid_models_rejected_with_fixed_errors(field, value):
    order = remote_order()
    object.__setattr__(order, field, value)
    report = run(rem=remote((order,)))
    assert report.outcome is Outcome.ERROR
    assert report.findings[0].code is FindingCode.INVALID


@pytest.mark.parametrize("value", ["2026-11-10T15:59:58+00:60", "not-time", "2026-11-10T15:59:58"])
def test_malformed_timestamps_fail_closed(value):
    order = remote_order()
    object.__setattr__(
        order,
        "timestamps",
        tuple((name, value if i < 3 else None) for i, name in enumerate(ORDER_TIMESTAMPS)),
    )
    assert run(rem=remote((order,))).outcome is Outcome.ERROR


@pytest.mark.parametrize(
    "compatible,quantity", [(False, "2"), (True, "2"), (True, "3"), (True, "0.5")]
)
def test_positions_compare_only_compatible_quantity_facts(compatible, quantity):
    loc = local(holdings=(Holding("SPY", 2),), holdings_at=NOW, holdings_compatible=compatible)
    rem = remote()
    pos = PositionView(ASSET_ID, "SPY", D(quantity), D("100"), D("200"), NOW)
    rem = replace(rem, positions=replace(rem.positions, records=(pos,)))
    report = run(loc, rem, Scope.FULL)
    if compatible and quantity == "2":
        assert has(report, "position_quantity", Outcome.MATCHED)
    else:
        assert report.outcome is Outcome.INDETERMINATE
    assert has(report, "balances", Outcome.INDETERMINATE)
    assert not report.account_wide_reconciled


def test_input_order_binding_is_explicit_not_mock_id_or_key_inference():
    report = run(local(bindings=()))
    assert has(report, "identity", Outcome.INDETERMINATE, FindingCode.BINDING)
    assert has(report, "presence", code=FindingCode.EXTRA_ORDER)


def test_unconsumed_local_fill_is_reported_not_imported():
    event = BrokerEvent(
        "mock-fill", 1, record().order_id, AT, OrderState.PARTIALLY_FILLED, 1, D("99")
    )
    report = run(local(events=(event,)))
    assert has(report, "local_event", Outcome.INDETERMINATE, FindingCode.LOCAL_EVENT)


def test_deterministic_frozen_report_and_safe_serialization():
    loc, rem = local(), remote()
    first = run(loc, rem)
    with localcontext() as ctx:
        ctx.prec = 2
        assert run(loc, rem) == first
        assert run(loc, rem).to_json() == first.to_json()
    with pytest.raises(FrozenInstanceError):
        first.scope = Scope.FULL
    with pytest.raises(FrozenInstanceError):
        first.findings[0].fact = "changed"
    encoded = first.to_json()
    for private in (ACCOUNT, BROKER_ID, record().order_id, "explicit-client", "local-key"):
        assert private not in encoded
    assert json.loads(encoded)["trading_authorized"] is False
    assert len(first.input_hashes) == 3
    assert json.loads(encoded)["max_age_microseconds"] == 30_000_000
    assert run(rem=remote(())).input_hashes != first.input_hashes


def durable(path, failure=FailureMode.NONE):
    core = DurablePaperCore.create(
        path,
        PaperLimits(D("1000"), D("2000"), D("2000"), ("SPY",), timedelta(seconds=30)),
        session_id="reconciliation",
        clock=lambda: NOW,
        failure=failure,
    )
    core.initialize_fresh(
        AccountState(1, 0, NOW, D("2000"), D("2000"), (), (Quote("SPY", D("100"), NOW),))
    )
    core.set_kill_switch(False)
    return core


@pytest.mark.parametrize("recovered", [False, True])
def test_read_only_capture_and_even_matched_report_cannot_enable_core(tmp_path, recovered):
    path = tmp_path / "offline.sqlite3"
    core = durable(path, FailureMode.UNCERTAIN if recovered else FailureMode.NONE)
    order = core.submit(record().intent, "key")
    if recovered:
        core.close()
        core = DurablePaperCore.open(path, clock=lambda: NOW)
    else:
        core.set_kill_switch(True)
    try:
        before = dumps(core._snapshot())
        digest = hashlib.sha256(path.read_bytes()).hexdigest()
        calls = core.mock_submit_calls
        loc = capture_local(
            core,
            account_id=ACCOUNT,
            captured_at=NOW,
            bindings=(OrderBinding(order.order_id, "explicit-client", BROKER_ID),),
        )
        report = run(loc, remote(), Scope.IDENTITY)
        assert report.outcome is Outcome.MATCHED and not report.trading_authorized
        assert core.kill_switch and core.mock_submit_calls == calls
        assert dumps(core._snapshot()) == before
        assert hashlib.sha256(path.read_bytes()).hexdigest() == digest
        assert run(loc, remote(), Scope.FULL).outcome is Outcome.INDETERMINATE
    finally:
        core.close()


def test_unresolved_absent_order_stays_explicit_and_indeterminate():
    report = run(local(record(ack=False, reason=Code.BROKER_UNCERTAIN)), remote(()))
    assert has(report, "lifecycle", Outcome.INDETERMINATE, FindingCode.UNRESOLVED)
    assert has(report, "presence", Outcome.INDETERMINATE, FindingCode.ABSENT_ORDER)


def test_client_only_binding_never_invents_broker_uuid():
    report = run(local(bindings=(OrderBinding(record().order_id, "explicit-client"),)))
    assert has(report, "identity", Outcome.INDETERMINATE, FindingCode.BINDING)


def test_recovery_incomplete_remains_a_blocking_unknown():
    report = run(local(recovery_complete=False))
    assert has(report, "recovery", Outcome.INDETERMINATE, FindingCode.RECOVERY)


@pytest.mark.parametrize("which", ["account", "orders", "positions"])
def test_errors_do_not_turn_partial_endpoint_data_into_success(which):
    endpoint = {
        "account": Endpoint.ACCOUNT,
        "orders": Endpoint.ORDERS,
        "positions": Endpoint.POSITIONS,
    }[which]
    report = run(
        rem=remote(failures=(EndpointFailure(endpoint, ReadErrorCode.AUTHENTICATION),)),
        scope=Scope.FULL,
    )
    assert report.outcome is Outcome.ERROR
    assert any(f.subject == which and f.code is FindingCode.READ_FAILED for f in report.findings)


def test_unchanged_account_hashes_do_not_prove_portfolio_atomicity():
    report = run(scope=Scope.FULL)
    assert has(report, "atomicity", Outcome.INDETERMINATE, FindingCode.NON_ATOMIC)
    assert not report.atomic and not report.account_wide_reconciled


def test_explicit_position_basis_does_not_make_old_holdings_current():
    report = run(
        local(
            holdings=(Holding("SPY", 2),),
            holdings_compatible=True,
            holdings_at=NOW - timedelta(seconds=31),
        ),
        scope=Scope.FULL,
    )
    assert has(report, "freshness", Outcome.INDETERMINATE, FindingCode.STALE)


def test_unexpected_remote_position_alert():
    rem = remote()
    pos = PositionView(ASSET_ID, "QQQ", D("1"), D("100"), D("100"), NOW)
    report = run(
        local(holdings=(), holdings_at=NOW, holdings_compatible=True),
        replace(rem, positions=replace(rem.positions, records=(pos,))),
        Scope.FULL,
    )
    assert has(report, "position_quantity", Outcome.INDETERMINATE, FindingCode.EXTRA_POSITION)


@pytest.mark.parametrize("bad", [D("NaN"), D("Infinity"), D("1e-1000000"), D("1e1000000")])
def test_local_decimal_bounds_revalidated_without_rounding(bad):
    order = record()
    object.__setattr__(order, "filled_notional", bad)
    # Construct valid container first, then adversarially replace the normally frozen member.
    loc = local()
    object.__setattr__(loc, "orders", (order,))
    assert run(loc).outcome is Outcome.ERROR


@pytest.mark.parametrize("which", ["remote", "local", "evaluation"])
def test_future_or_naive_timestamps_are_not_fresh_evidence(which):
    loc, rem = local(), remote()
    if which == "remote":
        rem = replace(rem, account=replace(rem.account, completed_at=NOW + timedelta(seconds=1)))
    if which == "local":
        loc = replace(loc, captured_at=NOW + timedelta(seconds=1))
    if which == "evaluation":
        report = reconcile(loc, rem, evaluated_at=NOW.replace(tzinfo=None))
    else:
        report = run(loc, rem)
    assert report.outcome is Outcome.ERROR


def test_records_outside_the_declared_query_are_invalid():
    rem = remote()
    report = run(
        rem=replace(
            rem, orders=replace(rem.orders, query=OrdersQuery(after=NOW - timedelta(seconds=1)))
        )
    )
    assert report.outcome is Outcome.ERROR


def test_policy_is_auditable_and_bound_to_evidence():
    a = run(scope=Scope.IDENTITY)
    b = reconcile(
        local(),
        remote(),
        evaluated_at=NOW,
        policy=ReconciliationPolicy(timedelta(seconds=60), Scope.IDENTITY),
    )
    assert a.outcome is b.outcome is Outcome.MATCHED
    assert a.input_hashes[:2] == b.input_hashes[:2]
    assert a.input_hashes[2] != b.input_hashes[2]
    assert json.loads(b.to_json())["max_age_microseconds"] == 60_000_000


def test_report_collections_are_immutable_by_contract():
    from alphaforge.paper.readonly_models import ReadOnlyError
    from alphaforge.paper.reconciliation_models import ReconciliationReport

    with pytest.raises(ReadOnlyError):
        ReconciliationReport(NOW, Scope.FULL, [])


def history_event(sequence, state, filled, *, price=None, fee="0", at=AT):
    """Existing MockBroker semantics: fill price and fee are incremental execution details."""
    return BrokerEvent(
        f"history-{sequence}",
        sequence,
        record().order_id,
        at,
        state,
        filled,
        D(price) if price is not None else None,
        D(fee),
    )


@pytest.mark.parametrize(
    "case", ["quantity_regression", "terminal_reopened", "predates_order", "wrong_notional"]
)
def test_astra_local_history_contradictions_are_errors(case):
    order = record(OrderState.PARTIALLY_FILLED, filled=2, notional="201.010")
    order = replace(order, intent=replace(order.intent, limit_price=D("101")))
    ack = history_event(1, OrderState.SUBMITTED, 0)
    last = history_event(3, OrderState.PARTIALLY_FILLED, 2, price="100.505")
    if case == "quantity_regression":
        events = (ack, history_event(2, OrderState.PARTIALLY_FILLED, 3, price="100.505"), last)
    elif case == "terminal_reopened":
        events = (ack, history_event(2, OrderState.CANCELED, 0), last)
    elif case == "predates_order":
        events = (
            history_event(1, OrderState.SUBMITTED, 0, at=AT - timedelta(seconds=2)),
            history_event(
                2, OrderState.PARTIALLY_FILLED, 2, price="100.505", at=AT - timedelta(seconds=1)
            ),
        )
    else:
        # Independent expected amount: two shares * 99 = 198, not 201.010.
        events = (ack, history_event(2, OrderState.PARTIALLY_FILLED, 2, price="99"))
    report = run(
        local(order, events=events),
        remote((remote_order(RemoteOrderStatus.PARTIALLY_FILLED, filled="2", average="100.505"),)),
    )
    assert report.outcome is Outcome.ERROR
    assert report.findings[0].code is FindingCode.INVALID
    assert not any(f.outcome is Outcome.MATCHED for f in report.findings)
    assert not report.trading_authorized


@pytest.mark.parametrize("ending", ["partial", "filled", "canceled", "submitted", "rejected"])
def test_valid_history_recomputes_incremental_fills_and_fees(ending):
    ack = history_event(1, OrderState.SUBMITTED, 0)
    # Hand calculation: 99.123456 + 98.654321 = 197.777777, fees .01 + .02 = .03.
    events = (
        ack,
        history_event(2, OrderState.PARTIALLY_FILLED, 1, price="99.123456", fee="0.01"),
        history_event(3, OrderState.PARTIALLY_FILLED, 2, price="98.654321", fee="0.02"),
    )
    state, status, filled, notional, fees, average = (
        OrderState.PARTIALLY_FILLED,
        RemoteOrderStatus.PARTIALLY_FILLED,
        2,
        "197.777777",
        "0.03",
        "98.8888885",
    )
    if ending == "filled":
        events += (history_event(4, OrderState.FILLED, 4, price="97.000001", fee="0.03"),)
        state, status, filled = OrderState.FILLED, RemoteOrderStatus.FILLED, 4
        # Remaining two shares contribute 194.000002; fee sum is .06.
        notional, fees, average = "391.777779", "0.06", "97.94444475"
    elif ending == "canceled":
        events += (history_event(4, OrderState.CANCELED, 2),)
        state, status = OrderState.CANCELED, RemoteOrderStatus.CANCELED
    elif ending in ("submitted", "rejected"):
        state, status = (
            (OrderState.SUBMITTED, RemoteOrderStatus.ACCEPTED)
            if ending == "submitted"
            else (OrderState.REJECTED, RemoteOrderStatus.REJECTED)
        )
        events = (history_event(1, state, 0),)
        filled, notional, fees, average = 0, "0", "0", None
    order = replace(record(state, filled=filled, notional=notional), fees=D(fees))
    report = run(
        local(order, events=events),
        remote((remote_order(status, filled=str(filled), average=average),)),
    )
    assert report.outcome is Outcome.INDETERMINATE
    assert has(report, "local_history", Outcome.MATCHED)
    assert has(report, "fill_average", Outcome.MATCHED)
    assert has(report, "fees", Outcome.INDETERMINATE)  # Remote fees are still absent.
    assert not report.trading_authorized


@pytest.mark.parametrize(
    "case",
    [
        "duplicate",
        "duplicate_id",
        "duplicate_sequence",
        "sequence_order",
        "time_order",
        "too_many",
        "false_filled",
        "false_partial",
        "duplicate_fill",
        "repeated_ack",
        "after_filled",
        "after_rejected",
        "cancel_quantity",
        "price_limit",
        "fee_budget",
        "snapshot_fee",
        "snapshot_notional",
        "acknowledgement",
        "impossible_prefix",
    ],
)
def test_invalid_history_never_leaves_matched_findings(case):
    order = record(OrderState.PARTIALLY_FILLED, filled=2, notional="198")
    ack = history_event(1, OrderState.SUBMITTED, 0)
    fill = history_event(2, OrderState.PARTIALLY_FILLED, 2, price="99")
    events = (ack, fill)
    if case == "duplicate":
        events += (fill,)
    elif case == "duplicate_id":
        events += (replace(fill, sequence=3),)
    elif case == "duplicate_sequence":
        events += (replace(fill, event_id="other-event"),)
    elif case == "sequence_order":
        events = (fill, ack)
    elif case == "time_order":
        events = (replace(ack, occurred_at=NOW), fill)
    elif case == "too_many":
        events = (ack, replace(fill, cumulative_quantity=5))
    elif case == "false_filled":
        events = (ack, replace(fill, state=OrderState.FILLED))
    elif case == "false_partial":
        events = (ack, replace(fill, cumulative_quantity=4))
    elif case == "duplicate_fill":
        events += (replace(fill, event_id="another-fill", sequence=3),)
    elif case == "repeated_ack":
        events = (ack, replace(ack, event_id="another-ack", sequence=2))
    elif case == "after_filled":
        events = (
            ack,
            history_event(2, OrderState.FILLED, 4, price="99"),
            history_event(3, OrderState.CANCELED, 3),
        )
    elif case == "after_rejected":
        events = (history_event(1, OrderState.REJECTED, 0), fill)
    elif case == "cancel_quantity":
        events += (history_event(3, OrderState.CANCELED, 3),)
    elif case == "price_limit":
        events = (ack, replace(fill, fill_price=D("101")))
    elif case == "fee_budget":
        events = (ack, replace(fill, fee=D("2.01")))
    elif case == "snapshot_fee":
        order = replace(order, fees=D("0.01"))
    elif case == "snapshot_notional":
        order = replace(order, filled_notional=D("198.000001"))
    elif case == "acknowledgement":
        order = record(OrderState.REJECTED, ack=False, reason=Code.STALE_STATE)
        events = (history_event(1, OrderState.REJECTED, 0),)
    elif case == "impossible_prefix":
        events = (ack, replace(fill, cumulative_quantity=3))
    report = run(local(order, events=events))
    assert report.outcome is Outcome.ERROR
    assert not any(f.outcome is Outcome.MATCHED for f in report.findings)
    assert not report.trading_authorized


@pytest.mark.parametrize(
    "case", ["missing", "legacy_suffix", "gap", "missing_tail", "missing_cancel", "other_order_gap"]
)
def test_incomplete_history_is_explicit_and_never_reconstructed(case):
    order = record(OrderState.PARTIALLY_FILLED, filled=2, notional="198")
    ack = history_event(1, OrderState.SUBMITTED, 0)
    fill = history_event(2, OrderState.PARTIALLY_FILLED, 2, price="99")
    events = ()
    if case == "legacy_suffix":
        events = (replace(fill, sequence=5),)
    elif case == "gap":
        events = (ack, replace(fill, sequence=3, fill_price=D("98")))
    elif case == "missing_tail":
        events = (ack, replace(fill, cumulative_quantity=1))
    elif case == "missing_cancel":
        events = (ack, fill)
        order = replace(order, state=OrderState.CANCELED)
    elif case == "other_order_gap":
        # A gap could contain this order's execution, even if the caller says it was another order.
        events = (ack, replace(fill, sequence=4, fill_price=D("98")))
    report = run(local(order, events=events))
    assert report.outcome is Outcome.INDETERMINATE
    assert has(report, "local_history", Outcome.INDETERMINATE, FindingCode.HISTORY)
    assert not has(report, "local_history", Outcome.MATCHED)
    assert not report.trading_authorized


def test_global_interleaving_does_not_create_a_false_per_order_gap():
    first = record(OrderState.PARTIALLY_FILLED, filled=2, notional="198")
    second = replace(record(), order_id="second", idempotency_key="second-key")
    events = (
        history_event(1, OrderState.SUBMITTED, 0),
        replace(history_event(2, OrderState.SUBMITTED, 0), order_id="second"),
        history_event(3, OrderState.PARTIALLY_FILLED, 2, price="99"),
    )
    report = run(local(first, orders=(first, second), events=events))
    assert report.outcome is Outcome.INDETERMINATE
    assert (
        sum(f.fact == "local_history" and f.outcome is Outcome.MATCHED for f in report.findings)
        == 2
    )


@pytest.mark.parametrize("snapshot", ["before_ack", "before_fill", "before_cancel"])
def test_valid_unconsumed_events_are_unknown_and_not_imported(snapshot):
    ack = history_event(1, OrderState.SUBMITTED, 0)
    fill = history_event(2, OrderState.PARTIALLY_FILLED, 2, price="99")
    events = (ack, fill)
    order = record(
        ack=snapshot != "before_ack",
        reason=Code.BROKER_UNCERTAIN if snapshot == "before_ack" else Code.SUBMITTED,
    )
    if snapshot == "before_cancel":
        order = record(OrderState.PARTIALLY_FILLED, filled=2, notional="198")
        events += (history_event(3, OrderState.CANCELED, 2),)
    loc = local(order, events=events)
    before = dumps(loc.orders)
    report = run(loc)
    assert report.outcome is Outcome.INDETERMINATE
    assert has(report, "local_history", Outcome.INDETERMINATE)
    if snapshot != "before_ack":
        assert has(report, "local_event", Outcome.INDETERMINATE)
    assert not has(report, "lifecycle", Outcome.MATCHED)
    assert not has(report, "fill_average", Outcome.MATCHED)
    assert dumps(loc.orders) == before


def test_history_arithmetic_ignores_low_precision_and_rounding_traps():
    from decimal import ROUND_DOWN, Inexact

    base = record()
    order = replace(
        base,
        state=OrderState.PARTIALLY_FILLED,
        filled_quantity=999999999,
        filled_notional=D("1499.999998"),
        intent=replace(base.intent, request=OrderRequest("SPY", Side.BUY, 1000000000)),
    )
    events = (
        history_event(1, OrderState.SUBMITTED, 0),
        history_event(2, OrderState.PARTIALLY_FILLED, 500000000, price="0.000001"),
        history_event(3, OrderState.PARTIALLY_FILLED, 999999999, price="0.000002"),
    )
    loc = local(order, events=events)
    rem = remote(
        (
            remote_order(
                RemoteOrderStatus.PARTIALLY_FILLED,
                quantity=D(1000000000),
                filled="999999999",
                average="0.0000015",
            ),
        )
    )
    expected = run(loc, rem)
    assert has(expected, "local_history", Outcome.MATCHED)
    assert has(expected, "fill_average", Outcome.INDETERMINATE)
    with localcontext() as context:
        context.prec = 2
        context.rounding = ROUND_DOWN
        context.traps[Inexact] = True
        assert run(loc, rem).to_json() == expected.to_json()
    # A one-microdollar aggregate error must survive validation even in a hostile context.
    invalid = replace(loc, orders=(replace(order, filled_notional=D("1499.999999")),))
    with localcontext() as context:
        context.prec = 2
        assert run(invalid, rem).outcome is Outcome.ERROR


def test_snapshot_fact_matches_do_not_certify_missing_execution_history():
    report = run()
    assert has(report, "lifecycle", Outcome.MATCHED)  # Equality of supplied snapshot fields only.
    assert has(report, "local_history", Outcome.INDETERMINATE, FindingCode.HISTORY)
    assert report.outcome is Outcome.INDETERMINATE
    assert not report.account_wide_reconciled and not report.trading_authorized


def test_incomplete_history_still_rejects_a_provably_excessive_incremental_fee():
    order = record(OrderState.PARTIALLY_FILLED, filled=2, notional="198")
    events = (history_event(5, OrderState.PARTIALLY_FILLED, 2, price="99", fee="2.01"),)
    assert run(local(order, events=events)).outcome is Outcome.ERROR


@pytest.mark.parametrize("recovered", [False, True])
def test_actual_durable_fill_history_is_checked_without_writes(tmp_path, recovered):
    path = tmp_path / "history.sqlite3"
    core = durable(path)
    order = core.submit(record().intent, "history-key")
    first = core.mock_fill(order.order_id, 1, D("99.123456"), D("0.01"), NOW)
    core.receive(first)
    second = core.mock_fill(order.order_id, 1, D("98.654321"), D("0.02"), NOW)
    core.receive(second)
    if recovered:
        core.close()
        core = DurablePaperCore.open(path, clock=lambda: NOW)
    else:
        core.set_kill_switch(True)
    try:
        before = dumps(core._snapshot())
        files = {
            p.name: hashlib.sha256(p.read_bytes()).hexdigest()
            for p in tmp_path.iterdir()
            if p.is_file()
        }
        calls = core.mock_submit_calls
        loc = capture_local(
            core,
            account_id=ACCOUNT,
            captured_at=NOW,
            bindings=(OrderBinding(order.order_id, "explicit-client", BROKER_ID),),
        )
        report = run(
            loc,
            remote(
                (
                    remote_order(
                        RemoteOrderStatus.PARTIALLY_FILLED, filled="2", average="98.8888885"
                    ),
                )
            ),
        )
        assert has(report, "local_history", Outcome.MATCHED)
        assert has(report, "fill_average", Outcome.MATCHED)
        assert loc.orders[0].filled_notional == D("197.777777")
        assert loc.orders[0].fees == D("0.03")
        assert loc.orders[0].reserved_cash == D("200")
        assert loc.orders[0].reserved_fees == D("1.97")
        assert report.outcome is Outcome.INDETERMINATE and not report.trading_authorized
        assert core.kill_switch and core.mock_submit_calls == calls == 1
        assert dumps(core._snapshot()) == before
        assert {
            p.name: hashlib.sha256(p.read_bytes()).hexdigest()
            for p in tmp_path.iterdir()
            if p.is_file()
        } == files
    finally:
        core.close()


@pytest.mark.parametrize("field", ["fill_price", "fee"])
def test_legacy_event_missing_required_detail_is_not_silently_defaulted(field):
    order = record(OrderState.PARTIALLY_FILLED, filled=2, notional="198")
    event = history_event(5, OrderState.PARTIALLY_FILLED, 2, price="99")
    loc = local(order, events=(event,))
    # A legacy deserializer/mutation must not turn a missing price or fee into zero.
    object.__setattr__(event, field, None)
    report = run(loc)
    assert report.outcome is Outcome.ERROR
    assert not any(f.outcome is Outcome.MATCHED for f in report.findings)


@pytest.mark.parametrize(
    "case", ["terminal_snapshot_loses_shares", "snapshot_after_broker_rejection"]
)
def test_complete_history_cannot_support_an_impossible_terminal_prefix(case):
    if case == "terminal_snapshot_loses_shares":
        order = record(OrderState.CANCELED, filled=2, notional="198")
        events = (
            history_event(1, OrderState.SUBMITTED, 0),
            history_event(2, OrderState.PARTIALLY_FILLED, 3, price="99"),
        )
    else:
        order = record(OrderState.PARTIALLY_FILLED, filled=2, notional="198")
        events = (history_event(1, OrderState.REJECTED, 0),)
    report = run(local(order, events=events))
    assert report.outcome is Outcome.ERROR
    assert not any(f.outcome is Outcome.MATCHED for f in report.findings)


@pytest.mark.parametrize("contradiction", ["notional", "fees"])
def test_astra_truncated_prefix_lower_bound_contradictions(contradiction):
    # Independently known prefix: one execution costs $100 and charges $.50.
    events = (
        history_event(1, OrderState.SUBMITTED, 0),
        history_event(2, OrderState.PARTIALLY_FILLED, 1, price="100", fee="0.50"),
    )
    amount, fees, average = (
        ("99", "0.50", "24.75") if contradiction == "notional" else ("400", "0.25", "100")
    )
    order = replace(record(OrderState.FILLED, filled=4, notional=amount), fees=D(fees))
    report = run(
        local(order, events=events),
        remote((remote_order(RemoteOrderStatus.FILLED, filled="4", average=average),)),
    )
    assert report.outcome is Outcome.ERROR
    assert report.findings[0].code is FindingCode.INVALID
    assert not any(f.outcome is Outcome.MATCHED for f in report.findings)
    assert not report.trading_authorized


def lower_bound_history(form):
    ack = history_event(1, OrderState.SUBMITTED, 0)
    if form == "prefix":
        return (ack, history_event(2, OrderState.PARTIALLY_FILLED, 1, price="100", fee="0.50"))
    if form == "suffix":
        return (history_event(5, OrderState.PARTIALLY_FILLED, 3, price="100", fee="0.50"),)
    if form == "gap":
        return (ack, history_event(3, OrderState.PARTIALLY_FILLED, 3, price="100", fee="0.50"))
    return (
        ack,
        history_event(3, OrderState.PARTIALLY_FILLED, 2, price="1", fee="0.01"),
        history_event(4, OrderState.FILLED, 4, price="100", fee="0.49"),
    )


@pytest.mark.parametrize("form", ["suffix", "gap", "after_gap"])
@pytest.mark.parametrize("contradiction", ["notional", "fees"])
def test_provable_execution_lower_bounds_survive_missing_predecessors(form, contradiction):
    # A suffix/gap still proves at least one share at the recorded execution price.
    # After a gap, consecutive cumulative quantities 2 -> 4 prove exactly two shares.
    amount = "199" if form == "after_gap" else "99"
    if contradiction == "fees":
        amount = "400"
    fees = "0.25" if contradiction == "fees" else "0.50"
    order = replace(record(OrderState.FILLED, filled=4, notional=amount), fees=D(fees))
    report = run(local(order, events=lower_bound_history(form)))
    assert report.outcome is Outcome.ERROR
    assert not any(f.outcome is Outcome.MATCHED for f in report.findings)


@pytest.mark.parametrize("form", ["prefix", "suffix", "gap", "after_gap"])
def test_unknown_execution_deltas_are_not_replaced_with_cumulative_quantity(form):
    # Possible independent histories: a single $100 execution, other shares at $.000001;
    # or known $1 and 2*$100 executions plus one $.000001 share after a sequence gap.
    amount = "201.000001" if form == "after_gap" else "100.000003"
    order = replace(record(OrderState.FILLED, filled=4, notional=amount), fees=D("0.50"))
    report = run(local(order, events=lower_bound_history(form)))
    assert report.outcome is Outcome.INDETERMINATE
    assert has(report, "local_history", Outcome.INDETERMINATE)
    assert has(report, "fees", Outcome.INDETERMINATE)
    assert not has(report, "local_history", Outcome.MATCHED)
    assert not report.trading_authorized


@pytest.mark.parametrize("side", [Side.BUY, Side.SELL])
@pytest.mark.parametrize("contradiction", [False, True])
def test_lower_bound_is_unsigned_gross_notional_not_signed_cash_or_net_proceeds(
    side, contradiction
):
    # Prices may fall from $100 to $1: 100 + 3*1 = 103 remains valid for either side.
    # SELL has a $1 limit, BUY a $100 limit; no cash/position balance enters the check.
    order = replace(
        record(OrderState.FILLED, filled=4, notional="99" if contradiction else "103"),
        fees=D("0.50"),
    )
    order = replace(
        order,
        intent=replace(
            order.intent,
            request=OrderRequest("SPY", side, 4),
            limit_price=D("1" if side is Side.SELL else "100"),
        ),
    )
    rem = remote(
        (
            remote_order(
                RemoteOrderStatus.FILLED,
                filled="4",
                average="24.75" if contradiction else "25.75",
                side=side.value,
            ),
        )
    )
    report = run(local(order, events=lower_bound_history("prefix")), rem)
    assert report.outcome is (Outcome.ERROR if contradiction else Outcome.INDETERMINATE)


def test_later_unconsumed_executions_do_not_raise_the_earlier_snapshot_bound():
    order = record(OrderState.PARTIALLY_FILLED, filled=1, notional="1")
    events = (
        history_event(1, OrderState.SUBMITTED, 0),
        history_event(2, OrderState.PARTIALLY_FILLED, 1, price="1"),
        history_event(3, OrderState.PARTIALLY_FILLED, 3, price="100", fee="1"),
    )
    report = run(local(order, events=events))
    assert report.outcome is Outcome.INDETERMINATE
    assert has(report, "local_event", Outcome.INDETERMINATE)
    assert not has(report, "fill_average", Outcome.MATCHED)


def test_distinct_execution_fees_are_known_even_when_execution_quantities_are_not():
    events = (
        history_event(5, OrderState.PARTIALLY_FILLED, 2, price="100", fee="0.25"),
        history_event(7, OrderState.PARTIALLY_FILLED, 3, price="100", fee="0.30"),
    )
    # Both execution charges are known: .25 + .30 = .55, regardless of missing prices.
    order = replace(record(OrderState.FILLED, filled=4, notional="400"), fees=D("0.50"))
    assert run(local(order, events=events)).outcome is Outcome.ERROR


def test_cumulative_status_update_is_not_counted_as_a_second_execution():
    order = replace(record(OrderState.CANCELED, filled=1, notional="100"), fees=D("0.50"))
    events = lower_bound_history("prefix") + (history_event(3, OrderState.CANCELED, 1),)
    report = run(local(order, events=events))
    assert has(report, "local_history", Outcome.MATCHED)
    assert report.outcome is Outcome.INDETERMINATE
    # An apparent repeated fill is not a supported cumulative-only status notification.
    duplicate = events[:2] + (history_event(3, OrderState.PARTIALLY_FILLED, 1, price="100"),)
    assert run(local(order, events=duplicate)).outcome is Outcome.ERROR


@pytest.mark.parametrize(
    "unsupported", ["missing_fee", "rebate", "correction_state", "price_correction"]
)
def test_unsupported_fee_and_correction_semantics_are_never_coerced(unsupported):
    order = replace(record(OrderState.FILLED, filled=4, notional="400"), fees=D("0.50"))
    events = lower_bound_history("prefix")
    loc = local(order, events=events)
    if unsupported == "missing_fee":
        object.__setattr__(events[-1], "fee", None)
    elif unsupported == "rebate":
        object.__setattr__(events[-1], "fee", D("-0.50"))
    elif unsupported == "correction_state":
        object.__setattr__(events[-1], "state", "CORRECTED")
    else:
        # Same cumulative qty with a revised price is an unsupported correction,
        # not a new distinct execution. Real correction support requires a new contract.
        loc = replace(
            loc, events=events + (history_event(3, OrderState.PARTIALLY_FILLED, 1, price="99"),)
        )
    report = run(loc)
    assert report.outcome is Outcome.ERROR
    assert not any(f.outcome is Outcome.MATCHED for f in report.findings)


@pytest.mark.parametrize("valid", [False, True])
def test_lower_bound_minimum_tick_is_exact_under_low_decimal_precision(valid):
    from decimal import Inexact

    # One known share at 99.123456 plus three unknown whole-share fills:
    # the model's six-decimal positive price minimum gives a bound of 99.123459.
    amount = "99.123459" if valid else "99.123458"
    order = replace(record(OrderState.FILLED, filled=4, notional=amount), fees=D("0.50"))
    events = (
        history_event(1, OrderState.SUBMITTED, 0),
        history_event(2, OrderState.PARTIALLY_FILLED, 1, price="99.123456", fee="0.50"),
    )
    loc = local(order, events=events)
    expected = run(loc)
    assert expected.outcome is (Outcome.INDETERMINATE if valid else Outcome.ERROR)
    with localcontext() as context:
        context.prec = 2
        context.traps[Inexact] = True
        assert run(loc).to_json() == expected.to_json()
