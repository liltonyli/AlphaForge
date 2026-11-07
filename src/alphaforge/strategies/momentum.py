"""Unoptimized moving-average trend and prior-range breakout research models."""

from collections.abc import Sequence
from dataclasses import dataclass
from typing import ClassVar

from alphaforge.backtesting.models import BacktestError, Bar
from alphaforge.strategies.base import Decision, Target
from alphaforge.strategies.indicators import moving_average, prior_extreme, window_size


@dataclass(frozen=True)
class MovingAverageTrend:
    short_window: int = 20
    long_window: int = 100
    name: ClassVar[str] = "moving_average_trend"

    def __post_init__(self) -> None:
        window_size(self.short_window)
        window_size(self.long_window)
        if self.short_window >= self.long_window:
            raise BacktestError("short_window must precede long_window")

    @property
    def warmup(self) -> int:
        return self.long_window

    def decide(self, history: Sequence[Bar], previous: Target) -> Decision:
        closes = [bar.close for bar in history]
        short = moving_average(closes, self.short_window)
        long = moving_average(closes, self.long_window)
        values = (("short_average", short), ("long_average", long))
        if long is None:
            return Decision(None, "warmup", values)
        return Decision(Target.LONG if short > long else Target.FLAT, "trend condition", values)


@dataclass(frozen=True)
class BreakoutMomentum:
    lookback: int = 20
    exit_lookback: int = 10
    name: ClassVar[str] = "breakout_momentum"

    def __post_init__(self) -> None:
        window_size(self.lookback)
        window_size(self.exit_lookback)

    @property
    def warmup(self) -> int:
        return max(self.lookback, self.exit_lookback) + 1

    def decide(self, history: Sequence[Bar], previous: Target) -> Decision:
        upper = prior_extreme([bar.high for bar in history], self.lookback)
        lower = prior_extreme([bar.low for bar in history], self.exit_lookback, highest=False)
        values = (("prior_high", upper), ("prior_low", lower))
        if upper is None or lower is None:
            return Decision(None, "warmup", values)
        if history[-1].close < lower:
            return Decision(Target.FLAT, "prior-low exit", values)
        if history[-1].close > upper:
            return Decision(Target.LONG, "prior-high breakout", values)
        return Decision(previous, "retain target", values)
