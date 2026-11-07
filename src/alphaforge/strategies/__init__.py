"""Deterministic Phase 2B research models; no live trading or parameter optimization."""

from alphaforge.strategies.mean_reversion import RSIMeanReversion, ZScoreMeanReversion
from alphaforge.strategies.momentum import BreakoutMomentum, MovingAverageTrend
from alphaforge.strategies.research import (
    ResearchSpec,
    ResearchWindow,
    run_research,
    run_synthetic_research,
)
from alphaforge.strategies.sizing import Allocation

__all__ = [
    "Allocation",
    "BreakoutMomentum",
    "MovingAverageTrend",
    "RSIMeanReversion",
    "ResearchSpec",
    "ResearchWindow",
    "ZScoreMeanReversion",
    "run_research",
    "run_synthetic_research",
]
