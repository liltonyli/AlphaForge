"""Explicit ordinary corporate actions, with historical knowledge and source identity."""

from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from zoneinfo import ZoneInfo

import exchange_calendars as xcals

from alphaforge.backtesting.models import UNIVERSE, BacktestError, number


def aware(value: datetime, field: str) -> None:
    if not isinstance(value, datetime) or value.tzinfo is None or value.utcoffset() is None:
        raise BacktestError(f"{field} requires an aware timestamp")


def text(value: str, field: str) -> None:
    if not isinstance(value, str) or not value.strip():
        raise BacktestError(f"{field} is required")


def sha256_value(value: str) -> None:
    if (
        not isinstance(value, str)
        or len(value) != 64
        or any(c not in "0123456789abcdef" for c in value)
    ):
        raise BacktestError("source/frame SHA-256 must be 64 lowercase hexadecimal characters")


@dataclass(frozen=True)
class Evidence:
    provider: str
    dataset_id: str
    acquired_at_utc: datetime
    source_sha256: str
    reference: str

    def __post_init__(self) -> None:
        for field in ("provider", "dataset_id", "reference"):
            text(getattr(self, field), field)
        aware(self.acquired_at_utc, "acquired_at_utc")
        if self.acquired_at_utc.utcoffset() != timedelta(0):
            raise BacktestError("acquisition timestamp must use UTC")
        sha256_value(self.source_sha256)


@dataclass(frozen=True)
class Split:
    event_id: str
    symbol: str
    effective_at: datetime
    known_at: datetime
    numerator: int
    denominator: int
    evidence: Evidence
    currency: str = "USD"
    fractional_policy: str = "reject"

    def __post_init__(self) -> None:
        _event_identity(self.event_id, self.symbol, self.currency, self.evidence)
        _timing(self.effective_at, self.known_at)
        if self.known_at > self.evidence.acquired_at_utc:
            raise BacktestError("event knowledge postdates its source snapshot")
        if any(
            type(value) is not int or not 0 < value <= 10**9
            for value in (self.numerator, self.denominator)
        ):
            raise BacktestError(
                "split ratio requires positive bounded integer numerator/denominator"
            )
        if self.numerator == self.denominator or self.fractional_policy != "reject":
            raise BacktestError(
                "require nontrivial split; only explicit fractional rejection is supported"
            )

    @property
    def session(self) -> date:
        return self.effective_at.astimezone(ZoneInfo("America/New_York")).date()


@dataclass(frozen=True)
class CashDividend:
    event_id: str
    symbol: str
    ex_at: datetime
    known_at: datetime
    payment_date: date | None
    amount_per_share: Decimal
    evidence: Evidence
    record_date: date | None = None
    currency: str = "USD"
    amount_basis: str = "ex_session_share"
    kind: str = "ordinary_cash"

    def __post_init__(self) -> None:
        _event_identity(self.event_id, self.symbol, self.currency, self.evidence)
        _timing(self.ex_at, self.known_at)
        if self.known_at > self.evidence.acquired_at_utc:
            raise BacktestError("event knowledge postdates its source snapshot")
        amount = number(self.amount_per_share)
        if amount <= 0 or self.kind != "ordinary_cash" or self.amount_basis != "ex_session_share":
            raise BacktestError(
                "only positive ordinary cash dividends per ex-session share are supported"
            )
        object.__setattr__(self, "amount_per_share", amount)
        if type(self.payment_date) is not date or self.payment_date < self.session:
            raise BacktestError("a verified payment date on/after ex-date is required")
        if self.record_date is not None and (
            type(self.record_date) is not date
            or not self.session <= self.record_date <= self.payment_date
        ):
            raise BacktestError("record date must lie between ex-date and payment date")

    @property
    def session(self) -> date:
        return self.ex_at.astimezone(ZoneInfo("America/New_York")).date()


def _event_identity(identifier: str, symbol: str, currency: str, evidence: Evidence) -> None:
    text(identifier, "event_id")
    if symbol not in UNIVERSE or currency != "USD" or not isinstance(evidence, Evidence):
        raise BacktestError(
            "corporate actions require initial-universe symbols, USD and source evidence"
        )


def _timing(effective: datetime, known: datetime) -> None:
    aware(effective, "effective/ex timestamp")
    aware(known, "known_at")
    if known > effective:
        raise BacktestError(
            "event was not known by effective time; point-in-time use is unsupported"
        )


@dataclass(frozen=True)
class ActionSchedule:
    coverage_start: str
    coverage_end: str
    events: tuple[Split | CashDividend, ...]
    evidence: Evidence
    complete: bool = False

    def validate(self, symbols: set[str], start: str, end: str) -> None:
        if not isinstance(self.evidence, Evidence) or self.complete is not True:
            raise BacktestError(
                "a source-backed complete action schedule is required, including no-event periods"
            )
        if (self.coverage_start, self.coverage_end) != (start, end):
            raise BacktestError("action coverage must exactly match the requested interval")
        if type(self.events) is not tuple:
            raise BacktestError("action schedule must be an immutable tuple")
        latest = max(
            [
                date.fromisoformat(end),
                *[event.payment_date for event in self.events if isinstance(event, CashDividend)],
            ]
        )
        calendar = xcals.get_calendar(
            "XNYS",
            start=date.fromisoformat(start) - timedelta(days=7),
            end=latest + timedelta(days=7),
        )
        identifiers, keys = set(), set()
        for event in self.events:
            if not isinstance(event, (Split, CashDividend)):
                raise BacktestError("unsupported corporate-action type")
            if event.symbol not in symbols or not start <= event.session.isoformat() < end:
                raise BacktestError("event outside input symbols or supported effective-date range")
            key = (type(event).__name__, event.symbol, event.session)
            if event.event_id in identifiers or key in keys:
                raise BacktestError("duplicate event or contradictory same-session action")
            identifiers.add(event.event_id)
            keys.add(key)
            if not calendar.is_session(event.session):
                raise BacktestError("effective/ex date must be an XNYS session")
            effective = event.effective_at if isinstance(event, Split) else event.ex_at
            if effective.astimezone(UTC) != calendar.session_open(event.session).to_pydatetime():
                raise BacktestError(
                    "effective/ex timestamp must identify the first new-unit session open"
                )
            if isinstance(event, CashDividend) and not calendar.is_session(event.payment_date):
                raise BacktestError(
                    "non-session payment dates are unsupported; never shift payment dates"
                )


@dataclass(frozen=True)
class ActionRecord:
    event_id: str
    symbol: str
    session: date
    kind: str
    quantity_before: int
    quantity_after: int
    cost_before: Decimal
    cost_after: Decimal
    cash_change: Decimal = Decimal(0)
    receivable_change: Decimal = Decimal(0)
    dividend_income: Decimal = Decimal(0)


@dataclass(frozen=True)
class Receivable:
    dividend: CashDividend
    entitled_quantity: int
    amount: Decimal
