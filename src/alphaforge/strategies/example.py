"""Fixed, explicitly synthetic Phase 2B demonstrations; no search or price downloads."""

from decimal import Decimal
from pathlib import Path

import pandas as pd

from alphaforge.backtesting.execution import ExecutionCosts
from alphaforge.backtesting.models import UNIVERSE, DataSource, PriceBasis
from alphaforge.data.validation import expected_sessions
from alphaforge.strategies.mean_reversion import RSIMeanReversion, ZScoreMeanReversion
from alphaforge.strategies.momentum import BreakoutMomentum, MovingAverageTrend
from alphaforge.strategies.regimes import RegimeConfig
from alphaforge.strategies.research import (
    ResearchSpec,
    ResearchWindow,
    run_synthetic_research,
    write_research_report,
)


def synthetic_frames(window: ResearchWindow) -> dict[str, pd.DataFrame]:
    sessions = expected_sessions(window.start, window.end)
    frames = {}
    for symbol, scale in zip(UNIVERSE, (1.0, 1.2, 0.5, 0.8, 1.5), strict=True):
        values = [scale * (92 + min(index % 32, 32 - index % 32)) for index in range(len(sessions))]
        opens = [values[0], *values[:-1]]
        frames[symbol] = pd.DataFrame(
            {
                "date": sessions,
                "symbol": symbol,
                "open": opens,
                "high": [max(o, c) + 0.5 for o, c in zip(opens, values, strict=True)],
                "low": [min(o, c) - 0.5 for o, c in zip(opens, values, strict=True)],
                "close": values,
                "adj_close": values,
                "volume": [10000] * len(sessions),
                "dividends": [0.0] * len(sessions),
                "stock_splits": [0.0] * len(sessions),
                "capital_gains": [0.0] * len(sessions),
            }
        )
    return frames


def main() -> None:
    window = ResearchWindow("2024-01-02", "2024-05-01")
    frames = synthetic_frames(window)
    source = DataSource("synthetic", "triangular-five-symbol-path-v1", PriceBasis.RAW, True)
    models = (
        MovingAverageTrend(3, 8),
        BreakoutMomentum(5, 3),
        RSIMeanReversion(5),
        ZScoreMeanReversion(5, Decimal("-1")),
    )
    for strategy in models:
        spec = ResearchSpec(
            strategy,
            symbols=UNIVERSE,
            regime=RegimeConfig(8, 5, 8, high_volatility=Decimal("1"))
            if isinstance(strategy, MovingAverageTrend)
            else None,
        )
        result = run_synthetic_research(
            frames,
            source,
            window,
            spec,
            costs=ExecutionCosts(flat_fee=Decimal("0.10"), slippage_bps=Decimal("5")),
        )
        output = write_research_report(result, Path("reports/strategies") / strategy.name)
        print(f"Illustrative synthetic {strategy.name}: {output}")


if __name__ == "__main__":
    main()
