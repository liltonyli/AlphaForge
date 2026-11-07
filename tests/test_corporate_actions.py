"""Independent synthetic accounting examples; no network or historical price reconstruction."""

import json
from dataclasses import dataclass, replace
from datetime import UTC, date, datetime, timedelta
from decimal import ROUND_DOWN, Decimal, localcontext
from typing import ClassVar

import exchange_calendars as xcals
import pandas as pd
import pytest

from alphaforge.backtesting.actions import ActionSchedule, CashDividend, Evidence, Split
from alphaforge.backtesting.contracts import (
    CorporateData,
    ExecutionContract,
    GapReview,
    IndicatorData,
    frame_sha256,
)
from alphaforge.backtesting.engine import BacktestEngine
from alphaforge.backtesting.execution import ExecutionCosts, RiskLimits
from alphaforge.backtesting.models import (
    BacktestError,
    DataSource,
    Fill,
    Order,
    OrderRequest,
    PriceBasis,
    Side,
    UnsupportedDataError,
)
from alphaforge.backtesting.portfolio import Portfolio
from alphaforge.backtesting.reporting import write_report
from alphaforge.data.validation import DataValidationError, expected_sessions
from alphaforge.strategies.base import Decision, Target
from alphaforge.strategies.evaluation import evaluate
from alphaforge.strategies.mean_reversion import RSIMeanReversion, ZScoreMeanReversion
from alphaforge.strategies.momentum import BreakoutMomentum, MovingAverageTrend
from alphaforge.strategies.research import ResearchSpec, ResearchWindow, run_synthetic_research
from alphaforge.strategies.sizing import Allocation, entry_size

D = Decimal
START, END = "2024-06-03", "2024-06-11"
DAYS = tuple(day.date() for day in expected_sessions(START, END))
CAL = xcals.get_calendar("XNYS", start="2024-05-01", end="2024-07-31")
SOURCE = DataSource("synthetic", "corporate-fixture-v1", PriceBasis.RAW, True)
EVIDENCE = Evidence(
    SOURCE.provider,
    SOURCE.dataset_id,
    datetime(2026, 11, 6, tzinfo=UTC),
    "a" * 64,
    "Explicit synthetic prices and action schedule; not observed market data",
)


def frame(values=(100, 100, 99, 99, 99, 99), symbol="SPY"):
    dates = expected_sessions(START, "2024-07-01")[: len(values)]
    return pd.DataFrame(
        {
            "date": dates,
            "symbol": symbol,
            **{
                key: [float(value) for value in values]
                for key in ("open", "high", "low", "close", "adj_close")
            },
            "volume": 10000,
            "dividends": 0.0,
            "stock_splits": 0.0,
            "capital_gains": 0.0,
        }
    )


def split(numerator=2, denominator=1, session=DAYS[2], **kwargs):
    return Split(
        "split",
        "SPY",
        CAL.session_open(session).to_pydatetime(),
        datetime(2024, 5, 1, tzinfo=UTC),
        numerator,
        denominator,
        EVIDENCE,
        **kwargs,
    )


def dividend(session=DAYS[2], pay=DAYS[4], amount="1", **kwargs):
    return CashDividend(
        "dividend",
        "SPY",
        CAL.session_open(session).to_pydatetime(),
        datetime(2024, 5, 1, tzinfo=UTC),
        pay,
        D(amount),
        EVIDENCE,
        **kwargs,
    )


def contract(frames, events=(), start=START, end=END, **kwargs):
    return CorporateData(
        ExecutionContract(
            EVIDENCE,
            tuple((s, frame_sha256(f)) for s, f in frames.items()),
            "Independently specified synthetic fixture",
        ),
        ActionSchedule(start, end, tuple(events), EVIDENCE, True),
        **kwargs,
    )


def request(side=Side.BUY, quantity=10, symbol="SPY"):
    return OrderRequest(symbol, side, quantity)


def run(values=(100, 100, 99, 99, 99, 99), events=(), plan=None, **kwargs):
    frames = {"SPY": frame(values)}
    return BacktestEngine(**kwargs).run_synthetic(
        frames,
        SOURCE,
        START,
        END,
        lambda context: (plan or {}).get(context.session, ()),
        corporate_data=contract(frames, events),
    )


def state(snapshot):
    return (
        snapshot.cash,
        sum(p.position.quantity for p in snapshot.positions),
        sum(p.position.total_cost for p in snapshot.positions),
        snapshot.realized_pnl,
        snapshot.unrealized_pnl,
        snapshot.dividend_receivables,
        snapshot.dividend_income,
        snapshot.equity,
    )


def assert_reconciles(result):
    for s in result.snapshots:
        assert s.equity == s.cash + s.holdings + s.dividend_receivables
        assert s.equity == D(2000) + s.realized_pnl + s.unrealized_pnl + s.dividend_income
    ids = [trade.fill.order.order_id for trade in result.trades]
    assert len(ids) == len(set(ids))


@pytest.mark.parametrize("ratio,qty,post_price", [(2, 20, 50), (10, 100, 10), (D(".5"), 5, 200)])
def test_split_neutrality_and_complete_sale(ratio, qty, post_price):
    event = split(1, 2) if ratio == D(".5") else split(int(ratio))
    result = run(
        (100, 100, post_price, post_price, post_price, post_price),
        (event,),
        {
            DAYS[0]: [request()],
            DAYS[2]: [request(Side.SELL, qty)],
        },
    )
    # $2,000 - 10*$100 = $1,000 cash; quantity changes, $1,000 basis does not.
    assert state(result.snapshots[2]) == (1000, qty, 1000, 0, 0, 0, 0, 2000)
    assert state(result.snapshots[-1]) == (2000, 0, 0, 0, 0, 0, 0, 2000)
    assert result.snapshots[2].positions[0].position.average_cost == post_price
    assert evaluate(result)["closed_round_trips"] == 1
    assert_reconciles(result)


def test_split_partial_sales_and_subcent_residual_conservation():
    result = run(
        (1.005, 1.005, 0.5025, 0.5025, 0.5025, 0.5025),
        (split(),),
        {
            DAYS[0]: [request(quantity=1000)],
            DAYS[2]: [request(Side.SELL, 1)],
            DAYS[3]: [request(Side.SELL, 999)],
            DAYS[4]: [request(Side.SELL, 1000)],
        },
    )
    assert result.snapshots[1].cash == 995
    assert result.snapshots[2].positions[0].position.total_cost == 1005
    assert state(result.snapshots[-1]) == (2000, 0, 0, 0, 0, 0, 0, 2000)
    assert_reconciles(result)


def test_split_fees_and_directional_slippage_hand_reconciliation():
    result = run(
        (100, 100, 50, 50, 50, 50),
        (split(),),
        {
            DAYS[0]: [request()],
            DAYS[2]: [request(Side.SELL, 20)],
        },
        costs=ExecutionCosts(flat_fee=D(1), slippage_bps=D(100)),
    )
    # Buy 10*$101+$1=$1,011; split preserves basis. Sell 20*$49.50-$1=$989.
    assert result.snapshots[1].cash == 989
    assert state(result.snapshots[2]) == (989, 20, 1011, 0, -11, 0, 0, 1989)
    assert state(result.snapshots[-1]) == (1978, 0, 0, -22, 0, 0, 0, 1978)
    assert result.snapshots[-1].fees == 2
    assert evaluate(result)["slippage_cost"].value == 20
    assert_reconciles(result)


def bought_ledger(quantity=10):
    ledger = Portfolio()
    order = Order("buy", request(quantity=quantity), DAYS[0], DAYS[1])
    ledger.apply_fill(Fill(order, DAYS[1], D(100), D(100), D(0)))
    return ledger


def test_fractional_reverse_split_rejected_atomically():
    ledger = bought_ledger(3)
    before = (ledger.cash, dict(ledger.positions))
    with pytest.raises(BacktestError, match="fractional"):
        ledger.apply_split(split(1, 2))
    assert (ledger.cash, dict(ledger.positions)) == before
    assert ledger.snapshot(DAYS[2], {"SPY": D(100)}).equity == 2000
    with pytest.raises(BacktestError, match="fractional"):
        run((100, 100, 200, 200, 200, 200), (split(1, 2),), {DAYS[0]: [request(quantity=3)]})


@pytest.mark.parametrize("kind", ["split", "entitlement", "payment"])
def test_actions_exactly_once_in_direct_ledger(kind):
    ledger = bought_ledger()
    if kind == "payment":
        ledger.accrue_dividend(dividend())

    def action():
        if kind == "split":
            return ledger.apply_split(split())
        if kind == "entitlement":
            return ledger.accrue_dividend(dividend())
        return ledger.pay_dividend("dividend", DAYS[4])

    action()
    before = (ledger.cash, dict(ledger.positions), dict(ledger.receivables))
    with pytest.raises(BacktestError, match="already applied|duplicate"):
        action()
    assert (ledger.cash, dict(ledger.positions), dict(ledger.receivables)) == before
    if kind != "payment":
        with pytest.raises(BacktestError, match="already applied"):
            (ledger.apply_split if kind == "split" else ledger.accrue_dividend)(
                replace(split() if kind == "split" else dividend(), event_id="different-id")
            )


@pytest.mark.parametrize("side", [Side.BUY, Side.SELL])
def test_queued_orders_crossing_split_terminally_rejected(side):
    result = run(
        (100, 100, 50, 50, 50, 50),
        (split(),),
        {
            DAYS[0]: [request()],
            DAYS[1]: [request(side, 1)],
            DAYS[2]: [request(Side.SELL, 20)],
        },
    )
    assert [record.status for record in result.orders] == ["filled", "rejected", "filled"]
    assert "split invalidated" in result.orders[1].reason
    assert [trade.fill.session for trade in result.trades] == [DAYS[1], DAYS[3]]
    assert_reconciles(result)


def test_dividend_receivable_sale_between_ex_and_pay_hand_table():
    result = run(
        events=(dividend(),),
        plan={
            DAYS[0]: [request()],
            DAYS[2]: [request(Side.SELL)],
        },
    )
    # Cash, quantity, basis, realized, unrealized, receivable, income, equity.
    expected = [
        (2000, 0, 0, 0, 0, 0, 0, 2000),
        (1000, 10, 1000, 0, 0, 0, 0, 2000),
        (1000, 10, 1000, 0, -10, 10, 10, 2000),
        (1990, 0, 0, -10, 0, 10, 10, 2000),
        (2000, 0, 0, -10, 0, 0, 10, 2000),
        (2000, 0, 0, -10, 0, 0, 10, 2000),
    ]
    assert list(map(state, result.snapshots)) == expected
    metrics = evaluate(result)
    assert metrics["total_return"].value == 0
    assert metrics["closed_round_trips"] == 1
    assert metrics["win_rate_closed_round_trips"].value == 0
    assert metrics["profit_factor_closed_round_trips"].value is None  # zero, not a losing episode
    assert_reconciles(result)


@pytest.mark.parametrize("buy_on_ex", [True, False])
def test_ex_open_purchase_not_entitled_but_ex_open_sale_is(buy_on_ex):
    plan = (
        {DAYS[1]: [request()]}
        if buy_on_ex
        else {
            DAYS[0]: [request()],
            DAYS[1]: [request(Side.SELL)],
        }
    )
    result = run(events=(dividend(record_date=DAYS[3]),), plan=plan)
    assert result.snapshots[-1].dividend_income == (0 if buy_on_ex else 10)
    assert result.snapshots[-1].cash == (1010 if buy_on_ex else 2000)
    assert_reconciles(result)


def test_payment_cash_unavailable_for_payment_day_open():
    result = run(
        (100, 100, 99, 99, 99, 99),
        (dividend(amount="5"),),
        {
            DAYS[0]: [request(quantity=20)],
            DAYS[3]: [request(quantity=1)],
            DAYS[4]: [request(quantity=1)],
        },
    )
    assert [order.status for order in result.orders] == ["filled", "rejected", "filled"]
    assert "insufficient cash" in result.orders[1].reason
    assert result.snapshots[4].cash == 100
    assert result.snapshots[-1].cash == 1
    assert_reconciles(result)


def test_same_session_split_and_dividend_use_new_share_units_once():
    result = run(
        (100, 100, 49, 49, 49, 49),
        (dividend(), split()),
        {
            DAYS[0]: [request()],
            DAYS[2]: [request(Side.SELL, 20)],
        },
    )
    assert state(result.snapshots[2]) == (1000, 20, 1000, 0, -20, 20, 20, 2000)
    assert state(result.snapshots[-1]) == (2000, 0, 0, -20, 0, 0, 20, 2000)
    kinds = [e.kind for e in result.events if e.session == DAYS[2]]
    assert kinds == [
        "split",
        "dividend_entitlement",
        "open",
        "close_valuation",
        "signal",
        "order_created",
        "snapshot",
    ]
    assert evaluate(result)["closed_round_trips"] == 1
    assert_reconciles(result)


def test_same_ex_and_pay_date_never_double_counts_income():
    result = run(events=(dividend(pay=DAYS[2]),), plan={DAYS[0]: [request()]})
    assert state(result.snapshots[2]) == (1010, 10, 1000, 0, -10, 0, 10, 2000)
    assert result.snapshots[-1].dividend_income == 10


def test_payment_after_end_keeps_receivable_without_fabricated_payment():
    result = run(events=(dividend(pay=date(2024, 6, 28)),), plan={DAYS[0]: [request()]})
    assert state(result.snapshots[-1]) == (1000, 10, 1000, 0, -10, 10, 10, 2000)
    assert [a.kind for a in result.corporate_actions] == ["dividend_entitlement"]


@pytest.mark.parametrize("session", [date(2024, 5, 31), date(2024, 6, 11)])
def test_effective_date_outside_run_rejected(session):
    with pytest.raises(BacktestError, match="range"):
        run(events=(split(session=session),))


def test_first_session_split_applies_to_zero_holdings_only():
    result = run((50,) * 6, (split(session=DAYS[0]),), {DAYS[0]: [request()]})
    assert result.corporate_actions[0].quantity_after == 0
    assert result.snapshots[-1].positions[0].position.quantity == 10
    assert result.snapshots[-1].equity == 2000


@pytest.mark.parametrize(
    "changes",
    [
        {"payment_date": None},
        {"payment_date": DAYS[0]},
        {"payment_date": "2024-06-07"},
        {"record_date": DAYS[0]},
        {"record_date": DAYS[-1]},
        {"currency": "EUR"},
        {"kind": "special_cash"},
        {"amount_basis": "pre_split_share"},
        {"amount_per_share": 0},
        {"amount_per_share": D("NaN")},
        {"ex_at": datetime(2024, 6, 5)},
        {"known_at": datetime(2024, 6, 6, tzinfo=UTC)},
    ],
)
def test_invalid_dividend_semantics_rejected(changes):
    with pytest.raises(BacktestError):
        replace(dividend(), **changes)


@pytest.mark.parametrize(
    "changes",
    [
        {"numerator": 0},
        {"denominator": -1},
        {"numerator": True},
        {"denominator": 2},
        {"currency": "EUR"},
        {"fractional_policy": "round"},
        {"event_id": ""},
        {"known_at": datetime(2024, 6, 6, tzinfo=UTC)},
    ],
)
def test_invalid_split_semantics_rejected(changes):
    with pytest.raises(BacktestError):
        replace(split(), **changes)


@pytest.mark.parametrize(
    "events,pattern",
    [
        ((split(), split()), "duplicate"),
        ((split(), replace(split(10), event_id="conflict")), "contradictory"),
        ((dividend(), replace(dividend(amount="2"), event_id="conflict")), "contradictory"),
        ((replace(split(), effective_at=split().effective_at + timedelta(hours=1)),), "timestamp"),
        ((dividend(pay=date(2024, 6, 8)),), "non-session payment"),
    ],
)
def test_schedule_errors_preflight_before_callbacks(events, pattern):
    frames, seen = {"SPY": frame()}, []
    with pytest.raises(BacktestError, match=pattern):
        BacktestEngine().run_synthetic(
            frames, SOURCE, START, END, seen.append, corporate_data=contract(frames, events)
        )
    assert not seen


@pytest.mark.parametrize("basis", [PriceBasis.SPLIT_ADJUSTED, PriceBasis.TOTAL_RETURN])
def test_adjusted_data_still_rejected_with_corporate_contract(basis):
    frames = {"SPY": frame()}
    with pytest.raises(UnsupportedDataError, match="raw executable"):
        BacktestEngine().run_synthetic(
            frames,
            replace(SOURCE, price_basis=basis),
            START,
            END,
            lambda c: (),
            corporate_data=contract(frames),
        )


def test_yahoo_relabelling_still_blocked():
    frames = {"SPY": frame()}
    with pytest.raises(UnsupportedDataError, match="Yahoo"):
        BacktestEngine().run_synthetic(
            frames,
            replace(SOURCE, provider="Yahoo"),
            START,
            END,
            lambda c: (),
            corporate_data=contract(frames),
        )


def test_snapshot_revision_and_mixed_adj_close_rejected():
    frames = {"SPY": frame()}
    data = contract(frames)
    frames["SPY"].loc[0, "volume"] += 1
    with pytest.raises(BacktestError, match="hash mismatch"):
        data.prepare(frames, SOURCE, START, END)
    frames["SPY"].loc[0, "adj_close"] = 95
    with pytest.raises(BacktestError, match="adj_close"):
        contract(frames).prepare(frames, SOURCE, START, END)


@pytest.mark.parametrize(
    "change,pattern",
    [
        (lambda c: replace(c, actions=replace(c.actions, complete=False)), "complete"),
        (lambda c: replace(c, actions=replace(c.actions, coverage_end="2024-06-12")), "coverage"),
        (lambda c: replace(c, execution=replace(c.execution, currency="EUR")), "USD"),
        (lambda c: replace(c, execution=replace(c.execution, frame_hashes=())), "manifest"),
        (
            lambda c: replace(c, execution=replace(c.execution, verification_reference="")),
            "required",
        ),
    ],
)
def test_contract_refuses_ambiguous_inputs(change, pattern):
    frames = {"SPY": frame()}
    with pytest.raises(BacktestError, match=pattern):
        change(contract(frames)).prepare(frames, SOURCE, START, END)


@pytest.mark.parametrize(
    "change",
    [
        lambda f: f.drop(index=2),
        lambda f: pd.concat([f, f.iloc[[-1]]]),
        lambda f: f.assign(close=float("nan")),
        lambda f: f.assign(low=-1),
    ],
)
def test_missing_duplicate_invalid_prices_still_rejected(change):
    frames = {"SPY": change(frame())}
    with pytest.raises(DataValidationError):
        BacktestEngine().run_synthetic(
            frames, SOURCE, START, END, lambda c: (), corporate_data=contract(frames)
        )


def test_large_gap_requires_explicit_review_never_infers_split():
    frames = {"SPY": frame((100, 100, 20, 20, 20, 20))}
    with pytest.raises(BacktestError, match="large gap"):
        contract(frames).prepare(frames, SOURCE, START, END)
    data = contract(
        frames,
        gap_reviews=(
            GapReview(
                "SPY",
                DAYS[2],
                "Synthetic economic price crash, not a split",
                "fixture specification",
            ),
        ),
    )
    result = BacktestEngine().run_synthetic(
        frames,
        SOURCE,
        START,
        END,
        lambda c: [request()] if c.session == DAYS[0] else (),
        corporate_data=data,
    )
    assert state(result.snapshots[-1]) == (1000, 10, 1000, 0, -800, 0, 0, 1200)
    assert not result.corporate_actions


def test_receivable_is_equity_but_not_spendable_or_gross_exposure():
    # cash=0 + position=990 + receivable=10 => equity=1000, no borrowing from receivable.
    assert (
        entry_size(
            D(10),
            D(1000),
            D(0),
            RiskLimits(),
            ExecutionCosts(),
            position_values={"SPY": D(990)},
            symbol="QQQ",
            noncash_assets=D(10),
        )
        == 0
    )


@dataclass(frozen=True)
class FixedTarget:
    name: ClassVar[str] = "synthetic_corporate_audit"
    warmup: ClassVar[int] = 1

    def decide(self, history, previous):
        return Decision(Target.LONG, "synthetic constant target")


def spec(strategy=None, symbols=("SPY",)):
    return ResearchSpec(
        FixedTarget() if strategy is None else strategy, symbols, Allocation(D(".5"), 10, D(2000))
    )


def research(frames, events=(), strategy=None, data=None):
    end = (frames["SPY"].date.iloc[-1].date() + timedelta(days=1)).isoformat()
    return run_synthetic_research(
        frames,
        SOURCE,
        ResearchWindow(START, end),
        spec(strategy),
        corporate_data=data or contract(frames, events, end=end),
    )


def test_research_benchmarks_and_sizing_include_corporate_actions():
    frames = {"SPY": frame(), "QQQ": frame(symbol="QQQ")}
    result = research(frames, (dividend(),))
    assert result.backtest.snapshots[-1].equity == 2000
    spy, qqq = result.benchmarks
    assert spy.backtest.snapshots[-1].dividend_income > 0
    assert qqq.backtest.snapshots[-1].dividend_income == 0
    assert "corporate_data" in json.loads(result.provenance_json)["configuration"]
    assert_reconciles(result.backtest)


@pytest.mark.parametrize(
    "model",
    [MovingAverageTrend(2, 3), BreakoutMomentum(3, 2), RSIMeanReversion(2), ZScoreMeanReversion(3)],
)
def test_causal_split_history_and_prefix_invariance(model):
    values = (100, 102, 104, 53, 54, 52, 51, 55)
    full = {"SPY": frame(values)}
    event = split(session=full["SPY"].date.iloc[3].date())
    first = research(full, (event,), model)
    shorter = {"SPY": full["SPY"].iloc[:6].copy()}
    prefix = research(shorter, (event,), model)
    changed = {"SPY": frame((*values[:6], 72, 74))}
    future = research(changed, (event,), model)
    assert first.signals[:6] == future.signals[:6]
    # Only terminal eligibility differs: a truncated run has no next in-range open.
    # The last decision, indicators, target, quantity and order ID must still agree.
    assert first.signals[:5] == prefix.signals[:5]
    assert replace(first.signals[5], eligible_open_at_utc=None) == prefix.signals[5]
    assert first.backtest.snapshots[:6] == prefix.backtest.snapshots
    pd.testing.assert_frame_equal(full["SPY"], frame(values))


def test_split_does_not_create_false_momentum_crash():
    values = (100, 102, 104, 53, 54, 55)
    result = research({"SPY": frame(values)}, (split(session=DAYS[3]),), MovingAverageTrend(2, 3))
    # At split close history is [50,51,52,53], not [100,102,104,53].
    assert result.signals[3].decision.target == Target.LONG


def indicators(values=(10, 11, 12, 13, 14, 15)):
    f = frame(values)
    f["available_at"] = [CAL.session_close(day).to_pydatetime() for day in f.date]
    return IndicatorData({"SPY": f}, EVIDENCE, (("SPY", frame_sha256(f)),))


def test_separate_indicator_series_cannot_set_execution_price():
    frames = {"SPY": frame((100,) * 6)}
    data = contract(frames, indicators=indicators())
    result = research(frames, strategy=MovingAverageTrend(2, 3), data=data)
    assert result.backtest.trades
    assert all(trade.fill.execution_price == 100 for trade in result.backtest.trades)
    assert result.signals[2].decision.target == Target.LONG
    assert result.backtest.snapshots[-1].equity == 2000


def test_future_indicator_availability_and_retrospective_claim_rejected():
    f = indicators().frames["SPY"].copy()
    f.loc[0, "available_at"] += timedelta(days=1)
    future = IndicatorData({"SPY": f}, EVIDENCE, (("SPY", frame_sha256(f)),))
    with pytest.raises(BacktestError, match="unavailable"):
        future.prepare({"SPY"}, START, END)
    with pytest.raises(BacktestError, match="point-in-time"):
        replace(indicators(), convention="retrospective_adjusted").prepare({"SPY"}, START, END)


def test_deterministic_actions_under_repeated_run_and_decimal_context():
    def execute():
        return run(
            (100, 100, 49, 49, 49, 49),
            (split(), dividend(amount=".333333")),
            {
                DAYS[0]: [request()],
                DAYS[2]: [request(Side.SELL, 7)],
                DAYS[3]: [request(Side.SELL, 13)],
            },
            costs=ExecutionCosts(flat_fee=D(".01")),
        )

    baseline = execute()
    assert execute() == baseline
    with localcontext() as context:
        context.prec, context.rounding = 6, ROUND_DOWN
        assert execute() == baseline
    assert_reconciles(baseline)


def test_export_includes_action_ledger_contract_and_receivables(tmp_path):
    result = run(events=(dividend(),), plan={DAYS[0]: [request()]})
    tmp_path = write_report(result, tmp_path).parent
    actions = json.loads((tmp_path / "corporate_actions.json").read_text())
    assert [a["kind"] for a in actions] == ["dividend_entitlement", "dividend_payment"]
    summary = json.loads((tmp_path / "summary.json").read_text())
    assert summary["data_contract"]["actions"]["complete"] is True
    assert "dividend_receivables" in (tmp_path / "equity.csv").read_text().splitlines()[0]


def test_split_after_ex_does_not_resize_existing_dividend_receivable():
    result = run(
        (100, 100, 99, 49.5, 49.5, 49.5),
        (dividend(), split(session=DAYS[3])),
        {DAYS[0]: [request()]},
    )
    assert state(result.snapshots[3]) == (1000, 20, 1000, 0, -10, 10, 10, 2000)
    assert state(result.snapshots[4]) == (1010, 20, 1000, 0, -10, 0, 10, 2000)
    assert_reconciles(result)


def test_receivable_equity_and_stock_exposure_agree_in_sizer_and_executor():
    limits = RiskLimits(max_gross_exposure=D(".5"))
    assert (
        entry_size(
            D(10),
            D(2000),
            D(1000),
            limits,
            ExecutionCosts(),
            position_values={"SPY": D(990)},
            symbol="QQQ",
            noncash_assets=D(10),
        )
        == 1
    )
    frames = {"SPY": frame(), "QQQ": frame((10,) * 6, "QQQ")}
    plan = {
        DAYS[0]: [request()],
        DAYS[2]: [request(quantity=1, symbol="QQQ")],
        DAYS[3]: [request(quantity=1, symbol="QQQ")],
    }
    result = BacktestEngine(limits).run_synthetic(
        frames,
        SOURCE,
        START,
        END,
        lambda c: plan.get(c.session, ()),
        corporate_data=contract(frames, (dividend(),)),
    )
    assert [o.status for o in result.orders] == ["filled", "filled", "rejected"]
    assert "gross exposure" in result.orders[-1].reason
    assert_reconciles(result)


def test_unapplied_future_action_does_not_rewrite_prefix_signals():
    values = (100, 102, 104, 106, 108, 110, 56, 57)
    frames = {"SPY": frame(values)}
    event = split(session=frames["SPY"].date.iloc[6].date())
    full = research(frames, (event,), MovingAverageTrend(2, 3))
    prefix = research({"SPY": frames["SPY"].iloc[:6].copy()}, (), MovingAverageTrend(2, 3))
    assert full.signals[:5] == prefix.signals[:5]
    assert replace(full.signals[5], eligible_open_at_utc=None) == prefix.signals[5]
    assert full.backtest.snapshots[:6] == prefix.backtest.snapshots


def test_execution_evidence_cannot_predate_completed_bars():
    frames = {"SPY": frame()}
    data = contract(frames)
    early = replace(EVIDENCE, acquired_at_utc=datetime(2024, 6, 4, tzinfo=UTC))
    with pytest.raises(BacktestError, match="predates"):
        replace(data.execution, evidence=early).validate(frames, SOURCE)


def test_same_day_source_revision_is_not_event_knowledge():
    with pytest.raises(BacktestError, match="source snapshot"):
        replace(
            split(), evidence=replace(EVIDENCE, acquired_at_utc=datetime(2024, 4, 1, tzinfo=UTC))
        )


def test_silent_missing_two_for_one_split_cannot_pass_gap_check():
    frames = {"SPY": frame((100, 100, 50, 50, 50, 50))}
    with pytest.raises(BacktestError, match="large gap"):
        contract(frames).prepare(frames, SOURCE, START, END)
