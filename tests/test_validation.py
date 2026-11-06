"""Accounting-free validation tests using explicitly synthetic market observations."""

import numpy as np
import pandas as pd
import pytest
from pandas.testing import assert_frame_equal

from alphaforge.data.validation import (
    DataValidationError,
    expected_sessions,
    normalize_history,
    validate_daily,
)


@pytest.fixture
def history():
    # July 4 is a holiday; July 3 is an early-close session and must be present.
    index = pd.DatetimeIndex(["2024-07-02", "2024-07-03", "2024-07-05"], tz="America/New_York")
    return pd.DataFrame(
        {
            "Open": [100.0, 101.0, 102.0],
            "High": [102.0, 103.0, 104.0],
            "Low": [99.0, 100.0, 101.0],
            "Close": [101.0, 102.0, 103.0],
            "Adj Close": [90.0, 91.0, 92.0],
            "Volume": [1000, 1100, 1200],
            "Dividends": [0.0, 0.5, 0.0],
            "Stock Splits": [0.0, 0.0, 2.0],
        },
        index=index,
    )


@pytest.fixture
def daily(history):
    return normalize_history(history, "SPY")


def validate(frame):
    return validate_daily(frame, "SPY", "2024-07-02", "2024-07-06")


def test_normalization_and_validation_preserve_source(history):
    original = history.copy(deep=True)
    daily = normalize_history(history, "SPY")
    report = validate(daily)
    assert report["rows"] == report["expected_sessions"] == 3
    assert report["first_session"] == "2024-07-02"
    assert report["last_session"] == "2024-07-05"
    assert report["split_events"] == report["dividend_events"] == 1
    assert daily["capital_gains"].eq(0).all()
    assert_frame_equal(history, original)


def test_adjusted_close_is_not_compared_to_ohlc(daily):
    daily["adj_close"] = 20.0
    validate(daily)


def test_utc_and_new_york_source_indexes_normalize_identically(history):
    utc = history.copy()
    utc.index = utc.index.tz_convert("UTC")
    assert_frame_equal(normalize_history(utc, "SPY"), normalize_history(history, "SPY"))


def test_naive_date_labels_are_accepted_but_intraday_is_rejected(history):
    history.index = history.index.tz_localize(None)
    validate(normalize_history(history, "SPY"))
    history.index = history.index + pd.Timedelta(np.timedelta64(1, "h"))
    with pytest.raises(DataValidationError, match="naive intraday"):
        normalize_history(history, "SPY")


def test_capital_gain_events_preserved(history):
    history["Capital Gains"] = [0.0, 0.0, 1.5]
    assert validate(normalize_history(history, "SPY"))["capital_gain_events"] == 1


@pytest.mark.parametrize("column", ["Open", "Adj Close", "Volume", "Dividends", "Stock Splits"])
def test_missing_source_fields_rejected(history, column):
    with pytest.raises(DataValidationError, match="missing source columns"):
        normalize_history(history.drop(columns=column), "SPY")


def test_non_datetime_source_index_rejected(history):
    with pytest.raises(DataValidationError, match="DatetimeIndex"):
        normalize_history(history.reset_index(drop=True), "SPY")


def test_duplicate_dates_not_silently_removed(history):
    history = pd.concat([history, history.iloc[[-1]]])
    normalized = normalize_history(history, "SPY")
    assert len(normalized) == 4
    with pytest.raises(DataValidationError, match="duplicate session"):
        validate(normalized)


@pytest.mark.parametrize("column", ["open", "high", "low", "close", "adj_close"])
@pytest.mark.parametrize("value", [0.0, -1.0, np.nan, np.inf, -np.inf])
def test_invalid_prices_rejected(daily, column, value):
    daily.loc[0, column] = value
    with pytest.raises(DataValidationError, match=column):
        validate(daily)


@pytest.mark.parametrize("column", ["volume", "dividends", "stock_splits", "capital_gains"])
@pytest.mark.parametrize("value", [-1.0, np.nan, np.inf])
def test_invalid_volume_or_actions_rejected(daily, column, value):
    daily[column] = daily[column].astype(float)
    daily.loc[0, column] = value
    with pytest.raises(DataValidationError, match=column):
        validate(daily)


@pytest.mark.parametrize("column,value", [("open", 110.0), ("close", 98.0), ("low", 105.0)])
def test_inconsistent_ohlc_rejected(daily, column, value):
    daily.loc[0, column] = value
    with pytest.raises(DataValidationError, match="OHLC"):
        validate(daily)


def test_missing_session_is_an_error_not_imputed(daily):
    incomplete = daily.drop(index=1)
    with pytest.raises(DataValidationError, match="missing=1.*2024-07-03"):
        validate(incomplete)
    assert len(incomplete) == 2


def test_holiday_observation_is_rejected(daily):
    daily.loc[1, "date"] = pd.Timestamp("2024-07-04")
    with pytest.raises(DataValidationError, match="unexpected=1.*2024-07-04"):
        validate(daily)


def test_end_is_exclusive(daily):
    with pytest.raises(DataValidationError, match="unexpected=1.*2024-07-05"):
        validate_daily(daily, "SPY", "2024-07-02", "2024-07-05")


def test_unsorted_sessions_rejected(daily):
    with pytest.raises(DataValidationError, match="ascending"):
        validate(daily.iloc[::-1])


@pytest.mark.parametrize("symbol", ["QQQ", None])
def test_mixed_or_missing_symbols_rejected(daily, symbol):
    daily.loc[1, "symbol"] = symbol
    with pytest.raises(DataValidationError, match="symbol SPY"):
        validate(daily)


@pytest.mark.parametrize(
    "start,end", [("2024-07-02", "2024-07-02"), ("bad", "2024-07-06"), ("2024-07-06", "2024-07-02")]
)
def test_invalid_ranges_rejected(start, end):
    with pytest.raises(DataValidationError):
        expected_sessions(start, end)


def test_no_session_request_rejected():
    with pytest.raises(DataValidationError):
        expected_sessions("2024-07-06", "2024-07-08")


@pytest.mark.parametrize(
    "start,end,expected",
    [
        ("2024-07-04", "2024-07-09", ["2024-07-05", "2024-07-08"]),
        ("2024-07-06", "2024-07-10", ["2024-07-08", "2024-07-09"]),
        ("2024-07-02", "2024-07-05", ["2024-07-02", "2024-07-03"]),
        ("2024-07-05", "2024-07-08", ["2024-07-05"]),
    ],
)
def test_holiday_and_weekend_request_bounds(start, end, expected):
    assert expected_sessions(start, end).strftime("%Y-%m-%d").tolist() == expected


def test_default_research_period_includes_every_session():
    sessions = expected_sessions("2020-01-01", "2025-01-01")
    assert len(sessions) == 1258
    assert sessions[0] == pd.Timestamp("2020-01-02")
    assert sessions[-1] == pd.Timestamp("2024-12-31")


def test_exceptional_exchange_closure_not_expected():
    sessions = expected_sessions("2018-12-03", "2018-12-08")
    assert sessions.strftime("%Y-%m-%d").tolist() == [
        "2018-12-03",
        "2018-12-04",
        "2018-12-06",
        "2018-12-07",
    ]


def test_zero_volume_is_explicitly_reported(daily):
    daily.loc[0, "volume"] = 0
    report = validate(daily)
    assert report["warnings"] == ["1 session(s) have zero reported volume"]


def test_validation_does_not_mutate_input(daily):
    original = daily.copy(deep=True)
    validate(daily)
    assert_frame_equal(daily, original)


@pytest.mark.parametrize(
    "transform",
    [
        lambda dates: dates.dt.tz_localize("UTC"),
        lambda dates: dates + pd.Timedelta(np.timedelta64(1, "h")),
        lambda dates: dates.astype(str),
    ],
)
def test_processed_dates_must_be_naive_midnight_datetime(daily, transform):
    daily["date"] = transform(daily["date"])
    with pytest.raises(DataValidationError, match="date must"):
        validate(daily)


def test_missing_date_rejected(daily):
    daily.loc[0, "date"] = pd.NaT
    with pytest.raises(DataValidationError, match="date must"):
        validate(daily)


def test_empty_dataset_rejected(daily):
    with pytest.raises(DataValidationError, match="empty"):
        validate(daily.iloc[:0])


def test_nonnumeric_price_rejected(daily):
    daily["open"] = daily["open"].astype(str)
    with pytest.raises(DataValidationError, match="open must contain numeric"):
        validate(daily)
