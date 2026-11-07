"""Deterministic indicator and strategy rules with explicitly synthetic observations."""

from dataclasses import replace
from datetime import date
from decimal import Decimal

import pytest

from alphaforge.backtesting.models import BacktestError, Bar
from alphaforge.strategies.base import Target
from alphaforge.strategies.indicators import (
    moving_average,
    prior_extreme,
    rolling_zscore,
    sample_std,
    wilder_rsi,
)
from alphaforge.strategies.mean_reversion import RSIMeanReversion, ZScoreMeanReversion
from alphaforge.strategies.momentum import BreakoutMomentum, MovingAverageTrend
from alphaforge.strategies.regimes import Regime, RegimeConfig, classify_regime

D = Decimal


def bars(values):
    return tuple(
        Bar(
            date(2024, 1, index + 2),
            "SPY",
            D(str(value)),
            D(str(value)) + D("0.1"),
            D(str(value)) - D("0.1"),
            D(str(value)),
            D(1000),
        )
        for index, value in enumerate(values)
    )


def test_moving_average_known_result_and_warmup():
    assert moving_average([D(1), D(2)], 3) is None
    assert moving_average([D(99), D(1), D(2), D(3)], 3) == 2


def test_wilder_initialization_and_recursive_smoothing():
    assert wilder_rsi([D(10), D(12)], 2) is None
    assert abs(wilder_rsi([D(10), D(12), D(11)], 2) - D(200) / 3) < D("1e-24")
    # Initial avg gain=1, loss=.5; next +3 => gain=2, loss=.25, RSI=800/9.
    assert abs(wilder_rsi([D(10), D(12), D(11), D(14)], 2) - D(800) / 9) < D("1e-24")


@pytest.mark.parametrize(
    "values,expected",
    [
        ([1, 2, 3, 4], 100),
        ([4, 3, 2, 1], 0),
        ([2, 2, 2, 2], 50),
    ],
)
def test_rsi_zero_gain_loss_edges(values, expected):
    assert wilder_rsi([D(value) for value in values], 2) == expected


def test_zscore_sample_ddof_and_zero_variance():
    assert sample_std([D(1), D(2), D(3)]) == 1
    assert rolling_zscore([D(1), D(2)], 3) is None
    assert rolling_zscore([D(1), D(2), D(3)], 3) == 1
    assert rolling_zscore([D(3), D(2), D(1)], 3) == -1
    assert rolling_zscore([D(2)] * 3, 3) is None


def test_prior_extreme_excludes_current_observation():
    assert prior_extreme([D(2), D(4)], 2) is None
    assert prior_extreme([D(2), D(4), D(999)], 2) == 4
    assert prior_extreme([D(2), D(4), D("0.5")], 2, highest=False) == 2


@pytest.mark.parametrize(
    "function,window",
    [
        (moving_average, 2),
        (wilder_rsi, 2),
        (rolling_zscore, 2),
        (prior_extreme, 2),
    ],
)
@pytest.mark.parametrize("value", [D("NaN"), D("Infinity"), D(0), D(-1), True])
def test_invalid_indicator_observations_are_never_filled(function, window, value):
    with pytest.raises(BacktestError):
        function([D(1), value, D(2)], window)


@pytest.mark.parametrize("function", [moving_average, wilder_rsi, rolling_zscore, prior_extreme])
@pytest.mark.parametrize("window", [0, -1, True, 2.5])
def test_invalid_windows(function, window):
    with pytest.raises(BacktestError):
        function([D(1), D(2)], window)


def test_trend_entry_reversal_and_equality_exit():
    model = MovingAverageTrend(2, 3)
    assert model.warmup == 3
    assert model.decide(bars([1, 2]), Target.FLAT).target is None
    assert model.decide(bars([1, 2, 3]), Target.FLAT).target == Target.LONG
    assert model.decide(bars([3, 2, 1]), Target.LONG).target == Target.FLAT
    assert model.decide(bars([2, 2, 2]), Target.LONG).target == Target.FLAT


def test_breakout_uses_prior_high_and_configured_prior_low_exit():
    model = BreakoutMomentum(2, 2)
    observed = list(bars([1, 2, 3]))
    observed[-1] = replace(observed[-1], high=D(1000))
    decision = model.decide(observed, Target.FLAT)
    assert model.warmup == 3 and decision.target == Target.LONG
    assert dict(decision.indicators)["prior_high"] == D("2.1")
    assert model.decide(bars([3, 2, 1]), Target.LONG).target == Target.FLAT
    assert model.decide(bars([3, 2, 2]), Target.LONG).target == Target.LONG


def test_rsi_entry_hysteresis_and_exit():
    model = RSIMeanReversion(2)
    assert model.warmup == 3
    assert model.decide(bars([12, 11, 10]), Target.FLAT).target == Target.LONG
    assert model.decide(bars([12, 11, 10, 11]), Target.LONG).target == Target.LONG
    assert model.decide(bars([12, 11, 10, 11, 12]), Target.LONG).target == Target.FLAT


def test_zscore_entry_exit_and_flat_variance_retains_target():
    model = ZScoreMeanReversion(3, D("-0.9"))
    assert model.decide(bars([3, 2, 1]), Target.FLAT).target == Target.LONG
    assert model.decide(bars([1, 2, 3]), Target.LONG).target == Target.FLAT
    decision = model.decide(bars([2, 2, 2]), Target.LONG)
    assert decision.target is None and "zero variance" in decision.reason


@pytest.mark.parametrize(
    "values,expected",
    [
        ([100, 101, 102, 103], Regime.BULLISH),
        ([103, 102, 101, 100], Regime.BEARISH),
        ([100, 100, 100, 100], Regime.SIDEWAYS),
        ([100, 150, 75, 110], Regime.HIGH_VOLATILITY),
    ],
)
def test_regime_classification_is_descriptive_and_prefix_only(values, expected):
    config = RegimeConfig(3, 2, 3, D("1"), D("0.001"))
    assert classify_regime([D(value) for value in values], config).regime == expected
    assert classify_regime([D(value) for value in values[:2]], config).regime is None


def test_regime_rolling_drawdown_overrides_small_trend_band():
    config = RegimeConfig(2, 2, 4, D(100), D("0.01"), D("0.15"))
    observation = classify_regime([D(100), D(70), D(75), D(80)], config)
    assert observation.rolling_drawdown == D("0.2")
    assert observation.regime == Regime.BEARISH  # Despite being above the short average.


@pytest.mark.parametrize(
    "factory",
    [
        lambda: MovingAverageTrend(3, 2),
        lambda: MovingAverageTrend(True, 4),
        lambda: BreakoutMomentum(0, 2),
        lambda: RSIMeanReversion(2, D(60), D(50)),
        lambda: RSIMeanReversion(2, D("NaN")),
        lambda: ZScoreMeanReversion(1),
        lambda: ZScoreMeanReversion(3, D(1), D(0)),
        lambda: RegimeConfig(volatility_window=1),
        lambda: RegimeConfig(trend_band=D(1)),
        lambda: RegimeConfig(drawdown_trigger=D(0)),
    ],
)
def test_invalid_strategy_parameters(factory):
    with pytest.raises(BacktestError):
        factory()
