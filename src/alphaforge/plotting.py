"""Compare historical adjusted prices without filling missing observations."""

from pathlib import Path

import numpy as np
import pandas as pd
from matplotlib.backends.backend_agg import FigureCanvasAgg
from matplotlib.dates import AutoDateLocator, ConciseDateFormatter
from matplotlib.figure import Figure
from matplotlib.ticker import ScalarFormatter


def normalized_prices(frames: dict[str, pd.DataFrame]) -> pd.DataFrame:
    """Return aligned adjusted-close indices starting at 100.

    The input must already use timezone-naive, midnight exchange session labels.
    An identical session sequence is required for every symbol: an inner join
    could otherwise silently hide missing observations.
    """
    if not frames:
        raise ValueError("At least one symbol is required for a comparison.")

    values: dict[str, np.ndarray] = {}
    reference_dates: pd.DatetimeIndex | None = None
    for symbol, frame in frames.items():
        required = {"date", "symbol", "adj_close"}
        if not frame.columns.is_unique or not required.issubset(frame.columns):
            raise ValueError(f"{symbol}: unique date, symbol, adj_close columns are required.")
        if len(frame) < 2:
            raise ValueError(f"{symbol}: at least two sessions are required.")
        if frame["symbol"].isna().any() or not frame["symbol"].eq(symbol).all():
            raise ValueError(f"{symbol}: symbol values do not match the dataset key.")
        try:
            dates = pd.DatetimeIndex(pd.to_datetime(frame["date"], errors="raise"))
        except (TypeError, ValueError) as exc:
            raise ValueError(f"{symbol}: invalid session dates.") from exc
        if (
            dates.tz is not None
            or dates.hasnans
            or not dates.equals(dates.normalize())
            or not dates.is_unique
            or not dates.is_monotonic_increasing
        ):
            raise ValueError(f"{symbol}: dates must be unique, increasing, naive session labels.")
        if reference_dates is None:
            reference_dates = dates.rename("date")
        elif not dates.equals(reference_dates):
            raise ValueError(f"{symbol}: sessions differ from the comparison universe.")
        try:
            prices = frame["adj_close"].to_numpy(dtype=np.float64)
        except (TypeError, ValueError) as exc:
            raise ValueError(f"{symbol}: adjusted prices must be numeric.") from exc
        if not np.isfinite(prices).all() or (prices <= 0).any():
            raise ValueError(f"{symbol}: adjusted prices must be finite and positive.")
        with np.errstate(over="ignore", invalid="ignore"):
            normalized = prices / prices[0] * 100.0
        if not np.isfinite(normalized).all():
            raise ValueError(f"{symbol}: normalization exceeds numeric bounds.")
        values[symbol] = normalized

    return pd.DataFrame(values, index=reference_dates)


def plot_comparison(
    frames: dict[str, pd.DataFrame],
    output_path: Path,
    *,
    title: str = "AlphaForge | Adjusted price comparison",
) -> Path:
    """Write a headless PNG or SVG chart of validated adjusted-price series."""
    normalized = normalized_prices(frames)
    output_path = Path(output_path)
    if output_path.suffix.lower() not in {".png", ".svg"}:
        raise ValueError("Comparison output must have a .png or .svg extension.")
    output_path.parent.mkdir(parents=True, exist_ok=True)

    figure = Figure(figsize=(12, 7), facecolor="#f7f9fc")
    FigureCanvasAgg(figure)
    axes = figure.add_axes((0.09, 0.20, 0.86, 0.62), facecolor="white")
    palette = ("#0072B2", "#D55E00", "#009E73", "#CC79A7", "#6D61AD")
    for index, symbol in enumerate(normalized.columns):
        axes.plot(
            normalized.index,
            normalized[symbol],
            label=symbol,
            color=palette[index % len(palette)],
            linewidth=1.8,
            alpha=0.95,
        )

    axes.set_yscale("log")
    axes.set_ylabel("Normalized adjusted close (log scale)", color="#334155", labelpad=10)
    axes.yaxis.set_major_formatter(ScalarFormatter())
    axes.grid(axis="y", which="major", color="#dde3ec", linewidth=0.8)
    axes.grid(axis="x", color="#edf0f5", linewidth=0.5)
    axes.axhline(100, color="#94a3b8", linestyle="--", linewidth=0.9, zorder=0)
    axes.tick_params(axis="both", colors="#475569", labelsize=9)
    axes.margins(x=0.01)
    for spine in axes.spines.values():
        spine.set_color("#dce2eb")
    locator = AutoDateLocator(minticks=4, maxticks=9)
    axes.xaxis.set_major_locator(locator)
    axes.xaxis.set_major_formatter(ConciseDateFormatter(locator))
    axes.legend(
        loc="lower left",
        bbox_to_anchor=(0.0, 1.01),
        ncol=min(len(normalized.columns), 5),
        frameon=False,
        borderaxespad=0,
    )
    figure.text(0.09, 0.94, title, fontsize=19, weight="bold", color="#10243a")
    figure.text(
        0.09,
        0.895,
        "Adjusted historical prices · start = 100",
        fontsize=11,
        color="#475569",
    )
    first = normalized.index[0].date().isoformat()
    last = normalized.index[-1].date().isoformat()
    figure.text(
        0.09,
        0.095,
        f"Sessions: {first} to {last}  |  "
        "Adjusted close includes provider distribution adjustments.",
        fontsize=9,
        color="#475569",
    )
    figure.text(
        0.09,
        0.06,
        "Historical data; not strategy or trading performance. No missing prices filled.",
        fontsize=9,
        color="#475569",
    )
    try:
        figure.savefig(output_path, dpi=180, facecolor=figure.get_facecolor())
    finally:
        figure.clear()
    return output_path
