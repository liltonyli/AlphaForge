"""Versioned local-state encoding; exact decimals and closed typed constructors."""

import json
from dataclasses import fields, is_dataclass
from datetime import datetime, timedelta
from decimal import Decimal

from alphaforge.backtesting.models import OrderRequest, Side
from alphaforge.paper.broker import FailureMode
from alphaforge.paper.coordination_models import CoordinationApproval, CoordinationBinding
from alphaforge.paper.fake_models import (
    DispatchOutcome,
    DispatchResult,
    FakeClockDomain,
    FakeCode,
    FakeObservation,
    Lifecycle,
    OperatorApproval,
    PreparedOrder,
    Reservation,
    SessionWindow,
    Transmission,
)
from alphaforge.paper.http_coordination_models import (
    HTTPAttempt,
    HTTPAttemptV2,
    HTTPExchange,
    HTTPFailureStage,
)
from alphaforge.paper.models import (
    AccountState,
    AuditEntry,
    BrokerEvent,
    Code,
    Holding,
    OrderIntent,
    OrderRecord,
    OrderState,
    PaperLimits,
    Quote,
    RecoveryPolicy,
    require,
)
from alphaforge.paper.order_http_models import (
    HTTPCode,
    HTTPDisposition,
    HTTPOutcome,
    Operation,
    OrderHTTPEvidence,
    OrderHTTPResult,
    PaperOrder,
)
from alphaforge.paper.readiness_models import (
    AssetEvidence,
    BrokerCapture,
    EvidenceKind,
    EvidenceStamp,
    FeeEvidence,
    FundsEvidence,
    LocalReadinessEvidence,
    OrderTermsEvidence,
    QuotationEvidence,
    ReadinessCode,
    ReadinessEvidence,
    ReadinessFinding,
    ReadinessOutcome,
    ReadinessPolicy,
    ReadinessReport,
    ReadinessRequest,
    SessionClockBasis,
    SessionEvidence,
)
from alphaforge.paper.readonly_models import (
    AccountView,
    Endpoint,
    Observation,
    OrderSelection,
    OrdersQuery,
    OrderView,
    PositionView,
    RemoteOrderStatus,
)

RECORDS = {
    cls.__name__: cls
    for cls in (
        OrderRequest,
        AccountState,
        AuditEntry,
        BrokerEvent,
        Holding,
        OrderIntent,
        OrderRecord,
        PaperLimits,
        Quote,
        DispatchResult,
        FakeObservation,
        OperatorApproval,
        PreparedOrder,
        Reservation,
        SessionWindow,
        CoordinationBinding,
        CoordinationApproval,
        AssetEvidence,
        BrokerCapture,
        EvidenceStamp,
        FeeEvidence,
        FundsEvidence,
        LocalReadinessEvidence,
        OrderTermsEvidence,
        QuotationEvidence,
        ReadinessEvidence,
        ReadinessFinding,
        ReadinessPolicy,
        ReadinessReport,
        ReadinessRequest,
        SessionEvidence,
        AccountView,
        Observation,
        OrdersQuery,
        OrderView,
        PositionView,
        HTTPExchange,
        HTTPAttempt,
        HTTPAttemptV2,
        PaperOrder,
        OrderHTTPEvidence,
        OrderHTTPResult,
    )
}
ENUMS = {
    cls.__name__: cls
    for cls in (
        Side,
        FailureMode,
        Code,
        OrderState,
        RecoveryPolicy,
        DispatchOutcome,
        FakeClockDomain,
        FakeCode,
        Lifecycle,
        Transmission,
        EvidenceKind,
        ReadinessCode,
        ReadinessOutcome,
        SessionClockBasis,
        Endpoint,
        OrderSelection,
        RemoteOrderStatus,
        HTTPCode,
        HTTPDisposition,
        HTTPOutcome,
        Operation,
        HTTPFailureStage,
    )
}


def _pack(value):
    if type(value) in ENUMS.values():
        return {"enum": type(value).__name__, "value": value.value}
    if value is None or type(value) in (str, int, bool):
        return value
    if type(value) is Decimal:
        require(value.is_finite())
        return {"decimal": str(value)}
    if type(value) is datetime:
        return {"datetime": value.isoformat()}
    if type(value) is timedelta:
        return {"microseconds": (value.days * 86400 + value.seconds) * 1000000 + value.microseconds}
    if type(value) is tuple:
        return {"tuple": [_pack(v) for v in value]}
    if type(value) is dict:
        require(all(type(k) is str for k in value))
        return {"mapping": {k: _pack(v) for k, v in value.items()}}
    if is_dataclass(value) and type(value) in RECORDS.values():
        return {
            "record": type(value).__name__,
            "fields": {field.name: _pack(getattr(value, field.name)) for field in fields(value)},
        }
    raise ValueError("unsupported local state type")


def _unpack(value):
    if value is None or type(value) in (str, int, bool):
        return value
    require(type(value) is dict)
    if set(value) == {"enum", "value"}:
        return ENUMS[value["enum"]](value["value"])
    if set(value) == {"decimal"}:
        require(type(value["decimal"]) is str and len(value["decimal"]) <= 128)
        result = Decimal(value["decimal"])
        require(result.is_finite())
        return result
    if set(value) == {"datetime"}:
        return datetime.fromisoformat(value["datetime"])
    if set(value) == {"microseconds"}:
        require(type(value["microseconds"]) is int)
        return timedelta(microseconds=value["microseconds"])
    if set(value) == {"tuple"}:
        require(type(value["tuple"]) is list)
        return tuple(_unpack(v) for v in value["tuple"])
    if set(value) == {"mapping"}:
        require(type(value["mapping"]) is dict)
        return {k: _unpack(v) for k, v in value["mapping"].items()}
    if set(value) == {"record", "fields"}:
        cls = RECORDS[value["record"]]
        require(set(value["fields"]) == {field.name for field in fields(cls)})
        return cls(**{k: _unpack(v) for k, v in value["fields"].items()})
    raise ValueError("unsupported local state encoding")


def dumps(value) -> str:
    encoded = json.dumps(_pack(value), sort_keys=True, separators=(",", ":"), allow_nan=False)
    require(len(encoded) <= 16_000_000)
    return encoded


def loads(value: str):
    def pairs(items):
        result = {}
        for key, item in items:
            require(key not in result)
            result[key] = item
        return result

    def invalid_number(value):
        raise ValueError("non-integer JSON numeric representation")

    require(type(value) is str and len(value) <= 16_000_000)
    result = _unpack(
        json.loads(
            value,
            object_pairs_hook=pairs,
            parse_float=invalid_number,
            parse_constant=invalid_number,
        )
    )
    require(dumps(result) == value)  # Reject ambiguity, alternate types and encodings.
    return result
