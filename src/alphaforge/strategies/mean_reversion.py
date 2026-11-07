"""RSI and rolling z-score hysteresis models; low values do not guarantee rebounds."""

from collections.abc import Sequence
from dataclasses import dataclass
from decimal import Decimal
from typing import ClassVar

from alphaforge.backtesting.models import BacktestError, Bar, number
from alphaforge.strategies.base import Decision, Target
from alphaforge.strategies.indicators import rolling_zscore, wilder_rsi, window_size


@dataclass(frozen=True)
class RSIMeanReversion:
    window: int = 14
    entry: Decimal = Decimal("30")
    exit: Decimal = Decimal("55")
    name: ClassVar[str] = "rsi_mean_reversion"

    def __post_init__(self) -> None:
        window_size(self.window)
        object.__setattr__(self, "entry", number(self.entry))
        object.__setattr__(self, "exit", number(self.exit))
        if not 0 <= self.entry < self.exit <= 100:
            raise BacktestError("RSI thresholds require 0 <= entry < exit <= 100")

    @property
    def warmup(self) -> int:
        return self.window + 1

    def decide(self, history: Sequence[Bar], previous: Target) -> Decision:
        rsi = wilder_rsi([bar.close for bar in history], self.window)
        values = (("rsi", rsi),)
        if rsi is None:
            return Decision(None, "warmup", values)
        target = Target.LONG if rsi <= self.entry else Target.FLAT if rsi >= self.exit else previous
        return Decision(target, "RSI hysteresis", values)


@dataclass(frozen=True)
class ZScoreMeanReversion:
    window: int = 20
    entry: Decimal = Decimal("-2")
    exit: Decimal = Decimal("0")
    name: ClassVar[str] = "zscore_mean_reversion"

    def __post_init__(self) -> None:
        window_size(self.window, 2)
        object.__setattr__(self, "entry", number(self.entry))
        object.__setattr__(self, "exit", number(self.exit))
        if not self.entry < self.exit:
            raise BacktestError("z-score entry must be below exit")

    @property
    def warmup(self) -> int:
        return self.window

    def decide(self, history: Sequence[Bar], previous: Target) -> Decision:
        zscore = rolling_zscore([bar.close for bar in history], self.window)
        values = (("zscore", zscore),)
        if zscore is None:
            reason = (
                "warmup" if len(history) < self.window else "undefined zero variance; retain target"
            )
            return Decision(None, reason, values)
        target = (
            Target.LONG
            if zscore <= self.entry
            else Target.FLAT
            if zscore >= self.exit
            else previous
        )
        return Decision(target, "z-score hysteresis", values)
