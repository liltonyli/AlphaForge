"""Independent authored USD examples; all observations are explicitly synthetic."""

import http.client
import json
import socket
import sqlite3
from dataclasses import FrozenInstanceError, fields, is_dataclass, replace
from datetime import UTC, datetime, timedelta
from decimal import Decimal as D
from decimal import localcontext

import pytest

from alphaforge.backtesting.models import OrderRequest, Side
from alphaforge.paper import AccountState, OrderIntent, PaperLimits, Quote
from alphaforge.paper.alpaca_readonly import PaperHTTPTransport
from alphaforge.paper.fake_execution import FakeExecutionAdapter, FakeOwnershipAuthority
from alphaforge.paper.fake_models import FakeError, SessionWindow
from alphaforge.paper.readiness import assess_readiness, readiness_is_current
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
from alphaforge.paper.readiness_models import (
    ReadinessCode as C,
)
from alphaforge.paper.readiness_models import (
    ReadinessOutcome as O,
)
from alphaforge.paper.readonly_models import (
    ORDER_TIMESTAMPS,
    AccountView,
    Endpoint,
    Observation,
    OrderSelection,
    OrdersQuery,
    OrderView,
    PositionView,
    RemoteOrderStatus,
)
from alphaforge.verification import alpaca

NOW = datetime(2026, 11, 10, 16, tzinfo=UTC)
START, END = NOW - timedelta(seconds=2), NOW - timedelta(seconds=1)
ACCOUNT = "00000000-0000-0000-0000-000000000001"
OTHER = "00000000-0000-0000-0000-000000000002"
ASSET = "00000000-0000-0000-0000-000000000003"
ORDER = "00000000-0000-0000-0000-000000000004"
HASH = "a" * 64
PAPER = "https://paper-api.alpaca.markets"


@pytest.fixture(autouse=True)
def no_io(monkeypatch):
    def forbidden(*args, **kwargs):
        pytest.fail("network, credentials or SQLite access is forbidden")

    monkeypatch.setattr(socket.socket, "connect", forbidden)
    monkeypatch.setattr(socket, "create_connection", forbidden)
    monkeypatch.setattr(http.client, "HTTPSConnection", forbidden)
    monkeypatch.setattr(PaperHTTPTransport, "get", forbidden)
    monkeypatch.setattr(alpaca, "load_credentials", forbidden)
    monkeypatch.setattr(sqlite3, "connect", forbidden)


def stamp(provider, reference):
    return EvidenceStamp(EvidenceKind.SYNTHETIC, provider, reference, START, END, HASH)


def capture(endpoint, records, query=None):
    value = Observation(
        records,
        ACCOUNT,
        endpoint,
        START,
        END,
        (HASH,),
        query,
        () if endpoint is Endpoint.ACCOUNT else (HASH, HASH),
    )
    return BrokerCapture(value, stamp("alpaca-paper", PAPER + endpoint.value), True)


@pytest.fixture
def inputs():
    request = ReadinessRequest(
        ACCOUNT,
        OrderIntent(OrderRequest("SPY", Side.BUY, 2), D(100), D(1)),
        "limit",
        "day",
        "simple",
        False,
        NOW + timedelta(seconds=20),
    )
    policy = ReadinessPolicy(
        "v1",
        PaperLimits(D(500), D(500), D(1000), ("SPY", "QQQ"), timedelta(seconds=30)),
        D(2000),
        timedelta(seconds=10),
        timedelta(seconds=5),
        timedelta(seconds=5),
        timedelta(minutes=2),
        "alpaca-market-data",
        "sip",
        "authored-fee-bound-v1",
        "authored-available-cash-v1",
        True,
    )
    evidence = ReadinessEvidence(
        capture(
            Endpoint.ACCOUNT,
            (
                AccountView(
                    ACCOUNT, "ACTIVE", "USD", D(2000), D(4000), False, False, False, False, END
                ),
            ),
        ),
        capture(Endpoint.ORDERS, (), OrdersQuery(status=OrderSelection.OPEN)),
        capture(Endpoint.POSITIONS, ()),
        AssetEvidence(
            "SPY",
            ASSET,
            "us_equity",
            "USD",
            "active",
            True,
            D(".01"),
            stamp("alpaca-paper", PAPER + "/v2/assets/SPY"),
        ),
        QuotationEvidence(
            "SPY",
            D("99.99"),
            D(100),
            START,
            "sip",
            False,
            "unadjusted_current_quote",
            stamp("alpaca-market-data", "https://data.alpaca.markets/v2/stocks/SPY/quotes/latest"),
        ),
        SessionEvidence(
            "2026-11-10",
            datetime(2026, 11, 10, 14, 30, tzinfo=UTC),
            datetime(2026, 11, 10, 21, tzinfo=UTC),
            True,
            stamp("alpaca-paper", PAPER + "/v2/clock"),
            END,
            SessionClockBasis.ACQUISITION_UTC,
        ),
        FeeEvidence(
            D(".75"),
            "USD",
            "nonnegative_total_charge_upper_bound",
            stamp("approved-fee-policy", "authored-fee-bound-v1"),
        ),
        FundsEvidence(
            ACCOUNT,
            D(2000),
            "USD",
            "settled_unlevered_available_cash",
            stamp("reviewed-cash-evidence", "authored-available-cash-v1"),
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
    return request, evidence, policy


def assess(inputs, **kwargs):
    request, evidence, policy = inputs
    return assess_readiness(request, evidence, policy, evaluated_at=kwargs.pop("at", NOW), **kwargs)


def changed(inputs, field, **changes):
    request, evidence, policy = inputs
    return (
        request,
        replace(evidence, **{field: replace(getattr(evidence, field), **changes)}),
        policy,
    )


def remote_order(**changes):
    times = {
        "created_at": (NOW - timedelta(seconds=20)).isoformat(),
        "submitted_at": (NOW - timedelta(seconds=19)).isoformat(),
        "updated_at": END.isoformat(),
    }
    return replace(
        OrderView(
            ORDER,
            "client",
            ASSET,
            "SPY",
            "buy",
            "limit",
            D(2),
            D(0),
            RemoteOrderStatus.NEW,
            tuple((name, times.get(name)) for name in ORDER_TIMESTAMPS),
            END,
        ),
        **changes,
    )


def test_hand_calculated_narrow_buy_and_bound_report(inputs):
    # 2*100 + 1 budget = 201 <= min(2000 cash, 4000 broker BP, 2000 policy).
    # Projected exposure 200 <= 500 symbol/order caps and 1000 gross cap.
    report = assess(inputs)
    assert report.outcome is O.READY_FOR_FUTURE_AUTHORIZATION
    assert report.evaluated_at == NOW and report.expires_at == NOW + timedelta(seconds=5)
    assert report.evidence_kind is EvidenceKind.SYNTHETIC
    assert not report.trading_authorized and not report.atomic
    assert report == assess(inputs)
    payload = report.to_json()
    assert ACCOUNT not in payload and ASSET not in payload and "2000" not in payload
    assert json.loads(payload)["scope"] == "quiescent_flat_account_single_limit_day_buy"
    with pytest.raises(FrozenInstanceError):
        report.expires_at = NOW
    with pytest.raises(TypeError):
        bool(report)


@pytest.mark.parametrize(
    "field",
    ["account", "orders", "positions", "asset", "quotation", "session", "fees", "funds", "local"],
)
def test_missing_evidence_never_ready(inputs, field):
    r, e, p = inputs
    report = assess((r, replace(e, **{field: None}), p))
    assert report.outcome is O.INDETERMINATE
    assert any(f.code is C.MISSING for f in report.findings)


@pytest.mark.parametrize(
    "field",
    ["account", "orders", "positions", "asset", "quotation", "session", "fees", "funds", "local"],
)
def test_stale_acquisition_is_measured_from_start(inputs, field):
    r, e, p = inputs
    value = getattr(e, field)
    old = replace(value.stamp, started_at=NOW - timedelta(seconds=31))
    if isinstance(value, BrokerCapture):
        value = replace(value, observation=replace(value.observation, started_at=old.started_at))
    e = replace(e, **{field: replace(value, stamp=old)})
    assert assess((r, e, p)).outcome is O.BLOCKED


@pytest.mark.parametrize(
    "field",
    ["account", "orders", "positions", "asset", "quotation", "session", "fees", "funds", "local"],
)
@pytest.mark.parametrize("name", ["provider", "reference", "artifact_sha256"])
def test_missing_provenance_is_not_invented(inputs, field, name):
    r, e, p = inputs
    value = getattr(e, field)
    e = replace(e, **{field: replace(value, stamp=replace(value.stamp, **{name: None}))})
    assert assess((r, e, p)).outcome is O.INDETERMINATE


@pytest.mark.parametrize("complete,outcome", [(False, O.BLOCKED), (None, O.INDETERMINATE)])
def test_partial_pagination_and_unknown_completion(inputs, complete, outcome):
    assert assess(changed(inputs, "orders", complete=complete)).outcome is outcome


@pytest.mark.parametrize(
    "query",
    [
        OrdersQuery(),
        OrdersQuery(status=OrderSelection.OPEN, symbols=("SPY",)),
        OrdersQuery(status=OrderSelection.OPEN, side="buy"),
        OrdersQuery(status=OrderSelection.OPEN, after=START),
    ],
)
def test_filtered_or_all_history_query_cannot_prove_empty_open_inventory(inputs, query):
    r, e, p = inputs
    e = replace(e, orders=replace(e.orders, observation=replace(e.orders.observation, query=query)))
    assert assess((r, e, p)).outcome is O.BLOCKED


@pytest.mark.parametrize("field", ["orders", "positions"])
def test_changed_brackets_and_non_atomic_policy(inputs, field):
    r, e, p = inputs
    value = getattr(e, field)
    e = replace(
        e,
        **{
            field: replace(
                value, observation=replace(value.observation, identity_hashes=(HASH, "b" * 64))
            )
        },
    )
    assert assess((r, e, p)).outcome is O.BLOCKED
    assert (
        assess((r, inputs[1], replace(p, accept_quiescent_non_atomic=False))).outcome
        is O.INDETERMINATE
    )


def test_collection_budget_is_explicit_even_with_fresh_individual_data(inputs):
    r, e, p = inputs
    e = replace(
        e, fees=replace(e.fees, stamp=replace(e.fees.stamp, started_at=NOW - timedelta(seconds=7)))
    )
    assert assess((r, e, p)).outcome is O.BLOCKED


@pytest.mark.parametrize(
    "flag", ["trading_blocked", "transfers_blocked", "account_blocked", "trade_suspended_by_user"]
)
def test_all_account_restrictions_block_narrow_scope(inputs, flag):
    r, e, p = inputs
    account = replace(e.account.observation.records[0], **{flag: True})
    e = replace(e, account=capture(Endpoint.ACCOUNT, (account,)))
    assert assess((r, e, p)).outcome is O.BLOCKED


@pytest.mark.parametrize("field", ["orders", "positions", "local"])
def test_expected_identity_is_checked_everywhere(inputs, field):
    r, e, p = inputs
    value = getattr(e, field)
    value = (
        replace(value, account_id=OTHER)
        if field == "local"
        else replace(value, observation=replace(value.observation, account_id=OTHER))
    )
    assert assess((r, replace(e, **{field: value}), p)).outcome is O.BLOCKED


@pytest.mark.parametrize(
    "changes",
    [{"tradable": False}, {"currency": "EUR"}, {"asset_class": "crypto"}, {"status": "inactive"}],
)
def test_asset_eligibility_blocked(inputs, changes):
    assert assess(changed(inputs, "asset", **changes)).outcome is O.BLOCKED


@pytest.mark.parametrize(
    "changes",
    [
        {"order_type": "market"},
        {"time_in_force": "gtc"},
        {"extended_hours": True},
        {"order_class": "bracket"},
    ],
)
def test_only_explicit_simple_limit_day_contract(inputs, changes):
    r, e, p = inputs
    assert assess((replace(r, **changes), e, p)).outcome is O.BLOCKED


def test_sell_and_subtick_prices_not_in_initial_scope(inputs):
    r, e, p = inputs
    assert (
        assess(
            (replace(r, intent=replace(r.intent, request=OrderRequest("SPY", Side.SELL, 2))), e, p)
        ).outcome
        is O.BLOCKED
    )
    assert (
        assess((replace(r, intent=replace(r.intent, limit_price=D("100.001"))), e, p)).outcome
        is O.BLOCKED
    )


@pytest.mark.parametrize(
    "changes",
    [
        {"outstanding_order_ids": ("known",)},
        {"unresolved_order_ids": ("uncertain",)},
        {"pending_adjustments": ("unknown-fee",)},
        {"reserved_cash": D(100)},
        {"reserved_fees": D(1)},
        {"reserved_shares": (("SPY", 1),)},
        {"inventory_complete": False},
        {"recovery_complete": False},
        {"kill_switch_enabled": False},
    ],
)
def test_local_activity_or_reservations_never_silently_subtracted(inputs, changes):
    assert assess(changed(inputs, "local", **changes)).outcome is O.BLOCKED


@pytest.mark.parametrize(
    "rows,outcome",
    [
        ((remote_order(),), O.BLOCKED),
        ((remote_order(), remote_order()), O.ERROR),
        ((remote_order(), remote_order(quantity=D(3))), O.ERROR),
    ],
)
def test_unknown_open_orders_and_duplicates(inputs, rows, outcome):
    r, e, p = inputs
    assert (
        assess(
            (
                r,
                replace(
                    e,
                    orders=capture(Endpoint.ORDERS, rows, OrdersQuery(status=OrderSelection.OPEN)),
                ),
                p,
            )
        ).outcome
        is outcome
    )


def test_existing_position_and_duplicate_position_not_ignored(inputs):
    r, e, p = inputs
    position = PositionView(ASSET, "SPY", D(1), D(90), D(100), END)
    assert (
        assess((r, replace(e, positions=capture(Endpoint.POSITIONS, (position,))), p)).outcome
        is O.BLOCKED
    )
    assert (
        assess(
            (r, replace(e, positions=capture(Endpoint.POSITIONS, (position, position))), p)
        ).outcome
        is O.ERROR
    )


@pytest.mark.parametrize("headroom,ready", [("201", True), ("200.99", False)])
@pytest.mark.parametrize("where", ["cash", "buying_power", "cash_budget"])
def test_exact_cash_fee_boundary_no_margin_or_double_deduction(inputs, headroom, ready, where):
    r, e, p = inputs
    if where == "cash_budget":
        p = replace(p, cash_budget=D(headroom))
    else:
        value = replace(e.account.observation.records[0], **{where: D(headroom)})
        e = replace(e, account=capture(Endpoint.ACCOUNT, (value,)))
        if where == "cash":
            e = replace(e, funds=replace(e.funds, spendable_cash=D(headroom)))
    assert assess((r, e, p)).outcome is (O.READY_FOR_FUTURE_AUTHORIZATION if ready else O.BLOCKED)


@pytest.mark.parametrize(
    "limit", ["max_order_notional", "max_position_exposure", "max_gross_exposure"]
)
def test_existing_pure_exposure_rules_are_reused(inputs, limit):
    r, e, p = inputs
    assert (
        assess((r, e, replace(p, limits=replace(p.limits, **{limit: D("199.99")})))).outcome
        is O.BLOCKED
    )


@pytest.mark.parametrize(
    "changes,outcome",
    [
        ({"total_upper_bound": None}, O.INDETERMINATE),
        ({"total_upper_bound": D("1.01")}, O.BLOCKED),
        ({"semantics": "net_after_rebate"}, O.BLOCKED),
        ({"currency": "EUR"}, O.BLOCKED),
    ],
)
def test_unknown_fee_or_unsupported_adjustment_not_zero(inputs, changes, outcome):
    assert assess(changed(inputs, "fees", **changes)).outcome is outcome


@pytest.mark.parametrize(
    "changes,outcome",
    [
        ({"ask": None}, O.INDETERMINATE),
        ({"feed": None}, O.INDETERMINATE),
        ({"delayed": True}, O.BLOCKED),
        ({"feed": "iex"}, O.BLOCKED),
        ({"price_basis": "split_adjusted"}, O.BLOCKED),
        ({"quoted_at": NOW - timedelta(seconds=11)}, O.BLOCKED),
        ({"quoted_at": NOW + timedelta(seconds=1)}, O.ERROR),
    ],
)
def test_quote_quality_and_future_values(inputs, changes, outcome):
    assert assess(changed(inputs, "quotation", **changes)).outcome is outcome


def test_expiry_and_every_context_change_require_fresh_evaluation(inputs):
    r, e, p = inputs
    report = assess(inputs)
    assert readiness_is_current(report, r, e, p, evaluated_at=NOW + timedelta(seconds=1))
    assert not readiness_is_current(report, r, e, p, evaluated_at=report.expires_at)
    assert not readiness_is_current(report, r, e, p, evaluated_at=NOW - timedelta(microseconds=1))
    variants = [
        (replace(r, deadline=r.deadline - timedelta(seconds=1)), e, p),
        (r, e, replace(p, version="v2")),
        (r, e, replace(p, cash_budget=D(1999))),
        (r, replace(e, local=replace(e.local, revision=2)), p),
        (r, replace(e, quotation=replace(e.quotation, ask=D("100.01"))), p),
    ]
    for req, ev, pol in variants:
        assert not readiness_is_current(report, req, ev, pol, evaluated_at=NOW)
        assert assess((req, ev, pol)).context_fingerprint != report.context_fingerprint


@pytest.mark.parametrize(
    "change", ["crossed_quote", "mixed_origins", "record_clock", "asset_symbol"]
)
def test_contradictions_yield_error_not_partial_ready(inputs, change):
    r, e, p = inputs
    if change == "crossed_quote":
        object.__setattr__(e.quotation, "bid", D(101))
    elif change == "mixed_origins":
        e = replace(
            e,
            fees=replace(
                e.fees, stamp=replace(e.fees.stamp, kind=EvidenceKind.IMPORTED_UNVERIFIED)
            ),
        )
    elif change == "record_clock":
        record = replace(e.account.observation.records[0], retrieved_at=NOW)
        e = replace(
            e,
            account=replace(
                e.account, observation=replace(e.account.observation, records=(record,))
            ),
        )
    else:
        e = replace(e, asset=replace(e.asset, symbol="QQQ"))
    result = assess((r, e, p))
    assert result.outcome is O.ERROR
    assert all(f.outcome is not O.READY_FOR_FUTURE_AUTHORIZATION for f in result.findings)


@pytest.mark.parametrize("bad", ["NaN", "Infinity", "-1", "0", "1e9999"])
def test_invalid_decimal_revalidated_without_exception_payload(inputs, bad):
    r, e, p = inputs
    object.__setattr__(e.quotation, "ask", D(bad))
    report = assess((r, e, p))
    assert report.outcome is O.ERROR
    payload = json.loads(report.to_json())
    assert payload["context_fingerprint"] is None
    assert payload["findings"] == [
        {"subject": "assessment", "outcome": "ERROR", "code": "invalid_or_contradictory_input"}
    ]


@pytest.mark.parametrize("qty", [True, 0, -1, D(".5")])
def test_invalid_nested_order_quantity_revalidated(inputs, qty):
    object.__setattr__(inputs[0].intent.request, "quantity", qty)
    assert assess(inputs).outcome is O.ERROR


def test_caller_decimal_context_cannot_round_a_shortfall_into_ready(inputs):
    r, e, p = inputs
    with localcontext() as context:
        context.prec = 2
        assert assess((r, e, replace(p, cash_budget=D("200.999999")))).outcome is O.BLOCKED
        assert assess(inputs).outcome is O.READY_FOR_FUTURE_AUTHORIZATION


def test_no_implicit_conversion_to_fake_permit_or_state_mutation(inputs):
    authority = FakeOwnershipAuthority()
    owner = authority.claim(ACCOUNT, "database", "owner", 1, NOW + timedelta(hours=1))
    adapter = FakeExecutionAdapter(
        authority=authority,
        owner=owner,
        account=AccountState(1, 0, NOW, D(2000), D(2000), (), (Quote("SPY", D(100), NOW),)),
        limits=inputs[2].limits,
        namespace="test",
        policy_version="v1",
        session=SessionWindow("test", NOW - timedelta(seconds=1), NOW + timedelta(hours=1)),
        clock=lambda: NOW,
    )
    adapter.set_kill_switch(False)
    order = adapter.prepare(inputs[0].intent, "key")
    adapter.set_kill_switch(True)
    before = adapter.audit_json(), adapter.reservation(order)
    report = assess(inputs)
    assert report.outcome is O.READY_FOR_FUTURE_AUTHORIZATION
    with pytest.raises(FakeError):
        adapter.dispatch(order, report)
    assert (adapter.audit_json(), adapter.reservation(order)) == before
    assert adapter.kill_switch and not adapter._transport.requests


@pytest.mark.parametrize(
    "at", [None, NOW.replace(tzinfo=None), NOW.astimezone().replace(tzinfo=None)]
)
def test_invalid_evaluation_clock_is_structured_error(inputs, at):
    assert assess(inputs, at=at).outcome is O.ERROR


@pytest.mark.parametrize("field", ["asset_id", "currency", "tradable", "price_increment"])
def test_missing_asset_eligibility_is_indeterminate(inputs, field):
    assert assess(changed(inputs, "asset", **{field: None})).outcome is O.INDETERMINATE


@pytest.mark.parametrize(
    "field",
    [
        "inventory_complete",
        "recovery_complete",
        "kill_switch_enabled",
        "outstanding_order_ids",
        "unresolved_order_ids",
        "reserved_cash",
        "reserved_fees",
        "reserved_shares",
        "pending_adjustments",
    ],
)
def test_missing_local_inventory_is_not_an_empty_inventory(inputs, field):
    assert assess(changed(inputs, "local", **{field: None})).outcome is O.INDETERMINATE


@pytest.mark.parametrize(
    "amount,outcome",
    [("201", O.READY_FOR_FUTURE_AUTHORIZATION), ("200.99", O.BLOCKED), (None, O.INDETERMINATE)],
)
def test_separate_spendable_cash_evidence_required(inputs, amount, outcome):
    value = D(amount) if amount is not None else None
    assert assess(changed(inputs, "funds", spendable_cash=value)).outcome is outcome
    assert assess(changed(inputs, "funds", semantics="unsettled_cash")).outcome is O.INDETERMINATE
    assert assess(changed(inputs, "funds", account_id=OTHER)).outcome is O.BLOCKED


def test_funds_claim_above_observed_cash_is_inconsistent(inputs):
    assert assess(changed(inputs, "funds", spendable_cash=D(2001))).outcome is O.ERROR


@pytest.mark.parametrize("field", ["fees", "funds"])
def test_policy_approval_reference_cannot_be_substituted(inputs, field):
    r, e, p = inputs
    value = getattr(e, field)
    e = replace(
        e, **{field: replace(value, stamp=replace(value.stamp, reference="different-policy"))}
    )
    assert assess((r, e, p)).outcome is O.BLOCKED


@pytest.mark.parametrize(
    "field",
    ["account", "orders", "positions", "asset", "quotation", "session", "fees", "funds", "local"],
)
def test_absent_stamp_is_indeterminate(inputs, field):
    assert assess(changed(inputs, field, stamp=None)).outcome is O.INDETERMINATE


@pytest.mark.parametrize(
    "field", ["account", "orders", "positions", "asset", "quotation", "session"]
)
def test_host_or_provider_relabeling_cannot_satisfy_source_contract(inputs, field):
    r, e, p = inputs
    value = getattr(e, field)
    e = replace(
        e,
        **{
            field: replace(
                value, stamp=replace(value.stamp, reference="https://api.alpaca.markets/forged")
            )
        },
    )
    assert assess((r, e, p)).outcome is O.BLOCKED


def test_conservative_ask_and_price_premium_limits(inputs):
    r, e, p = inputs
    e = replace(e, quotation=replace(e.quotation, ask=D(101)))
    p = replace(p, limits=replace(p.limits, max_order_notional=D(201)))
    assert assess((r, e, p)).outcome is O.BLOCKED  # 2*max(100,101)=202.
    r, e, p = inputs
    r = replace(r, intent=replace(r.intent, limit_price=D(110)))
    p = replace(p, cash_budget=D(221))
    assert assess((r, e, p)).outcome is O.READY_FOR_FUTURE_AUTHORIZATION
    assert assess((r, e, replace(p, cash_budget=D("220.99")))).outcome is O.BLOCKED


def test_open_query_cannot_contain_a_terminal_record(inputs):
    r, e, p = inputs
    row = remote_order(status=RemoteOrderStatus.CANCELED)
    e = replace(e, orders=capture(Endpoint.ORDERS, (row,), OrdersQuery(status=OrderSelection.OPEN)))
    assert assess((r, e, p)).outcome is O.ERROR


def test_bad_expected_account_and_non_active_status(inputs):
    r, e, p = inputs
    assert assess((replace(r, expected_account_id=OTHER), e, p)).outcome is O.BLOCKED
    row = replace(e.account.observation.records[0], status="PAPER_ONLY")
    assert (
        assess((r, replace(e, account=capture(Endpoint.ACCOUNT, (row,))), p)).outcome is O.BLOCKED
    )


@pytest.mark.parametrize("deadline", [NOW, NOW - timedelta(seconds=1), NOW + timedelta(hours=6)])
def test_expired_or_after_session_deadline_blocks(inputs, deadline):
    r, e, p = inputs
    assert assess((replace(r, deadline=deadline), e, p)).outcome is O.BLOCKED


def translated(value, delta):
    if type(value) is datetime:
        return value + delta
    if type(value) is tuple:
        return tuple(translated(item, delta) for item in value)
    if is_dataclass(value):
        return replace(
            value,
            **{
                field.name: translated(getattr(value, field.name), delta) for field in fields(value)
            },
        )
    return value


@pytest.mark.parametrize(
    "day,hour,opens,closes,outcome",
    [
        ("2026-03-06", 16, "14:30", "21:00", O.READY_FOR_FUTURE_AUTHORIZATION),
        ("2026-03-09", 16, "13:30", "20:00", O.READY_FOR_FUTURE_AUTHORIZATION),
        ("2026-11-27", 17, "14:30", "18:00", O.READY_FOR_FUTURE_AUTHORIZATION),
        ("2026-11-27", 19, "14:30", "18:00", O.BLOCKED),
        ("2026-11-26", 16, "14:30", "21:00", O.BLOCKED),
        ("2026-11-08", 16, "14:30", "21:00", O.BLOCKED),
        ("2026-11-10", 14, "14:30", "21:00", O.BLOCKED),
    ],
)
def test_xnys_calendar_dst_early_close_holiday_and_weekend(
    inputs, day, hour, opens, closes, outcome
):
    now = datetime.fromisoformat(day + f"T{hour:02}:00:00+00:00")
    r, e, p = translated(inputs, now - NOW)
    e = replace(
        e,
        session=replace(
            e.session,
            session_date=day,
            opens_at=datetime.fromisoformat(day + "T" + opens + ":00+00:00"),
            closes_at=datetime.fromisoformat(day + "T" + closes + ":00+00:00"),
        ),
    )
    assert assess((r, e, p), at=now).outcome is outcome


def test_conflicting_calendar_fields_and_clock_are_errors(inputs):
    assert assess(changed(inputs, "session", opens_at=NOW - timedelta(hours=1))).outcome is O.ERROR
    r, e, p = inputs
    stamp_in_future = replace(e.fees.stamp, completed_at=NOW + timedelta(seconds=1))
    assert (
        assess((r, replace(e, fees=replace(e.fees, stamp=stamp_in_future)), p)).outcome is O.ERROR
    )
    assert assess(changed(inputs, "session", market_open=False)).outcome is O.BLOCKED


def test_imported_inputs_never_claim_authentication_or_automatic_authorization(inputs):
    r, e, p = inputs
    e = replace(
        e,
        **{
            f.name: replace(
                getattr(e, f.name),
                stamp=replace(getattr(e, f.name).stamp, kind=EvidenceKind.IMPORTED_UNVERIFIED),
            )
            for f in fields(e)
        },
    )
    result = assess((r, e, p))
    assert result.outcome is O.READY_FOR_FUTURE_AUTHORIZATION
    data = json.loads(result.to_json())
    assert data["evidence_kind"] == "imported_unverified" and not data["trading_authorized"]
    assert "capture_claims_not_authenticated" in data["limitations"]


def test_readiness_context_binds_numeric_representations_and_scope(inputs):
    r, e, p = inputs
    a = assess(inputs)
    b = assess((r, e, replace(p, cash_budget=D("2000.0"))))
    assert a.outcome == b.outcome == O.READY_FOR_FUTURE_AUTHORIZATION
    assert a.context_fingerprint != b.context_fingerprint  # Exact captured representation.
    assert not readiness_is_current(a, r, e, replace(p, cash_budget=D("2000.0")), evaluated_at=NOW)


def test_audit_preopen_claim_cannot_become_ready_after_open(inputs):
    now = datetime(2026, 11, 12, 14, 30, 2, tzinfo=UTC)
    r, e, p = translated(inputs, now - NOW)
    opens = now.replace(second=0)
    e = replace(
        e,
        session=replace(
            e.session,
            session_date="2026-11-12",
            opens_at=opens,
            closes_at=opens.replace(hour=21, minute=0),
            observed_at=opens - timedelta(seconds=1),
            stamp=replace(
                e.session.stamp,
                started_at=opens - timedelta(seconds=2),
                completed_at=opens - timedelta(seconds=1),
            ),
        ),
    )
    result = assess((r, e, p), at=now)
    assert result.outcome is O.BLOCKED
    assert not readiness_is_current(result, r, e, p, evaluated_at=now)


@pytest.mark.parametrize(
    "field,changes,code",
    [
        ("local", {"inventory_complete": None, "reserved_cash": D(100)}, C.OVERLAP),
        ("local", {"reserved_cash": None, "unresolved_order_ids": ("uncertain",)}, C.ACTIVITY),
        ("asset", {"asset_id": None, "tradable": False}, C.RESTRICTED),
    ],
)
def test_audit_missing_fields_preserve_known_blocking_facts(inputs, field, changes, code):
    result = assess(changed(inputs, field, **changes))
    assert result.outcome is O.BLOCKED
    assert (field, O.INDETERMINATE, C.MISSING) in {
        (f.subject, f.outcome, f.code) for f in result.findings
    }
    assert (field, O.BLOCKED, code) in {(f.subject, f.outcome, f.code) for f in result.findings}


def session_boundary_inputs(inputs, day, opens, closes, at):
    """Hand-authored XNYS UTC boundaries; no calendar-derived test oracle."""
    opened = datetime.fromisoformat(day + "T" + opens + ":00+00:00")
    closed = datetime.fromisoformat(day + "T" + closes + ":00+00:00")
    now = (opened if at == "open" else closed) + timedelta(seconds=2)
    r, e, p = translated(inputs, now - NOW)
    e = replace(
        e,
        session=replace(e.session, session_date=day, opens_at=opened, closes_at=closed),
    )
    return r, e, p, now


@pytest.mark.parametrize(
    "day,opens,closes",
    [
        ("2026-03-06", "14:30", "21:00"),
        ("2026-03-09", "13:30", "20:00"),
        ("2026-10-30", "13:30", "20:00"),
        ("2026-11-06", "14:30", "21:00"),
        ("2026-11-12", "14:30", "21:00"),
        ("2026-11-27", "14:30", "18:00"),
    ],
)
@pytest.mark.parametrize("boundary", ["open", "close"])
def test_capture_crossing_calendar_boundary_is_ambiguous(inputs, day, opens, closes, boundary):
    r, e, p, now = session_boundary_inputs(inputs, day, opens, closes, boundary)
    point = e.session.opens_at if boundary == "open" else e.session.closes_at
    e = replace(
        e,
        session=replace(
            e.session,
            observed_at=point,
            stamp=replace(
                e.session.stamp,
                started_at=point - timedelta(seconds=1),
                completed_at=point + timedelta(seconds=1),
            ),
        ),
    )
    result = assess((r, e, p), at=now)
    assert result.outcome is (O.INDETERMINATE if boundary == "open" else O.BLOCKED)
    assert any(f.code is C.SESSION_TIME and f.outcome is O.INDETERMINATE for f in result.findings)
    assert not any(f.outcome is O.ERROR for f in result.findings)


@pytest.mark.parametrize(
    "start_us,end_us,observed_us,outcome",
    [
        (-1, 0, 0, O.INDETERMINATE),
        (0, 0, 0, O.READY_FOR_FUTURE_AUTHORIZATION),
        (0, 1, 1, O.READY_FOR_FUTURE_AUTHORIZATION),
        (-2, -1, -1, O.BLOCKED),
    ],
)
def test_precise_open_boundary_and_stable_capture_semantics(
    inputs, start_us, end_us, observed_us, outcome
):
    r, e, p, now = session_boundary_inputs(inputs, "2026-11-12", "14:30", "21:00", "open")
    point = e.session.opens_at
    e = replace(
        e,
        session=replace(
            e.session,
            observed_at=point + timedelta(microseconds=observed_us),
            stamp=replace(
                e.session.stamp,
                started_at=point + timedelta(microseconds=start_us),
                completed_at=point + timedelta(microseconds=end_us),
            ),
        ),
    )
    assert assess((r, e, p), at=now).outcome is outcome


@pytest.mark.parametrize(
    "changes",
    [
        {"observed_at": None},
        {"clock_basis": None},
        {"clock_basis": SessionClockBasis.UNVERIFIED},
        {"stamp": None},
    ],
)
def test_missing_or_unverified_session_time_cannot_borrow_evaluation_time(inputs, changes):
    result = assess(changed(inputs, "session", **changes))
    assert result.outcome is O.INDETERMINATE
    assert any(f.code is C.SESSION_TIME for f in result.findings)


@pytest.mark.parametrize("at", [START - timedelta(microseconds=1), END + timedelta(microseconds=1)])
def test_session_observation_outside_its_capture_is_error(inputs, at):
    assert assess(changed(inputs, "session", observed_at=at)).outcome is O.ERROR


def test_session_observation_timezone_preserves_the_same_instant(inputs):
    from zoneinfo import ZoneInfo

    r, e, p = changed(inputs, "session", observed_at=END.astimezone(ZoneInfo("America/New_York")))
    assert assess((r, e, p)).outcome is O.READY_FOR_FUTURE_AUTHORIZATION


@pytest.mark.parametrize("field", ["quotation", "session"])
def test_independent_quote_and_session_freshness(inputs, field):
    r, e, p = inputs
    value = getattr(e, field)
    changes = {"stamp": replace(value.stamp, started_at=NOW - timedelta(seconds=31))}
    if field == "quotation":
        changes["quoted_at"] = NOW - timedelta(seconds=11)
    e = replace(e, **{field: replace(value, **changes)})
    result = assess((r, e, p))
    assert result.outcome is O.BLOCKED
    assert any(f.subject == field and f.code is C.STALE for f in result.findings)


@pytest.mark.parametrize(
    "missing_field,blocking_field,value,code",
    [
        (missing, blocking, value, code)
        for missing in (
            "inventory_complete",
            "recovery_complete",
            "kill_switch_enabled",
            "outstanding_order_ids",
            "unresolved_order_ids",
            "reserved_cash",
            "reserved_fees",
            "reserved_shares",
            "pending_adjustments",
        )
        for blocking, value, code in (
            ("reserved_cash", D(100), C.OVERLAP),
            ("unresolved_order_ids", ("uncertain",), C.ACTIVITY),
            ("kill_switch_enabled", False, C.LOCAL),
        )
        if missing != blocking
    ],
)
def test_independent_local_findings_are_complete(
    inputs, missing_field, blocking_field, value, code
):
    result = assess(changed(inputs, "local", **{missing_field: None, blocking_field: value}))
    assert result.outcome is O.BLOCKED
    assert {C.MISSING, code} <= {f.code for f in result.findings if f.subject == "local"}


@pytest.mark.parametrize(
    "field,changes,code",
    [
        ("asset", {"asset_id": None, "status": "inactive"}, C.RESTRICTED),
        ("asset", {"price_increment": None, "asset_class": "crypto"}, C.RESTRICTED),
        ("asset", {"asset_id": None, "price_increment": D(".03")}, C.ORDER),
        ("quotation", {"bid": None, "feed": "iex"}, C.QUOTE),
        ("quotation", {"bid": None, "quoted_at": NOW - timedelta(seconds=11)}, C.STALE),
        ("fees", {"total_upper_bound": None, "currency": "EUR"}, C.FEES),
    ],
)
def test_other_known_restrictions_survive_missing_fields(inputs, field, changes, code):
    result = assess(changed(inputs, field, **changes))
    assert result.outcome is O.BLOCKED
    assert {C.MISSING, code} <= {f.code for f in result.findings if f.subject == field}


def test_multiple_missing_blocking_and_error_findings_remain_deterministic(inputs):
    r, e, p = inputs
    e = replace(
        e,
        local=replace(
            e.local,
            inventory_complete=None,
            reserved_cash=D(100),
            unresolved_order_ids=("uncertain",),
            kill_switch_enabled=False,
        ),
        asset=replace(e.asset, asset_id=None, tradable=False),
        funds=replace(e.funds, spendable_cash=D(2001), semantics=None),
    )
    result = assess((r, e, p))
    assert result.outcome is O.ERROR
    assert {C.MISSING, C.OVERLAP, C.ACTIVITY, C.LOCAL, C.RESTRICTED, C.INVALID} <= {
        f.code for f in result.findings
    }
    assert not any(f.outcome is O.READY_FOR_FUTURE_AUTHORIZATION for f in result.findings)
    assert result.to_json() == assess((r, e, p)).to_json()


def test_unknown_fee_semantics_and_currency_do_not_invent_comparable_amounts(inputs):
    result = assess(changed(inputs, "fees", currency=None, total_upper_bound=D(100)))
    assert result.outcome is O.INDETERMINATE
    result = assess(changed(inputs, "funds", currency=None, spendable_cash=D(2001)))
    assert result.outcome is O.INDETERMINATE


def test_session_time_is_bound_into_context_and_expiry(inputs):
    r, e, p = inputs
    result = assess(inputs)
    e = replace(e, session=replace(e.session, observed_at=START))
    assert assess((r, e, p)).outcome is O.READY_FOR_FUTURE_AUTHORIZATION
    assert not readiness_is_current(result, r, e, p, evaluated_at=NOW)
    assert not readiness_is_current(result, *inputs, evaluated_at=NOW + p.readiness_ttl)


def test_capture_crossing_new_york_session_date_is_ambiguous(inputs):
    now = datetime(2026, 11, 12, 5, 0, 2, tzinfo=UTC)
    r, e, p = translated(inputs, now - NOW)
    point = now.replace(second=0)
    e = replace(
        e,
        session=replace(
            e.session,
            session_date="2026-11-12",
            opens_at=now.replace(hour=14, minute=30, second=0),
            closes_at=now.replace(hour=21, minute=0, second=0),
            observed_at=point,
            stamp=replace(
                e.session.stamp,
                started_at=point - timedelta(seconds=1),
                completed_at=point + timedelta(seconds=1),
            ),
        ),
    )
    result = assess((r, e, p), at=now)
    assert result.outcome is O.BLOCKED  # Current time is definitely outside the session.
    assert any(f.code is C.SESSION_TIME for f in result.findings)
    assert not any(f.outcome is O.ERROR for f in result.findings)


def test_unknown_session_clock_label_is_invalid_and_never_a_shared_clock(inputs):
    r, e, p = inputs
    object.__setattr__(e.session, "clock_basis", "SHARED")
    assert assess((r, e, p)).outcome is O.ERROR
