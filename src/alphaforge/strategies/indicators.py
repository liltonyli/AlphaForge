"""Causal indicator mathematics over an explicitly supplied observed prefix."""

from collections.abc import Sequence
from decimal import Decimal

from alphaforge.backtesting.models import BacktestError, decimal_math, number


def window_size(value: int, minimum: int = 1) -> None:
    if type(value) is not int or value < minimum:
        raise BacktestError(f"window must be an integer >= {minimum}")


def prices(values: Sequence[Decimal]) -> tuple[Decimal, ...]:
    result = tuple(number(value) for value in values)
    if any(value <= 0 for value in result):
        raise BacktestError("indicator observations must be finite and positive")
    return result


@decimal_math
def moving_average(values: Sequence[Decimal], window: int) -> Decimal | None:
    window_size(window)
    observed = prices(values)
    return sum(observed[-window:]) / window if len(observed) >= window else None


@decimal_math
def sample_std(values: Sequence[Decimal]) -> Decimal | None:
    observed = tuple(number(value) for value in values)
    if len(observed) < 2:
        return None
    mean = sum(observed) / len(observed)
    return (sum((value - mean) ** 2 for value in observed) / (len(observed) - 1)).sqrt()


@decimal_math
def wilder_rsi(values: Sequence[Decimal], window: int = 14) -> Decimal | None:
    """Seed with n changes, then Wilder smoothing. Flat=50, gain-only=100, loss-only=0."""
    window_size(window)
    observed = prices(values)
    if len(observed) <= window:
        return None
    changes = [right - left for left, right in zip(observed[:-1], observed[1:], strict=True)]
    gains = [max(value, Decimal(0)) for value in changes]
    losses = [max(-value, Decimal(0)) for value in changes]
    gain, loss = sum(gains[:window]) / window, sum(losses[:window]) / window
    for next_gain, next_loss in zip(gains[window:], losses[window:], strict=True):
        gain = (gain * (window - 1) + next_gain) / window
        loss = (loss * (window - 1) + next_loss) / window
    if gain == loss == 0:
        return Decimal(50)
    if loss == 0:
        return Decimal(100)
    return 100 * gain / (gain + loss)


@decimal_math
def rolling_zscore(values: Sequence[Decimal], window: int = 20) -> Decimal | None:
    """Current close against a trailing window including that close, sample ddof=1.

    Zero variance is undefined, not evidence for an entry or exit.
    """
    window_size(window, 2)
    observed = prices(values)
    if len(observed) < window:
        return None
    trailing = observed[-window:]
    deviation = sample_std(trailing)
    if deviation == 0:
        return None
    return (trailing[-1] - sum(trailing) / window) / deviation


def prior_extreme(
    values: Sequence[Decimal], window: int, *, highest: bool = True
) -> Decimal | None:
    """Exclude the current observation from a historical high/low threshold."""
    window_size(window)
    observed = prices(values)
    if len(observed) <= window:
        return None
    trailing = observed[-window - 1 : -1]
    return max(trailing) if highest else min(trailing)
