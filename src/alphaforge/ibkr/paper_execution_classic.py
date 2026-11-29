"""Validate economic and identity fields before trusting a reusable Classic projection."""

import re
from decimal import Decimal

from alphaforge.backtesting.models import decimal_math
from alphaforge.ibkr.bootstrap import validate_native_classic_fields
from alphaforge.ibkr.observations import number, require

# Official SDK 1052.1, negotiated protocol 226. The SDK still decodes and
# consumes the entire message. Indices refer to the original NUL-delimited
# fields after the four-byte message ID.
_PROCESS_INTS = {
    1: (0, 1, 2, 5),  # tickPrice: version, request, tick type, attributes
    2: (0, 1, 2),  # tickSize: version, request, tick type
    4: (0, 1),  # error: request, broker code
    10: (0, 12),  # contractDetails: request, conId
    61: (0, 2),  # position: version, conId
    81: (0, 3),  # tickReqParams: request, permissions
}
_ECONOMIC_FLOATS = {
    1: (3,),  # tickPrice: price
    3: (4, 7, 10),  # orderStatus: average, last fill and capped price
    10: (13,),  # contractDetails: minimum price increment
    11: (19, 24),  # execDetails: execution and average price
    59: (2,),  # commissionAndFeesReport: observed charge
}


def _integer(raw):
    require(re.fullmatch(rb"[+-]?[0-9]+", raw), "classic_integer_text")


def _decimal(raw):
    require(
        len(raw) <= 80
        and re.fullmatch(rb"[+-]?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)(?:[eE][+-]?[0-9]+)?", raw),
        "classic_decimal_text",
    )
    return number(Decimal(raw.decode("ascii")), signed=True)


def _exact_float(raw):
    exact = _decimal(raw)
    require(exact == Decimal(str(float(raw))), "classic_economic_value_rounded")
    return exact


@decimal_math
def check_classic_packet(code, fields, handler, version, limit):
    require(version == 226, "paper_server_version")
    if handler.wrapperMeth is not None:
        # interpretWithSignature skips the version, unescapes text and uses
        # Python int/float. Validate the original identity and summary bytes.
        _integer(fields[0])
        params = tuple(handler.wrapperParams.values())[1:]
        for raw, param in zip(fields[1:], params, strict=True):
            if param.annotation is int:
                _integer(raw)
            elif code in (15, 63):
                require(raw.isascii() and b"\\" not in raw, "classic_identity_text")
        if code == 63:
            _decimal(fields[4])
        return
    if code in (3, 11, 55, 59):
        validate_native_classic_fields(code, fields, version)
    for index in _PROCESS_INTS.get(code, ()):
        _integer(fields[index])
    for index in _ECONOMIC_FLOATS.get(code, ()):
        value = _exact_float(fields[index])
        if code == 10:
            require(value > 0 and limit % value == 0, "buy_limit_tick")
    if code == 61:
        # Trading class is introduced in v2; average cost is introduced in v3.
        layout = int(fields[0])
        require(layout in (1, 2, 3), "classic_position_version")
        _decimal(fields[13 if layout >= 2 else 12])
        if layout == 3:
            _exact_float(fields[14])
