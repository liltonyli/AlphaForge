"""Offline H1 callback consistency, not acquisition or current-session authority.

No SDK import/client/transport/collector. Explicit trusted generated SDK types are
supplied by an integrity-verified caller, as in bootstrap compatibility checks.
Raw payload and callback captures are claims; even matching sources authenticate
neither their origin nor Paper identity. No report can satisfy the execution H1 gate.
"""

import hashlib
import inspect
import json
from dataclasses import dataclass, fields, is_dataclass
from datetime import datetime, timedelta

from alphaforge.ibkr import execution_evidence as e
from alphaforge.ibkr.bootstrap import ProtobufEvidence
from alphaforge.ibkr.callback_bridge import Capture, _arguments
from alphaforge.ibkr.observations import require
from alphaforge.ibkr.supervised_exposure import ConfigurationClaim
from alphaforge.paper.financial_admission import AdmissionCode as C
from alphaforge.paper.financial_admission import AdmissionOutcome as O
from alphaforge.paper.financial_admission import validate_contract
from alphaforge.paper.readonly_models import check
from alphaforge.paper.reconciliation import _hash

SETTING = "maintainAndResubmitOrdersOnReconnect"
CALLBACK = "configResponseProtoBuf"
MESSAGE_ID = 310  # Official 1052.1 IN.CONFIG_RESPONSE=110 plus Protobuf offset 200.
SCHEMA_HASHES = {
    "ConfigResponse": "e066e23317b6e5e094b327b2fa867a0ae8c37c0f22867530ef69b3d3ad62898b",
    "ApiConfig": "9c3329d66e6f567218cc9739874e637e2142268a22cdc72adbb26e5387c59274",
    "ApiSettingsConfig": "1aba2b22d4ec43652267ab1d3ad7342797eb19ed80b4d0716d99e7cccaeec732",
}


@dataclass(frozen=True, repr=False)
class ConfigurationSchema:
    schema_version: int
    sdk_version: str
    response_type: type


@dataclass(frozen=True, repr=False)
class ConfigurationRecord:
    """One original payload and one existing Bridge capture, never a network receipt."""

    capture: Capture
    payload: bytes


@dataclass(frozen=True, repr=False)
class ConfigurationExpectation:
    schema_version: int
    binding: e.Binding
    environment: e.Environment
    tws_instance: str
    tws_build: str
    endpoint: str
    server_version: int
    generation: int
    request_id: int
    configuration_version: str
    started_ns: int
    completed_ns: int
    max_age: timedelta
    revoked: bool


@dataclass(frozen=True)
class Finding:
    subject: str
    outcome: O
    code: C


@dataclass(frozen=True, repr=False)
class ConfigurationReport:
    findings: tuple[Finding, ...]
    setting: bool | None

    @property
    def outcome(self) -> O:
        for value in (O.INVALID, O.BLOCKED, O.INDETERMINATE):
            if any(f.outcome is value for f in self.findings):
                return value
        return O.CONSISTENT_UNVERIFIED

    @property
    def funding_admitted(self) -> bool:
        return False

    @property
    def execution_authorized(self) -> bool:
        return False

    @property
    def trading_authorized(self) -> bool:
        return False

    @property
    def authenticated(self) -> bool:
        return False

    @property
    def h1_admitted(self) -> bool:
        return False

    def __bool__(self) -> bool:
        raise TypeError("Configuration consistency is not H1 execution admission")

    def to_json(self) -> str:
        validate_contract(self, ConfigurationReport)
        check(all(f.subject in _SUBJECTS for f in self.findings))
        return json.dumps(
            {
                "schema_version": 1,
                "outcome": self.outcome.value,
                "funding_admitted": False,
                "execution_authorized": False,
                "trading_authorized": False,
                "authenticated": False,
                "h1_admitted": False,
                "findings": [
                    {"subject": f.subject, "outcome": f.outcome.value, "code": f.code.value}
                    for f in self.findings
                ],
            },
            sort_keys=True,
        )


_SUBJECTS = frozenset({"assessment", "schema", "source", "binding", "session", "time", "setting"})


def configuration_schema(wrapper_type: type, *, sdk_version: str) -> ConfigurationSchema:
    """Resolve actual generated types from the pinned wrapper annotation; no SDK import.

    Type/schema equality is not source authenticity against hostile supplied Python.
    Use sdk_source.stage_sdk before this factory, not an arbitrary wrapper class.
    """
    require(
        isinstance(wrapper_type, type) and wrapper_type.__name__ == "EWrapper",
        "configuration_wrapper_type",
    )
    method = getattr(wrapper_type, CALLBACK, None)
    require(callable(method), "configuration_callback_missing")
    parameters = inspect.signature(method).parameters
    require(tuple(parameters) == ("self", "configResponseProto"), "configuration_signature")
    schema = ConfigurationSchema(1, sdk_version, parameters["configResponseProto"].annotation)
    _schema(schema)
    return schema


def _schema(schema: ConfigurationSchema) -> None:
    require(
        type(schema) is ConfigurationSchema
        and set(vars(schema)) == {"schema_version", "sdk_version", "response_type"},
        "configuration_schema",
    )
    require(
        type(schema.schema_version) is int
        and schema.schema_version == 1
        and type(schema.sdk_version) is str
        and schema.sdk_version == "1052.1",
        "configuration_schema_version",
    )
    cls = schema.response_type
    require(
        isinstance(cls, type)
        and cls.__name__ == "ConfigResponse"
        and cls.__module__ == "ConfigResponse_pb2",
        "configuration_message_type",
    )
    root = cls.DESCRIPTOR
    api = root.fields_by_name["api"].message_type
    settings = api.fields_by_name["settings"].message_type
    for name, descriptor in (
        ("ConfigResponse", root),
        ("ApiConfig", api),
        ("ApiSettingsConfig", settings),
    ):
        require(
            descriptor.full_name == "protobuf." + name
            and descriptor.file.name == name + ".proto"
            and hashlib.sha256(descriptor.file.serialized_pb).hexdigest() == SCHEMA_HASHES[name],
            "configuration_schema_fingerprint",
        )
    for descriptor, name, number, kind in (
        (root, "reqId", 1, 5),
        (root, "api", 4, 11),
        (api, "settings", 2, 11),
        (settings, SETTING, 31, 8),
    ):
        field = descriptor.fields_by_name[name]
        require(
            field.number == number and field.type == kind and field.has_presence,
            "configuration_field_schema",
        )


def _shape(value: object, expected: type) -> None:
    validate_contract(value, expected)

    def visit(node: object) -> None:
        if type(node) is str:
            check(0 < len(node) <= 128 and all(32 <= ord(c) <= 126 for c in node))
        elif type(node) is datetime:
            check(node.utcoffset() == timedelta(0))
        elif is_dataclass(node):
            if hasattr(node, "schema_version"):
                check(node.schema_version == 1)
            if type(node) is e.Binding:
                check(0 < node.client_id < 2**31 and node.owner_epoch > 0)
            for field in fields(node):
                visit(getattr(node, field.name))

    visit(value)


def configuration_source_sha256(records: tuple[ConfigurationRecord, ...]) -> str:
    """Bounded exact source/metadata hash, not an acquisition or authentication seal."""
    check(type(records) is tuple and len(records) <= 2)
    values = []
    for record in records:
        check(type(record) is ConfigurationRecord and set(vars(record)) == {"capture", "payload"})
        capture = record.capture
        check(type(capture) is Capture)
        check(type(record.payload) is bytes and len(record.payload) <= 16384)
        check(type(capture.source) is bytes and len(capture.source) <= 65536)
        for value in (capture.generation, capture.sequence, capture.received_ns):
            check(type(value) is int and 0 <= value < 2**63)
        check(type(capture.name) is str and capture.name == CALLBACK)
        check(
            capture.problem is None or type(capture.problem) is str and len(capture.problem) <= 128
        )
        for value in (capture.packet_id, capture.message_id):
            check(value is None or type(value) is int and 0 < value < 2**31)
        values.append(
            (
                capture.generation,
                capture.sequence,
                capture.received_ns,
                capture.name,
                capture.source.hex(),
                capture.problem,
                capture.packet_id,
                capture.message_id,
                record.payload.hex(),
            )
        )
    return _hash(("ibkr-offline-config-source-v1", tuple(values)))


def _message(cls: type, payload: bytes) -> object:
    """Use the supplied official generated parser, with fixed failure diagnostics."""
    try:
        return cls.FromString(payload)
    except Exception:
        raise ValueError("configuration_payload_invalid") from None


def assess_configuration_evidence(
    records: tuple[ConfigurationRecord, ...],
    claim: ConfigurationClaim,
    expected: ConfigurationExpectation,
    schema: ConfigurationSchema | None,
    *,
    evaluated_at: datetime,
) -> ConfigurationReport:
    """Assess frozen synthetic payload/callback correspondence at explicitly supplied time.

    Strict canonical payloads reject duplicate scalar encodings, unknown fields
    and noncanonical forms rather than accepting Protobuf last-value-wins/defaults.
    No M1 claim adapter or current-session H1 execution admission exists.
    """
    findings: list[Finding] = []
    setting = None

    def add(subject: str, outcome: O, code: C) -> None:
        item = Finding(subject, outcome, code)
        if item not in findings:
            findings.append(item)

    try:
        _shape(claim, ConfigurationClaim)
        _shape(expected, ConfigurationExpectation)
        _shape(evaluated_at, datetime)
        check(timedelta(0) < expected.max_age <= timedelta(minutes=5))
        check(0 < expected.generation < 2**31 and 0 <= expected.request_id < 2**31)
        check(expected.started_ns <= expected.completed_ns)
        source_hash = configuration_source_sha256(records)
        p = claim.provenance
        check(p.started_at <= claim.verified_at <= p.completed_at < p.expires_at)
        check(p.completed_at <= evaluated_at)
        check(len(p.source_sha256) == 64 and all(c in "0123456789abcdef" for c in p.source_sha256))
        if p.source_sha256 != source_hash:
            add("source", O.BLOCKED, C.BINDING)
        if p.sdk_version != "1052.1" or not 219 <= claim.server_version <= 226:
            add("schema", O.BLOCKED, C.SCOPE)
        if p.kind is not e.SourceKind.SYNTHETIC:
            add("source", O.INDETERMINATE, C.PROVENANCE)
        if expected.environment is not e.Environment.PAPER:
            add("session", O.BLOCKED, C.SCOPE)
        if p.binding != expected.binding or any(
            getattr(claim, field) != getattr(expected, field)
            for field in (
                "tws_instance",
                "tws_build",
                "endpoint",
                "server_version",
                "generation",
                "request_id",
                "configuration_version",
            )
        ):
            add("binding", O.BLOCKED, C.BINDING)
        if (
            expected.revoked
            or claim.restarted
            or claim.reconnected
            or claim.changed
            or claim.conflicting
        ):
            add("session", O.BLOCKED, C.REVOKED)
        if claim.maintain_and_resubmit is True:
            add("setting", O.BLOCKED, C.RESTRICTED)
        elif claim.maintain_and_resubmit is None:
            add("setting", O.INDETERMINATE, C.MISSING)
        if evaluated_at >= p.expires_at or evaluated_at - p.started_at >= expected.max_age:
            add("time", O.BLOCKED, C.STALE)
        if not records:
            add("source", O.INDETERMINATE, C.MISSING)
        if len(records) > 1:
            add("source", O.BLOCKED, C.EXPOSURE)  # Even identical duplicate responses deny.
        if schema is None:
            add("schema", O.INDETERMINATE, C.MISSING)
        elif schema.sdk_version != "1052.1" or schema.schema_version != 1:
            add("schema", O.BLOCKED, C.SCOPE)
        else:
            _schema(schema)
            last_sequence = last_packet = 0
            for record in records:
                c = record.capture
                if (
                    c.generation != expected.generation
                    or c.sequence <= last_sequence
                    or c.problem is not None
                    or c.packet_id is None
                    or c.packet_id <= last_packet
                    or c.message_id != MESSAGE_ID
                    or not expected.started_ns <= c.received_ns <= expected.completed_ns
                ):
                    add("source", O.BLOCKED, C.BINDING)
                last_sequence, last_packet = c.sequence, c.packet_id or 0
                args, kwargs = _arguments(c.source)
                if args and not kwargs and len(args) == 1:
                    frozen = args[0]
                elif not args and set(kwargs) == {"configResponseProto"}:
                    frozen = kwargs["configResponseProto"]
                else:
                    raise ValueError("invalid_callback_envelope")
                check(type(frozen) is ProtobufEvidence)
                check(frozen.type_name == schema.response_type.__module__ + ".ConfigResponse")
                if frozen.data != record.payload:
                    add("source", O.BLOCKED, C.BINDING)
                message = _message(schema.response_type, record.payload)
                known = schema.response_type()
                known.CopyFrom(message)
                known.DiscardUnknownFields()
                if known.SerializeToString(deterministic=True) != record.payload:
                    add("source", O.BLOCKED, C.INVALID)
                if not message.HasField("reqId"):
                    add("binding", O.INDETERMINATE, C.MISSING)
                elif type(message.reqId) is not int or message.reqId != expected.request_id:
                    add("binding", O.BLOCKED, C.BINDING)
                if (
                    not message.HasField("api")
                    or not message.api.HasField("settings")
                    or not message.api.settings.HasField(SETTING)
                ):
                    add("setting", O.INDETERMINATE, C.MISSING)
                    continue
                value = getattr(message.api.settings, SETTING)
                check(type(value) is bool)
                setting = value
                if value:
                    add("setting", O.BLOCKED, C.RESTRICTED)
                if claim.maintain_and_resubmit is None:
                    add("setting", O.INDETERMINATE, C.MISSING)
                elif value is not claim.maintain_and_resubmit:
                    add("setting", O.BLOCKED, C.BINDING)
    except (ValueError, TypeError, AttributeError, KeyError, OverflowError):
        add("assessment", O.INVALID, C.INVALID)
        setting = None
    return ConfigurationReport(tuple(findings), setting)
