"""Prefix-only strategies using audited execution and opt-in corporate-action accounting."""

import hashlib
import io
import json
from collections.abc import Mapping
from dataclasses import dataclass, is_dataclass, replace
from datetime import date, timedelta
from decimal import Decimal
from pathlib import Path

import exchange_calendars as xcals
import pandas as pd

from alphaforge.backtesting.contracts import CorporateData
from alphaforge.backtesting.engine import (
    BacktestEngine,
    BacktestResult,
    _historical_preflight,
    _require_synthetic_source,
)
from alphaforge.backtesting.execution import ExecutionCosts, RiskLimits
from alphaforge.backtesting.metrics import BenchmarkCurve, compare_benchmark
from alphaforge.backtesting.models import (
    UNIVERSE,
    BacktestError,
    Bar,
    CloseContext,
    DataSource,
    OrderRequest,
    Side,
    decimal_math,
    money,
    price,
)
from alphaforge.backtesting.publication import publish_report
from alphaforge.backtesting.reporting import _report_artifacts, _write_report
from alphaforge.data.validation import expected_sessions
from alphaforge.strategies.base import Decision, SignalRecord, Strategy, Target
from alphaforge.strategies.evaluation import Measure, evaluate
from alphaforge.strategies.indicators import window_size
from alphaforge.strategies.provenance import (
    canonical,
    capture_provenance,
    encode,
    implementation_hashes,
)
from alphaforge.strategies.regimes import Regime, RegimeConfig, classify_regime
from alphaforge.strategies.sizing import Allocation, entry_size, exit_size


@dataclass(frozen=True)
class ResearchWindow:
    start: str
    end: str
    holdout_start: str = "2027-01-01"

    def __post_init__(self) -> None:
        for bound in (self.start, self.end, self.holdout_start):
            if date.fromisoformat(bound).isoformat() != bound:
                raise BacktestError("research bounds require YYYY-MM-DD")
        if not self.start < self.end <= self.holdout_start:
            raise BacktestError("require start < end <= reserved holdout_start; no holdout access")


@dataclass(frozen=True)
class ResearchSpec:
    strategy: Strategy
    symbols: tuple[str, ...] = ("SPY",)
    allocation: Allocation = Allocation()
    regime: RegimeConfig | None = None
    regime_symbol: str = "SPY"
    permitted_regimes: tuple[Regime, ...] = (Regime.BULLISH, Regime.SIDEWAYS)

    def __post_init__(self) -> None:
        if (
            not self.symbols
            or len(set(self.symbols)) != len(self.symbols)
            or not set(self.symbols).issubset(UNIVERSE)
        ):
            raise BacktestError("strategy symbols must be unique members of the initial universe")
        if (
            not is_dataclass(self.strategy)
            or isinstance(self.strategy, type)
            or not callable(getattr(self.strategy, "decide", None))
        ):
            raise BacktestError("strategy must expose a dataclass configuration and decide method")
        window_size(self.strategy.warmup)
        if not isinstance(self.strategy.name, str) or not self.strategy.name:
            raise BacktestError("strategy must declare a name")
        if self.regime_symbol not in UNIVERSE:
            raise BacktestError("invalid regime reference symbol")
        if any(not isinstance(value, Regime) for value in self.permitted_regimes):
            raise BacktestError("permitted_regimes must contain Regime values")


@dataclass(frozen=True)
class BenchmarkResult:
    symbol: str
    backtest: BacktestResult | None
    comparison: dict | None
    unavailable_reason: str | None


@dataclass(frozen=True)
class ResearchResult:
    backtest: BacktestResult
    spec: ResearchSpec
    window: ResearchWindow
    signals: tuple[SignalRecord, ...]
    metrics: dict[str, Measure | int]
    benchmarks: tuple[BenchmarkResult, ...]
    input_hashes: tuple[tuple[str, str], ...]
    provenance_json: str


class StrategyAdapter:
    """Fresh state per run. Only the current completed bar enters each history."""

    def __init__(
        self,
        spec: ResearchSpec,
        window: ResearchWindow,
        limits: RiskLimits,
        costs: ExecutionCosts,
    ) -> None:
        self.spec, self.limits, self.costs = spec, limits, costs
        sessions = expected_sessions(window.start, window.end)
        calendar = xcals.get_calendar(
            "XNYS",
            start=date.fromisoformat(window.start) - timedelta(days=7),
            end=date.fromisoformat(window.end) + timedelta(days=7),
        )
        self.timings = {
            session.date(): (
                calendar.session_close(session).to_pydatetime(),
                calendar.session_open(sessions[index + 1]).to_pydatetime()
                if index + 1 < len(sessions)
                else None,
            )
            for index, session in enumerate(sessions)
        }
        self.history: dict[str, list[Bar]] = {}
        self.targets = dict.fromkeys(spec.symbols, Target.FLAT)
        self.records: list[SignalRecord] = []
        self.sequence = 0
        self.last_session: date | None = None

    @decimal_math
    def __call__(self, context: CloseContext) -> tuple[OrderRequest, ...]:
        if context.session not in self.timings or any(
            bar.session != context.session for bar in context.bars.values()
        ):
            raise BacktestError("strategy context contains an out-of-range or future bar")
        required = set(self.spec.symbols)
        if self.spec.regime is not None:
            required.add(self.spec.regime_symbol)
        if not required.issubset(context.bars):
            raise BacktestError("strategy context is missing required symbols")
        if self.last_session is not None and context.session <= self.last_session:
            raise BacktestError("strategy context must advance strictly by session")
        self.last_session = context.session
        input_bars = context.indicator_bars if context.indicator_bars is not None else context.bars
        if set(input_bars) != set(context.bars) or any(
            bar.session != context.session for bar in input_bars.values()
        ):
            raise BacktestError("indicator context must match current execution symbols/session")
        if context.indicator_bars is None:
            # Rebase only the already observed prefix, when a split becomes
            # effective and known. Prior signal records remain immutable.
            for split in context.applied_splits:
                factor = Decimal(split.denominator) / split.numerator
                self.history[split.symbol] = [
                    replace(
                        bar,
                        open=bar.open * factor,
                        high=bar.high * factor,
                        low=bar.low * factor,
                        close=bar.close * factor,
                        volume=bar.volume / factor,
                    )
                    for bar in self.history.get(split.symbol, ())
                ]
        for symbol, bar in input_bars.items():
            self.history.setdefault(symbol, []).append(bar)
        regime = None
        if self.spec.regime is not None:
            regime = classify_regime(
                [bar.close for bar in self.history[self.spec.regime_symbol]], self.spec.regime
            ).regime
        positions = {
            value.position.symbol: value.position.quantity for value in context.portfolio.positions
        }
        drafts = []
        for symbol in sorted(self.spec.symbols):
            history = tuple(self.history[symbol])
            decision = (
                self.spec.strategy.decide(history, self.targets[symbol])
                if (len(history) >= self.spec.strategy.warmup)
                else Decision(None, "warmup")
            )
            if not isinstance(decision, Decision):
                raise BacktestError("strategy must return a Decision")
            if decision.target is not None:
                self.targets[symbol] = decision.target
            target = self.targets[symbol]
            blocked = self.spec.regime is not None and regime not in self.spec.permitted_regimes
            if blocked:
                target = Target.FLAT
            held = positions.get(symbol, 0)
            side = (
                Side.BUY
                if target == Target.LONG and not held
                else (Side.SELL if target == Target.FLAT and held else None)
            )
            drafts.append((symbol, decision, target, side, blocked))
        drafts.sort(key=lambda draft: (0 if draft[3] == Side.SELL else 1, draft[0]))
        requests = []
        available = context.portfolio.cash
        projected_equity = context.portfolio.equity
        projected_values = {
            value.position.symbol: value.market_value for value in context.portfolio.positions
        }
        for symbol, decision, target, side, blocked in drafts:
            close = context.bars[symbol].close
            quantity = 0
            note = "regime blocks long exposure" if blocked else decision.reason
            if side == Side.BUY:
                quantity = (
                    entry_size(
                        close,
                        projected_equity,
                        available,
                        self.limits,
                        self.costs,
                        position_values=projected_values,
                        symbol=symbol,
                        noncash_assets=context.portfolio.dividend_receivables,
                    )
                    if available > 0 and projected_equity > 0
                    else 0
                )
            elif side == Side.SELL:
                quantity = exit_size(close, positions[symbol], self.limits, self.costs)
            identifier = None
            if side is not None and quantity:
                self.sequence += 1
                identifier = f"order-{self.sequence:06d}"
                requests.append(OrderRequest(symbol, side, quantity))
                direction = 1 if side == Side.BUY else -1
                estimated_price = price(close * (1 + direction * self.costs.slippage_bps / 10000))
                fee = money(self.costs.flat_fee + self.costs.per_share_fee * quantity)
                cost = direction * (estimated_price - close) * quantity + fee
                projected_equity -= cost
                if side == Side.BUY:
                    available -= estimated_price * quantity + fee
                    projected_values[symbol] = (
                        projected_values.get(symbol, Decimal(0)) + close * quantity
                    )
                else:
                    # Reserve sale costs but neither credit proceeds nor release
                    # exposure: subsequent buys must not depend on a sale filling.
                    available -= cost
            elif side is not None:
                note += "; no feasible whole-share order at the close estimate"
            timestamp, eligible = self.timings[context.session]
            self.records.append(
                SignalRecord(
                    context.session,
                    symbol,
                    self.spec.strategy.name,
                    timestamp,
                    eligible,
                    decision,
                    target,
                    regime.value if regime is not None else None,
                    identifier,
                    side.value if identifier else None,
                    quantity,
                    note,
                )
            )
        return tuple(requests)


def _benchmark(
    symbol: str,
    frames: Mapping[str, pd.DataFrame],
    source: DataSource,
    window: ResearchWindow,
    limits: RiskLimits,
    costs: ExecutionCosts,
    strategy_result: BacktestResult,
    corporate_data: CorporateData | None = None,
) -> BenchmarkResult:
    if symbol not in frames:
        return BenchmarkResult(
            symbol, None, None, "reference symbol absent; no download or filling"
        )
    first = True

    def signal(context: CloseContext) -> tuple[OrderRequest, ...]:
        nonlocal first
        if not first:
            return ()
        first = False
        quantity = entry_size(
            context.bars[symbol].close,
            context.portfolio.equity,
            context.portfolio.cash,
            limits,
            costs,
        )
        return (OrderRequest(symbol, Side.BUY, quantity),) if quantity else ()

    result = BacktestEngine(limits, costs).run_synthetic(
        {symbol: frames[symbol]},
        source,
        window.start,
        window.end,
        signal,
        corporate_data=corporate_data.subset({symbol}) if corporate_data else None,
    )
    if not result.trades:
        return BenchmarkResult(
            symbol, result, None, "no benchmark entry filled; no price-exposure comparison"
        )
    curve = BenchmarkCurve(
        f"{symbol} delayed-entry whole-share buy-and-hold (same execution costs)",
        limits.starting_cash,
        tuple((s.session, s.equity) for s in result.snapshots),
    )
    comparison = compare_benchmark(
        [s.session for s in strategy_result.snapshots],
        strategy_result.limits.starting_cash,
        [s.equity for s in strategy_result.snapshots],
        curve,
    )
    return BenchmarkResult(symbol, result, comparison, None)


def run_research(
    frames: Mapping[str, pd.DataFrame],
    source: DataSource,
    window: ResearchWindow,
    spec: ResearchSpec,
    *,
    limits: RiskLimits | None = None,
    costs: ExecutionCosts | None = None,
    corporate_data: CorporateData | None = None,
) -> ResearchResult:
    """Historical research is closed until an independently reviewed adapter exists."""
    _historical_preflight(frames, source, window.start, window.end, corporate_data)


def run_synthetic_research(
    frames: Mapping[str, pd.DataFrame],
    source: DataSource,
    window: ResearchWindow,
    spec: ResearchSpec,
    *,
    limits: RiskLimits | None = None,
    costs: ExecutionCosts | None = None,
    corporate_data: CorporateData | None = None,
) -> ResearchResult:
    _require_synthetic_source(source)
    limits = limits if limits is not None else RiskLimits()
    costs = costs if costs is not None else ExecutionCosts()
    if not set(spec.symbols).issubset(frames):
        raise BacktestError("missing configured strategy symbol")
    if spec.regime is not None and spec.regime_symbol not in frames:
        raise BacktestError("missing regime reference symbol")
    effective = replace(
        limits,
        max_position_weight=min(limits.max_position_weight, spec.allocation.max_weight),
        max_order_shares=min(limits.max_order_shares, spec.allocation.max_order_shares),
        max_order_notional=min(limits.max_order_notional, spec.allocation.max_order_notional),
    )
    inputs = {symbol: frame.copy(deep=True) for symbol, frame in frames.items()}
    configuration = {
        "execution_mode": "synthetic_demonstration_only",
        "strategy_implementation": type(spec.strategy).__module__
        + "."
        + type(spec.strategy).__qualname__,
        "strategy_name": spec.strategy.name,
        "specification": spec,
        "window": window,
        "source": source,
        "caller_limits": limits,
        "effective_limits": effective,
        "costs": costs,
        "corporate_data": corporate_data.description() if corporate_data else None,
    }
    provenance = capture_provenance(configuration, spec.strategy)
    adapter = StrategyAdapter(spec, window, effective, costs)
    result = BacktestEngine(effective, costs).run_synthetic(
        inputs, source, window.start, window.end, adapter, corporate_data=corporate_data
    )
    references = tuple(
        _benchmark(symbol, inputs, source, window, limits, costs, result, corporate_data)
        for symbol in ("SPY", "QQQ")
    )
    hashes = []
    datasets = []
    for symbol, frame in sorted(inputs.items()):
        stream = io.BytesIO()
        frame.to_parquet(stream, index=True)
        hashes.append((symbol, hashlib.sha256(stream.getvalue()).hexdigest()))
        datasets.append(
            {
                "symbol": symbol,
                "provider": source.provider,
                "dataset_id": source.dataset_id,
                "price_basis": source.price_basis,
                "frame_sha256": hashes[-1][1],
                "rows": len(frame),
                "first_session": frame.date.iloc[0].date(),
                "last_session": frame.date.iloc[-1].date(),
                "missing_sessions": 0,
                "duplicate_sessions": 0,
                "coverage_validation": "complete XNYS request validated by Phase 2A preflight",
            }
        )
    if implementation_hashes(spec.strategy) != provenance["implementation_sha256"]:
        raise BacktestError("implementation source changed during research run")
    if json.loads(canonical(configuration)) != provenance["configuration"]:
        raise BacktestError("strategy configuration changed during research run")
    provenance["datasets"] = datasets
    return ResearchResult(
        result,
        spec,
        window,
        tuple(adapter.records),
        evaluate(result),
        references,
        tuple(hashes),
        canonical(provenance),
    )


def write_research_report(result: ResearchResult, output: Path) -> Path:
    """Publish a new complete run under output; never overwrite prior experiments.

    Interrupted attempts stay under .incomplete-* and are never valid reports.
    Consumers require a run-* directory AND COMPLETE.json with artifact hashes.
    """
    _require_synthetic_source(result.backtest.source)
    expected = {"research.json", "signals.json"}
    expected.update("strategy/" + name for name in _report_artifacts(result.backtest))
    for reference in result.benchmarks:
        if reference.backtest is not None:
            _require_synthetic_source(reference.backtest.source)
            expected.update(
                f"benchmarks/{reference.symbol}/" + name
                for name in _report_artifacts(reference.backtest)
            )

    def writer(staging: Path, identifier: str, generated: str) -> None:
        _write_research_report(result, staging, identifier, generated)

    published = publish_report(output, expected, writer)
    return published / "research.json"


def _write_research_report(
    result: ResearchResult, output: Path, identifier: str, generated: str
) -> None:
    provenance = json.loads(result.provenance_json)
    configuration = provenance["configuration"]
    _write_report(result.backtest, output / "strategy")
    comparisons = []
    for reference in result.benchmarks:
        if reference.backtest is not None:
            _write_report(reference.backtest, output / "benchmarks" / reference.symbol)
        comparisons.append(
            {
                "symbol": reference.symbol,
                "comparison": reference.comparison,
                "unavailable_reason": reference.unavailable_reason,
            }
        )
    summary = {
        "run_id": identifier,
        "report_generated_at_utc": generated,
        "provenance": provenance,
        "label": "Illustrative synthetic research"
        if result.backtest.source.illustrative
        else "Historical research; unvalidated signals, no profitability claim",
        "strategy": configuration["strategy_name"],
        "parameters": configuration["specification"]["strategy"],
        "specification": configuration["specification"],
        "window": result.window,
        "metrics": result.metrics,
        "benchmarks": comparisons,
        "input_frame_sha256": dict(result.input_hashes),
        "hash_semantics": "Parquet representation of supplied frames, not vendor HTTP bytes",
        "source": result.backtest.source,
        "software": provenance["software"],
        "strategy_implementation": configuration["strategy_implementation"],
        "implementation_sha256": {
            name.removeprefix("strategies/"): value
            for name, value in provenance["implementation_sha256"].items()
            if name.startswith("strategies/")
        },
        "metric_conventions": {
            "annual_sessions": 252,
            "risk_free_daily": "0",
            "downside_target_daily": "0",
            "volatility_ddof": 1,
            "trade_statistics": "completed flat-to-flat position episodes",
            "sampling": "daily closes including initial-equity-to-first-close return",
        },
        "methodology": (
            "fixed configuration demonstration; no search, selection, or holdout evaluation"
        ),
    }
    for name, value in (("research", summary), ("signals", result.signals)):
        (output / f"{name}.json").write_text(
            json.dumps(value, default=encode, indent=2, allow_nan=False) + "\n", encoding="utf-8"
        )
