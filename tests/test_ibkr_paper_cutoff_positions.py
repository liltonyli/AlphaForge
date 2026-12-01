"""Synthetic Account Window portfolio CSVs; no account data or broker access."""

import hashlib

import pytest

from alphaforge.ibkr.observations import ObservationError
from alphaforge.ibkr.paper_cutoff_positions import read_scoped_positions

HEADER = (
    b"Financial Instrument Description,Position,Currency,Market Price,Market Value,"
    b"Average Price,Unrealized P&L,Realized P&L,Liquidate Last,Security Type,Delta Dollars"
)
FIRST = b"Portfolio\r\n" + HEADER + b"\r\n"
CASH = b"Cash Balances\r\nUSD,1234.75,USD\r\nUSD,1234.75,USD\r\n\r\n"
FLAT = FIRST + CASH
LONG = b'"Example, Inc.",2.500,USD,20,50,19,2.5,0,No,STK,50\r\n'
SHORT = b"Example B,-2.500,USD,20,-50,19,-2.5,0,No,STK,-50\r\n"


@pytest.mark.parametrize("raw", [FLAT, FLAT.replace(b"\r\n", b"\n"), b"\xef\xbb\xbf" + FLAT])
def test_flat_security_table_with_cash_rows_has_no_position(raw):
    result = read_scoped_positions(raw)
    assert result.position_count == 0
    assert result.cash_rows == 2
    assert result.raw_sha256 == hashlib.sha256(raw).hexdigest()


def test_long_and_short_count_separately_and_do_not_net_to_zero():
    assert read_scoped_positions(FIRST + LONG + SHORT + CASH).position_count == 2


def test_every_strict_prefix_of_valid_native_export_refuses():
    for size in range(len(FLAT)):
        with pytest.raises(ObservationError):
            read_scoped_positions(FLAT[:size])


@pytest.mark.parametrize(
    "bad",
    [
        b"",
        b"Cash Balances\r\nUSD,1,USD\r\n\r\n",
        b"Portfolio\r\n" + CASH,
        FIRST + b"Cash Balances\r\n\r\n",
        FIRST + b"\r\n" + CASH,
        FIRST + b"FILTER: SPY\r\n" + CASH,
        FLAT.replace(b"Portfolio", b"Portfolio (SPY)"),
        FLAT.replace(b"Position,Currency", b"Currency,Position"),
        FLAT.replace(b"Delta Dollars", b"Delta Dollars,Extra"),
        FLAT.replace(b"USD,1234.75,USD", b"USD,1K,USD"),
        FLAT.replace(b"USD,1234.75,USD", b"USD,INF,USD"),
        FLAT.replace(b"USD,1234.75,USD", b"USD,1234.75"),
        FLAT.replace(b"USD,1234.75,USD", b"1234.75,USD,USD"),
        FLAT.replace(b"USD,1234.75,USD", b"xxx,1234.75,USD"),
        FLAT.replace(b"USD,1234.75,USD", b"USD,1234.75,EUR"),
        FLAT.replace(b"Cash Balances", b"Extra Section"),
        FLAT.replace(b"Cash Balances", b"Cash Balances\r\nCash Balances"),
        FLAT + b"hidden,position\r\n\r\n",
        FLAT + b"\r\n",
        FIRST + LONG.replace(b"2.500", b"NaN") + CASH,
        FIRST + LONG.replace(b"2.500", b"-0.00") + CASH,
        FIRST + LONG.replace(b"No,STK", b"No,") + CASH,
        FIRST + LONG.replace(b"2.500", b"2\x002") + CASH,
        FIRST + b"Summary,0\r\n" + CASH,
        FIRST + b'"Unclosed quote\r\n' + CASH,
        FIRST + b"\xff\r\n" + CASH,
        FLAT.replace(b"Cash Balances\r\n", b"Cash Balances\n"),
    ],
)
def test_unknown_or_partial_formats_refuse(bad):
    with pytest.raises(ObservationError):
        read_scoped_positions(bad)
