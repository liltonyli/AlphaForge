"""Normalize provider observations and validate complete daily session coverage."""

from __future__ import annotations

from datetime import date, timedelta

import exchange_calendars as xcals
import numpy as np
import pandas as pd

SOURCE_COLUMNS = {
    "Open": "open",
    "High": "high",
    "Low": "low",
    "Close": "close",
    "Adj Close": "adj_close",
    "Volume": "volume",
    "Dividends": "dividends",
    "Stock Splits": "stock_splits",
}
PRICE_COLUMNS = ("open", "high", "low", "close", "adj_close")
NONNEGATIVE_COLUMNS = ("volume", "dividends", "stock_splits", "capital_gains")
REQUIRED_COLUMNS = ("date", "symbol", *PRICE_COLUMNS, *NONNEGATIVE_COLUMNS)


class DataValidationError(ValueError):
    """The source or processed dataset violates the daily data contract."""


def _check_symbol(symbol: str) -> None:
    if not isinstance(symbol, str) or not symbol or symbol != symbol.strip():
        raise DataValidationError("symbol must be a nonempty string without surrounding whitespace")


def normalize_history(history: pd.DataFrame, symbol: str) -> pd.DataFrame:
    """Map a single-ticker yfinance frame without filling or removing observations.

    Aware timestamps are converted to New York before extracting the session date.
    Naive midnight timestamps are already session labels; naive intraday timestamps
    are ambiguous and rejected. Yahoo omits Capital Gains for many securities;
    absence of that event column denotes no reported capital-gain distributions.
    """
    _check_symbol(symbol)
    if history.empty:
        raise DataValidationError(f"{symbol}: provider returned no observations")
    if not history.columns.is_unique or isinstance(history.columns, pd.MultiIndex):
        raise DataValidationError("expected unique single-ticker source columns")
    missing = set(SOURCE_COLUMNS).difference(history.columns)
    if missing:
        raise DataValidationError(f"missing source columns: {sorted(missing)}")
    if not isinstance(history.index, pd.DatetimeIndex):
        raise DataValidationError("source index must be a DatetimeIndex")
    dates = history.index
    if dates.hasnans:
        raise DataValidationError("source index contains missing timestamps")
    if dates.tz is not None:
        dates = dates.tz_convert("America/New_York").tz_localize(None).normalize()
    elif not dates.equals(dates.normalize()):
        raise DataValidationError("naive intraday source timestamps have ambiguous session dates")
    result = history[list(SOURCE_COLUMNS)].rename(columns=SOURCE_COLUMNS).reset_index(drop=True)
    result.insert(0, "symbol", symbol)
    result.insert(0, "date", dates)
    result["capital_gains"] = (
        history["Capital Gains"].to_numpy() if "Capital Gains" in history.columns else 0.0
    )
    return result.loc[:, list(REQUIRED_COLUMNS)]


def _parse_bound(value: str, name: str) -> date:
    try:
        parsed = date.fromisoformat(value)
        if parsed.isoformat() != value:
            raise ValueError("noncanonical date")
    except (ValueError, TypeError) as exc:
        raise DataValidationError(f"{name} must be a YYYY-MM-DD date") from exc
    return parsed


def expected_sessions(start: str, end: str) -> pd.DatetimeIndex:
    """Return XNYS sessions for the half-open [start, end) request."""
    start_date, end_date = _parse_bound(start, "start"), _parse_bound(end, "end")
    if end_date <= start_date:
        raise DataValidationError("end must be later than start")
    try:
        # The calendar's first/last bounds are trading sessions, not the requested
        # civil dates. Padding keeps holiday/weekend bounds inside its schedule.
        calendar = xcals.get_calendar(
            "XNYS", start=start_date - timedelta(days=7), end=end_date + timedelta(days=7)
        )
        sessions = calendar.sessions_in_range(start_date, end_date - timedelta(days=1))
    except (ValueError, KeyError, OverflowError) as exc:
        raise DataValidationError(
            f"cannot resolve XNYS calendar for [{start}, {end}): {exc}"
        ) from exc
    if sessions.empty:
        raise DataValidationError("requested range contains no XNYS trading sessions")
    if sessions.tz is not None:
        sessions = sessions.tz_localize(None)
    return sessions


def _numeric_values(frame: pd.DataFrame, column: str) -> np.ndarray:
    series = frame[column]
    if not pd.api.types.is_numeric_dtype(series.dtype) or pd.api.types.is_bool_dtype(series.dtype):
        raise DataValidationError(f"{column} must contain numeric observations")
    try:
        values = series.to_numpy(dtype=float, na_value=np.nan)
    except (ValueError, TypeError, OverflowError) as exc:
        raise DataValidationError(
            f"{column} cannot be interpreted as numeric observations"
        ) from exc
    if not np.isfinite(values).all():
        raise DataValidationError(f"{column} contains missing or nonfinite observations")
    return values


def validate_daily(frame: pd.DataFrame, symbol: str, start: str, end: str) -> dict:
    """Reject invalid prices, duplicate rows, or incomplete exchange-session coverage.

    Validation does not mutate its input and never repairs or imputes data.
    Adjusted close is deliberately excluded from OHLC consistency comparisons:
    it has a different corporate-action adjustment convention.
    """
    _check_symbol(symbol)
    if not frame.columns.is_unique:
        raise DataValidationError("duplicate processed column names")
    missing = set(REQUIRED_COLUMNS).difference(frame.columns)
    if missing:
        raise DataValidationError(f"missing processed columns: {sorted(missing)}")
    if frame.empty:
        raise DataValidationError(f"{symbol}: processed dataset is empty")
    if frame["symbol"].isna().any() or not frame["symbol"].eq(symbol).all():
        raise DataValidationError(f"all rows must have symbol {symbol}")
    if not pd.api.types.is_datetime64_any_dtype(frame["date"].dtype):
        raise DataValidationError("date must use a datetime dtype")
    dates = pd.DatetimeIndex(frame["date"])
    if dates.hasnans or dates.tz is not None or not dates.equals(dates.normalize()):
        raise DataValidationError("date must contain nonmissing, timezone-naive session dates")
    if not dates.is_unique:
        raise DataValidationError("duplicate session dates")
    if not dates.is_monotonic_increasing:
        raise DataValidationError("session dates must be strictly ascending")

    values = {
        column: _numeric_values(frame, column) for column in (*PRICE_COLUMNS, *NONNEGATIVE_COLUMNS)
    }
    for column in PRICE_COLUMNS:
        if (values[column] <= 0).any():
            raise DataValidationError(f"{column} must be strictly positive")
    for column in NONNEGATIVE_COLUMNS:
        if (values[column] < 0).any():
            raise DataValidationError(f"{column} must be nonnegative")
    if (
        (values["high"] < values["low"]).any()
        or (values["open"] < values["low"]).any()
        or (values["close"] < values["low"]).any()
        or (values["open"] > values["high"]).any()
        or (values["close"] > values["high"]).any()
    ):
        raise DataValidationError("inconsistent OHLC: low <= open/close <= high is required")

    expected = expected_sessions(start, end)
    missing_dates = expected.difference(dates)
    unexpected_dates = dates.difference(expected)
    if len(missing_dates) or len(unexpected_dates):
        missing_examples = [value.date().isoformat() for value in missing_dates[:8]]
        unexpected_examples = [value.date().isoformat() for value in unexpected_dates[:8]]
        raise DataValidationError(
            f"XNYS coverage mismatch: missing={len(missing_dates)} {missing_examples}; "
            f"unexpected={len(unexpected_dates)} {unexpected_examples}"
        )
    warnings = []
    zero_volume = int((values["volume"] == 0).sum())
    if zero_volume:
        warnings.append(f"{zero_volume} session(s) have zero reported volume")
    return {
        "symbol": symbol,
        "rows": len(frame),
        "first_session": dates[0].date().isoformat(),
        "last_session": dates[-1].date().isoformat(),
        "expected_sessions": len(expected),
        "calendar": "XNYS",
        "missing_sessions": 0,
        "duplicate_sessions": 0,
        "dividend_events": int((values["dividends"] > 0).sum()),
        "split_events": int((values["stock_splits"] > 0).sum()),
        "capital_gain_events": int((values["capital_gains"] > 0).sum()),
        "warnings": warnings,
    }
