"""Local XNYS time guard for the explicit, default-off functional Paper profile."""

from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

import exchange_calendars as xcals

from alphaforge.ibkr.observations import require
from alphaforge.paper.models import utc


def rth_close(now: datetime) -> datetime:
    """Return the exact XNYS close only while this regular session is open."""
    utc(now)
    day = now.astimezone(ZoneInfo("America/New_York")).date()
    calendar = xcals.get_calendar(
        "XNYS", start=day - timedelta(days=7), end=day + timedelta(days=7)
    )
    require(calendar.is_session(day.isoformat()), "functional_rth_required")
    opens = calendar.session_open(day.isoformat()).to_pydatetime()
    closes = calendar.session_close(day.isoformat()).to_pydatetime()
    require(opens <= now < closes, "functional_rth_required")
    return closes


def require_rth(now: datetime) -> None:
    """Fail closed outside [XNYS open, close), including holidays and early closes."""
    rth_close(now)
