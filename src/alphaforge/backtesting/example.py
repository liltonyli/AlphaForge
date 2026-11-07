"""Illustrative synthetic accounting example; no provider downloads or investment advice."""

from datetime import date
from decimal import Decimal
from pathlib import Path

import numpy as np
import pandas as pd

from alphaforge.backtesting import (
    BacktestEngine,
    DataSource,
    ExecutionCosts,
    OrderRequest,
    PriceBasis,
    Side,
)
from alphaforge.backtesting.metrics import BenchmarkCurve
from alphaforge.backtesting.models import CloseContext
from alphaforge.backtesting.reporting import write_report


def main() -> None:
    """Buy ten shares at the second open and sell at the third open, with $1 fees."""
    sessions = pd.to_datetime(["2024-07-02", "2024-07-03", "2024-07-05", "2024-07-08"])
    opens = np.array([10.0, 10.0, 12.0, 11.0])
    closes = np.array([10.0, 12.0, 11.0, 11.0])
    frame = pd.DataFrame(
        {
            "date": sessions,
            "symbol": "SPY",
            "open": opens,
            "high": np.maximum(opens, closes) + 1,
            "low": np.minimum(opens, closes) - 1,
            "close": closes,
            "adj_close": closes,
            "volume": np.full(4, 1000),
            "dividends": np.zeros(4),
            "stock_splits": np.zeros(4),
            "capital_gains": np.zeros(4),
        }
    )

    def signal(context: CloseContext) -> tuple[OrderRequest, ...]:
        if context.session == date(2024, 7, 2):
            return (OrderRequest("SPY", Side.BUY, 10),)
        if context.session == date(2024, 7, 3):
            return (OrderRequest("SPY", Side.SELL, 10),)
        return ()

    source = DataSource("synthetic", "illustrative-accounting-v1", PriceBasis.RAW, True)
    result = BacktestEngine(costs=ExecutionCosts(flat_fee=Decimal("1"))).run_synthetic(
        {"SPY": frame}, source, "2024-07-02", "2024-07-09", signal
    )
    benchmark = BenchmarkCurve(
        "Illustrative synthetic flat-cash benchmark",
        Decimal("2000"),
        tuple((snapshot.session, Decimal("2000")) for snapshot in result.snapshots),
    )
    output = write_report(result, Path("reports/backtesting/illustrative"), benchmark)
    print(output.read_text(encoding="utf-8"))


if __name__ == "__main__":
    main()
