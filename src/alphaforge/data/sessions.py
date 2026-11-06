"""Resolve completed exchange sessions from an explicit UTC acquisition cutoff."""

from datetime import UTC, datetime, timedelta

import exchange_calendars as xcals
import pandas as pd


def completed_session_end(now: datetime | None = None) -> str:
    """Return exclusive civil-date bound after the latest closed XNYS session.

    Calendar close includes early closes and daylight saving transitions. A closed
    session is eligible, but provider availability still requires full validation.
    """
    cutoff = now if now is not None else datetime.now(UTC)
    if cutoff.tzinfo is None or cutoff.utcoffset() is None:
        raise ValueError("session cutoff must be timezone-aware")
    day = cutoff.astimezone(UTC).date()
    calendar = xcals.get_calendar(
        "XNYS", start=day - timedelta(days=30), end=day + timedelta(days=7)
    )
    schedule = calendar.schedule
    completed = schedule.loc[schedule["close"] <= pd.Timestamp(cutoff)]
    if completed.empty:
        raise ValueError("no completed XNYS session within calendar window")
    return (completed.index[-1].date() + timedelta(days=1)).isoformat()
