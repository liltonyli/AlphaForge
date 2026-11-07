"""Explicit synthetic reconciliations; no provider records become ledger actions."""

from datetime import UTC, date, datetime
from decimal import Decimal
from fractions import Fraction

import exchange_calendars as xcals

from alphaforge.backtesting.actions import CashDividend, Evidence, Split
from alphaforge.backtesting.models import (
    BacktestError,
    Fill,
    Order,
    OrderRequest,
    Side,
    decimal_math,
)
from alphaforge.backtesting.portfolio import Portfolio
from alphaforge.verification.alpaca import VerificationError


@decimal_math
def neutral_split_check(
    quantity: int, numerator: int, denominator: int, before: Decimal, after: Decimal
) -> int:
    """Check a zero-market-move synthetic case, not infer units of real market quotes."""
    if any(type(v) is not int or not 0 < v <= 10**9 for v in (quantity, numerator, denominator)):
        raise VerificationError("invalid_integer_split_inputs")
    if any(
        type(v) is not Decimal
        or not v.is_finite()
        or not 0 < v <= Decimal("1e9")
        or not -12 <= v.as_tuple().exponent <= 9
        or len(v.as_tuple().digits) > 24
        for v in (before, after)
    ):
        raise VerificationError("invalid_split_price")
    shares = Fraction(quantity * numerator, denominator)
    if shares.denominator != 1 or shares.numerator > 10**9:
        raise VerificationError("fractional_or_out_of_range_split_shares")
    if quantity * Fraction(before) != shares.numerator * Fraction(after):
        raise VerificationError("neutral_fixture_price_and_share_units_mismatch")
    return shares.numerator


def accounting_examples() -> dict:
    """Exercise the unchanged audited ledger using solely authored synthetic inputs."""
    d = Decimal
    calendar = xcals.get_calendar("XNYS", start="2024-03-01", end="2024-07-01")
    evidence = Evidence(
        "synthetic",
        "corporate-research-accounting-fixture-v1",
        datetime.now(UTC),
        "a" * 64,
        "Authored synthetic accounting demonstration, not a provider event",
    )

    def fill(
        ledger: Portfolio,
        identifier: str,
        symbol: str,
        side: Side,
        created: date,
        session: date,
        price: Decimal,
    ) -> None:
        order = Order(identifier, OrderRequest(symbol, side, 10), created, session)
        ledger.apply_fill(Fill(order, session, price, price, d(0)))

    def state(ledger: Portfolio, day: date, symbol: str, mark: Decimal) -> dict:
        snapshot = ledger.snapshot(day, {symbol: mark})
        return {
            "date": day.isoformat(),
            "cash": str(snapshot.cash),
            "shares": sum(v.position.quantity for v in snapshot.positions),
            "basis": str(sum((v.position.total_cost for v in snapshot.positions), d(0))),
            "receivable": str(snapshot.dividend_receivables),
            "dividend_income": str(snapshot.dividend_income),
            "realized": str(snapshot.realized_pnl),
            "unrealized": str(snapshot.unrealized_pnl),
            "equity": str(snapshot.equity),
        }

    split_ledger = Portfolio(d(2000))
    fill(split_ledger, "nvda-buy", "NVDA", Side.BUY, date(2024, 6, 5), date(2024, 6, 6), d(100))
    split_states = [state(split_ledger, date(2024, 6, 7), "NVDA", d(100))]
    event = Split(
        "synthetic-nvda-split",
        "NVDA",
        calendar.session_open("2024-06-10").to_pydatetime(),
        datetime(2024, 5, 22, tzinfo=UTC),
        10,
        1,
        evidence,
    )
    split_ledger.apply_split(event)
    neutral_split_check(10, 10, 1, d(100), d(10))
    split_states.append(state(split_ledger, date(2024, 6, 10), "NVDA", d(10)))

    dividend_ledger = Portfolio(d(2000))
    fill(
        dividend_ledger, "msft-buy", "MSFT", Side.BUY, date(2024, 5, 13), date(2024, 5, 14), d(100)
    )
    dividend_states = [state(dividend_ledger, date(2024, 5, 14), "MSFT", d(100))]
    dividend = CashDividend(
        "synthetic-msft-dividend",
        "MSFT",
        calendar.session_open("2024-05-15").to_pydatetime(),
        datetime(2024, 3, 12, tzinfo=UTC),
        date(2024, 6, 13),
        d("0.75"),
        evidence,
        record_date=date(2024, 5, 16),
    )
    dividend_ledger.accrue_dividend(dividend)
    dividend_states.append(state(dividend_ledger, date(2024, 5, 15), "MSFT", d("99.25")))
    fill(
        dividend_ledger,
        "msft-sell",
        "MSFT",
        Side.SELL,
        date(2024, 5, 16),
        date(2024, 5, 17),
        d("99.25"),
    )
    dividend_states.append(state(dividend_ledger, date(2024, 5, 17), "MSFT", d("99.25")))
    dividend_ledger.pay_dividend(dividend.event_id, date(2024, 6, 13))
    dividend_states.append(state(dividend_ledger, date(2024, 6, 13), "MSFT", d("99.25")))
    duplicate_rejected = False
    try:
        dividend_ledger.pay_dividend(dividend.event_id, date(2024, 6, 13))
    except BacktestError:
        duplicate_rejected = True
    if not duplicate_rejected:
        raise VerificationError("synthetic_duplicate_payment_guard_failed")
    return {
        "mode": "synthetic_accounting_only",
        "prices": "Authored 100, 10 and 99.25 USD; no observed prices",
        "split": split_states,
        "dividend": dividend_states,
        "duplicate_payment_rejected": duplicate_rejected,
        "withholding": "not modeled; 0.75 is declared gross, not verified net cash",
        "event_fixture": dividend.event_id,
    }
