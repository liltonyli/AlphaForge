"""Descriptive, prefix-only trend/volatility/drawdown classification."""

from collections.abc import Sequence
from dataclasses import dataclass
from decimal import Decimal
from enum import StrEnum

from alphaforge.backtesting.models import BacktestError, decimal_math, number
from alphaforge.strategies.indicators import moving_average, prices, sample_std, window_size


class Regime(StrEnum):
    BULLISH = "bullish"
    BEARISH = "bearish"
    HIGH_VOLATILITY = "high_volatility"
    SIDEWAYS = "sideways"


@dataclass(frozen=True)
class RegimeConfig:
    trend_window: int = 100
    volatility_window: int = 20
    drawdown_window: int = 60
    high_volatility: Decimal = Decimal("0.30")
    trend_band: Decimal = Decimal("0.01")
    drawdown_trigger: Decimal = Decimal("0.15")

    def __post_init__(self) -> None:
        window_size(self.trend_window)
        window_size(self.volatility_window, 2)
        window_size(self.drawdown_window)
        for name in ("high_volatility", "trend_band", "drawdown_trigger"):
            object.__setattr__(self, name, number(getattr(self, name)))
        if self.high_volatility <= 0 or not 0 <= self.trend_band < 1:
            raise BacktestError("invalid regime volatility threshold or trend band")
        if not 0 < self.drawdown_trigger <= 1:
            raise BacktestError("drawdown_trigger must be in (0, 1]")

    @property
    def warmup(self) -> int:
        return max(self.trend_window, self.volatility_window + 1, self.drawdown_window)


@dataclass(frozen=True)
class RegimeObservation:
    regime: Regime | None
    average: Decimal | None = None
    annualized_volatility: Decimal | None = None
    rolling_drawdown: Decimal | None = None


@decimal_math
def classify_regime(values: Sequence[Decimal], config: RegimeConfig) -> RegimeObservation:
    observed = prices(values)
    if len(observed) < config.warmup:
        return RegimeObservation(None)
    average = moving_average(observed, config.trend_window)
    tail = observed[-config.volatility_window - 1 :]
    returns = [right / left - 1 for left, right in zip(tail[:-1], tail[1:], strict=True)]
    volatility = sample_std(returns) * Decimal(252).sqrt()
    drawdown = 1 - observed[-1] / max(observed[-config.drawdown_window :])
    if volatility >= config.high_volatility:
        regime = Regime.HIGH_VOLATILITY
    elif drawdown >= config.drawdown_trigger or observed[-1] < average * (1 - config.trend_band):
        regime = Regime.BEARISH
    elif observed[-1] > average * (1 + config.trend_band):
        regime = Regime.BULLISH
    else:
        regime = Regime.SIDEWAYS
    return RegimeObservation(regime, average, volatility, drawdown)
