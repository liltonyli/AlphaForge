"""Hand-calculated, explicitly synthetic financial paths; never network data."""

import json
from dataclasses import FrozenInstanceError, replace
from datetime import date
from decimal import ROUND_DOWN, Decimal, localcontext

import numpy as np
import pandas as pd
import pytest

from alphaforge.backtesting import (
    BacktestEngine,
    DataSource,
    ExecutionCosts,
    OrderRequest,
    PriceBasis,
    RiskLimits,
    Side,
)
from alphaforge.backtesting.execution import ExecutionSimulator
from alphaforge.backtesting.metrics import BenchmarkCurve, compare_benchmark, performance
from alphaforge.backtesting.models import BacktestError, Fill, Order, UnsupportedDataError
from alphaforge.backtesting.portfolio import Portfolio
from alphaforge.backtesting.reporting import write_report
from alphaforge.data.validation import DataValidationError

D = Decimal
DAYS = (date(2024, 7, 2), date(2024, 7, 3), date(2024, 7, 5), date(2024, 7, 8))
SOURCE = DataSource("synthetic", "hand-calculated-v1", PriceBasis.RAW, illustrative=True)
START, END = "2024-07-02", "2024-07-09"


def synthetic_frame(symbol="SPY", opens=(10, 10, 12, 11), closes=(10, 12, 11, 11)):
    return pd.DataFrame(
        {
            "date": pd.to_datetime(DAYS),
            "symbol": symbol,
            "open": np.array(opens, dtype=float),
            "high": np.maximum(opens, closes) + 1.0,
            "low": np.minimum(opens, closes) - 1.0,
            "close": np.array(closes, dtype=float),
            # Deliberately different: adjusted research close must never drive fills or marks.
            "adj_close": np.full(4, 2.0),
            "volume": np.full(4, 1000),
            "dividends": np.zeros(4),
            "stock_splits": np.zeros(4),
            "capital_gains": np.zeros(4),
        }
    )


def scheduled(plan):
    return lambda context: plan.get(context.session, ())


def run(plan=None, frames=None, costs=None, limits=None):
    return BacktestEngine(limits, costs).run_synthetic(
        {"SPY": synthetic_frame()} if frames is None else frames,
        SOURCE,
        START,
        END,
        scheduled({} if plan is None else plan),
    )


def request(side=Side.BUY, quantity=10, symbol="SPY"):
    return OrderRequest(symbol, side, quantity)


def fill(identifier, side, quantity, execution_price, fee="0", session=DAYS[1]):
    order = Order(identifier, request(side, quantity), DAYS[0], session)
    return Fill(order, session, D(execution_price), D(execution_price), D(fee))


def test_buy_mark_to_market_and_next_session_open():
    result = run({DAYS[0]: [request()]})
    assert [snapshot.equity for snapshot in result.snapshots] == [2000, 2020, 2010, 2010]
    snapshot = result.snapshots[1]
    assert snapshot.cash == 1900 and snapshot.holdings == 120
    assert snapshot.unrealized_pnl == 20 and snapshot.realized_pnl == 0
    assert snapshot.positions[0].position.average_cost == 10
    assert result.trades[0].fill.session == DAYS[1]
    assert result.trades[0].fill.execution_price == 10
    assert result.orders[0].status == "filled"


def test_round_trip_fees_and_realized_pnl():
    result = run(
        {DAYS[0]: [request()], DAYS[1]: [request(Side.SELL)]},
        costs=ExecutionCosts(flat_fee=D("1")),
    )
    # Buy costs 101, sell nets 119; net profit 18, both fees deducted exactly once.
    assert result.snapshots[1].cash == 1899
    assert result.snapshots[1].positions[0].position.average_cost == D("10.1")
    final = result.snapshots[-1]
    assert final.cash == final.equity == 2018
    assert final.realized_pnl == result.trades[-1].realized_pnl == 18
    assert final.unrealized_pnl == 0 and final.fees == 2 and not final.positions


@pytest.mark.parametrize(
    "side,quantity,reason",
    [
        (Side.BUY, 201, "insufficient cash"),
        (Side.SELL, 1, "sell exceeds held shares"),
    ],
)
def test_insufficient_cash_or_oversell_is_atomic(side, quantity, reason):
    result = run(
        {DAYS[0]: [request(side, quantity)]}, limits=RiskLimits(max_order_notional=D("10000"))
    )
    assert result.orders[0].status == "rejected" and reason in result.orders[0].reason
    assert not result.trades
    assert all(snapshot.cash == snapshot.equity == 2000 for snapshot in result.snapshots)


def test_buying_power_includes_fees():
    result = run({DAYS[0]: [request(quantity=200)]}, costs=ExecutionCosts(flat_fee=D("0.01")))
    assert "insufficient cash" in result.orders[0].reason
    assert result.snapshots[-1].fees == 0


def test_buy_and_sell_slippage_and_per_share_fee():
    result = run(
        {DAYS[0]: [request()], DAYS[1]: [request(Side.SELL)]},
        costs=ExecutionCosts(D("0.50"), D("0.02"), D("100")),
    )
    buy, sell = result.trades
    assert buy.fill.execution_price == D("10.10")
    assert sell.fill.execution_price == D("11.88")
    assert buy.fill.fee == sell.fill.fee == D("0.70")
    assert result.snapshots[-1].equity == D("2016.40")
    assert result.snapshots[-1].realized_pnl == D("16.40")


def test_partial_sales_release_cost_without_rounding_residue():
    ledger = Portfolio()
    ledger.apply_fill(fill("buy", Side.BUY, 3, "1", "0.01"))
    assert ledger.positions["SPY"].total_cost == D("3.01")
    first = ledger.apply_fill(fill("sell-1", Side.SELL, 1, "1"))
    assert first.realized_pnl == D("-0.003333333333333333333333")
    assert ledger.positions["SPY"].total_cost == D("2.006666666666666666666667")
    last = ledger.apply_fill(fill("sell-2", Side.SELL, 2, "1"))
    assert last.realized_pnl == D("-0.006666666666666666666667")
    assert first.realized_pnl + last.realized_pnl == D("-0.01")
    assert ledger.cash == D("1999.99") and not ledger.positions
    assert ledger.snapshot(DAYS[1], {}).equity == D("1999.99")


def test_multiple_buys_use_fee_inclusive_weighted_average():
    ledger = Portfolio()
    ledger.apply_fill(fill("a", Side.BUY, 2, "10", "1"))
    ledger.apply_fill(fill("b", Side.BUY, 3, "20", "1"))
    assert ledger.positions["SPY"].total_cost == 82
    assert ledger.positions["SPY"].average_cost == D("16.4")
    sale = ledger.apply_fill(fill("c", Side.SELL, 2, "30", "1"))
    assert sale.realized_pnl == D("26.20")
    assert ledger.positions["SPY"].total_cost == D("49.20")


def test_cash_holdings_pnl_reconciliation_every_day():
    result = run(
        {DAYS[0]: [request()], DAYS[1]: [request(Side.SELL, 3)]},
        costs=ExecutionCosts(flat_fee=D("0.15")),
    )
    for snapshot in result.snapshots:
        assert snapshot.cash >= 0
        assert snapshot.equity == snapshot.cash + snapshot.holdings
        assert snapshot.equity == 2000 + snapshot.realized_pnl + snapshot.unrealized_pnl
        assert all(value.position.quantity > 0 for value in snapshot.positions)


def test_order_cannot_fill_twice_and_failure_does_not_change_ledger():
    ledger = Portfolio()
    trade_fill = fill("unique", Side.BUY, 1, "10", "1")
    ledger.apply_fill(trade_fill)
    before = ledger.snapshot(DAYS[1], {"SPY": D("10")})
    with pytest.raises(BacktestError, match="already filled"):
        ledger.apply_fill(trade_fill)
    assert ledger.snapshot(DAYS[1], {"SPY": D("10")}) == before


def test_same_bar_and_late_fills_are_rejected():
    ledger = Portfolio()
    for session in (DAYS[0], DAYS[2]):
        # Each invalid attempt is terminal; use separate IDs to test both timings.
        valid = fill(f"x-{session}", Side.BUY, 1, "10")
        with pytest.raises(BacktestError, match="chronological"):
            ledger.apply_fill(replace(valid, session=session))
    assert ledger.cash == 2000 and not ledger.positions


def test_multiple_symbols_and_order_priority_are_deterministic():
    frames = {"SPY": synthetic_frame(), "QQQ": synthetic_frame("QQQ")}
    plan = {DAYS[0]: [request(quantity=150), request(quantity=100, symbol="QQQ")]}
    result = run(plan, frames, limits=RiskLimits(max_order_notional=D("10000")))
    assert [record.status for record in result.orders] == ["filled", "rejected"]
    assert result.trades[0].fill.order.request.symbol == "SPY"
    assert result.snapshots[-1].cash == 500
    assert result == run(
        plan, dict(reversed(list(frames.items()))), limits=RiskLimits(max_order_notional=D("10000"))
    )


def test_sell_then_buy_can_reuse_simplified_available_cash():
    result = run(
        {
            DAYS[0]: [request(quantity=200)],
            DAYS[1]: [request(Side.SELL, 100), request(quantity=100, symbol="QQQ")],
        },
        {"SPY": synthetic_frame(), "QQQ": synthetic_frame("QQQ")},
    )
    assert all(record.status == "filled" for record in result.orders)
    assert {value.position.symbol for value in result.snapshots[-1].positions} == {"SPY", "QQQ"}


@pytest.mark.parametrize(
    "limits,quantity,reason",
    [
        (RiskLimits(max_order_shares=5), 6, "share limit"),
        (RiskLimits(max_order_notional=D("50")), 6, "notional limit"),
        (RiskLimits(max_position_weight=D("0.25")), 51, "position weight"),
        (RiskLimits(max_gross_exposure=D("0.5")), 101, "gross exposure"),
    ],
)
def test_research_risk_limits(limits, quantity, reason):
    result = run({DAYS[0]: [request(quantity=quantity)]}, limits=limits)
    assert result.orders[0].status == "rejected" and reason in result.orders[0].reason
    assert result.snapshots[-1].cash == 2000


def test_position_weight_accounts_for_fees_after_fill():
    result = run(
        {DAYS[0]: [request(quantity=100)]},
        limits=RiskLimits(max_position_weight=D("0.5")),
        costs=ExecutionCosts(flat_fee=D("1")),
    )
    assert "position weight" in result.orders[0].reason


def test_last_session_orders_expire_without_fill():
    result = run({DAYS[-1]: [request()]})
    assert result.orders[0].status == "expired"
    assert result.orders[0].order.eligible_on is None
    assert not result.trades


def test_zero_volume_rejects_once_without_carry_forward():
    frame = synthetic_frame()
    frame.loc[1, "volume"] = 0
    result = run({DAYS[0]: [request()]}, {"SPY": frame})
    assert result.orders[0].status == "rejected"
    assert "zero-volume" in result.orders[0].reason
    assert result.orders[0].resolved_on == DAYS[1] and not result.trades


def test_unknown_symbol_is_logged_as_rejection():
    result = run({DAYS[0]: [request(symbol="QQQ")]})
    assert result.orders[0].status == "rejected"
    assert "input universe" in result.orders[0].reason


@pytest.mark.parametrize("quantity", [0, -1, 1.0, 0.5, True, float("nan"), float("inf"), "1"])
def test_invalid_quantities_explicitly_rejected(quantity):
    with pytest.raises(BacktestError, match="whole-share"):
        request(quantity=quantity)


@pytest.mark.parametrize("column", ["open", "high", "low", "close", "adj_close"])
@pytest.mark.parametrize("value", [0, -1, np.nan, np.inf])
def test_invalid_prices_abort_before_signals(column, value):
    frame = synthetic_frame()
    frame.loc[2, column] = value
    called = []
    with pytest.raises(DataValidationError):
        BacktestEngine().run_synthetic({"SPY": frame}, SOURCE, START, END, called.append)
    assert not called


@pytest.mark.parametrize(
    "transform",
    [
        lambda frame: frame.drop(index=1),
        lambda frame: pd.concat([frame, frame.iloc[[-1]]]),
        lambda frame: frame.iloc[::-1],
    ],
)
def test_missing_duplicate_unsorted_sessions_abort_without_stale_marks(transform):
    with pytest.raises(DataValidationError):
        run({DAYS[0]: [request()]}, {"SPY": transform(synthetic_frame())})


def test_missing_session_in_second_symbol_is_not_silently_aligned():
    with pytest.raises(DataValidationError, match="missing=1"):
        run(frames={"SPY": synthetic_frame(), "QQQ": synthetic_frame("QQQ").drop(index=2)})


def test_exchange_holiday_is_skipped_but_next_session_is_not():
    result = run({DAYS[1]: [request()]})
    assert tuple(snapshot.session for snapshot in result.snapshots) == DAYS
    assert result.trades[0].fill.session == date(2024, 7, 5)


@pytest.mark.parametrize(
    "column,value",
    [
        ("stock_splits", 2),
        ("dividends", 0.5),
        ("capital_gains", 0.5),
    ],
)
def test_unsupported_corporate_actions_rejected_before_any_pnl(column, value):
    frame = synthetic_frame()
    frame.loc[2, column] = value
    calls = []
    with pytest.raises(UnsupportedDataError, match="unsupported"):
        BacktestEngine().run_synthetic({"SPY": frame}, SOURCE, START, END, calls.append)
    assert not calls  # No split-created P&L and no double-counted dividend can be reported.


@pytest.mark.parametrize("basis", [PriceBasis.SPLIT_ADJUSTED, PriceBasis.TOTAL_RETURN])
def test_adjusted_execution_prices_rejected(basis):
    with pytest.raises(UnsupportedDataError, match="raw executable"):
        BacktestEngine().run_synthetic(
            {"SPY": synthetic_frame()},
            replace(SOURCE, price_basis=basis),
            START,
            END,
            scheduled({}),
        )


@pytest.mark.parametrize("provider", ["Yahoo", "yfinance", "Yahoo via yfinance"])
def test_yahoo_cannot_be_relabelled_raw(provider):
    with pytest.raises(UnsupportedDataError, match="Yahoo"):
        BacktestEngine().run_synthetic(
            {"SPY": synthetic_frame()},
            replace(SOURCE, provider=provider),
            START,
            END,
            scheduled({}),
        )


def test_close_context_is_immutable_and_contains_no_future_bars():
    seen = []

    def signal(context):
        seen.append(context.session)
        assert context.bars["SPY"].session == context.session
        assert context.portfolio.session == context.session
        with pytest.raises(TypeError):
            context.bars["QQQ"] = context.bars["SPY"]
        with pytest.raises(FrozenInstanceError):
            context.portfolio.cash = D("100000")
        return [request()] if context.session == DAYS[0] else []

    result = BacktestEngine().run_synthetic({"SPY": synthetic_frame()}, SOURCE, START, END, signal)
    assert tuple(seen) == DAYS
    assert result.snapshots[0].cash == 2000  # Signal cannot mutate first-session holdings.
    day_events = [event.kind for event in result.events if event.session == DAYS[1]]
    assert day_events == ["open", "fill", "close_valuation", "signal"]


def test_frame_mutation_during_signal_cannot_rewrite_prepared_future():
    frame = synthetic_frame()

    def signal(context):
        if context.session == DAYS[0]:
            frame.loc[1:, "open"] = 1000
            return [request()]
        return []

    result = BacktestEngine().run_synthetic({"SPY": frame}, SOURCE, START, END, signal)
    assert result.trades[0].fill.execution_price == 10


def test_repeated_runs_and_decimal_context_are_deterministic():
    plan = {DAYS[0]: [request()], DAYS[1]: [request(Side.SELL, 3)]}
    baseline = run(plan, costs=ExecutionCosts(D("0.01"), D("0.002"), D("1.5")))
    with localcontext() as context:
        context.prec = 6
        context.rounding = ROUND_DOWN
        assert baseline == run(plan, costs=ExecutionCosts(D("0.01"), D("0.002"), D("1.5")))
    engine = BacktestEngine()
    first = engine.run_synthetic({"SPY": synthetic_frame()}, SOURCE, START, END, scheduled(plan))
    assert first == engine.run_synthetic(
        {"SPY": synthetic_frame()}, SOURCE, START, END, scheduled(plan)
    )


def test_known_return_and_drawdown_include_initial_equity_anchor():
    metrics = performance(D("2000"), [D("1800"), D("2200"), D("1980")])
    assert metrics.total_return == D("-0.01")
    assert metrics.maximum_drawdown == D("0.1")
    assert performance(D("2000"), [D("0")]).maximum_drawdown == 1


def test_benchmark_alignment_and_known_comparison():
    benchmark = BenchmarkCurve(
        "Synthetic flat benchmark", D("100"), tuple((day, D("100")) for day in DAYS)
    )
    comparison = compare_benchmark(
        DAYS, D("2000"), [D("2000"), D("2020"), D("2010"), D("2010")], benchmark
    )
    assert comparison["total_return_difference"] == D("0.005")
    with pytest.raises(BacktestError, match="alignment"):
        compare_benchmark(
            DAYS, D("2000"), [D("2000")] * 4, replace(benchmark, values=benchmark.values[:-1])
        )


def test_report_artifacts_and_decimal_serialization(tmp_path):
    result = run({DAYS[0]: [request()], DAYS[1]: [request(Side.SELL)]})
    benchmark = BenchmarkCurve(
        "Synthetic benchmark", D("2000"), tuple((day, D("2000")) for day in DAYS)
    )
    output = tmp_path / "reports"
    output = write_report(result, output, benchmark).parent
    summary = json.loads((output / "summary.json").read_text())
    assert summary["label"] == "Illustrative synthetic backtest"
    assert D(summary["performance"]["total_return"]) == D("0.01")
    assert D(summary["comparison"]["total_return_difference"]) == D("0.01")
    assert D(json.loads((output / "snapshots.json").read_text())[-1]["equity"]) == D("2020.00")
    assert (output / "equity.png").read_bytes().startswith(b"\x89PNG")
    assert len((output / "equity.csv").read_text().splitlines()) == 5
    assert {path.name for path in output.iterdir()} == {
        "COMPLETE.json",
        "summary.json",
        "orders.json",
        "trades.json",
        "snapshots.json",
        "events.json",
        "equity.csv",
        "equity.png",
    }


@pytest.mark.parametrize(
    "kwargs",
    [
        {"starting_cash": D("0")},
        {"max_gross_exposure": D("1.01")},
        {"max_position_weight": D("0")},
        {"max_order_shares": True},
        {"max_order_notional": D("NaN")},
    ],
)
def test_invalid_risk_configuration(kwargs):
    with pytest.raises(BacktestError):
        RiskLimits(**kwargs)


@pytest.mark.parametrize(
    "kwargs",
    [
        {"flat_fee": D("-1")},
        {"per_share_fee": D("Infinity")},
        {"slippage_bps": D("10000")},
        {"slippage_bps": D("NaN")},
    ],
)
def test_invalid_cost_configuration(kwargs):
    with pytest.raises(BacktestError):
        ExecutionCosts(**kwargs)


def test_missing_valuation_price_is_error():
    ledger = Portfolio()
    ledger.apply_fill(fill("buy", Side.BUY, 1, "10"))
    with pytest.raises(BacktestError, match="missing valuation"):
        ledger.snapshot(DAYS[2], {})


def test_missing_open_in_executor_is_terminal_rejection():
    ledger = Portfolio()
    executor = ExecutionSimulator(RiskLimits(), ExecutionCosts())
    order = fill("x", Side.BUY, 1, "10").order
    with pytest.raises(BacktestError, match="missing open"):
        executor.execute(order, ledger, DAYS[1], {}, {"SPY": D("100")})
    assert ledger.cash == 2000


@pytest.mark.parametrize("value", [D("NaN"), D("Infinity"), D("0"), D("-1")])
def test_invalid_fill_price_cannot_mutate_ledger(value):
    ledger = Portfolio()
    candidate = replace(fill("bad", Side.BUY, 1, "10"), execution_price=value)
    with pytest.raises(BacktestError):
        ledger.apply_fill(candidate)
    assert ledger.cash == 2000 and not ledger.positions
    assert not ledger.has_filled("bad")


def test_sale_fee_cannot_create_negative_cash():
    ledger = Portfolio(D("10"))
    ledger.apply_fill(fill("buy", Side.BUY, 1, "10"))
    with pytest.raises(BacktestError, match="insufficient cash"):
        ledger.apply_fill(fill("sell", Side.SELL, 1, "1", fee="2"))
    assert ledger.cash == 0 and ledger.positions["SPY"].quantity == 1


def test_risk_reducing_sale_allowed_after_market_weight_drift():
    result = run(
        {DAYS[0]: [request(quantity=100)], DAYS[1]: [request(Side.SELL, 10)]},
        limits=RiskLimits(max_position_weight=D("0.5")),
    )
    assert all(record.status == "filled" for record in result.orders)


def test_close_signal_uses_tomorrows_open_after_a_gap():
    frame = synthetic_frame(opens=(10, 20, 12, 11), closes=(10, 20, 11, 11))
    result = run({DAYS[0]: [request()]}, {"SPY": frame})
    assert result.trades[0].fill.execution_price == 20
    assert result.snapshots[1].cash == 1800
    assert result.snapshots[1].equity == 2000


def test_invalid_callback_output_fails_explicitly():
    with pytest.raises(BacktestError, match="OrderRequest"):
        BacktestEngine().run_synthetic(
            {"SPY": synthetic_frame()}, SOURCE, START, END, lambda ctx: ["buy"]
        )


@pytest.mark.parametrize("values", [[], [D("NaN")], [D("-1")]])
def test_invalid_metric_curves_rejected(values):
    with pytest.raises(BacktestError):
        performance(D("2000"), values)


def test_synthetic_inputs_require_illustrative_label():
    with pytest.raises(BacktestError, match="illustrative"):
        DataSource("synthetic", "v1", PriceBasis.RAW)


def test_report_repeated_exports_are_byte_identical(tmp_path):
    result = run({DAYS[0]: [request()]})
    first = write_report(result, tmp_path / "a").parent
    second = write_report(result, tmp_path / "b").parent
    for artifact in first.iterdir():
        if artifact.name != "COMPLETE.json":  # publication identity/time intentionally differ
            assert artifact.read_bytes() == (second / artifact.name).read_bytes()
