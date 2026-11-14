"""Fictional claims; actual SDK tests opt in through verify_ibkr_config_evidence.py.

Ordinary pytest never discovers/imports vendor sources. The opt-in tool stages
all pinned source hashes and supplies the real decoder/type fixtures, without
network access. These skips are explicit compatibility preconditions, not PASS.
"""

import builtins
import inspect
import json
import socket
import sqlite3
import time
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace

import pytest

from alphaforge.ibkr import config_evidence as a
from alphaforge.ibkr import execution_evidence as e
from alphaforge.ibkr.callback_bridge import CallbackBridge, _encode
from alphaforge.ibkr.observations import Policy
from alphaforge.ibkr.supervised_exposure import ConfigurationClaim
from alphaforge.paper.financial_admission import AdmissionOutcome as O

# DU1234567 is an explicitly fictional account-shaped fixture, never a lookup.
NOW = datetime(2026, 1, 2, 15, 0, tzinfo=UTC)


@pytest.fixture
def metadata():
    binding = e.Binding("DU1234567", "session", 5, "owner", 1, "lease", "database", 4, "p1")
    expected = a.ConfigurationExpectation(
        1,
        binding,
        e.Environment.PAPER,
        "tws-instance",
        "fictional-build",
        "127.0.0.1:7497",
        226,
        7,
        41,
        "config-v1",
        100,
        200,
        timedelta(seconds=30),
        False,
    )
    provenance = e.Provenance(
        1,
        "fictional-evidence",
        e.SourceKind.SYNTHETIC,
        binding,
        "synthetic-decoder",
        a.configuration_source_sha256(()),
        "1052.1",
        NOW - timedelta(seconds=1),
        NOW,
        NOW + timedelta(seconds=20),
    )
    claim = ConfigurationClaim(
        provenance,
        expected.tws_instance,
        expected.tws_build,
        expected.endpoint,
        226,
        41,
        NOW,
        7,
        "config-v1",
        False,
        False,
        False,
        False,
        False,
    )
    return SimpleNamespace(expected=expected, claim=claim, records=(), schema=None)


def assess(c, now=NOW):
    return a.assess_configuration_evidence(
        c.records, c.claim, c.expected, c.schema, evaluated_at=now
    )


def rehash(c):
    c.claim = replace(
        c.claim,
        provenance=replace(
            c.claim.provenance, source_sha256=a.configuration_source_sha256(c.records)
        ),
    )


def isolated(report):
    assert not report.funding_admitted
    assert not report.execution_authorized
    assert not report.trading_authorized
    assert not report.authenticated
    assert not report.h1_admitted
    with pytest.raises(TypeError):
        bool(report)
    public = json.loads(report.to_json())
    for name in (
        "funding_admitted",
        "execution_authorized",
        "trading_authorized",
        "authenticated",
        "h1_admitted",
    ):
        assert public[name] is False
    assert "DU1234567" not in report.to_json()


def test_missing_sources_and_schema_never_accept(metadata):
    report = assess(metadata)
    assert report.outcome is O.INDETERMINATE
    isolated(report)


@pytest.mark.parametrize(
    "field,value",
    [
        ("server_version", 218),
        ("server_version", 227),
        ("tws_instance", "different"),
        ("request_id", 42),
        ("generation", 8),
        ("maintain_and_resubmit", True),
        ("restarted", True),
        ("reconnected", True),
        ("changed", True),
        ("conflicting", True),
    ],
)
def test_known_blockers_survive_missing_schema(metadata, field, value):
    metadata.claim = replace(metadata.claim, **{field: value})
    report = assess(metadata)
    assert report.outcome is O.BLOCKED
    isolated(report)


@pytest.mark.parametrize("bad", ["false", 0, 1, [], object()])
def test_boolean_claim_never_coerces(metadata, bad):
    metadata.claim = replace(metadata.claim, maintain_and_resubmit=bad)
    report = assess(metadata)
    assert report.outcome is O.INVALID
    isolated(report)


@pytest.mark.parametrize(
    "field,value", [("schema_version", 2), ("max_age", timedelta(0)), ("completed_ns", 99)]
)
def test_malformed_expectations(metadata, field, value):
    metadata.expected = replace(metadata.expected, **{field: value})
    assert assess(metadata).outcome is O.INVALID


def test_no_production_outbound_or_callback_allowlist_extension():
    from alphaforge.ibkr.bootstrap import PAIRS
    from alphaforge.ibkr.callback_bridge import FIELDS
    from alphaforge.ibkr.sdk_boundary import MESSAGE_IDS, SIGNATURES

    for name in ("reqConfigProtoBuf", "updateConfigProtoBuf"):
        assert name not in MESSAGE_IDS
        assert name not in SIGNATURES
    assert a.CALLBACK not in FIELDS
    assert a.CALLBACK not in PAIRS


@pytest.fixture
def sdk(request):
    try:
        return request.getfixturevalue("pinned_config_sdk")
    except pytest.FixtureLookupError:
        pytest.skip(
            "opt-in verified SDK 1052.1 fixture required; run verify_ibkr_config_evidence.py"
        )


@pytest.fixture
def native(metadata, sdk):
    metadata.schema = a.configuration_schema(sdk.wrapper, sdk_version="1052.1")
    metadata.sdk = sdk
    return metadata


def message(c, value=False, *, req_id=41):
    msg = c.schema.response_type(reqId=req_id)
    if value is not None:
        setattr(msg.api.settings, a.SETTING, value)
    return msg


def ingest(c, msg=None, *, payload=None):
    """Actual pinned decoder -> unchanged Bridge -> immutable source capture."""
    msg = message(c) if msg is None else msg
    payload = msg.SerializeToString(deterministic=True) if payload is None else payload
    bridge = CallbackBridge(Policy("DU1234567", 7, 41, (5,)), client_id=5, clock=lambda: 100)
    wrapper = bridge.wrapper(c.sdk.wrapper)
    bridge._begin_packet(a.MESSAGE_ID)
    c.sdk.decoder(wrapper, 226).processProtoBuf(payload, 110)
    bridge._end_packet(validated=True)
    observation = bridge.observation()
    assert observation.status == "INCOMPLETE"  # No production callback admission was added.
    assert len(observation.captures) == 1
    c.records = (a.ConfigurationRecord(observation.captures[0], payload),)
    rehash(c)
    return c


@pytest.mark.parametrize(
    "value,outcome", [(False, O.CONSISTENT_UNVERIFIED), (True, O.BLOCKED), (None, O.INDETERMINATE)]
)
def test_real_optional_setting_presence(native, value, outcome):
    msg = message(native, value)
    assert msg.api.settings.HasField(a.SETTING) is (value is not None)
    assert type(getattr(msg.api.settings, a.SETTING)) is bool
    native.claim = replace(native.claim, maintain_and_resubmit=value)
    ingest(native, msg)
    report = assess(native)
    assert report.outcome is outcome
    isolated(report)
    assert assess(native) == report


@pytest.mark.parametrize("clear", ["reqId", "api", "settings", "setting"])
def test_required_nested_fields(native, clear):
    msg = message(native)
    if clear == "settings":
        msg.api.ClearField("settings")
    elif clear == "setting":
        msg.api.settings.ClearField(a.SETTING)
    else:
        msg.ClearField(clear)
    ingest(native, msg)
    assert assess(native).outcome is O.INDETERMINATE


@pytest.mark.parametrize("request_id", [0, 42, -1])
def test_conflicting_or_wrong_request(native, request_id):
    ingest(native, message(native, req_id=request_id))
    assert assess(native).outcome is O.BLOCKED


@pytest.mark.parametrize(
    "field,value",
    [("account", "other"), ("session", "other"), ("client_id", 6), ("owner_epoch", 2)],
)
def test_wrong_account_session_binding(native, field, value):
    ingest(native)
    native.claim = replace(
        native.claim,
        provenance=replace(
            native.claim.provenance,
            binding=replace(native.claim.provenance.binding, **{field: value}),
        ),
    )
    assert assess(native).outcome is O.BLOCKED


@pytest.mark.parametrize(
    "field,value",
    [
        ("generation", 8),
        ("message_id", 311),
        ("packet_id", None),
        ("received_ns", 201),
        ("problem", "stale_generation"),
    ],
)
def test_wrong_callback_correlation(native, field, value):
    ingest(native)
    record = native.records[0]
    native.records = (replace(record, capture=replace(record.capture, **{field: value})),)
    rehash(native)
    assert assess(native).outcome is O.BLOCKED


@pytest.mark.parametrize("field", ["restarted", "reconnected", "changed", "conflicting"])
def test_lifecycle_invalidation(native, field):
    ingest(native)
    native.claim = replace(native.claim, **{field: True})
    assert assess(native).outcome is O.BLOCKED


@pytest.mark.parametrize("kind", ["source_age", "expiry", "revoked", "future"])
def test_stale_revoked_and_future_metadata(native, kind):
    ingest(native)
    p = native.claim.provenance
    if kind == "source_age":
        native.claim = replace(
            native.claim, provenance=replace(p, started_at=NOW - timedelta(seconds=30))
        )
    elif kind == "expiry":
        pass  # Evaluate at the valid evidence's exclusive expiry below.
    elif kind == "revoked":
        native.expected = replace(native.expected, revoked=True)
    else:
        native.claim = replace(native.claim, verified_at=NOW + timedelta(seconds=1))
    report = assess(native, NOW + timedelta(seconds=20) if kind == "expiry" else NOW)
    assert report.outcome is (O.INVALID if kind == "future" else O.BLOCKED)


@pytest.mark.parametrize("version", [218, 219, 226, 227])
def test_supported_server_versions(native, version):
    ingest(native)
    native.claim = replace(native.claim, server_version=version)
    native.expected = replace(native.expected, server_version=version)
    assert assess(native).outcome is (
        O.CONSISTENT_UNVERIFIED if 219 <= version <= 226 else O.BLOCKED
    )


@pytest.mark.parametrize("version", ["1051.1", "1052.01", "unknown"])
def test_unsupported_sdk_version(native, version):
    ingest(native)
    native.claim = replace(
        native.claim, provenance=replace(native.claim.provenance, sdk_version=version)
    )
    native.schema = replace(native.schema, sdk_version=version)
    assert assess(native).outcome is O.BLOCKED


def test_exact_schema_and_sdk_type(native):
    descriptor = native.schema.response_type.DESCRIPTOR
    assert descriptor.fields_by_name["reqId"].number == 1
    settings = descriptor.fields_by_name["api"].message_type.fields_by_name["settings"].message_type
    assert settings.fields_by_name[a.SETTING].number == 31
    assert settings.fields_by_name[a.SETTING].has_presence
    assert tuple(inspect.signature(native.sdk.wrapper.configResponseProtoBuf).parameters) == (
        "self",
        "configResponseProto",
    )
    with pytest.raises(ValueError):
        a.configuration_schema(native.sdk.wrapper, sdk_version="unsupported")
    ingest(native)
    native.schema = replace(native.schema, schema_version=2)
    assert assess(native).outcome is O.BLOCKED


@pytest.mark.parametrize("contradictory", [False, True])
def test_duplicate_and_contradictory_responses(native, contradictory):
    ingest(native)
    first = native.records[0]
    other = message(native, contradictory)
    ingest(native, other)
    second = native.records[0]
    second = replace(second, capture=replace(second.capture, sequence=2, packet_id=2))
    native.records = (first, second)
    rehash(native)
    report = assess(native)
    assert report.outcome is O.BLOCKED
    isolated(report)


@pytest.mark.parametrize(
    "payload",
    [
        b"\xff",
        b"\x22\x80",
        b"\x08\x29\x08\x29",
        b"\x08\x29\x22\x05\x12\x03\xf8\x01\x02",
        b"\x08\x29\x22\x06\x12\x04\xf8\x01\x01\x00",
    ],
)
def test_malformed_or_noncanonical_payload(native, payload):
    # Malformed SDK parsing may not call the wrapper. Supply a retained original
    # valid capture with the bad raw payload; validation must still fail closed.
    ingest(native)
    native.records = (replace(native.records[0], payload=payload),)
    rehash(native)
    report = assess(native)
    assert report.outcome in (O.INVALID, O.BLOCKED)
    isolated(report)


def test_unknown_field_and_duplicate_bool_cannot_hide_enabled_value(native):
    for payload in (
        # reqId=41; api.settings has field31=true followed by field31=false.
        b"\x08\x29\x22\x08\x12\x06\xf8\x01\x01\xf8\x01\x00",
        message(native).SerializeToString() + b"\xf8\x07\x01",
    ):
        ingest(native, payload=payload)
        assert assess(native).outcome is O.BLOCKED


def test_wrong_boolean_or_dto_callback_types(native):
    msg = message(native)
    with pytest.raises(TypeError):
        setattr(msg.api.settings, a.SETTING, "false")
    ingest(native)
    record = native.records[0]
    wrong = _encode(
        ((SimpleNamespace(reqId=41, maintainAndResubmitOrdersOnReconnect=False),), {}), 65536
    )
    native.records = (replace(record, capture=replace(record.capture, source=wrong)),)
    rehash(native)
    assert assess(native).outcome is O.INVALID


def test_source_hash_is_checked_and_non_synthetic_label_never_authenticates(native):
    ingest(native)
    native.claim = replace(
        native.claim, provenance=replace(native.claim.provenance, source_sha256="f" * 64)
    )
    assert assess(native).outcome is O.BLOCKED
    rehash(native)
    native.claim = replace(
        native.claim, provenance=replace(native.claim.provenance, kind=e.SourceKind.BROKER_OBSERVED)
    )
    report = assess(native)
    assert report.outcome is O.INDETERMINATE
    isolated(report)


def test_fake_socket_ingress_uses_real_sdk_decoder_without_sends(native, request):
    from alphaforge.ibkr.wire import _WireBoundary
    from alphaforge.ibkr.wire_transport import Packet

    FakeSocket = request.getfixturevalue("config_fake_socket")
    payload = message(native).SerializeToString(deterministic=True)
    frame = native.sdk.comm.make_msg_proto(310, payload)
    peer = FakeSocket(226, fragment=3)
    peer.push(frame)
    received = bytearray()
    while len(received) < len(frame):
        received.extend(peer.recv(len(frame) - len(received)))
    size, body, remainder = native.sdk.comm.read_msg(bytes(received))
    assert size == len(body) and remainder == b""
    code, decoded_payload = _WireBoundary._message(
        SimpleNamespace(negotiated_version=226), Packet(body, 1, 1)
    )
    assert code == 310
    ingest(native, payload=decoded_payload)
    assert assess(native).outcome is O.CONSISTENT_UNVERIFIED
    assert peer.received == b"" and peer.frames == [] and peer.endpoint is None
    peer.close()


def test_no_network_sdk_send_clock_io_or_authority(native, monkeypatch):
    ingest(native)

    def denied(*args, **kwargs):
        pytest.fail("offline configuration assessment attempted I/O, clock or SDK request")

    for obj, name in (
        (socket, "socket"),
        (socket, "create_connection"),
        (sqlite3, "connect"),
        (builtins, "open"),
        (time, "time"),
        (time, "monotonic"),
        (native.sdk.client, "reqConfigProtoBuf"),
        (native.sdk.client, "updateConfigProtoBuf"),
        (native.sdk.client, "placeOrder"),
        (native.sdk.client, "cancelOrder"),
        (native.sdk.client, "sendMsgProtoBuf"),
        (native.sdk.client, "connect"),
    ):
        monkeypatch.setattr(obj, name, denied)
    report = assess(native)
    assert report.outcome is O.CONSISTENT_UNVERIFIED
    isolated(report)


def test_wrong_schema_fingerprint_and_type_cannot_pass(native):
    ingest(native)
    original = native.schema.response_type.DESCRIPTOR
    fake_descriptor = SimpleNamespace(
        full_name=original.full_name,
        fields_by_name=original.fields_by_name,
        file=SimpleNamespace(name="ConfigResponse.proto", serialized_pb=b"fictional-wrong-schema"),
    )
    fake_type = type(
        "ConfigResponse", (), {"__module__": "ConfigResponse_pb2", "DESCRIPTOR": fake_descriptor}
    )
    native.schema = replace(native.schema, response_type=fake_type)
    assert assess(native).outcome is O.INVALID
    native.schema = replace(native.schema, response_type=dict)
    assert assess(native).outcome is O.INVALID


@pytest.mark.parametrize("which", ["payload", "capture", "count"])
def test_source_bounds_cannot_be_truncated_into_success(native, which):
    ingest(native)
    record = native.records[0]
    if which == "payload":
        native.records = (replace(record, payload=b"x" * 16385),)
    elif which == "capture":
        native.records = (replace(record, capture=replace(record.capture, source=b"x" * 65537)),)
    else:
        native.records = (record,) * 3
    report = assess(native)
    assert report.outcome is O.INVALID
    isolated(report)


def test_decoded_boolean_cannot_disagree_with_claim(native):
    ingest(native, message(native, False))
    native.claim = replace(native.claim, maintain_and_resubmit=True)
    assert assess(native).outcome is O.BLOCKED


def test_report_cannot_convert_into_m1_claim_or_existing_permission(native):
    from alphaforge.paper.financial_admission import validate_contract
    from alphaforge.paper.one_time_permit import OneTimePermit

    ingest(native)
    report = assess(native)
    assert not isinstance(report, OneTimePermit)
    with pytest.raises(ValueError):
        validate_contract(report, ConfigurationClaim)
    for name in ("funding_admitted", "execution_authorized", "trading_authorized", "h1_admitted"):
        with pytest.raises(AttributeError):
            object.__setattr__(report, name, True)
