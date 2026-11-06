"""Synthetic-fixture tests; these values are not market observations."""

from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from alphaforge.plotting import normalized_prices, plot_comparison


@pytest.fixture
def frames() -> dict[str, pd.DataFrame]:
    dates = pd.to_datetime(["2024-01-02", "2024-01-03", "2024-01-04"])
    return {
        "SPY": pd.DataFrame({"date": dates, "symbol": "SPY", "adj_close": [50.0, 55.0, 45.0]}),
        "QQQ": pd.DataFrame({"date": dates, "symbol": "QQQ", "adj_close": [200.0, 180.0, 220.0]}),
    }


def test_normalization_preserves_relative_changes(frames: dict[str, pd.DataFrame]) -> None:
    original = frames["SPY"].copy(deep=True)
    result = normalized_prices(frames)
    np.testing.assert_allclose(result["SPY"], [100, 110, 90])
    np.testing.assert_allclose(result["QQQ"], [100, 90, 110])
    pd.testing.assert_frame_equal(frames["SPY"], original)
    assert result.index.name == "date"


@pytest.mark.parametrize("invalid", [0.0, -1.0, np.nan, np.inf, -np.inf])
def test_rejects_invalid_prices(frames: dict[str, pd.DataFrame], invalid: float) -> None:
    frames["SPY"].loc[1, "adj_close"] = invalid
    with pytest.raises(ValueError, match="finite and positive"):
        normalized_prices(frames)


def test_rejects_missing_sessions_instead_of_inner_join(
    frames: dict[str, pd.DataFrame],
) -> None:
    frames["QQQ"] = frames["QQQ"].drop(index=1)
    with pytest.raises(ValueError, match="sessions differ"):
        normalized_prices(frames)


@pytest.mark.parametrize("order", [[1, 0, 2], [0, 1, 1]])
def test_rejects_unsorted_or_duplicate_sessions(
    frames: dict[str, pd.DataFrame], order: list[int]
) -> None:
    frames["SPY"] = frames["SPY"].iloc[order]
    with pytest.raises(ValueError, match="unique, increasing"):
        normalized_prices(frames)


def test_rejects_intraday_session_labels(frames: dict[str, pd.DataFrame]) -> None:
    frames["SPY"].loc[0, "date"] = pd.Timestamp("2024-01-02 12:00:00")
    with pytest.raises(ValueError, match="naive session labels"):
        normalized_prices(frames)


def test_rejects_timezone_aware_session_labels(frames: dict[str, pd.DataFrame]) -> None:
    frames["SPY"]["date"] = frames["SPY"]["date"].dt.tz_localize("America/New_York")
    with pytest.raises(ValueError, match="naive session labels"):
        normalized_prices(frames)


def test_rejects_symbol_mismatch(frames: dict[str, pd.DataFrame]) -> None:
    frames["SPY"].loc[0, "symbol"] = "QQQ"
    with pytest.raises(ValueError, match="symbol values"):
        normalized_prices(frames)


def test_rejects_absent_adjusted_price_column(frames: dict[str, pd.DataFrame]) -> None:
    frames["SPY"] = frames["SPY"].drop(columns="adj_close")
    with pytest.raises(ValueError, match="columns are required"):
        normalized_prices(frames)


@pytest.mark.parametrize("suffix", ["png", "svg"])
def test_writes_headless_chart(
    frames: dict[str, pd.DataFrame], tmp_path: Path, suffix: str
) -> None:
    target = tmp_path / "charts" / f"synthetic.{suffix}"
    assert plot_comparison(frames, target) == target
    assert target.stat().st_size > 1_000
    content = target.read_bytes()
    if suffix == "png":
        assert content.startswith(b"\x89PNG\r\n\x1a\n")
    else:
        assert b"Historical data; not strategy or trading performance" in content


def test_rejects_empty_comparison() -> None:
    with pytest.raises(ValueError, match="At least one symbol"):
        normalized_prices({})


def test_rejects_single_observation(frames: dict[str, pd.DataFrame]) -> None:
    with pytest.raises(ValueError, match="at least two sessions"):
        normalized_prices({"SPY": frames["SPY"].iloc[:1]})
