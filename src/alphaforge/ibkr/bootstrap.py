"""Narrow source consistency checks for official SDK read-only dual callbacks.

No SDK import, protocol decoder, observation reducer or authorization lives here.
The verified caller supplies the actual generated types from EWrapper annotations.
"""

import inspect
import re
from dataclasses import dataclass
from decimal import Decimal

from alphaforge.ibkr.observations import ObservationError, number, require

# Wire ID, classic callback, native parameter, generated message and field mapping.
BOOTSTRAP = {
    "nextValidIdProtoBuf": (
        209,
        "nextValidId",
        "nextValidIdProto",
        "NextValidId",
        (("orderId", "orderId"),),
    ),
    "managedAccountsProtoBuf": (
        215,
        "managedAccounts",
        "managedAccountsProto",
        "ManagedAccounts",
        (("accountsList", "accountsList"),),
    ),
    "errorProtoBuf": (
        204,
        "error",
        "errorMessageProto",
        "ErrorMessage",
        (
            ("id", "reqId"),
            ("errorTime", "errorTime"),
            ("errorCode", "errorCode"),
            ("errorMsg", "errorString"),
            ("advancedOrderRejectJson", "advancedOrderRejectJson"),
        ),
    ),
}

# Only fields consumed by the existing observation reducer are compared. Every
# such field requires native presence, including zero/empty values. Other known
# SDK fields remain in the private source; no financial defaults are invented.
SNAPSHOT = {
    "accountSummaryProtoBuf": (
        263,
        "accountSummary",
        "accountSummaryProto",
        "AccountSummary",
        tuple((k, k) for k in ("reqId", "account", "tag", "value", "currency")),
    ),
    "accountSummaryEndProtoBuf": (
        264,
        "accountSummaryEnd",
        "accountSummaryEndProto",
        "AccountSummaryEnd",
        (("reqId", "reqId"),),
    ),
    "positionProtoBuf": (
        261,
        "position",
        "positionProto",
        "Position",
        (("account", "account"), ("position", "position"), ("avgCost", "avgCost")),
    ),
    "positionEndProtoBuf": (262, "positionEnd", "positionEndProto", "PositionEnd", ()),
    "openOrderProtoBuf": (
        205,
        "openOrder",
        "openOrderProto",
        "OpenOrder",
        (("orderId", "orderId"),),
    ),
    "openOrdersEndProtoBuf": (253, "openOrderEnd", "openOrdersEndProto", "OpenOrdersEnd", ()),
    "orderStatusProtoBuf": (
        203,
        "orderStatus",
        "orderStatusProto",
        "OrderStatus",
        tuple(
            (k, k)
            for k in (
                "orderId",
                "status",
                "filled",
                "remaining",
                "avgFillPrice",
                "permId",
                "parentId",
                "lastFillPrice",
                "clientId",
                "whyHeld",
                "mktCapPrice",
            )
        ),
    ),
}
PAIRS = BOOTSTRAP | SNAPSHOT

# Opt-in offline execution evidence only; never added to read-only PAIRS.
NATIVE = {
    "executionDetailsProtoBuf": (
        211,
        "execDetails",
        "executionDetailsProto",
        "ExecutionDetails",
        (("reqId", "reqId"),),
    ),
    "executionDetailsEndProtoBuf": (
        255,
        "execDetailsEnd",
        "executionDetailsProto",
        "ExecutionDetailsEnd",
        (("reqId", "reqId"),),
    ),
    "commissionAndFeesReportProtoBuf": (
        259,
        "commissionAndFeesReport",
        "commissionAndFeesReportProto",
        "CommissionAndFeesReport",
        tuple(
            (k, "commissionAndFeesReport." + k) for k in ("execId", "commissionAndFees", "currency")
        ),
    ),
}
ALL_PAIRS = PAIRS | NATIVE

# Pinned 1052.1 utils.decode(Decimal): exact lexical tokens map to const.UNSET_DECIMAL.
# The same-looking ordinary values/spellings are not interchangeable with it.
_CLASSIC_DECIMAL_SLOTS = {3: {2, 3}, 11: {18, 23}}
_CLASSIC_UNSET_DECIMAL = {
    b"2147483647",
    b"9223372036854775807",
    b"1.7976931348623157E308",
    b"-9223372036854775808",
}
_SDK_UNSET_DECIMAL = Decimal(2**127 - 1)


def validate_native_classic_fields(
    message_id: int, fields: tuple[bytes, ...], version: int
) -> None:
    """Presence/lexical checks only, before SDK 1052.1 can replace blanks by zero.

    This narrow native profile supports the stable 198..226 Classic layouts.
    No values are decoded, substituted or normalized; SDK bytecode still parses
    the original tokens and the existing consumption check still exhausts them.
    Blank optional *strings* are preserved. Numeric absence, including unused
    metadata/strike, is unsupported here; no undocumented default is accepted.
    """
    require(type(version) is int and 198 <= version <= 226, "native_classic_layout_unsupported")
    require(
        type(fields) is tuple and all(type(f) is bytes for f in fields),
        "native_classic_source_type",
    )
    # Count, integer indices, float/Decimal indices, boolean indices, required text.
    layouts = {
        11: (
            32,
            (0, 1, 2, 20, 21, 22, 29),
            (6, 18, 19, 23, 24, 27),
            (30,),
            (3, 4, 9, 10, 13, 14, 15, 16, 17),
        ),
        59: (7, (0, 6), (2, 4, 5), (), (1, 3)),
        55: (2, (0, 1), (), (), ()),
        3: (11, (0, 5, 6, 8), (2, 3, 4, 7, 10), (), (1,)),
    }
    require(message_id in layouts, "native_classic_layout_unsupported")
    count, integers, numbers, booleans, text = layouts[message_id]
    require(len(fields) == count, "native_classic_field_count")
    for index in (*integers, *numbers, *booleans, *text):
        require(bool(fields[index]), "native_classic_missing_field")
    for index in integers:
        require(
            re.fullmatch(rb"[+-]?[0-9]+", fields[index]) is not None,
            "native_classic_representation",
        )
    for index in numbers:
        require(
            re.fullmatch(
                rb"[+-]?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)(?:[eE][+-]?[0-9]+)?", fields[index]
            )
            is not None,
            "native_classic_representation",
        )
        # Reuse existing native numeric bounds as validation only; never feed a
        # parsed replacement into the SDK. This also excludes underflow-to-zero.
        # SDK UNSET_DOUBLE is retained only for unconsumed STK/fee metadata.
        sentinel_metadata = (message_id == 11 and index == 6) or (
            message_id == 59 and index in {4, 5}
        )
        if (
            index in _CLASSIC_DECIMAL_SLOTS.get(message_id, ())
            and fields[index] in _CLASSIC_UNSET_DECIMAL
        ):
            continue  # Retain the SDK sentinel as unknown, never a financial quantity.
        if sentinel_metadata and fields[index] in {
            b"1.7976931348623157E308",
            b"1.7976931348623157e+308",
        }:
            continue
        try:
            number(fields[index].decode("ascii"), signed=True)
        except ObservationError:
            raise ObservationError("native_classic_representation") from None
    for index in booleans:
        require(fields[index] in {b"0", b"1"}, "native_classic_representation")
    if message_id in {55, 59}:
        require(fields[0] == b"1", "native_classic_layout_unsupported")


def validate_native_classic_callback(
    message_id: int, tokens: tuple[bytes, ...], version: int, name: str, callback: dict
) -> None:
    """Compare four pinned 1052.1 Classic shapes, never produce financial events.

    The SDK remains the decoder. These closed field correspondences are checked
    against its actual decoder in the offline verifier. Compare its native types,
    float bits, Decimal representation and full object fields, including fields
    unused by the Reducer. No missing member/default is inserted into evidence.
    """
    validate_native_classic_fields(message_id, tokens, version)
    expected_name = {
        3: "orderStatus",
        11: "execDetails",
        55: "execDetailsEnd",
        59: "commissionAndFeesReport",
    }[message_id]
    require(name == expected_name and type(callback) is dict, "native_classic_correspondence")
    # Wire positions follow processOrderStatusMsg/processExecutionDataMsg/
    # processCommissionAndFeesReportMsg and execDetailsEnd signature dispatch.
    if message_id == 11:
        paths = (
            "reqId",
            "execution.orderId",
            "contract.conId",
            "contract.symbol",
            "contract.secType",
            "contract.lastTradeDateOrContractMonth",
            "contract.strike",
            "contract.right",
            "contract.multiplier",
            "contract.exchange",
            "contract.currency",
            "contract.localSymbol",
            "contract.tradingClass",
            "execution.execId",
            "execution.time",
            "execution.acctNumber",
            "execution.exchange",
            "execution.side",
            "execution.shares",
            "execution.price",
            "execution.permId",
            "execution.clientId",
            "execution.liquidation",
            "execution.cumQty",
            "execution.avgPrice",
            "execution.orderRef",
            "execution.evRule",
            "execution.evMultiplier",
            "execution.modelCode",
            "execution.lastLiquidity",
            "execution.pendingPriceRevision",
            "execution.submitter",
        )
        integers, decimals, floats, booleans = (
            {0, 1, 2, 20, 21, 22, 29},
            {18, 23},
            {6, 19, 24, 27},
            {30},
        )
        offset = 0
    elif message_id == 3:
        paths = (
            "orderId",
            "status",
            "filled",
            "remaining",
            "avgFillPrice",
            "permId",
            "parentId",
            "lastFillPrice",
            "clientId",
            "whyHeld",
            "mktCapPrice",
        )
        integers, decimals, floats, booleans = {0, 5, 6, 8}, {2, 3}, {4, 7, 10}, set()
        offset = 0
    elif message_id == 59:
        paths = tuple(
            "commissionAndFeesReport." + field
            for field in (
                "execId",
                "commissionAndFees",
                "currency",
                "realizedPNL",
                "yield_",
                "yieldRedemptionDate",
            )
        )
        integers, decimals, floats, booleans = {5}, set(), {1, 3, 4}, set()
        offset = 1  # Version is constrained by the original presence validator.
    else:
        paths, integers, decimals, floats, booleans, offset = (
            ("reqId",),
            {0},
            set(),
            set(),
            set(),
            1,
        )

    def same(actual: object, expected: object) -> bool:
        if type(actual) is not type(expected):
            return False
        if type(expected) is float:
            return actual.hex() == expected.hex()
        if type(expected) is Decimal:
            return actual.as_tuple() == expected.as_tuple()
        return actual == expected

    members: dict[str, set[str]] = {}
    roots = set()
    for index, path in enumerate(paths):
        parts = path.split(".")
        roots.add(parts[0])
        actual = callback[parts[0]]
        if len(parts) == 2:
            members.setdefault(parts[0], set()).add(parts[1])
            actual = vars(actual)[parts[1]]
        raw = tokens[index + offset]
        # Presence/lexical bounds were checked before these comparisons. This
        # mirrors SDK utils.decode conversions only for these supported fields;
        # its missing/UNSET representations are never silently substituted.
        if index in integers:
            expected = int(raw)
        elif index in decimals:
            expected = (
                _SDK_UNSET_DECIMAL
                if raw in _CLASSIC_UNSET_DECIMAL
                else Decimal(raw.decode("ascii"))
            )
        elif index in floats:
            expected = float(raw)
        elif index in booleans:
            expected = raw == b"1"
        else:
            expected = raw.decode("utf-8", errors="backslashreplace")
        require(same(actual, expected), "native_classic_correspondence")
    require(set(callback) == roots, "native_classic_correspondence")
    if message_id == 11:
        # Constructor-only fields in this pinned Classic layout. They must be
        # explicitly retained, unchanged, not inferred for an absent member.
        defaults = {
            "lastTradeDate": "",
            "primaryExchange": "",
            "includeExpired": False,
            "secIdType": "",
            "secId": "",
            "description": "",
            "issuerId": "",
            "comboLegsDescrip": "",
            "comboLegs": [],
            "deltaNeutralContract": None,
        }
        contract = vars(callback["contract"])
        require(
            set(contract) == members["contract"] | defaults.keys(), "native_classic_correspondence"
        )
        for key, expected in defaults.items():
            require(same(contract[key], expected), "native_classic_correspondence")
        execution = vars(callback["execution"])
        require(
            set(execution) == members["execution"] | {"optExerciseOrLapseType"},
            "native_classic_correspondence",
        )
        option = vars(execution["optExerciseOrLapseType"])
        require(
            set(option) == {"type_name", "name", "value"}
            and same(option["type_name"], "ibapi.execution.OptionExerciseType")
            and same(option["name"], "NoneItem")
            and type(option["value"]) is tuple
            and len(option["value"]) == 2
            and same(option["value"][0], -1)
            and same(option["value"][1], "None"),
            "native_classic_correspondence",
        )
    elif message_id == 59:
        require(
            set(vars(callback["commissionAndFeesReport"])) == members["commissionAndFeesReport"],
            "native_classic_correspondence",
        )


@dataclass(frozen=True, slots=True)
class ProtobufEvidence:
    type_name: str
    data: bytes


def bootstrap_types(
    wrapper: type, *, snapshot: bool = False, native: bool = False
) -> dict[str, type]:
    result = {}
    catalog = (PAIRS if snapshot else BOOTSTRAP) | (NATIVE if native else {})
    for name, (_, _, argument, message, _) in catalog.items():
        method = getattr(wrapper, name, None)
        require(callable(method), "incompatible_bootstrap_wrapper")
        parameters = inspect.signature(method).parameters
        require(tuple(parameters) == ("self", argument), "incompatible_bootstrap_signature")
        cls = parameters[argument].annotation
        if name == "executionDetailsEndProtoBuf":
            # Official 1052.1 uses executionDetailsProto: ExecutionDetailsProto
            # here, although its decoder dispatches ExecutionDetailsEnd. Verify
            # that exact quirk and use the wrapper's actual imported end type.
            require(
                isinstance(cls, type)
                and cls.__name__ == "ExecutionDetails"
                and cls.DESCRIPTOR.full_name == "protobuf.ExecutionDetails",
                "incompatible_bootstrap_type",
            )
            cls = method.__globals__.get("ExecutionDetailsEndProto")
        require(
            isinstance(cls, type)
            and cls.__name__ == message
            and cls.__module__.split(".")[-1] == message + "_pb2"
            and cls.DESCRIPTOR.full_name == "protobuf." + message
            and cls.DESCRIPTOR.file.name == message + ".proto",
            "incompatible_bootstrap_type",
        )
        result[name] = cls
    return result


def bind_bootstrap(name: str, args: tuple, kwargs: dict) -> object:
    argument = ALL_PAIRS[name][2]
    signature = inspect.Signature(
        [inspect.Parameter(argument, inspect.Parameter.POSITIONAL_OR_KEYWORD)]
    )
    return signature.bind(*args, **kwargs).arguments[argument]


def bootstrap_message(source: ProtobufEvidence, cls: type):
    require(type(source) is ProtobufEvidence, "bootstrap_message_type")
    require(source.type_name == cls.__module__ + "." + cls.__name__, "bootstrap_message_type")
    try:
        message = cls.FromString(source.data)
        known = cls()
        known.CopyFrom(message)
        known.DiscardUnknownFields()
    except Exception:
        raise ValueError("bootstrap_invalid_message") from None
    require(
        known.SerializeToString(deterministic=True)
        == message.SerializeToString(deterministic=True),
        "bootstrap_unknown_fields",
    )
    return message


def bootstrap_fields(
    name: str, source: ProtobufEvidence, cls: type, *, verify_missing_position_primary=None
) -> dict:
    try:
        message = bootstrap_message(source, cls)
        result = {}
        for native, classic in ALL_PAIRS[name][4]:
            present = message.HasField(native)
            # This optional SDK error-detail field has an explicit empty default;
            # all identity, ID, time, code and message fields require presence.
            require(present or native == "advancedOrderRejectJson", "bootstrap_missing_field")
            result[classic] = getattr(message, native) if present else ""
        if name == "executionDetailsProtoBuf":
            require(
                message.HasField("contract") and message.HasField("execution"),
                "bootstrap_missing_field",
            )
            for key in ("conId", "symbol", "secType", "currency", "exchange"):
                require(message.contract.HasField(key), "bootstrap_missing_field")
                result["contract." + key] = getattr(message.contract, key)
            mapping = {
                "orderId": "orderId",
                "clientId": "clientId",
                "permId": "permId",
                "execId": "execId",
                "time": "time",
                "acctNumber": "acctNumber",
                "exchange": "exchange",
                "side": "side",
                "shares": "shares",
                "price": "price",
                "cumQty": "cumQty",
                "avgPrice": "avgPrice",
                "orderRef": "orderRef",
                "isLiquidation": "liquidation",
                "evRule": "evRule",
                "evMultiplier": "evMultiplier",
                "modelCode": "modelCode",
                "lastLiquidity": "lastLiquidity",
                "isPriceRevisionPending": "pendingPriceRevision",
                "submitter": "submitter",
            }
            for native, classic in mapping.items():
                require(message.execution.HasField(native), "bootstrap_missing_field")
                value = getattr(message.execution, native)
                if native in {"shares", "cumQty"}:
                    value = Decimal(value)
                elif native == "isLiquidation":
                    value = int(value)
                result["execution." + classic] = value
            # An explicitly supplied option lifecycle is outside this STK scope.
            if message.execution.HasField("optExerciseOrLapseType"):
                require(
                    message.execution.optExerciseOrLapseType == "None",
                    "bootstrap_unsupported_execution",
                )
        if name in {"positionProtoBuf", "openOrderProtoBuf"}:
            require(message.HasField("contract"), "bootstrap_missing_field")
            for native, classic in (
                ("conId", "conId"),
                ("symbol", "symbol"),
                ("secType", "secType"),
                ("currency", "currency"),
                ("exchange", "exchange"),
                ("primaryExch", "primaryExchange"),
            ):
                if (
                    name == "positionProtoBuf"
                    and native == "primaryExch"
                    and not message.contract.HasField(native)
                    and verify_missing_position_primary is not None
                ):
                    verify_missing_position_primary(message)
                    result["contract.primaryExchange"] = ""
                else:
                    require(message.contract.HasField(native), "bootstrap_missing_field")
                    result["contract." + classic] = getattr(message.contract, native)
        if name == "openOrderProtoBuf":
            require(
                message.HasField("order") and message.HasField("orderState"),
                "bootstrap_missing_field",
            )
            for key in ("clientId", "permId", "account", "totalQuantity", "parentId"):
                require(message.order.HasField(key), "bootstrap_missing_field")
                result["order." + key] = getattr(message.order, key)
            # SDK may copy the outer ID into Order, but a conflicting explicit
            # nested ID must never override the recorded outer identity.
            if message.order.HasField("orderId"):
                require(
                    message.order.orderId == message.orderId, "bootstrap_representation_conflict"
                )
            result["order.orderId"] = message.orderId
            require(message.orderState.HasField("status"), "bootstrap_missing_field")
            result["orderState.status"] = message.orderState.status
        for key in ("position", "filled", "remaining", "order.totalQuantity"):
            if key in result:
                result[key] = Decimal(result[key])
        return result
    except Exception as exc:
        if str(exc) in {
            "bootstrap_message_type",
            "bootstrap_unknown_fields",
            "bootstrap_missing_field",
            "sell_position_omission_scope",
            "sell_position_sdk_default",
        }:
            raise
        raise ValueError("bootstrap_invalid_message") from None
