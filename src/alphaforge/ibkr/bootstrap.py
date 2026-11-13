"""Narrow source consistency checks for official SDK read-only dual callbacks.

No SDK import, protocol decoder, observation reducer or authorization lives here.
The verified caller supplies the actual generated types from EWrapper annotations.
"""

import inspect
from dataclasses import dataclass
from decimal import Decimal

from alphaforge.ibkr.observations import require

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


def bootstrap_fields(name: str, source: ProtobufEvidence, cls: type) -> dict:
    require(type(source) is ProtobufEvidence, "bootstrap_message_type")
    require(source.type_name == cls.__module__ + "." + cls.__name__, "bootstrap_message_type")
    try:
        message = cls.FromString(source.data)
        known = cls()
        known.CopyFrom(message)
        known.DiscardUnknownFields()
        require(
            known.SerializeToString(deterministic=True)
            == message.SerializeToString(deterministic=True),
            "bootstrap_unknown_fields",
        )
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
        if str(exc) in {"bootstrap_unknown_fields", "bootstrap_missing_field"}:
            raise
        raise ValueError("bootstrap_invalid_message") from None
