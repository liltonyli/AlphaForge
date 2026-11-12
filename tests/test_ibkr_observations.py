"""Explicitly synthetic IBKR callback fixtures; no SDK or brokerage access."""

import socket
import sys
from dataclasses import replace
from decimal import Decimal, localcontext
from itertools import repeat

import pytest

from alphaforge.ibkr.observations import (
    AccountSummary,
    AccountSummaryEnd,
    ConnectAck,
    ConnectionClosed,
    Contract,
    Error,
    Event,
    ManagedAccounts,
    ObservationError,
    OpenOrder,
    OpenOrderEnd,
    OrderStatus,
    Policy,
    Position,
    PositionEnd,
    Snapshot,
    reduce,
    replay,
)

D = Decimal
POLICY = Policy("DU1234567", 7, 41, (0, 5))  # Fictional native-format account ID.
CONTRACT = Contract(756733, "SPY", "STK", "USD", "SMART", "ARCA")
OPEN = OpenOrder(12, 5, 998877, POLICY.account, CONTRACT, "Submitted", D("3"))
STATUS = OrderStatus(12, "Submitted", D("0"), D("3"), 0.0, 998877, 0, 0.0, 5, "", 0.0)
SUMMARY = AccountSummary(41, POLICY.account, "NetLiquidation", "2000.125", "USD")
POSITION = Position(POLICY.account, CONTRACT, D("1.25"), 410.125)


def events(*callbacks):
    return tuple(Event(POLICY.generation, i, callback) for i, callback in enumerate(callbacks, 1))


def stream():
    return events(
        ConnectAck(),
        ManagedAccounts(POLICY.account),
        SUMMARY,
        OPEN,
        STATUS,
        POSITION,
        AccountSummaryEnd(41),
        OpenOrderEnd(),
        PositionEnd(),
    )


def changed(index, callback):
    source = list(stream())
    source[index] = replace(source[index], callback=callback)
    return source


def test_full_outputs_and_independent_replay():
    source = stream()
    state = Snapshot(POLICY)
    for event in source:
        previous = state
        state = reduce(state, event)
        assert previous.events == source[: event.sequence - 1]
        assert state == replay(POLICY, source[: event.sequence], complete=False)
    assert state == replay(POLICY, iter(source))
    assert state.events == source
    assert state.orders == (OPEN,)
    assert state.statuses == (STATUS,)
    assert state.positions == (POSITION,)
    assert state.summaries == (SUMMARY,)
    assert state.connected and state.managed and not state.faulted
    assert state.summary_end and state.orders_end and state.positions_end
    assert state.orders[0].orderId == 12 and state.orders[0].clientId == 5
    assert state.orders[0].permId == 998877 and state.orders[0].contract.conId == 756733
    assert state.summaries[0].value == "2000.125"
    assert state.positions[0].position == D("1.25")


def test_empty_orders_positions_are_complete_with_end_markers():
    state = replay(
        POLICY,
        events(
            ConnectAck(),
            ManagedAccounts(POLICY.account),
            SUMMARY,
            AccountSummaryEnd(41),
            OpenOrderEnd(),
            PositionEnd(),
        ),
    )
    assert state.orders == state.statuses == state.positions == ()


def test_partial_fill_progress_and_safe_native_duplicate():
    partial = replace(
        STATUS, filled=D("1"), remaining=D("2"), avgFillPrice=410.125, lastFillPrice=410.125
    )
    filled = replace(
        partial,
        status="Filled",
        filled=D("3"),
        remaining=D("0"),
        avgFillPrice=411.25,
        lastFillPrice=411.8125,
    )
    source = events(
        ConnectAck(),
        ManagedAccounts(POLICY.account),
        OPEN,
        STATUS,
        STATUS,
        partial,
        filled,
        filled,
        SUMMARY,
        AccountSummaryEnd(41),
        OpenOrderEnd(),
        PositionEnd(),
    )
    state = replay(POLICY, source)
    assert state.statuses == (filled,)
    assert len(state.events) == 12
    assert replay(POLICY, source) == state


def test_same_orderid_across_clients_keeps_native_identity():
    other = replace(OPEN, clientId=0, permId=555)
    other_status = replace(STATUS, clientId=0, permId=555)
    state = replay(
        POLICY,
        events(
            ConnectAck(),
            ManagedAccounts(POLICY.account),
            OPEN,
            other,
            STATUS,
            other_status,
            SUMMARY,
            AccountSummaryEnd(41),
            OpenOrderEnd(),
            PositionEnd(),
        ),
    )
    assert [(o.clientId, o.orderId, o.permId) for o in state.orders] == [
        (5, 12, 998877),
        (0, 12, 555),
    ]


@pytest.mark.parametrize(
    "index,callback,code",
    [
        (1, ManagedAccounts("DUFOREIGN"), "foreign_or_ambiguous_account"),
        (1, ManagedAccounts(POLICY.account + ",DUFOREIGN"), "foreign_or_ambiguous_account"),
        (1, ManagedAccounts(POLICY.account + ","), "foreign_or_ambiguous_account"),
        (2, replace(SUMMARY, account="DUFOREIGN"), "summary_identity"),
        (2, replace(SUMMARY, reqId=42), "summary_identity"),
        (2, replace(SUMMARY, currency="EUR"), "unrequested_summary"),
        (3, replace(OPEN, account="DUFOREIGN"), "foreign_order_account"),
        (3, replace(OPEN, clientId=9), "foreign_client"),
        (3, replace(OPEN, orderId=0), "invalid_integer"),
        (3, replace(OPEN, orderId=True), "invalid_integer"),
        (3, replace(OPEN, permId=0), "invalid_permid"),
        (3, replace(OPEN, parentId=1), "unsupported_parent_order"),
        (3, replace(OPEN, contract=replace(CONTRACT, secType="OPT")), "unsupported_contract"),
        (3, replace(OPEN, contract=replace(CONTRACT, symbol="AAPL")), "unsupported_contract"),
        (3, replace(OPEN, contract=replace(CONTRACT, currency="EUR")), "unsupported_contract"),
        (4, replace(STATUS, permId=555), "unknown_or_conflicting_order"),
        (4, replace(STATUS, orderId=13), "unknown_or_conflicting_order"),
        (4, replace(STATUS, clientId=0), "unknown_or_conflicting_order"),
        (4, replace(STATUS, remaining=D("2")), "quantity_conservation"),
        (4, replace(STATUS, status="Filled"), "incomplete_fill"),
        (4, replace(STATUS, status="PreSubmitted"), "status_regression"),
        (4, replace(STATUS, avgFillPrice=10.0), "fill_price_contradiction"),
        (4, replace(STATUS, mktCapPrice=10.0), "unsupported_capped_order"),
        (4, replace(STATUS, status="UNKNOWN"), "unsupported_status"),
        (5, replace(POSITION, account="DUFOREIGN"), "position_identity"),
        (6, AccountSummaryEnd(42), "summary_end_identity"),
    ],
)
def test_identity_and_semantic_rejections(index, callback, code):
    with pytest.raises(ObservationError, match=f"^{code}$"):
        replay(POLICY, changed(index, callback))


@pytest.mark.parametrize(
    "value",
    [
        D("NaN"),
        D("sNaN"),
        D("Infinity"),
        D("-Infinity"),
        D("1e99"),
        D("1e-19"),
        D("-0"),
        D(2**127 - 1),
        float("nan"),
        1.25,
        True,
        "1.25",
    ],
)
def test_invalid_native_decimal_quantity(value):
    with pytest.raises(ObservationError):
        replay(POLICY, changed(3, replace(OPEN, totalQuantity=value)))


@pytest.mark.parametrize(
    "value",
    [
        "NaN",
        "Infinity",
        "1.7976931348623157e308",
        "-0",
        "1e-19",
        "",
        "1,000",
        " 10",
        "1_000",
        "1e999",
    ],
)
def test_invalid_summary_decimal(value):
    with pytest.raises(ObservationError):
        replay(POLICY, changed(2, replace(SUMMARY, value=value)))


@pytest.mark.parametrize(
    "value",
    [
        float("nan"),
        float("inf"),
        -float("inf"),
        sys.float_info.max,
        -1.0,
        -0.0,
        True,
        "410.125",
        D("410.125"),
        410,
    ],
)
def test_invalid_native_float_price(value):
    with pytest.raises(ObservationError):
        replay(POLICY, changed(5, replace(POSITION, avgCost=value)))


@pytest.mark.parametrize("index", range(9))
def test_missing_every_event_fails(index):
    callbacks = [event.callback for i, event in enumerate(stream()) if i != index]
    # Missing position data is valid: end marker certifies an empty snapshot.
    if index == 5:
        assert replay(POLICY, events(*callbacks)).positions == ()
    else:
        with pytest.raises(ObservationError):
            replay(POLICY, events(*callbacks))


@pytest.mark.parametrize("index", [0, 1, 2, 3, 5, 6, 7, 8])
def test_unsafe_duplicate_callbacks_fail(index):
    callbacks = [event.callback for event in stream()]
    callbacks.insert(index, callbacks[index])
    with pytest.raises(ObservationError):
        replay(POLICY, events(*callbacks))


@pytest.mark.parametrize("index", range(9))
def test_wrong_generation_at_every_offset(index):
    source = list(stream())
    source[index] = replace(source[index], generation=6)
    with pytest.raises(ObservationError, match="stale_generation"):
        replay(POLICY, source)


@pytest.mark.parametrize("sequence", [0, 1, 3, True, 2**31 - 1])
def test_sequence_integrity(sequence):
    source = list(stream())
    source[1] = replace(source[1], sequence=sequence)
    with pytest.raises(ObservationError):
        replay(POLICY, source)


def test_all_truncated_prefixes_rejected():
    for length in range(len(stream())):
        with pytest.raises(ObservationError, match="incomplete_stream"):
            replay(POLICY, stream()[:length])


def test_status_before_open_order_and_after_end_fail():
    for source in [
        events(ConnectAck(), ManagedAccounts(POLICY.account), STATUS),
        (*stream(), Event(7, 10, STATUS)),
    ]:
        with pytest.raises(ObservationError):
            replay(POLICY, source)


def test_fill_and_terminal_contradictions():
    partial = replace(
        STATUS, filled=D("1"), remaining=D("2"), avgFillPrice=400.0, lastFillPrice=400.0
    )
    filled = replace(partial, status="Filled", filled=D("3"), remaining=D("0"))
    cancelled = replace(partial, status="Cancelled")
    for before, after in [
        (partial, STATUS),
        (partial, replace(partial, avgFillPrice=401.0)),
        (filled, partial),
        (cancelled, partial),
        (cancelled, replace(cancelled, whyHeld="locate")),
        (
            STATUS,
            replace(
                STATUS, remaining=D("0"), filled=D("3"), avgFillPrice=400.0, lastFillPrice=400.0
            ),
        ),
    ]:
        with pytest.raises(ObservationError):
            replay(
                POLICY,
                events(ConnectAck(), ManagedAccounts(POLICY.account), OPEN, before, after),
                complete=False,
            )


def test_permid_collision_and_contract_conflict():
    other = replace(OPEN, orderId=13)
    conflicting = replace(POSITION, contract=replace(CONTRACT, symbol="QQQ"))
    for callback in [other, conflicting]:
        with pytest.raises(ObservationError):
            replay(
                POLICY,
                events(ConnectAck(), ManagedAccounts(POLICY.account), OPEN, callback),
                complete=False,
            )


def test_multiple_currencies_and_signed_values_remain_distinct():
    policy = replace(
        POLICY, required_summary=(("NetLiquidation", "USD"), ("TotalCashValue", "EUR"))
    )
    eur = AccountSummary(41, POLICY.account, "TotalCashValue", "-12.50", "EUR")
    short = replace(POSITION, position=D("-2"))
    state = replay(
        policy,
        events(
            ConnectAck(),
            ManagedAccounts(POLICY.account),
            eur,
            SUMMARY,
            short,
            AccountSummaryEnd(41),
            OpenOrderEnd(),
            PositionEnd(),
        ),
    )
    assert state.summaries == (eur, SUMMARY)
    assert state.positions == (short,)


def test_errors_and_closed_connection_are_retained_but_non_authorizing():
    info = Error(-1, 1234567890123, 2104, "Synthetic data farm status")
    state = replay(POLICY, (*stream(), Event(7, 10, info)))
    assert state.errors == (info,) and not state.faulted
    fatal = replace(info, errorCode=1100)
    for callback in [fatal, ConnectionClosed(), replace(info, advancedOrderRejectJson="{}")]:
        source = (*stream(), Event(7, 10, callback))
        state = replay(POLICY, source, complete=False)
        assert state.faulted
        assert state.events[-1].callback == callback
        with pytest.raises(ObservationError, match="incomplete_stream"):
            replay(POLICY, source)
        with pytest.raises(ObservationError):
            reduce(state, Event(7, 11, ConnectAck()))


def test_bounded_iteration_and_forged_projection_fail_closed():
    with pytest.raises(ObservationError, match="event_sequence"):
        replay(POLICY, repeat(Event(7, 1, ConnectAck())))
    source = (*stream()[:5], *events())
    policy = replace(POLICY, max_events=5)
    state = replay(policy, source, complete=False)
    with pytest.raises(ObservationError, match="event_bound"):
        reduce(state, Event(7, 6, STATUS))
    with pytest.raises(ObservationError, match="snapshot_mismatch"):
        reduce(replace(state, orders=()), Event(7, 6, STATUS))


@pytest.mark.parametrize(
    "policy",
    [
        replace(POLICY, account="DU1,DU2"),
        replace(POLICY, generation=0),
        replace(POLICY, reqId=2**31 - 1),
        replace(POLICY, clientIds=(0, 0)),
        replace(POLICY, clientIds=[0]),
        replace(POLICY, max_events=4097),
        replace(POLICY, required_summary=()),
        replace(POLICY, required_summary=(("AccountType", "USD"),)),
    ],
)
def test_invalid_policy(policy):
    with pytest.raises(ObservationError):
        replay(policy, ())


def test_determinism_does_not_inherit_decimal_context_or_use_sockets(monkeypatch):
    def forbidden(*args, **kwargs):
        raise AssertionError("offline reducer attempted socket access")

    monkeypatch.setattr(socket, "socket", forbidden)
    expected = replay(POLICY, stream())
    with localcontext() as context:
        context.prec = 2
        context.traps.update({signal: True for signal in context.traps})
        assert replay(POLICY, stream()) == expected
    assert not any(name.startswith("ibapi") for name in sys.modules)


@pytest.mark.parametrize(
    "callback",
    [
        Error(-1, 0, 502, "Synthetic connection failure"),
        Error(-1, 0, 2104, "Synthetic pre-ack info"),
        ConnectionClosed(),
    ],
)
def test_connection_failure_before_ack_is_retained_and_cannot_complete(callback):
    source = events(callback)
    state = replay(POLICY, source, complete=False)
    assert state.events == source
    assert state.faulted and not state.connected
    assert state.errors == ((callback,) if type(callback) is Error else ())
    with pytest.raises(ObservationError, match="incomplete_stream"):
        replay(POLICY, source)
    with pytest.raises(ObservationError, match="duplicate_connection"):
        reduce(state, Event(7, 2, ConnectAck()))


def account_trace(account: str) -> tuple[Policy, tuple[Event, ...]]:
    """Change every account consistently, reproducing the independent defect."""
    policy = replace(POLICY, account=account)
    source = []
    for event in stream():
        callback = event.callback
        if type(callback) is ManagedAccounts:
            callback = replace(callback, accountsList=account)
        elif type(callback) in (AccountSummary, OpenOrder, Position):
            callback = replace(callback, account=account)
        source.append(replace(event, callback=callback))
    return policy, tuple(source)


@pytest.mark.parametrize("account", ["U1234567", "1234567", "LIVE"])
def test_paper_acceptance_rejects_nonpaper_policy_account(account):
    # The original three independent adversarial assertions, with nonempty data.
    policy, source = account_trace(account)
    with pytest.raises(ObservationError):
        replay(policy, source)


@pytest.mark.parametrize(
    "account",
    [
        "",
        "DU",
        "DU_SYNTHETIC",
        "DUSYNTHETIC",
        "DU123ABC",
        "du1234567",
        "Du1234567",
        " DU1234567",
        "DU1234567 ",
        "DU1234567\n",
        "DU+1234567",
        "DU-1234567",
        "DU123.4567",
        "DU1234567,DU7654321",
        "DU1234567,",
        "DU１２３４５６７",
        "DU١٢٣٤٥٦٧",
        "DU" + "1" * 31,
        "DUR",
        "DURusername",
        "DUR123ABC",
        "DURR1234567",
        "dur1234567",
        "Dur1234567",
        " DUR1234567",
        "DUR1234567 ",
        "DUR1234567\n",
        "DUR+1234567",
        "DUR-1234567",
        "DUR123.4567",
        "DUR1234567,DUR7654321",
        "DUR1234567,",
        "DUR１２３４５６７",
        "DUR١٢٣٤٥٦٧",
        "DUR" + "1" * 30,
    ],
)
def test_malformed_policy_identity_rejected_before_any_event(account):
    policy, source = account_trace(account)
    with pytest.raises(ObservationError):
        replay(policy, (), complete=False)
    with pytest.raises(ObservationError):
        replay(policy, source)
    with pytest.raises(ObservationError):
        reduce(Snapshot(policy), source[0])


@pytest.mark.parametrize(
    "account", ["DU1234567", "DU111519", "DUR1234567", "DUR111519", "DUR01234567"]
)
def test_valid_synthetic_paper_pin_preserved_exactly(account):
    policy, source = account_trace(account)
    full = replay(policy, source)
    state = Snapshot(policy)
    for event in source:
        state = reduce(state, event)
    assert state == full
    assert full.policy.account == account
    assert full.events[1].callback.accountsList == account
    assert full.summaries[0].account == account
    assert full.orders[0].account == account
    assert full.positions[0].account == account
    assert full.statuses[0] == STATUS
    assert full.summary_end and full.orders_end and full.positions_end


@pytest.mark.parametrize("pin", ["DU1234567", "DUR1234567"])
@pytest.mark.parametrize("index", [1, 2, 3, 5])
@pytest.mark.parametrize(
    "account",
    [
        "DU7654321",
        "DUR7654321",
        "U1234567",
        "1234567",
        "LIVE",
        "DUSYNTHETIC",
        "DURusername",
        "DU1234567,DU7654321",
        "DU1234567,",
        "DUR1234567,DU7654321",
        "DUR1234567,",
    ],
)
def test_callback_account_requires_exact_paper_pin(pin, index, account):
    policy, original = account_trace(pin)
    source = list(original)
    callback = source[index].callback
    field = "accountsList" if type(callback) is ManagedAccounts else "account"
    source[index] = replace(source[index], callback=replace(callback, **{field: account}))
    with pytest.raises(ObservationError):
        replay(policy, source)
    state = replay(policy, source[:index], complete=False)
    with pytest.raises(ObservationError):
        reduce(state, source[index])


@pytest.mark.parametrize("index", [1, 2, 3, 5])
@pytest.mark.parametrize(
    ("pin", "foreign"), [("DU1234567", "DUR1234567"), ("DUR1234567", "DU1234567")]
)
def test_prefix_is_part_of_exact_callback_account_identity(index, pin, foreign):
    policy, original = account_trace(pin)
    source = list(original)
    field = "accountsList" if index == 1 else "account"
    source[index] = replace(
        source[index], callback=replace(source[index].callback, **{field: foreign})
    )
    with pytest.raises(ObservationError):
        replay(policy, source)


@pytest.mark.parametrize(
    ("pin", "foreign"), [("DU1234567", "DUR1234567"), ("DUR1234567", "DU1234567")]
)
def test_all_callbacks_cannot_replace_pin_and_status_cannot_rebind_it(pin, foreign):
    policy, source = account_trace(pin)
    other_policy, other_source = account_trace(foreign)
    assert other_policy.account != policy.account
    with pytest.raises(ObservationError, match="foreign_or_ambiguous_account"):
        replay(policy, other_source)
    state = replay(policy, source[:4], complete=False)
    # orderStatus has no account field: reconstruction must retain the original
    # managedAccounts/openOrder binding even if a valid-shaped pin is substituted.
    with pytest.raises(ObservationError, match="foreign_or_ambiguous_account"):
        reduce(replace(state, policy=other_policy), source[4])
