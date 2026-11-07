"""Synthetic integration, timing, sizing, holdout and independently calculated statistics."""

import json
import math
import statistics
from dataclasses import dataclass, replace
from datetime import timedelta
from decimal import ROUND_DOWN, Decimal, localcontext
from typing import ClassVar

import pandas as pd
import pytest

from alphaforge.backtesting.execution import ExecutionCosts, RiskLimits
from alphaforge.backtesting.models import (
    UNIVERSE,
    BacktestError,
    Bar,
    CloseContext,
    DataSource,
    PriceBasis,
    UnsupportedDataError,
)
from alphaforge.backtesting.portfolio import Portfolio
from alphaforge.data.validation import DataValidationError, expected_sessions
from alphaforge.strategies.base import Decision, Target
from alphaforge.strategies.evaluation import evaluate
from alphaforge.strategies.mean_reversion import RSIMeanReversion, ZScoreMeanReversion
from alphaforge.strategies.momentum import BreakoutMomentum, MovingAverageTrend
from alphaforge.strategies.regimes import Regime, RegimeConfig
from alphaforge.strategies.research import (
    ResearchSpec,
    ResearchWindow,
    StrategyAdapter,
    run_synthetic_research,
    write_research_report,
)
from alphaforge.strategies.sizing import Allocation, entry_size

D = Decimal
SOURCE = DataSource("synthetic", "strategy-test-path-v1", PriceBasis.RAW, True)
ALLOCATION = Allocation(D(1), 10, D(2000))


@dataclass(frozen=True)
class FixedTarget:
    target: Target = Target.LONG
    name: ClassVar[str] = "synthetic_fixed_target"
    warmup: ClassVar[int] = 1

    def decide(self, history, previous):
        return Decision(self.target, "explicitly synthetic test target")


@dataclass(frozen=True)
class TwoRounds:
    name: ClassVar[str] = "synthetic_two_round_trips"
    warmup: ClassVar[int] = 1

    def decide(self, history, previous):
        return Decision(Target.LONG if len(history) in (1, 3) else Target.FLAT, "test sequence")


@dataclass(frozen=True)
class OneRound:
    name: ClassVar[str] = "synthetic_one_round_trip"
    warmup: ClassVar[int] = 1

    def decide(self, history, previous):
        return Decision(Target.LONG if len(history) == 1 else Target.FLAT, "test sequence")


def frame(values=(10, 12, 11, 11), symbol="SPY", opens=None):
    sessions = expected_sessions("2024-07-02", "2024-07-23")[: len(values)]
    opens = values if opens is None else opens
    return pd.DataFrame(
        {
            "date": sessions,
            "symbol": symbol,
            "open": [float(v) for v in opens],
            "high": [float(max(o, c) + 1) for o, c in zip(opens, values, strict=True)],
            "low": [float(min(o, c) / 2) for o, c in zip(opens, values, strict=True)],
            "close": [float(v) for v in values],
            "adj_close": [float(v) for v in values],
            "volume": [10000] * len(values),
            "dividends": [0.0] * len(values),
            "stock_splits": [0.0] * len(values),
            "capital_gains": [0.0] * len(values),
        }
    )


def window(data):
    return ResearchWindow(
        data.date.iloc[0].date().isoformat(),
        (data.date.iloc[-1].date() + timedelta(days=1)).isoformat(),
    )


def research(model=None, data=None, **kwargs):
    data = frame() if data is None else data
    spec = ResearchSpec(FixedTarget() if model is None else model, allocation=ALLOCATION)
    return run_synthetic_research({"SPY": data}, SOURCE, window(data), spec, **kwargs)


def test_known_trend_warmup_and_next_open_not_current_close():
    data = frame([10, 10, 13, 14, 7, 6], opens=[10, 10, 10, 12, 14, 7])
    result = research(MovingAverageTrend(2, 3), data)
    assert [record.decision.target for record in result.signals[:2]] == [None, None]
    first_signal = result.signals[2]
    first_fill = result.backtest.trades[0].fill
    assert first_signal.decision.target == Target.LONG
    assert first_fill.order.created_on == data.date.iloc[2].date()
    assert first_fill.session == data.date.iloc[3].date()
    assert first_fill.execution_price == 12  # Signal close was 13.
    assert result.backtest.orders[0].order.order_id == first_signal.order_id
    assert any(trade.fill.order.request.side == "sell" for trade in result.backtest.trades)


def test_signal_timestamps_use_early_close_holiday_and_final_boundary():
    result = research()
    first, early = result.signals[:2]
    assert first.signal_at_utc.isoformat() == "2024-07-02T20:00:00+00:00"
    assert first.eligible_open_at_utc.isoformat() == "2024-07-03T13:30:00+00:00"
    assert early.signal_at_utc.isoformat() == "2024-07-03T17:00:00+00:00"
    assert early.eligible_open_at_utc.isoformat() == "2024-07-05T13:30:00+00:00"
    assert result.signals[-1].eligible_open_at_utc is None
    assert all(trade.fill.session > trade.fill.order.created_on for trade in result.backtest.trades)


@pytest.mark.parametrize(
    "model",
    [
        MovingAverageTrend(2, 3),
        BreakoutMomentum(2, 2),
        RSIMeanReversion(2),
        ZScoreMeanReversion(3, D("-0.9")),
    ],
)
def test_future_suffix_cannot_change_prefix_signals_or_equity(model):
    data = frame([10, 9, 8, 9, 10, 12, 13, 11, 10, 12, 8, 7])
    full = research(model, data)
    cutoff = data.date.iloc[6].date()
    prefix = research(model, data.iloc[:7].copy())
    mutated = data.copy()
    for column in ("open", "high", "low", "close", "adj_close"):
        mutated.loc[7:, column] *= 100
    changed = research(model, mutated)

    def comparable(records):
        return tuple(
            replace(record, eligible_open_at_utc=None)
            for record in records
            if record.session <= cutoff
        )

    assert comparable(prefix.signals) == comparable(full.signals) == comparable(changed.signals)
    assert (
        prefix.backtest.snapshots == full.backtest.snapshots[:7] == changed.backtest.snapshots[:7]
    )


def test_regime_prefix_is_causal_and_filter_blocks_unready_or_bearish_entries():
    data = frame([20, 19, 18, 17, 16, 15])
    spec = ResearchSpec(
        FixedTarget(),
        allocation=ALLOCATION,
        regime=RegimeConfig(3, 2, 3, D(100)),
        permitted_regimes=(Regime.BULLISH,),
    )
    result = run_synthetic_research({"SPY": data}, SOURCE, window(data), spec)
    assert not result.backtest.trades
    assert all(record.effective_target == Target.FLAT for record in result.signals)
    assert result.signals[-1].regime == Regime.BEARISH
    assert result.signals[0].regime is None


def test_regime_reference_is_spy_not_the_traded_symbol():
    spy, qqq = frame([20, 19, 18, 17, 16]), frame([10, 11, 12, 13, 14], "QQQ")
    spec = ResearchSpec(
        FixedTarget(), symbols=("QQQ",), allocation=ALLOCATION, regime=RegimeConfig(3, 2, 3, D(100))
    )
    result = run_synthetic_research({"SPY": spy, "QQQ": qqq}, SOURCE, window(spy), spec)
    assert not result.backtest.trades
    assert result.signals[-1].regime == Regime.BEARISH


def test_regime_filter_exits_existing_exposure():
    data = frame([10, 11, 12, 13, 10, 8, 7])
    spec = ResearchSpec(
        FixedTarget(), allocation=ALLOCATION, regime=RegimeConfig(3, 2, 3, D(100), D("0.001"))
    )
    result = run_synthetic_research({"SPY": data}, SOURCE, window(data), spec)
    assert any(record.regime == Regime.BULLISH for record in result.signals)
    assert any(trade.fill.order.request.side == "sell" for trade in result.backtest.trades)


def test_sizing_includes_costs_and_whole_share_boundaries():
    limits = RiskLimits(max_position_weight=D("0.5"))
    assert entry_size(D(100), D(2000), D(2000), limits, ExecutionCosts()) == 10
    assert entry_size(D(100), D(2000), D(2000), limits, ExecutionCosts(flat_fee=D(1))) == 9
    assert entry_size(D(3000), D(2000), D(2000), limits, ExecutionCosts()) == 0
    assert entry_size(D(1), D(0), D(0), limits, ExecutionCosts()) == 0
    assert entry_size(D(10), D(2000), D(25), limits, ExecutionCosts(flat_fee=D(1))) == 2


@pytest.mark.parametrize("cash", [D("NaN"), D("Infinity"), D(-1)])
def test_sizing_rejects_invalid_balances(cash):
    with pytest.raises(BacktestError):
        entry_size(D(10), D(2000), cash, RiskLimits(), ExecutionCosts())


def test_multiple_symbols_reserve_estimated_cash_and_use_deterministic_order():
    data = frame([100, 100, 100])
    spec = ResearchSpec(
        FixedTarget(), symbols=("SPY", "QQQ"), allocation=Allocation(D(1), 100, D(2000))
    )
    result = run_synthetic_research(
        {"SPY": data, "QQQ": frame([100, 100, 100], "QQQ")}, SOURCE, window(data), spec
    )
    first = [record for record in result.signals if record.session == data.date.iloc[0].date()]
    assert [(record.symbol, record.quantity) for record in first] == [("QQQ", 20), ("SPY", 0)]
    assert result.backtest.snapshots[1].cash == 0


def test_unsupported_next_open_gap_remains_a_logged_rejection_not_a_fill():
    data = frame([10, 30, 30], opens=[10, 30, 30])
    spec = ResearchSpec(FixedTarget(), allocation=Allocation(D(1), 1000, D(2000)))
    result = run_synthetic_research({"SPY": data}, SOURCE, window(data), spec)
    assert result.signals[0].quantity == 200
    assert result.backtest.orders[0].status == "rejected"
    assert result.backtest.orders[0].order.order_id == result.signals[0].order_id
    assert result.backtest.orders[0].order.created_on < result.backtest.orders[0].resolved_on


def test_exit_target_persists_across_order_size_limited_partial_sales():
    # A changing order notional cap need not be bypassed to flatten an episode.
    data = frame([10, 10, 30, 30, 30, 30, 30])
    spec = ResearchSpec(OneRound(), allocation=Allocation(D(1), 10, D(100)))
    result = run_synthetic_research({"SPY": data}, SOURCE, window(data), spec)
    sales = [
        trade.fill.order.request.quantity
        for trade in result.backtest.trades
        if trade.fill.order.request.side == "sell"
    ]
    assert sales == [3, 3, 3, 1]
    assert not result.backtest.snapshots[-1].positions


def test_independent_return_risk_cost_and_closed_trade_statistics():
    result = research(
        OneRound(), frame(opens=[10, 10, 12, 11]), costs=ExecutionCosts(flat_fee=D(1))
    )
    metrics = result.metrics
    assert result.backtest.snapshots[-1].equity == 2018
    assert metrics["total_return"].value == D("0.009")
    assert metrics["transaction_fees"].value == 2
    assert metrics["executed_fills"] == 2 and metrics["closed_round_trips"] == 1
    assert metrics["win_rate_closed_round_trips"].value == 1
    assert metrics["profit_factor_closed_round_trips"].value is None
    returns = [0.0, 19 / 2000, -1 / 2019, 0.0]
    sharpe = statistics.mean(returns) / statistics.stdev(returns) * math.sqrt(252)
    downside = math.sqrt(sum(min(r, 0) ** 2 for r in returns) / 4)
    sortino = statistics.mean(returns) / downside * math.sqrt(252)
    assert abs(float(metrics["sharpe_ratio"].value) - sharpe) < 1e-12
    assert abs(float(metrics["sortino_ratio"].value) - sortino) < 1e-12
    assert abs(float(metrics["annualized_return"].value) - (1.009**63 - 1)) < 1e-12
    assert abs(float(metrics["average_close_exposure"].value) - (120 / 2019 / 4)) < 1e-12


def test_win_rate_and_profit_factor_count_completed_episodes_not_partial_fills():
    result = research(TwoRounds(), frame([10, 10, 12, 12, 11]))
    assert result.metrics["closed_round_trips"] == 2
    assert result.metrics["win_rate_closed_round_trips"].value == D("0.5")
    assert result.metrics["profit_factor_closed_round_trips"].value == 2
    assert result.backtest.snapshots[-1].equity == 2010


def test_undefined_statistics_are_explicit_not_zero_or_infinity():
    result = research(FixedTarget(Target.FLAT))
    assert result.metrics["annualized_return"].value == 0
    for name in (
        "sharpe_ratio",
        "sortino_ratio",
        "win_rate_closed_round_trips",
        "profit_factor_closed_round_trips",
    ):
        assert result.metrics[name].value is None
        assert result.metrics[name].unavailable_reason
    single = research(FixedTarget(Target.FLAT), frame([10]))
    assert "fewer than two" in single.metrics["sharpe_ratio"].unavailable_reason
    zero_snapshots = tuple(
        replace(snapshot, equity=D(0), cash=D(0), holdings=D(0))
        for snapshot in result.backtest.snapshots
    )
    zero = evaluate(replace(result.backtest, snapshots=zero_snapshots))
    assert zero["annualized_return"].value == -1
    assert zero["average_close_exposure"].value is None
    assert zero["sharpe_ratio"].value is None


def test_spy_and_qqq_benchmarks_use_same_costs_and_next_open_policy():
    data = frame([10, 11, 12, 13], opens=[10, 10, 11, 12])
    costs = ExecutionCosts(flat_fee=D(1), slippage_bps=D(10))
    result = run_synthetic_research(
        {"SPY": data, "QQQ": frame([20, 21, 22, 23], "QQQ", opens=[20, 20, 21, 22])},
        SOURCE,
        window(data),
        ResearchSpec(FixedTarget(), allocation=ALLOCATION),
        costs=costs,
    )
    for reference in result.benchmarks:
        assert reference.comparison is not None and reference.unavailable_reason is None
        assert reference.backtest.costs == costs
        assert reference.backtest.orders[0].order.created_on == data.date.iloc[0].date()
        assert reference.backtest.orders[0].resolved_on == data.date.iloc[1].date()
        expected = result.metrics["total_return"].value - (
            reference.backtest.snapshots[-1].equity / 2000 - 1
        )
        assert reference.comparison["total_return_difference"] == expected
    missing = research().benchmarks[1]
    assert missing.backtest is None and "absent" in missing.unavailable_reason


def test_unfilled_benchmark_is_not_mislabelled_as_market_exposure():
    result = research(data=frame([10, 30, 30]))
    spy = result.benchmarks[0]
    assert spy.backtest.orders[0].status == "rejected"
    assert spy.comparison is None
    assert "no benchmark entry filled" in spy.unavailable_reason


@pytest.mark.parametrize("column", ["dividends", "stock_splits", "capital_gains"])
def test_corporate_actions_remain_explicitly_unsupported(column):
    data = frame()
    data.loc[1, column] = 1.0
    with pytest.raises(UnsupportedDataError):
        research(data=data)


@pytest.mark.parametrize(
    "source",
    [
        replace(SOURCE, provider="yfinance"),
        replace(SOURCE, price_basis=PriceBasis.TOTAL_RETURN),
        replace(SOURCE, price_basis=PriceBasis.SPLIT_ADJUSTED),
    ],
)
def test_adjusted_prices_are_not_relabelled_for_execution(source):
    data = frame()
    with pytest.raises(UnsupportedDataError):
        run_synthetic_research({"SPY": data}, source, window(data), ResearchSpec(FixedTarget()))


@pytest.mark.parametrize("defect", ["missing", "duplicate", "nan", "nonfinite", "negative"])
def test_invalid_data_cannot_be_silently_repaired(defect):
    data = frame()
    request_window = window(data)
    if defect == "missing":
        data = data.drop(index=1)
    elif defect == "duplicate":
        data = pd.concat([data, data.iloc[[-1]]])
    else:
        data.loc[1, "close"] = {"nan": float("nan"), "nonfinite": float("inf"), "negative": -1.0}[
            defect
        ]
    with pytest.raises(DataValidationError):
        run_synthetic_research({"SPY": data}, SOURCE, request_window, ResearchSpec(FixedTarget()))


def test_holdout_is_reserved_and_extra_future_rows_are_not_silently_sliced():
    with pytest.raises(BacktestError, match="holdout"):
        ResearchWindow("2026-12-01", "2027-01-02")
    data = frame()
    short = window(data.iloc[:2])
    with pytest.raises(DataValidationError, match="unexpected"):
        run_synthetic_research({"SPY": data}, SOURCE, short, ResearchSpec(FixedTarget()))


def test_repeated_runs_and_reports_are_reproducible_without_future_state(tmp_path):
    data = frame([10, 9, 8, 9, 10, 12])
    spec = ResearchSpec(RSIMeanReversion(2), allocation=ALLOCATION)
    result = run_synthetic_research({"SPY": data}, SOURCE, window(data), spec)
    with localcontext() as context:
        context.prec = 6
        context.rounding = ROUND_DOWN
        repeated = run_synthetic_research({"SPY": data}, SOURCE, window(data), spec)
    assert result == repeated
    first = write_research_report(result, tmp_path / "a")
    second = write_research_report(repeated, tmp_path / "b")
    for path in first.parent.rglob("*"):
        if path.is_file() and path.name not in ("COMPLETE.json", "research.json"):
            assert (
                path.read_bytes() == (second.parent / path.relative_to(first.parent)).read_bytes()
            )
    summary = json.loads(first.read_text())
    repeated_summary = json.loads(second.read_text())
    # Export identity/time intentionally differ; economic results and frozen
    # provenance remain reproducible. Each manifest independently hashes its run.
    for name in ("run_id", "report_generated_at_utc"):
        summary.pop(name)
        repeated_summary.pop(name)
    assert summary == repeated_summary
    assert summary["label"] == "Illustrative synthetic research"
    assert summary["window"]["holdout_start"] == "2027-01-01"
    assert summary["parameters"]["window"] == 2
    assert summary["input_frame_sha256"]["SPY"]
    assert (first.parent / "signals.json").exists()


@pytest.mark.parametrize(
    "factory",
    [
        lambda: Allocation(D(0)),
        lambda: Allocation(D(2)),
        lambda: Allocation(max_order_shares=True),
        lambda: ResearchWindow("2024-01-02", "2024-01-01"),
        lambda: ResearchSpec(FixedTarget(), symbols=("SPY", "SPY")),
        lambda: ResearchSpec(FixedTarget(), symbols=("BTC",)),
    ],
)
def test_invalid_research_configuration(factory):
    with pytest.raises(BacktestError):
        factory()


def test_five_symbol_support_and_symbol_order_do_not_change_execution():
    frames = {symbol: frame([10, 10, 10], symbol) for symbol in UNIVERSE}
    spec = ResearchSpec(FixedTarget(), symbols=UNIVERSE)
    result = run_synthetic_research(frames, SOURCE, window(frames["SPY"]), spec)
    reverse = run_synthetic_research(
        dict(reversed(list(frames.items()))),
        SOURCE,
        window(frames["SPY"]),
        replace(spec, symbols=tuple(reversed(UNIVERSE))),
    )
    assert result.backtest == reverse.backtest
    assert result.signals == reverse.signals
    assert len(result.backtest.trades) == 5
    assert result.backtest.snapshots[-1].cash == 0
    assert len(result.backtest.snapshots[-1].positions) == 5


def test_final_close_intent_is_logged_as_expired_not_executed():
    @dataclass(frozen=True)
    class FinalOnly(FixedTarget):
        warmup: ClassVar[int] = 4

    result = research(FinalOnly())
    assert result.signals[-1].quantity == 10
    assert result.signals[-1].eligible_open_at_utc is None
    assert result.backtest.orders[-1].status == "expired"
    assert not result.backtest.trades


def test_adapter_rejects_future_bar_and_nonchronological_context():
    data = frame()
    spec = ResearchSpec(FixedTarget(), allocation=ALLOCATION)
    adapter = StrategyAdapter(spec, window(data), RiskLimits(), ExecutionCosts())
    session, future = data.date.iloc[0].date(), data.date.iloc[1].date()
    snapshot = Portfolio().snapshot(session, {})
    bar = Bar(session, "SPY", D(10), D(11), D(9), D(10), D(1000))
    with pytest.raises(BacktestError, match="future bar"):
        adapter(CloseContext(session, {"SPY": replace(bar, session=future)}, snapshot))
    adapter(CloseContext(session, {"SPY": bar}, snapshot))
    with pytest.raises(BacktestError, match="strictly"):
        adapter(CloseContext(session, {"SPY": bar}, snapshot))


def test_partial_sales_contribute_one_completed_round_trip():
    data = frame([10, 10, 30, 30, 30, 30, 30])
    spec = ResearchSpec(OneRound(), allocation=Allocation(D(1), 10, D(100)))
    result = run_synthetic_research({"SPY": data}, SOURCE, window(data), spec)
    assert result.metrics["executed_fills"] == 5
    assert result.metrics["closed_round_trips"] == 1
    assert result.metrics["win_rate_closed_round_trips"].value == 1
    assert result.metrics["profit_factor_closed_round_trips"].value is None
