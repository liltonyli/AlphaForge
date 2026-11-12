"""Narrow source consistency checks for official SDK bootstrap dual callbacks.

No SDK import, protocol decoder, observation reducer or authorization lives here.
The verified caller supplies the actual generated types from EWrapper annotations.
"""

import inspect
from dataclasses import dataclass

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


@dataclass(frozen=True, slots=True)
class ProtobufEvidence:
    type_name: str
    data: bytes


def bootstrap_types(wrapper: type) -> dict[str, type]:
    result = {}
    for name, (_, _, argument, message, _) in BOOTSTRAP.items():
        method = getattr(wrapper, name, None)
        require(callable(method), "incompatible_bootstrap_wrapper")
        parameters = inspect.signature(method).parameters
        require(tuple(parameters) == ("self", argument), "incompatible_bootstrap_signature")
        cls = parameters[argument].annotation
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
    argument = BOOTSTRAP[name][2]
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
        for native, classic in BOOTSTRAP[name][4]:
            present = message.HasField(native)
            # This optional SDK error-detail field has an explicit empty default;
            # all identity, ID, time, code and message fields require presence.
            require(present or native == "advancedOrderRejectJson", "bootstrap_missing_field")
            result[classic] = getattr(message, native) if present else ""
        return result
    except Exception as exc:
        if str(exc) in {"bootstrap_unknown_fields", "bootstrap_missing_field"}:
            raise
        raise ValueError("bootstrap_invalid_message") from None
