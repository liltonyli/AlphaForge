"""Project security positions from a supervised TWS Account Window portfolio export."""

import csv
import hashlib
import io
import re
from dataclasses import dataclass
from decimal import Decimal

from alphaforge.ibkr.observations import ObservationError, require
from alphaforge.ibkr.paper_pilot_evidence import MAX_BYTES

_HEADERS = (
    "Financial Instrument Description",
    "Position",
    "Currency",
    "Market Price",
    "Market Value",
    "Average Price",
    "Unrealized P&L",
    "Realized P&L",
    "Liquidate Last",
    "Security Type",
    "Delta Dollars",
)
_NUMBER = re.compile(r"-?[0-9]{1,32}(?:\.[0-9]{1,16})?", re.ASCII)
_CURRENCY = re.compile(r"[A-Z]{3}", re.ASCII)


@dataclass(frozen=True, slots=True)
class ScopedPositions:
    raw_sha256: str
    position_count: int
    cash_rows: int


def read_scoped_positions(raw: bytes) -> ScopedPositions:
    """Counts describe only the selected export. The Owner binds account, view and timing."""
    require(type(raw) is bytes and 0 < len(raw) <= MAX_BYTES, "portfolio_bytes")
    # This TWS format terminates the cash section with an empty record. A partial
    # final CRLF is not a completed export, even though csv.reader accepts it.
    if b"\r" in raw:
        require(
            raw.endswith(b"\r\n\r\n")
            and raw.count(b"\r\n") == raw.count(b"\r") == raw.count(b"\n"),
            "portfolio_line_endings",
        )
    else:
        require(raw.endswith(b"\n\n"), "portfolio_end_missing")
    try:
        body = raw.decode("utf-8-sig", errors="strict")
        rows = csv.reader(io.StringIO(body, newline=""), strict=True)
        require(next(rows, None) == ["Portfolio"], "portfolio_title")
        require(tuple(next(rows, [])) == _HEADERS, "portfolio_header")
        security_rows = 0
        for row in rows:
            if row == ["Cash Balances"]:
                break
            require(
                len(row) == len(_HEADERS)
                and row[0].strip()
                and row[9].strip()
                and _CURRENCY.fullmatch(row[2])
                and _NUMBER.fullmatch(row[1])
                and all(not cell or cell.isprintable() for cell in row),
                "portfolio_security_row",
            )
            # The validated flat export has no security rows. A displayed zero
            # in a listed instrument does not establish its underlying precision.
            require(not Decimal(row[1]).is_zero(), "portfolio_zero_displayed_for_listed_security")
            security_rows += 1
        else:
            raise ObservationError("portfolio_cash_section_missing")

        cash_rows = 0
        for row in rows:
            if row == []:
                break
            require(
                len(row) == 3
                and _CURRENCY.fullmatch(row[0])
                and _NUMBER.fullmatch(row[1])
                and row[2] == row[0],
                "portfolio_cash_row",
            )
            cash_rows += 1
        else:
            raise ObservationError("portfolio_end_missing")
        require(cash_rows > 0 and next(rows, None) is None, "portfolio_incomplete_or_extra_rows")
    except (UnicodeDecodeError, csv.Error) as exc:
        raise ObservationError("portfolio_invalid_csv") from exc
    return ScopedPositions(hashlib.sha256(raw).hexdigest(), security_rows, cash_rows)
