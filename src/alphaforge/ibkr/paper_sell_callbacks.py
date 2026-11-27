"""Presence-preserving comparison for the pinned Paper SELL acknowledgment shapes."""

import re
from dataclasses import dataclass
from decimal import Decimal

from alphaforge.backtesting.models import decimal_math
from alphaforge.ibkr.bootstrap import bootstrap_message
from alphaforge.ibkr.observations import number, require


@dataclass(frozen=True, slots=True)
class SellEchoTerms:
    account: str
    client_id: int
    order_id: int
    reference: str
    limit: Decimal


SELL_PROTO = {205: "openOrder", 203: "orderStatus", 261: "position"}


def same_sdk_types(actual, expected) -> bool:
    """The capture encoding checks every value but omits ordinary SDK class names.

    Call only after the bounded capture bytes agree (including object keys and
    sequence lengths). Check nested SDK members, e.g. Order.softDollarTier.
    """
    if type(actual) is not type(expected):
        return False
    if type(expected) in (tuple, list):
        return all(same_sdk_types(a, b) for a, b in zip(actual, expected, strict=True))
    if type(expected) is dict:
        return all(same_sdk_types(actual[k], value) for k, value in expected.items())
    if type(expected).__module__.startswith("ibapi."):
        return same_sdk_types(vars(actual), vars(expected))
    return True


def _stock(contract, exchange):
    require(
        {field.name for field, _ in contract.ListFields()}
        == {
            "conId",
            "symbol",
            "secType",
            "currency",
            "exchange",
            "strike",
            "localSymbol",
            "tradingClass",
        }
        and (
            contract.conId,
            contract.symbol,
            contract.secType,
            contract.currency,
            contract.exchange,
        )
        == (756733, "SPY", "STK", "USD", exchange)
        and contract.localSymbol == contract.tradingClass == "SPY"
        and number(contract.strike, price=True) == 0,
        "sell_echo_contract",
    )


@decimal_math
def _unmodified_order(order):
    from ibapi.client_utils import createOrderProto
    from ibapi.order import Order

    checked = {
        "orderId",
        "clientId",
        "permId",
        "account",
        "orderRef",
        "action",
        "orderType",
        "totalQuantity",
        "lmtPrice",
        "parentId",
        "tif",
        "filledQuantity",
        "transmit",
    }
    # In 1052.1 the confirmed SMART LMT acknowledgment contains passive
    # response-side fields absent from the approved encoder output. Admit this
    # particular representation as a whole. In particular, no OCA group, algo,
    # conditions, trailing order type or adjusted order instruction is present.
    passive = {
        "auxPrice": 0.0,
        "clearingIntent": "IB",
        "ocaType": 3,
        "triggerMethod": 0,
        "volatilityType": 0,
        "referencePriceType": 0,
        "deltaNeutralOrderType": "None",
        "deltaNeutralShortSaleSlot": 0,
        "origin": 0,
        "shortSaleSlot": 0,
        "exemptCode": -1,
        "adjustedOrderType": "None",
        "adjustableTrailingUnit": 0,
        "dontUseAutoPriceForHedge": True,
        "routeMarketableToBbo": 0,
        "usePriceMgmtAlgo": 0,
        "seekPriceImprovement": 0,
    }
    fields = {field.name for field, _ in order.ListFields()}
    if fields == (checked - {"transmit"}) | passive.keys() | {
        "trailStopPrice",
        "shareholder",
        "submitter",
    }:
        require(
            all(getattr(order, k) == value for k, value in passive.items())
            and number(order.trailStopPrice, price=True) == number(order.lmtPrice, price=True) - 1
            and re.fullmatch(r"[ -~]{41}", order.shareholder)
            and re.fullmatch(r"[ -~]{9}", order.submitter),
            "sell_order_modifier",
        )
        return
    # The PR #89 synthetic replay echoes the actual SDK request order with a
    # broker ID and an explicit zero filledQuantity. Every other field, including
    # its presence, must match the approved encoder's default one-share LMT.
    defaults = createOrderProto(Order())
    for key in checked - {"transmit"}:
        setattr(defaults, key, getattr(order, key))
    require(
        order.SerializeToString(deterministic=True)
        == defaults.SerializeToString(deterministic=True),
        "sell_order_modifier",
    )


def omitted_sell_projection(
    name, source, cls, terms: SellEchoTerms, perm_id, *, previous_open: bytes | None
):
    """Return the complete official classic arguments only for a checked omission.

    The position update and the status carry fewer identifiers: both require
    a previously validated, referenced order echo within this same stream.
    """
    m = bootstrap_message(source, cls)
    if name == "orderStatusProtoBuf":
        if m.HasField("whyHeld"):
            return None
    elif not m.HasField("contract") or m.contract.HasField("primaryExch"):
        return None

    require(
        re.fullmatch(r"DU(?:R)?[0-9]+", terms.account)
        and re.fullmatch(r"[0-9a-f]{32}", terms.reference)
        and terms.client_id > 0
        and terms.order_id > 0
        and terms.limit > 0,
        "sell_echo_scope",
    )
    if name == "openOrderProtoBuf":
        from ibapi.decoder_utils import decodeContract, decodeOrder, decodeOrderState

        # The retained SDK source uses deterministic serialization even when
        # physical wire field order differs. An identical acknowledgment can
        # repeat; a change to any supplied value or its presence is a conflict.
        require(
            source.data == m.SerializeToString(deterministic=True)
            and (previous_open is None or source.data == previous_open),
            "sell_open_echo_changed",
        )
        _stock(m.contract, "SMART")
        order = m.order
        require(
            all(m.HasField(k) for k in ("orderId", "order", "orderState"))
            and all(
                order.HasField(k)
                for k in (
                    "orderId",
                    "clientId",
                    "permId",
                    "account",
                    "orderRef",
                    "action",
                    "orderType",
                    "totalQuantity",
                    "lmtPrice",
                    "parentId",
                    "tif",
                    "filledQuantity",
                )
            )
            and m.orderState.HasField("status")
            and m.orderState.status == "PreSubmitted"
            and m.orderId == order.orderId == terms.order_id
            and order.clientId == terms.client_id
            and 0 < order.permId < 2**63 - 1
            and perm_id in (None, order.permId)
            and order.account == terms.account
            and order.orderRef == terms.reference
            and (order.action, order.orderType, order.tif) == ("SELL", "LMT", "DAY")
            and number(Decimal(order.totalQuantity)) == 1
            and number(Decimal(order.filledQuantity)) == 0
            and number(order.lmtPrice, price=True) == terms.limit
            and order.parentId == 0
            and not order.outsideRth
            and not order.whatIf
            and (not order.HasField("transmit") or order.transmit),
            "sell_open_echo_scope",
        )
        _unmodified_order(order)
        require({f.name for f, _ in m.orderState.ListFields()} == {"status"}, "sell_order_state")
        return (
            m.orderId,
            decodeContract(m.contract),
            decodeOrder(m.orderId, m.contract, order),
            decodeOrderState(m.orderState),
        )

    require(previous_open is not None and perm_id is not None, "sell_missing_order_echo")
    if name == "orderStatusProtoBuf":
        require(
            all(
                m.HasField(k)
                for k in (
                    "orderId",
                    "clientId",
                    "permId",
                    "status",
                    "filled",
                    "remaining",
                    "avgFillPrice",
                    "lastFillPrice",
                    "parentId",
                    "mktCapPrice",
                )
            )
            and (m.orderId, m.clientId, m.permId) == (terms.order_id, terms.client_id, perm_id)
            and m.status == "PreSubmitted"
            and number(Decimal(m.filled)) == 0
            and number(Decimal(m.remaining)) == 1
            and m.parentId == 0
            and all(
                number(value, price=True) == 0
                for value in (m.avgFillPrice, m.lastFillPrice, m.mktCapPrice)
            ),
            "sell_status_echo_scope",
        )
        return (
            m.orderId,
            m.status,
            Decimal(m.filled),
            Decimal(m.remaining),
            m.avgFillPrice,
            m.permId,
            m.parentId,
            m.lastFillPrice,
            m.clientId,
            "",
            m.mktCapPrice,
        )

    from ibapi.decoder_utils import decodeContract

    require(name == "positionProtoBuf", "sell_echo_scope")
    _stock(m.contract, "ARCA")
    require(
        all(m.HasField(k) for k in ("account", "position", "avgCost"))
        and m.account == terms.account
        and number(Decimal(m.position)) == 0
        and number(m.avgCost, price=True) == 0,
        "sell_flat_echo_scope",
    )
    return (m.account, decodeContract(m.contract), Decimal(m.position), m.avgCost)
