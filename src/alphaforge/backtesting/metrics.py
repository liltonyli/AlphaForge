"""Cash-flow-free equity metrics with an explicit pre-run initial-equity anchor."""

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date
from decimal import Decimal

from alphaforge.backtesting.models import ZERO, BacktestError, decimal_math, number


@dataclass(frozen=True)
class Performance:
    total_return: Decimal
    maximum_drawdown: Decimal


@dataclass(frozen=True)
class BenchmarkCurve:
    label: str
    starting_equity: Decimal
    values: tuple[tuple[date, Decimal], ...]


@decimal_math
def performance(starting_equity: Decimal, values: Sequence[Decimal]) -> Performance:
    initial = number(starting_equity)
    if initial <= 0 or not values:
        raise BacktestError("metrics require positive initial equity and a nonempty curve")
    curve = [number(value) for value in values]
    if any(value < 0 for value in curve):
        raise BacktestError("equity must be nonnegative")
    peak, drawdown = initial, ZERO
    for value in curve:
        peak = max(peak, value)
        drawdown = max(drawdown, (peak - value) / peak)
    return Performance(curve[-1] / initial - 1, drawdown)


@decimal_math
def compare_benchmark(
    sessions: Sequence[date],
    starting_equity: Decimal,
    values: Sequence[Decimal],
    benchmark: BenchmarkCurve,
) -> dict[str, str | Performance | Decimal]:
    if len(sessions) != len(values) or tuple(sessions) != tuple(day for day, _ in benchmark.values):
        raise BacktestError("benchmark requires exact session alignment; no filling")
    if tuple(sessions) != tuple(sorted(set(sessions))):
        raise BacktestError("benchmark sessions must be ascending and unique")
    strategy = performance(starting_equity, values)
    reference = performance(benchmark.starting_equity, [value for _, value in benchmark.values])
    return {
        "label": benchmark.label,
        "strategy": strategy,
        "benchmark": reference,
        "total_return_difference": strategy.total_return - reference.total_return,
    }
