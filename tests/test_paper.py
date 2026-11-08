"""Authored offline orders/accounts; independent amounts, no credentials or network."""

import json
import socket
from concurrent.futures import ThreadPoolExecutor
from dataclasses import FrozenInstanceError, replace
from datetime import UTC, datetime, timedelta
from decimal import Decimal, localcontext
from pathlib import Path
from types import SimpleNamespace

import pytest

from alphaforge.backtesting.engine import BacktestEngine
from alphaforge.backtesting.models import (
    UNIVERSE,
    BacktestError,
    DataSource,
    Fill,
    Order,
    OrderRequest,
    PriceBasis,
    Side,
)
from alphaforge.backtesting.portfolio import Portfolio
from alphaforge.paper import (
    AccountState,
    BrokerEvent,
    Code,
    FailureMode,
    Holding,
    MockBroker,
    OfflinePaperCore,
    OrderIntent,
    OrderState,
    PaperError,
    PaperLimits,
    Quote,
)

D = Decimal
CAPITAL, PRICE, FEE = D("2000"), D("100"), D("0")
NOW = datetime(2026, 11, 9, 15, tzinfo=UTC)  # An authored timestamp, not market evidence.


class Clock:
    def __init__(self):
        self.at = NOW

    def __call__(self):
        return self.at


def limits(**changes):
    values = dict(
        max_order_notional=D("2000"),
        max_position_exposure=D("1000"),
        max_gross_exposure=D("1500"),
        allowed_symbols=UNIVERSE,
        max_state_age=timedelta(seconds=30),
    )
    return PaperLimits(**(values | changes))


def quotes(at=NOW):
    return tuple(Quote(symbol, D("100"), at) for symbol in UNIVERSE)


def state(
    *, revision=1, sequence=0, at=NOW, cash=CAPITAL, buying_power=None, holdings=(), marks=None
):
    return AccountState(
        revision,
        sequence,
        at,
        cash,
        cash if buying_power is None else buying_power,
        holdings,
        quotes(at) if marks is None else marks,
    )


def intent(shares=1, symbol="SPY", side=Side.BUY, limit=PRICE, fee=FEE):
    return OrderIntent(OrderRequest(symbol, side, shares), limit, fee)


def setup(
    *, account=None, policy=None, failure=FailureMode.NONE, initialized=True, session="fixture"
):
    clock, broker = Clock(), MockBroker(failure)
    core = OfflinePaperCore(
        broker, limits() if policy is None else policy, session_id=session, clock=clock
    )
    if initialized:
        core.initialize_fresh(state() if account is None else account)
        core.set_kill_switch(False)
    return SimpleNamespace(core=core, broker=broker, clock=clock)


def assert_error(code, function, *args, **kwargs):
    with pytest.raises(PaperError) as error:
        function(*args, **kwargs)
    assert error.value.code == code


def test_explicit_initialization_kill_and_unknown_state():
    k = setup(initialized=False)
    assert k.core.kill_switch and k.core.recovery_required
    assert_error(Code.RECOVERY_REQUIRED, k.core.set_kill_switch, False)
    rejected = k.core.submit(intent(), "premature")
    assert rejected.state == OrderState.REJECTED and k.broker.submit_calls == 0
    k.core.initialize_fresh(state())
    k.core.set_kill_switch(False)
    assert k.core.submit(intent(), "ready").state == OrderState.SUBMITTED


def test_whole_lifecycle_partial_fills_and_independent_ledger_reconciliation():
    k, ledger = setup(), Portfolio(D("2000"))
    order = k.core.submit(intent(4, fee=D("1")), "purchase")
    events = []
    for shares, execution, fee in [(1, "99", "0.25"), (2, "100", "0.50"), (1, "98", "0.25")]:
        event = k.broker.fill(order.order_id, shares, D(execution), D(fee), NOW)
        events.append(event)
        updated = k.core.receive(event)
        ledger_order = Order(
            event.event_id,
            OrderRequest("SPY", Side.BUY, shares),
            NOW.date() - timedelta(days=1),
            NOW.date(),
        )
        ledger.apply_fill(Fill(ledger_order, NOW.date(), D("100"), D(execution), D(fee)))
    assert updated.state == OrderState.FILLED
    assert (updated.filled_quantity, updated.filled_notional, updated.fees) == (4, D("397"), D("1"))
    # Hand calculation: 2000 - (99 + 200 + 98) - 1 = 1602; basis 398;
    # four shares marked at 100 => equity 2002 and unrealized P&L 2.
    snapshot = ledger.snapshot(NOW.date(), {"SPY": D("100")})
    assert snapshot.cash == D("1602") and snapshot.equity == D("2002")
    assert snapshot.unrealized_pnl == D("2") and snapshot.realized_pnl == 0
    assert ledger.positions["SPY"].total_cost == D("398")
    denied = k.core.submit(intent(), "no-snapshot")
    assert denied.reason == Code.ACCOUNT_UNKNOWN and k.broker.submit_calls == 1
    account = AccountState.from_portfolio(
        ledger,
        session=NOW.date(),
        revision=2,
        through_sequence=k.broker.sequence,
        observed_at=NOW,
        buying_power=D("1602"),
        quotes=quotes(),
    )
    k.core.update_account(account)
    assert k.core.submit(intent(), "after-reconcile").state == OrderState.SUBMITTED
    assert k.core.receive(events[-1]).filled_quantity == 4  # Old replay cannot downgrade state.
    sequence = [
        e.order.state for e in k.core.audit if e.order and e.order.order_id == order.order_id
    ]
    assert sequence[:6] == [
        OrderState.CREATED,
        OrderState.SUBMITTED,
        OrderState.SUBMITTED,
        OrderState.PARTIALLY_FILLED,
        OrderState.PARTIALLY_FILLED,
        OrderState.FILLED,
    ]


def test_key_replay_conflict_and_terminal_identity():
    k = setup()
    order = k.core.submit(intent(), "stable-client-key")
    assert k.core.submit(intent(), "stable-client-key") == order
    assert_error(Code.KEY_CONFLICT, k.core.submit, intent(2), "stable-client-key")
    event = k.broker.fill(order.order_id, 1, D("100"), D("0"), NOW)
    completed = k.core.receive(event)
    assert k.core.submit(intent(), "stable-client-key") == completed
    assert k.core.receive(event) == completed
    assert k.broker.submit_calls == 1 and len(k.broker.events) == 2


def test_duplicate_keys_are_atomic_with_concurrent_callers():
    k = setup()
    with ThreadPoolExecutor(max_workers=8) as pool:
        results = list(pool.map(lambda _: k.core.submit(intent(), "one-key"), range(40)))
    assert len({r.order_id for r in results}) == 1
    assert k.broker.submit_calls == 1


def test_concurrent_distinct_orders_cannot_over_reserve_cash():
    k = setup(policy=limits(max_position_exposure=D("3000"), max_gross_exposure=D("3000")))
    with ThreadPoolExecutor(max_workers=8) as pool:
        results = list(pool.map(lambda n: k.core.submit(intent(), f"order-{n}"), range(30)))
    assert sum(r.state == OrderState.SUBMITTED for r in results) == 20
    assert sum(r.reason == Code.BUYING_POWER for r in results) == 10
    assert k.broker.submit_calls == 20


@pytest.mark.parametrize(
    "policy,proposal,code",
    [
        (limits(), intent(21), Code.ORDER_LIMIT),
        (limits(), intent(11), Code.POSITION_LIMIT),
        (limits(max_position_exposure=D("2000")), intent(16), Code.GROSS_LIMIT),
        (limits(allowed_symbols=("SPY",)), intent(symbol="QQQ"), Code.SYMBOL),
        (limits(), intent(symbol="BTC"), Code.SYMBOL),
    ],
)
def test_risk_rejects_before_broker_acceptance(policy, proposal, code):
    k = setup(policy=policy)
    rejected = k.core.submit(proposal, "denied")
    assert rejected.state == OrderState.REJECTED and rejected.reason == code
    assert k.broker.submit_calls == 0 and not k.broker.events
    assert k.core.submit(proposal, "denied") == rejected


def test_pending_multi_asset_buys_count_toward_all_exposures():
    k = setup()
    assert k.core.submit(intent(6, fee=D("1")), "spy").state == OrderState.SUBMITTED
    assert k.core.submit(intent(5), "spy-over").reason == Code.POSITION_LIMIT
    assert k.core.submit(intent(10, symbol="QQQ"), "gross-over").reason == Code.GROSS_LIMIT
    assert k.core.submit(intent(4, symbol="QQQ"), "qqq").state == OrderState.SUBMITTED
    assert k.broker.submit_calls == 2


def test_declared_buying_power_and_fees_are_reserved():
    k = setup(account=state(buying_power=D("250")))
    assert k.core.submit(intent(2, fee=D("10")), "first").state == OrderState.SUBMITTED
    assert k.core.submit(intent(1), "second").reason == Code.BUYING_POWER
    k.core.cancel(k.core.orders[0].order_id)
    assert k.core.submit(intent(1), "released").state == OrderState.SUBMITTED


def test_partial_fill_reserves_only_remaining_shares_and_unpaid_fee_budget():
    k = setup(policy=limits(max_position_exposure=D("3000"), max_gross_exposure=D("3000")))
    order = k.core.submit(intent(4, fee=D("1")), "first")
    k.core.receive(k.broker.fill(order.order_id, 1, D("99"), D("0.25"), NOW))
    # 2000 - 99 - .25 = 1900.75; reserve 3*100 + .75, leaving exactly 1600.
    k.core.update_account(
        state(revision=2, sequence=2, cash=D("1900.75"), holdings=(Holding("SPY", 1),))
    )
    assert k.core.submit(intent(16), "exact-boundary").state == OrderState.SUBMITTED
    assert k.core.submit(intent(), "over").reason == Code.BUYING_POWER


def test_limit_premium_is_not_optimistically_marked_away():
    k = setup(policy=limits(max_position_exposure=D("1050")))
    assert k.core.submit(intent(10, limit=D("110")), "premium").reason == Code.POSITION_LIMIT


def test_existing_positions_count_and_pending_sales_do_not_lend_capacity_or_cash():
    account = state(cash=D("100"), holdings=(Holding("SPY", 10),))
    k = setup(account=account)
    sold = k.core.submit(intent(10, side=Side.SELL), "sell")
    assert sold.state == OrderState.SUBMITTED
    assert k.core.submit(intent(2, symbol="QQQ"), "buy").reason == Code.BUYING_POWER
    assert k.core.submit(intent(1, side=Side.SELL), "oversell").reason == Code.OVERSELL
    k2 = setup(
        account=state(holdings=(Holding("SPY", 5),)), policy=limits(max_gross_exposure=D("500"))
    )
    k2.core.submit(intent(5, side=Side.SELL), "sell")
    assert k2.core.submit(intent(symbol="QQQ"), "buy").reason == Code.GROSS_LIMIT


def test_passive_exposure_breach_allows_only_risk_reducing_sale():
    k = setup(
        account=state(holdings=(Holding("SPY", 5),)),
        policy=limits(max_position_exposure=D("100"), max_gross_exposure=D("100")),
    )
    assert k.core.submit(intent(symbol="QQQ"), "buy").reason == Code.GROSS_LIMIT
    assert k.core.submit(intent(1, side=Side.SELL), "reduce").state == OrderState.SUBMITTED


def test_unfilled_buys_never_supply_sellable_shares():
    k = setup()
    k.core.submit(intent(5), "buy")
    assert k.core.submit(intent(side=Side.SELL), "sell").reason == Code.OVERSELL


def test_kill_switch_does_not_cancel_orders_or_prevent_existing_fills():
    k = setup()
    order = k.core.submit(intent(2), "open")
    events = k.broker.events
    k.core.set_kill_switch(True)
    assert k.broker.events == events
    assert k.core.submit(intent(), "new").reason == Code.KILL_ON
    updated = k.core.receive(k.broker.fill(order.order_id, 1, D("100"), D("0"), NOW))
    assert updated.state == OrderState.PARTIALLY_FILLED
    assert k.core.cancel(order.order_id).state == OrderState.CANCELED
    assert k.core.cancel(order.order_id).state == OrderState.CANCELED
    assert k.broker.submit_calls == 1


@pytest.mark.parametrize("mode", [FailureMode.REJECT, FailureMode.UNCERTAIN])
def test_broker_rejection_versus_uncertain_acceptance(mode):
    k = setup(failure=mode)
    order = k.core.submit(intent(), "key")
    assert k.core.submit(intent(), "key") == order
    assert k.broker.submit_calls == 1
    if mode == FailureMode.REJECT:
        assert order.state == OrderState.REJECTED and order.reason == Code.BROKER_REJECTED
        assert not k.core.recovery_required
        assert k.core.submit(intent(), "next").state == OrderState.SUBMITTED
    else:
        assert order.state == OrderState.SUBMITTED and not order.acknowledged
        assert order.reason == Code.BROKER_UNCERTAIN
        assert len(k.broker.events) == 1  # Broker accepted before the failure.
        assert k.core.kill_switch and k.core.recovery_required
        k.core.receive(k.broker.events[0])
        assert_error(Code.RECOVERY_REQUIRED, k.core.set_kill_switch, False)
        assert k.core.submit(intent(), "next").state == OrderState.REJECTED


def test_risk_runs_before_even_a_failing_broker():
    k = setup(failure=FailureMode.UNCERTAIN)
    assert k.core.submit(intent(100), "risk").reason == Code.ORDER_LIMIT
    assert k.broker.submit_calls == 0


def test_exception_diagnostics_are_fixed_and_do_not_echo_payloads(monkeypatch):
    k = setup()

    def failure(*args):
        raise RuntimeError("dummy-secret-must-not-be-logged")

    monkeypatch.setattr(k.broker, "submit", failure)
    result = k.core.submit(intent(), "key")
    assert result.reason == Code.BROKER_UNCERTAIN
    assert "dummy-secret-must-not-be-logged" not in k.core.audit_json()
    assert json.loads(k.core.audit_json())[-1]["code"] == "broker_outcome_unknown"


def test_failed_cancel_does_not_claim_terminal_cancellation(monkeypatch):
    k = setup()
    order = k.core.submit(intent(), "key")
    real_cancel = k.broker.cancel

    def lost_response(*args):
        real_cancel(*args)
        raise OSError("synthetic-private-payload")

    monkeypatch.setattr(k.broker, "cancel", lost_response)
    updated = k.core.cancel(order.order_id)
    assert updated.state == OrderState.SUBMITTED and k.core.recovery_required
    assert updated.reason == Code.BROKER_UNCERTAIN
    assert "synthetic-private-payload" not in k.core.audit_json()


def test_unknown_or_stale_account_and_quotes_fail_closed():
    k = setup()
    k.clock.at += timedelta(seconds=31)
    assert k.core.submit(intent(), "stale").reason == Code.STALE_STATE
    k2 = setup(account=state(marks=quotes(NOW - timedelta(seconds=31))))
    assert k2.core.submit(intent(), "stale-quote").reason == Code.STALE_STATE
    k3 = setup(account=state(marks=()))
    assert k3.core.submit(intent(), "unknown-quote").reason == Code.ACCOUNT_UNKNOWN
    assert k3.broker.submit_calls == 0


def test_account_update_must_be_new_fresh_and_cover_the_event_stream():
    k = setup()
    assert_error(Code.STALE_STATE, k.core.update_account, state())
    assert_error(
        Code.STALE_STATE, k.core.update_account, state(revision=2, at=NOW + timedelta(seconds=1))
    )
    order = k.core.submit(intent(), "key")
    fill = k.broker.fill(order.order_id, 1, D("100"), D("0"), NOW)
    assert k.core.submit(intent(), "unseen-fill").reason == Code.RECOVERY_REQUIRED
    assert_error(Code.RECOVERY_REQUIRED, k.core.cancel, order.order_id)
    k.core.receive(fill)
    assert_error(Code.RECOVERY_REQUIRED, k.core.update_account, state(revision=2, sequence=1))
    k.core.update_account(
        state(revision=2, sequence=2, cash=D("1900"), holdings=(Holding("SPY", 1),))
    )
    assert k.core.submit(intent(), "fresh-key").state == OrderState.SUBMITTED


@pytest.mark.parametrize(
    "clock_value", [NOW - timedelta(seconds=1), NOW.replace(tzinfo=None), None]
)
def test_clock_regression_or_unknown_time_halts_without_inventing_a_timestamp(clock_value):
    k = setup()
    k.clock.at = clock_value
    assert_error(Code.STALE_STATE, k.core.submit, intent(), "key")
    assert k.core.kill_switch and k.core.recovery_required
    assert k.core.audit[-1].occurred_at is None
    assert k.broker.submit_calls == 0


def test_out_of_order_events_never_release_the_recovery_fence():
    k = setup()
    order = k.core.submit(intent(2), "key")
    first = k.broker.fill(order.order_id, 1, D("100"), D("0"), NOW)
    second = k.broker.fill(order.order_id, 1, D("100"), D("0"), NOW)
    assert_error(Code.INVALID_EVENT, k.core.receive, second)
    assert k.core.orders[0].filled_quantity == 0
    k.core.receive(first)
    k.core.receive(second)
    assert k.core.orders[0].state == OrderState.FILLED
    assert k.core.recovery_required and k.core.kill_switch


def test_changed_duplicate_and_forged_unbound_events_are_not_silently_ignored():
    k = setup()
    order = k.core.submit(intent(2, fee=D("1")), "key")
    event = k.broker.fill(order.order_id, 1, D("100"), D("0.25"), NOW)
    record = k.core.receive(event)
    assert_error(Code.INVALID_EVENT, k.core.receive, replace(event, fee=D("0.50")))
    assert k.core.orders[0] == record
    k2 = setup()
    order2 = k2.core.submit(intent(), "key")
    forged = BrokerEvent("forged", 2, order2.order_id, NOW, OrderState.FILLED, 1, D("100"))
    assert_error(Code.INVALID_EVENT, k2.core.receive, forged)
    assert k2.core.orders[0].filled_quantity == 0


@pytest.mark.parametrize("terminal", [OrderState.FILLED, OrderState.CANCELED, OrderState.REJECTED])
def test_terminal_states_cannot_be_reopened_even_by_a_broken_normalized_journal(terminal):
    k = setup(failure=FailureMode.REJECT if terminal == OrderState.REJECTED else FailureMode.NONE)
    order = k.core.submit(intent(2), "key")
    if terminal == OrderState.FILLED:
        k.core.receive(k.broker.fill(order.order_id, 2, D("100"), D("0"), NOW))
    elif terminal == OrderState.CANCELED:
        k.core.cancel(order.order_id)
    before = k.core.orders[0]
    bad = BrokerEvent(
        "bad-transition",
        k.broker.sequence + 1,
        order.order_id,
        NOW,
        OrderState.PARTIALLY_FILLED,
        1,
        D("100"),
    )
    k.broker._events.append(bad)  # Deliberate adapter corruption, not production access.
    assert_error(Code.INVALID_EVENT, k.core.receive, bad)
    assert k.core.orders[0] == before


def test_future_events_and_unknown_orders_halt():
    k = setup()
    order = k.core.submit(intent(), "key")
    event = k.broker.fill(order.order_id, 1, D("100"), D("0"), NOW + timedelta(seconds=1))
    assert_error(Code.INVALID_EVENT, k.core.receive, event)
    k2 = setup()
    foreign = BrokerEvent("foreign", 1, "unregistered", NOW, OrderState.SUBMITTED, 0)
    k2.broker._events.append(foreign)
    assert_error(Code.INVALID_EVENT, k2.core.receive, foreign)


@pytest.mark.parametrize("shares", [0, -1, 1.0, True, D("1"), 1_000_000_001])
def test_invalid_quantities_use_the_existing_whole_share_contract(shares):
    with pytest.raises(BacktestError):
        intent(shares)


@pytest.mark.parametrize(
    "value",
    [
        D("0"),
        D("-1"),
        D("NaN"),
        D("Infinity"),
        D("1e1000"),
        D("1e-1000"),
        D("1.0000001"),
        D("1." + "1" * 32),
        100.0,
        "100",
        True,
    ],
)
def test_invalid_or_lossy_prices_are_rejected(value):
    assert_error(Code.INVALID_INPUT, intent, limit=value)


@pytest.mark.parametrize("fee", [D("-0.01"), D("0.001"), D("NaN"), 0.0])
def test_fee_budgets_must_be_explicit_finite_cent_exact_decimals(fee):
    assert_error(Code.INVALID_INPUT, intent, fee=fee)


@pytest.mark.parametrize(
    "changes",
    [
        {"cash": D("-1")},
        {"buying_power": D("2001")},
        {"revision": True},
        {"sequence": -1},
        {"holdings": (Holding("SPY", 1),), "marks": ()},
        {"marks": (Quote("SPY", D("100"), NOW),) * 2},
        {"holdings": []},
        {"marks": quotes(NOW + timedelta(seconds=1))},
    ],
)
def test_invalid_account_states_are_not_repaired(changes):
    assert_error(Code.INVALID_INPUT, state, **changes)


def test_mock_rejects_overfill_bad_prices_and_excess_fees_without_emitting_events():
    k = setup()
    order = k.core.submit(intent(2, fee=D("1")), "key")
    for qty, execution, fee in [
        (3, D("100"), D("0")),
        (1, D("101"), D("0")),
        (1, D("100"), D("1.01")),
    ]:
        assert_error(Code.INVALID_EVENT, k.broker.fill, order.order_id, qty, execution, fee, NOW)
    assert len(k.broker.events) == 1 and k.core.orders[0].filled_quantity == 0


def test_subcent_prices_and_hostile_decimal_context_remain_exact():
    with localcontext() as context:
        context.prec = 2
        context.Emax = 3
        context.Emin = -3
        account = state(marks=tuple(Quote(s, D("1.005"), NOW) for s in UNIVERSE))
        k = setup(account=account)
        order = k.core.submit(intent(10, limit=D("1.005")), "key")
        result = k.core.receive(k.broker.fill(order.order_id, 10, D("1.005"), D("0"), NOW))
    assert result.filled_notional == D("10.050") and result.fees == 0


def test_restart_is_not_automatic_and_memory_idempotency_is_not_crash_safe():
    first = setup(session="first")
    accepted = first.core.submit(intent(), "client-key")
    assert_error(
        Code.RECOVERY_REQUIRED,
        OfflinePaperCore,
        first.broker,
        limits(),
        session_id="reattach",
        clock=Clock(),
    )
    restarted = setup(initialized=False, session="new-session")
    assert restarted.core.submit(intent(), "key").state == OrderState.REJECTED
    # An explicit NEW session has no old key journal: this is the documented limitation.
    fresh = setup(session="second")
    again = fresh.core.submit(intent(), "client-key")
    assert again.order_id != accepted.order_id
    assert first.broker.submit_calls == fresh.broker.submit_calls == 1


def test_audit_is_immutable_structured_and_deterministic():
    def run():
        k = setup()
        order = k.core.submit(intent(2, fee=D("1")), "key")
        k.core.receive(k.broker.fill(order.order_id, 1, D("99"), D("0.25"), NOW))
        k.core.set_kill_switch(True)
        k.core.cancel(order.order_id)
        return k

    left, right = run(), run()
    assert left.core.audit_json() == right.core.audit_json()
    entries = json.loads(left.core.audit_json())
    assert [e["sequence"] for e in entries] == list(range(1, len(entries) + 1))
    assert entries[0]["limits"]["max_order_notional"] == "2000"
    assert any(e["account"] and e["account"]["cash"] == "2000" for e in entries)
    with pytest.raises(FrozenInstanceError):
        left.core.orders[0].state = OrderState.CREATED


def test_no_network_credentials_broker_substitution_or_historical_authorization(monkeypatch):
    def forbidden(*args, **kwargs):
        pytest.fail("offline core must not read credentials or open network connections")

    from alphaforge.verification import alpaca

    monkeypatch.setattr(socket, "create_connection", forbidden)
    monkeypatch.setattr(socket.socket, "connect", forbidden)
    monkeypatch.setattr(alpaca, "load_credentials", forbidden)
    with monkeypatch.context() as files:
        files.setattr(Path, "open", forbidden)
        k = setup()
        order = k.core.submit(intent(), "key")
        k.core.receive(k.broker.fill(order.order_id, 1, D("100"), D("0"), NOW))

    class OtherBroker(MockBroker):
        pass

    assert_error(
        Code.INVALID_INPUT,
        OfflinePaperCore,
        OtherBroker(),
        limits(),
        session_id="not-enabled",
        clock=Clock(),
    )
    with pytest.raises(BacktestError):
        BacktestEngine().run(
            {},
            DataSource("paper", "fixture", PriceBasis.RAW, True),
            "2026-11-09",
            "2026-11-10",
            forbidden,
        )


@pytest.mark.parametrize(
    "change",
    [
        {"max_order_notional": D("0")},
        {"max_position_exposure": D("-1")},
        {"max_gross_exposure": D("NaN")},
        {"allowed_symbols": ()},
        {"allowed_symbols": ("SPY", "SPY")},
        {"allowed_symbols": ("BTC",)},
        {"allowed_symbols": (["SPY"],)},
        {"max_state_age": timedelta(0)},
        {"max_state_age": timedelta(minutes=6)},
    ],
)
def test_policy_does_not_silently_default_invalid_limits(change):
    assert_error(Code.INVALID_INPUT, limits, **change)


@pytest.mark.parametrize("key", ["", "line\nbreak", "x" * 65, None, True])
def test_invalid_identities_cannot_be_submitted_or_echoed(key):
    k = setup()
    assert_error(Code.INVALID_INPUT, k.core.submit, intent(), key)
    assert not k.core.orders and k.broker.submit_calls == 0


@pytest.mark.parametrize(
    "change",
    [
        {"filled_quantity": -1},
        {"fees": D("-0.01")},
        {"filled_notional": D("NaN")},
        {"filled_quantity": 1},
        {"state": OrderState.FILLED},
        {"acknowledged": "yes"},
    ],
)
def test_public_order_records_reject_invalid_financial_and_state_shapes(change):
    k = setup()
    record = k.core.submit(intent(), "key")
    assert_error(Code.INVALID_INPUT, replace, record, **change)


def test_projected_share_bounds_include_existing_positions_and_pending_buys():
    tiny = tuple(Quote(s, D("0.000001"), NOW) for s in UNIVERSE)
    k = setup(
        account=state(holdings=(Holding("SPY", 10**9),), marks=tiny),
        policy=limits(max_position_exposure=D("2000"), max_gross_exposure=D("3000")),
    )
    assert k.core.submit(intent(limit=D("0.000001")), "too-many").reason == Code.POSITION_LIMIT
    assert k.broker.submit_calls == 0


def test_partial_sale_can_complete_but_cannot_oversell_or_violate_limit():
    k = setup(account=state(holdings=(Holding("SPY", 3),)))
    order = k.core.submit(intent(3, side=Side.SELL, fee=D("1")), "sale")
    first = k.core.receive(k.broker.fill(order.order_id, 1, D("101"), D("0.25"), NOW))
    assert first.state == OrderState.PARTIALLY_FILLED
    assert_error(Code.INVALID_EVENT, k.broker.fill, order.order_id, 1, D("99"), D("0"), NOW)
    last = k.core.receive(k.broker.fill(order.order_id, 2, D("100"), D("0.75"), NOW))
    assert last.state == OrderState.FILLED and last.filled_notional == D("301")
    assert last.fees == D("1")
    assert_error(Code.INVALID_EVENT, k.broker.fill, order.order_id, 1, D("100"), D("0"), NOW)


def test_mock_has_its_own_process_local_key_deduplication():
    k = setup()
    order = k.core.submit(intent(), "key")
    replay = k.broker.submit(order, NOW)
    assert replay == k.broker.events[0] and len(k.broker.events) == 1
    assert_error(Code.KEY_CONFLICT, k.broker.submit, replace(order, order_id="other-id"), NOW)


def test_nonprogressing_new_fill_id_requires_reconciliation():
    k = setup()
    order = k.core.submit(intent(3), "key")
    first = k.broker.fill(order.order_id, 1, D("100"), D("0"), NOW)
    before = k.core.receive(first)
    bad = replace(first, event_id="different-id", sequence=3)
    k.broker._events.append(bad)
    assert_error(Code.INVALID_EVENT, k.core.receive, bad)
    assert k.core.orders[0] == before and k.core.recovery_required


@pytest.mark.parametrize("interrupt", [KeyboardInterrupt, SystemExit])
@pytest.mark.parametrize("operation", ["submit", "cancel"])
def test_interrupted_transport_fences_before_propagating(interrupt, operation, monkeypatch):
    k = setup()
    if operation == "cancel":
        order = k.core.submit(intent(), "key")
    method = getattr(k.broker, operation)

    def interrupted(*args):
        method(*args)  # The mock accepted/canceled before the response was lost.
        raise interrupt()

    monkeypatch.setattr(k.broker, operation, interrupted)
    with pytest.raises(interrupt):
        if operation == "submit":
            k.core.submit(intent(), "key")
        else:
            k.core.cancel(order.order_id)
    assert k.core.kill_switch and k.core.recovery_required
    assert k.core.orders[0].state == OrderState.SUBMITTED
    assert k.core.orders[0].reason == Code.BROKER_UNCERTAIN
    calls = k.broker.submit_calls
    assert k.core.submit(intent(), "new-key").state == OrderState.REJECTED
    assert k.broker.submit_calls == calls


def test_interrupted_fill_commit_cannot_leave_the_old_account_spendable():
    class InterruptedCommit(OfflinePaperCore):
        def __setattr__(self, name, value):
            if name == "_last_event_at" and self.__dict__.get("interrupt_once", False):
                self.interrupt_once = False
                raise KeyboardInterrupt()
            super().__setattr__(name, value)

    broker = MockBroker()
    core = InterruptedCommit(broker, limits(), session_id="commit-fault", clock=Clock())
    core.initialize_fresh(state())
    core.set_kill_switch(False)
    order = core.submit(intent(), "first")
    fill = broker.fill(order.order_id, 1, D("100"), D("0"), NOW)
    core.interrupt_once = True
    with pytest.raises(KeyboardInterrupt):
        core.receive(fill)
    # The journal sequence may have advanced; the pre-fill cash/holdings must still
    # be unusable. Otherwise ten more shares pass a $1000 cap with one share hidden.
    assert core.kill_switch and core.recovery_required
    assert core.submit(intent(10), "cannot-spend-old-state").state == OrderState.REJECTED
    assert broker.submit_calls == 1
