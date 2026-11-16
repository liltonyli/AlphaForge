"""Fictional evidence only; native cases opt in through the pinned SDK verifier."""

import builtins
import hashlib
import json
import socket
import time
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace

import pytest

from alphaforge.ibkr import config_evidence as ce
from alphaforge.ibkr import execution_evidence as e
from alphaforge.ibkr import paper_readiness as a
from alphaforge.ibkr.callback_bridge import CallbackBridge
from alphaforge.ibkr.observations import Policy
from alphaforge.ibkr.paper_readiness import Dimension as D
from alphaforge.ibkr.paper_readiness import Outcome as O
from alphaforge.ibkr.supervised_exposure import ConfigurationClaim

NOW = datetime(2026, 1, 2, 15, tzinfo=UTC)
SECOND = 1_000_000_000
FLAGS = (
    "funding_admitted",
    "execution_authorized",
    "trading_authorized",
    "authenticated",
    "h1_admitted",
)


def stamp(runtime, label, classification):
    p = e.Provenance(
        1,
        label,
        e.SourceKind.SYNTHETIC,
        runtime.binding,
        "fictional-private/" + label,
        "0" * 64,
        "1052.1",
        NOW,
        NOW + timedelta(seconds=1),
        NOW + timedelta(seconds=20),
    )
    return a.EvidenceStamp(p, runtime, classification, SECOND, 2 * SECOND, 21 * SECOND)


def seal(record):
    raw = a.observation_source(record)
    p = replace(record.stamp.provenance, source_sha256=hashlib.sha256(raw).hexdigest())
    body = record.observation
    if type(body) is a.SDKObservation:
        body = replace(body, identity=replace(body.identity, provenance=p))
    record = replace(record, stamp=replace(record.stamp, provenance=p), observation=body)
    assert a.observation_source(record) == raw
    return record, a.PrivateSource(p.evidence_id, p.source_reference, raw)


@pytest.fixture
def case():
    binding = e.Binding(
        "DU1234567",
        "fictional-session",
        5,
        "fictional-owner",
        1,
        "fictional-lease",
        "fictional-database",
        4,
        "fictional-policy",
    )
    runtime = a.RuntimeBinding(
        1,
        binding,
        1234,
        501,
        "/fictional/TWS",
        NOW - timedelta(hours=1),
        "fictional-instance",
        "fictional-build",
        "127.0.0.1:7497",
        7,
        "fictional-connection",
        "fictional-config",
        "1052.1",
        a.SOURCE_HASH,
        a.SETUP_HASH,
        226,
    )
    policy = a.ReadinessPolicy(
        1,
        a.SEMANTICS,
        runtime,
        e.Environment.PAPER,
        NOW,
        NOW + timedelta(seconds=20),
        SECOND,
        21 * SECOND,
        timedelta(seconds=30),
    )
    context = a.AssessmentContext(
        1, NOW + timedelta(seconds=2), 3 * SECOND, NOW, SECOND, (), False, False
    )
    op = a.ObservationRecord(
        stamp(runtime, "operator", a.TrustClass.OPERATOR),
        a.OperatorObservation(e.Environment.PAPER, True, True),
    )
    local = a.ObservationRecord(
        stamp(runtime, "local", a.TrustClass.LOCAL),
        a.LocalObservation(1234, "127.0.0.1:7497", True),
    )
    s = stamp(runtime, "sdk", a.TrustClass.SDK)
    sdk = a.ObservationRecord(
        s,
        a.SDKObservation(
            e.AccountIdentity(s.provenance, (binding.account,), binding.account), True, 1
        ),
    )
    records, sources = zip(*(seal(r) for r in (op, local, sdk)), strict=True)
    return SimpleNamespace(
        policy=policy,
        context=context,
        bundle=a.EvidenceBundle(1, records, sources, None),
        schema=None,
    )


def assess(c):
    result = a.assess_readiness(c.bundle, c.policy, c.context, configuration_schema=c.schema)
    isolated(result)
    return result


def isolated(result):
    for name in FLAGS:
        assert getattr(result, name) is False
        assert json.loads(result.to_json())[name] is False
    with pytest.raises(TypeError):
        bool(result)
    for secret in ("DU1234567", "fictional-", "/fictional/TWS", "127.0.0.1", a.SOURCE_HASH):
        assert secret not in result.to_json()
        assert secret not in repr(result)


def change(c, index, record, *, reseal=True):
    records, sources = list(c.bundle.observations), list(c.bundle.sources)
    if reseal:
        records[index], sources[index] = seal(record)
    else:
        records[index] = record
    c.bundle = replace(c.bundle, observations=tuple(records), sources=tuple(sources))


def test_missing_configuration_is_unknown_not_success(case):
    result = assess(case)
    assert result.outcome_for(D.CONFIGURATION) is O.UNKNOWN
    assert result.outcome_for(D.PAPER) is O.UNKNOWN
    assert result.outcome_for(D.RUNTIME) is O.UNKNOWN
    assert result == assess(case)


@pytest.mark.parametrize("field", ["observations", "sources"])
def test_missing_required_evidence(case, field):
    case.bundle = replace(case.bundle, **{field: ()})
    result = assess(case)
    assert result.outcome_for(D.SOURCE) in (O.UNKNOWN, O.BLOCKED)
    assert result.outcome_for(D.RUNTIME) in (O.UNKNOWN, O.BLOCKED)


@pytest.mark.parametrize(
    "field,value",
    [
        ("account", "DU9999999"),
        ("client_id", 6),
        ("session", "other-session"),
        ("owner", "other-owner"),
        ("owner_epoch", 2),
        ("lease_epoch", "other-lease"),
        ("database_revision", 5),
        ("policy_version", "other-policy"),
    ],
)
def test_exact_identity_bindings_reject_resealed_conflicts(case, field, value):
    record = case.bundle.observations[1]
    binding = replace(record.stamp.runtime.binding, **{field: value})
    runtime = replace(record.stamp.runtime, binding=binding)
    change(case, 1, replace(record, stamp=replace(record.stamp, runtime=runtime)))
    assert assess(case).outcome_for(D.SESSION) is O.BLOCKED


@pytest.mark.parametrize(
    "field,value",
    [
        ("tws_pid", 1235),
        ("tws_uid", 502),
        ("tws_executable", "/fictional/other"),
        ("tws_started_at", NOW - timedelta(minutes=1)),
        ("tws_instance", "replacement"),
        ("tws_build", "different-build"),
        ("endpoint", "127.0.0.1:7496"),
        ("generation", 8),
        ("connection_epoch", "reconnected"),
        ("configuration_version", "changed"),
        ("server_version", 225),
    ],
)
def test_process_endpoint_and_generation_bindings(case, field, value):
    record = case.bundle.observations[1]
    runtime = replace(record.stamp.runtime, **{field: value})
    change(case, 1, replace(record, stamp=replace(record.stamp, runtime=runtime)))
    assert assess(case).outcome_for(D.SESSION) is O.BLOCKED


@pytest.mark.parametrize(
    "field,value",
    [
        ("endpoint", "127.0.0.1:7496"),
        ("sdk_version", "1051.1"),
        ("sdk_source_sha256", "f" * 64),
        ("sdk_setup_sha256", "f" * 64),
        ("server_version", 218),
        ("server_version", 227),
    ],
)
def test_unsupported_runtime_profile(case, field, value):
    case.policy = replace(case.policy, runtime=replace(case.policy.runtime, **{field: value}))
    assert assess(case).outcome_for(D.ENVIRONMENT) is O.BLOCKED


@pytest.mark.parametrize("environment", [e.Environment.LIVE, e.Environment.UNKNOWN])
def test_live_and_unknown_environment_claims(case, environment):
    record = case.bundle.observations[0]
    change(
        case, 0, replace(record, observation=replace(record.observation, environment=environment))
    )
    result = assess(case)
    assert result.outcome_for(D.ENVIRONMENT) is (
        O.BLOCKED if environment is e.Environment.LIVE else O.UNKNOWN
    )
    assert result.outcome_for(D.PAPER) is not O.CONSISTENT_UNVERIFIED


@pytest.mark.parametrize("field", ["readonly_api", "automatic_binding_disabled"])
@pytest.mark.parametrize("value", [None, False])
def test_missing_or_unsafe_readonly_setting(case, field, value):
    record = case.bundle.observations[0]
    change(case, 0, replace(record, observation=replace(record.observation, **{field: value})))
    assert assess(case).outcome_for(D.CONFIGURATION) is (O.UNKNOWN if value is None else O.BLOCKED)


@pytest.mark.parametrize("reason", list(a.Invalidation))
def test_invalidation_never_rearms_on_restored_clocks(case, reason):
    case.context = replace(case.context, invalidations=(reason,))
    assert assess(case).outcome_for(D.RUNTIME) is O.BLOCKED
    case.context = replace(
        case.context, evaluated_at=NOW + timedelta(seconds=3), evaluated_ns=4 * SECOND
    )
    assert assess(case).outcome_for(D.RUNTIME) is O.BLOCKED


@pytest.mark.parametrize(
    "field,value",
    [
        ("evaluated_at", NOW - timedelta(microseconds=1)),
        ("evaluated_ns", SECOND - 1),
        ("evaluated_at", NOW + timedelta(seconds=20)),
        ("evaluated_ns", 21 * SECOND),
        ("previous_at", NOW + timedelta(seconds=3)),
        ("previous_ns", 4 * SECOND),
        ("evaluated_ns", 3 * SECOND + 250_000_001),
    ],
)
def test_expiry_and_each_clock_sample(case, field, value):
    case.context = replace(case.context, **{field: value})
    assert assess(case).outcome_for(D.FRESHNESS) is O.BLOCKED


def test_exact_clock_tolerance_and_missing_watermark(case):
    case.context = replace(case.context, evaluated_ns=3 * SECOND + 250_000_000)
    assert not any(f.code is a.Code.CLOCK for f in assess(case).findings)
    case.context = replace(case.context, previous_ns=None)
    assert assess(case).outcome_for(D.FRESHNESS) is O.UNKNOWN


@pytest.mark.parametrize("value", [True, None])
def test_prior_attempt_and_external_activity_remain_blockers(case, value):
    case.context = replace(
        case.context, unresolved_prior_attempt=value, unknown_external_activity=value
    )
    assert assess(case).outcome_for(D.RUNTIME) is (O.BLOCKED if value else O.UNKNOWN)


@pytest.mark.parametrize(
    "classification", [a.TrustClass.BROKER, a.TrustClass.SDK, "A_OPERATOR_ATTESTED"]
)
def test_source_class_cannot_be_promoted(case, classification):
    record = case.bundle.observations[0]
    change(
        case,
        0,
        replace(record, stamp=replace(record.stamp, trust_class=classification)),
        reseal=type(classification) is a.TrustClass,
    )
    assert assess(case).outcome_for(D.SOURCE) in (O.BLOCKED, O.INVALID)


def test_real_source_labels_are_not_authenticated(case):
    for index, kind in enumerate(
        (e.SourceKind.OPERATOR_ATTESTED, e.SourceKind.LOCAL_PERSISTED, e.SourceKind.BROKER_OBSERVED)
    ):
        record = case.bundle.observations[index]
        change(
            case,
            index,
            replace(
                record,
                stamp=replace(record.stamp, provenance=replace(record.stamp.provenance, kind=kind)),
            ),
        )
    result = assess(case)
    assert result.outcome_for(D.SOURCE) is O.UNKNOWN
    assert result.outcome_for(D.PAPER) is O.UNKNOWN


@pytest.mark.parametrize("kind", [e.SourceKind.UNSUPPORTED, e.SourceKind.BROKER_OBSERVED])
def test_wrong_source_kind(case, kind):
    record = case.bundle.observations[0]
    change(
        case,
        0,
        replace(
            record,
            stamp=replace(record.stamp, provenance=replace(record.stamp.provenance, kind=kind)),
        ),
    )
    assert assess(case).outcome_for(D.SOURCE) is O.BLOCKED


@pytest.mark.parametrize("content", [None, b"corrupt", b"", b"x" * 16385])
def test_private_source_loss_and_corruption(case, content):
    sources = list(case.bundle.sources)
    sources[0] = replace(sources[0], content=content)
    case.bundle = replace(case.bundle, sources=tuple(sources))
    assert assess(case).outcome_for(D.SOURCE) in (O.UNKNOWN, O.BLOCKED, O.INVALID)


def test_private_evidence_reopened_bytes_detect_corruption(case, tmp_path):
    from alphaforge.ibkr.activation_io import PrivateEvidence

    root = tmp_path / "private"
    root.mkdir(mode=0o700)
    store = PrivateEvidence(root, "a" * 32)
    source = case.bundle.sources[0]
    store.write("raw.json", {"snapshot_hex": source.content.hex()})
    store.close()
    path = root / ("a" * 32) / "raw.json"
    reopened = bytes.fromhex(json.loads(path.read_bytes())["snapshot_hex"])
    assert reopened == source.content
    path.write_text('{"snapshot_hex":"00"}')
    corrupted = bytes.fromhex(json.loads(path.read_bytes())["snapshot_hex"])
    case.bundle = replace(
        case.bundle, sources=(replace(source, content=corrupted), *case.bundle.sources[1:])
    )
    assert assess(case).outcome_for(D.SOURCE) is O.BLOCKED


@pytest.mark.parametrize("which", ["observations", "sources"])
def test_duplicate_sources_even_identical_deny(case, which):
    values = getattr(case.bundle, which)
    case.bundle = replace(case.bundle, **{which: (*values, values[0])})
    assert assess(case).outcome_for(D.SOURCE) is O.BLOCKED


@pytest.mark.parametrize(
    "field,value",
    [
        ("account", "U1234567"),
        ("managed_accounts", ("DU9999999",)),
        ("managed_accounts", ("DU1234567", "DU1234567")),
    ],
)
def test_sdk_identity_does_not_override_pin(case, field, value):
    record = case.bundle.observations[2]
    identity = replace(record.observation.identity, **{field: value})
    change(case, 2, replace(record, observation=replace(record.observation, identity=identity)))
    assert assess(case).outcome_for(D.SESSION) is O.BLOCKED


@pytest.mark.parametrize("count", [0, 2, 3])
def test_duplicate_sdk_callbacks(case, count):
    record = case.bundle.observations[2]
    change(
        case,
        2,
        replace(record, observation=replace(record.observation, managed_accounts_callbacks=count)),
    )
    assert assess(case).outcome_for(D.SESSION) is O.BLOCKED


@pytest.mark.parametrize(
    "change_kind", ["client_zero", "bool_pid", "naive_clock", "version", "extra", "oversize"]
)
def test_strict_bounded_contract(case, change_kind):
    if change_kind == "client_zero":
        runtime = replace(
            case.policy.runtime, binding=replace(case.policy.runtime.binding, client_id=0)
        )
        case.policy = replace(case.policy, runtime=runtime)
    elif change_kind == "bool_pid":
        case.policy = replace(case.policy, runtime=replace(case.policy.runtime, tws_pid=True))
    elif change_kind == "naive_clock":
        case.context = replace(case.context, evaluated_at=NOW.replace(tzinfo=None))
    elif change_kind == "version":
        case.bundle = replace(case.bundle, schema_version=True)
    elif change_kind == "extra":
        object.__setattr__(case.bundle, "execution_authorized", True)
    else:
        case.bundle = replace(case.bundle, observations=case.bundle.observations * 3)
    assert assess(case).outcome_for(D.RUNTIME) is O.INVALID


def test_report_is_neither_permit_nor_configuration_claim(case):
    from alphaforge.paper.financial_admission import validate_contract
    from alphaforge.paper.one_time_permit import OneTimePermit

    report = assess(case)
    assert not isinstance(report, OneTimePermit)
    with pytest.raises(ValueError):
        validate_contract(report, ConfigurationClaim)
    for name in FLAGS:
        with pytest.raises(AttributeError):
            object.__setattr__(report, name, True)


@pytest.fixture
def native(case, request):
    try:
        sdk = request.getfixturevalue("pinned_readiness_sdk")
        fake = request.getfixturevalue("readiness_fake_socket")
    except pytest.FixtureLookupError:
        pytest.skip("Run verify_ibkr_paper_readiness.py under OS denial with SDK 1052.1")
    case.sdk, case.fake = sdk, fake
    case.schema = ce.configuration_schema(sdk.wrapper, sdk_version="1052.1")
    return case


def configuration(c, value=False, *, kind=e.SourceKind.SYNTHETIC):
    """FakeSocket framing -> unchanged official decoder -> existing CallbackBridge."""
    msg = c.schema.response_type(reqId=41)
    if value is not None:
        setattr(msg.api.settings, ce.SETTING, value)
    payload = msg.SerializeToString(deterministic=True)
    frame = c.sdk.comm.make_msg_proto(310, payload)
    peer = c.fake(226, fragment=3)
    peer.push(frame)
    received = bytearray()
    while len(received) < len(frame):
        received.extend(peer.recv(len(frame) - len(received)))
    size, body, remainder = c.sdk.comm.read_msg(bytes(received))
    assert size == len(body) and remainder == b""
    assert int.from_bytes(body[:4], "big") == 310
    bridge = CallbackBridge(Policy("DU1234567", 7, 41, (5,)), client_id=5, clock=lambda: 2 * SECOND)
    wrapper = bridge.wrapper(c.sdk.wrapper)
    bridge._begin_packet(310)
    c.sdk.decoder(wrapper, 226).processProtoBuf(body[4:], 110)
    bridge._end_packet(validated=True)
    captures = bridge.observation().captures
    assert len(captures) == 1
    records = (ce.ConfigurationRecord(captures[0], payload),)
    assert peer.frames == [] and peer.endpoint is None and peer.received == b""
    peer.close()
    s = stamp(c.policy.runtime, "config", a.TrustClass.SDK)
    p = replace(s.provenance, kind=kind, source_sha256=ce.configuration_source_sha256(records))
    claim = ConfigurationClaim(
        p,
        "fictional-instance",
        "fictional-build",
        "127.0.0.1:7497",
        226,
        41,
        NOW + timedelta(seconds=1),
        7,
        "fictional-config",
        value,
        False,
        False,
        False,
        False,
    )
    config = a.ConfigurationInput(replace(s, provenance=p), claim, records, 41)
    c.bundle = replace(c.bundle, configuration=config)
    return c


def test_consistent_native_observations_never_establish_paper_or_readiness(native):
    configuration(native)
    result = assess(native)
    for dimension in (D.ENVIRONMENT, D.SESSION, D.CONFIGURATION, D.SOURCE, D.FRESHNESS):
        assert result.outcome_for(dimension) is O.CONSISTENT_UNVERIFIED
    assert result.outcome_for(D.PAPER) is O.UNKNOWN
    assert result.outcome_for(D.RUNTIME) is O.UNKNOWN


@pytest.mark.parametrize(
    "value,outcome", [(False, O.CONSISTENT_UNVERIFIED), (True, O.BLOCKED), (None, O.UNKNOWN)]
)
def test_h1_false_true_and_missing(native, value, outcome):
    configuration(native, value)
    result = assess(native)
    assert result.outcome_for(D.CONFIGURATION) is outcome
    assert result.outcome_for(D.RUNTIME) is not O.CONSISTENT_UNVERIFIED


def test_real_h1_source_false_retains_unverified_provenance(native):
    configuration(native, kind=e.SourceKind.BROKER_OBSERVED)
    result = assess(native)
    assert result.outcome_for(D.CONFIGURATION) is O.UNKNOWN
    assert result.outcome_for(D.SOURCE) is O.UNKNOWN


@pytest.mark.parametrize("field", ["restarted", "reconnected", "changed", "conflicting"])
def test_h1_lifecycle_flags_preserved(native, field):
    configuration(native)
    cfg = native.bundle.configuration
    native.bundle = replace(
        native.bundle, configuration=replace(cfg, claim=replace(cfg.claim, **{field: True}))
    )
    assert assess(native).outcome_for(D.CONFIGURATION) is O.BLOCKED


@pytest.mark.parametrize(
    "mutation",
    [
        "duplicate",
        "conflict",
        "payload",
        "capture",
        "generation",
        "request",
        "source_session",
        "expiry",
    ],
)
def test_h1_raw_source_integrity(native, mutation):
    configuration(native)
    cfg = native.bundle.configuration
    first = cfg.records[0]
    if mutation in ("duplicate", "conflict"):
        configuration(native, mutation == "conflict")
        second = native.bundle.configuration.records[0]
        records = (first, replace(second, capture=replace(second.capture, sequence=2, packet_id=2)))
        p = replace(cfg.claim.provenance, source_sha256=ce.configuration_source_sha256(records))
        cfg = replace(
            cfg,
            records=records,
            stamp=replace(cfg.stamp, provenance=p),
            claim=replace(cfg.claim, provenance=p),
        )
    elif mutation == "payload":
        cfg = replace(cfg, records=(replace(first, payload=b"corrupt"),))
    elif mutation == "capture":
        cfg = replace(
            cfg, records=(replace(first, capture=replace(first.capture, source=b"corrupt")),)
        )
    elif mutation == "generation":
        cfg = replace(cfg, records=(replace(first, capture=replace(first.capture, generation=8)),))
    elif mutation == "request":
        cfg = replace(cfg, request_id=42)
    elif mutation == "source_session":
        cfg = replace(
            cfg,
            stamp=replace(cfg.stamp, runtime=replace(cfg.stamp.runtime, connection_epoch="old")),
        )
    else:
        native.context = replace(
            native.context, evaluated_at=NOW + timedelta(seconds=20), evaluated_ns=21 * SECOND
        )
    native.bundle = replace(native.bundle, configuration=cfg)
    result = assess(native)
    assert result.outcome_for(D.RUNTIME) in (O.BLOCKED, O.INVALID)


def test_pure_assessment_has_no_io_clock_or_sdk_calls(native, monkeypatch):
    configuration(native)
    expected = assess(native)

    def denied(*args, **kwargs):
        pytest.fail("Readiness assessment attempted I/O or acquisition")

    for obj, name in (
        (builtins, "open"),
        (socket, "socket"),
        (socket, "create_connection"),
        (time, "time"),
        (time, "monotonic"),
        (time, "monotonic_ns"),
        (native.sdk.client, "connect"),
        (native.sdk.client, "reqConfigProtoBuf"),
        (native.sdk.client, "placeOrder"),
        (native.sdk.client, "updateConfigProtoBuf"),
    ):
        monkeypatch.setattr(obj, name, denied)
    assert assess(native) == expected


def test_public_report_rejects_injected_diagnostics(case):
    report = a.ReadinessReport((a.Finding(D.SOURCE, O.BLOCKED, "DU1234567"),))
    with pytest.raises(ValueError):
        report.to_json()


def test_empty_report_cannot_advertise_paper_identity_or_runtime():
    report = a.ReadinessReport(())
    assert report.outcome_for(D.PAPER) is O.UNKNOWN
    assert report.outcome_for(D.RUNTIME) is O.UNKNOWN
    isolated(report)


@pytest.mark.parametrize(
    "field,value",
    [
        ("listener_pid", 4321),
        ("listener_endpoint", "127.0.0.1:7496"),
        ("lease_held", False),
        ("lease_held", None),
    ],
)
def test_local_listener_and_cooperative_lease_observations(case, field, value):
    record = case.bundle.observations[1]
    change(case, 1, replace(record, observation=replace(record.observation, **{field: value})))
    result = assess(case)
    dimension = D.SESSION if field == "lease_held" else D.ENVIRONMENT
    assert result.outcome_for(dimension) is (O.UNKNOWN if value is None else O.BLOCKED)


@pytest.mark.parametrize("mutation", ["old", "future", "monotonic", "hash", "reference"])
def test_replayed_or_relabelled_observation_sources(case, mutation):
    record = case.bundle.observations[2]
    p = record.stamp.provenance
    if mutation == "old":
        p = replace(p, started_at=NOW - timedelta(seconds=1))
    elif mutation == "future":
        p = replace(p, completed_at=NOW + timedelta(seconds=3))
    elif mutation == "monotonic":
        record = replace(record, stamp=replace(record.stamp, completed_ns=4 * SECOND))
    elif mutation == "hash":
        p = replace(p, source_sha256="f" * 64)
    else:
        p = replace(p, source_reference="fictional-private/other")
    record = replace(record, stamp=replace(record.stamp, provenance=p))
    change(case, 2, record, reseal=mutation not in {"hash", "reference"})
    result = assess(case)
    assert result.outcome_for(D.RUNTIME) is O.BLOCKED


@pytest.mark.parametrize("value", [0, 1, "true", "false"])
def test_configuration_claim_flags_are_exact_booleans(case, value):
    record = case.bundle.observations[0]
    change(
        case,
        0,
        replace(record, observation=replace(record.observation, readonly_api=value)),
        reseal=False,
    )
    assert assess(case).outcome_for(D.CONFIGURATION) is O.INVALID


def test_current_report_cannot_refresh_expired_or_replaced_evidence(native):
    configuration(native)
    first = assess(native)
    assert first.outcome_for(D.RUNTIME) is O.UNKNOWN
    native.context = replace(
        native.context, evaluated_at=NOW + timedelta(seconds=20), evaluated_ns=21 * SECOND
    )
    assert assess(native).outcome_for(D.RUNTIME) is O.BLOCKED
    native.bundle = replace(native.bundle, configuration=first)
    assert assess(native).outcome_for(D.RUNTIME) is O.INVALID


def test_evidence_permutation_has_deterministic_public_diagnostics(case):
    before = assess(case).to_json()
    case.bundle = replace(
        case.bundle,
        observations=tuple(reversed(case.bundle.observations)),
        sources=tuple(reversed(case.bundle.sources)),
    )
    assert assess(case).to_json() == before


@pytest.mark.parametrize("clock", ["utc", "monotonic"])
def test_evidence_expiry_cannot_outlive_selected_policy(case, clock):
    record = case.bundle.observations[0]
    s = record.stamp
    if clock == "utc":
        s = replace(
            s,
            provenance=replace(
                s.provenance, expires_at=s.provenance.expires_at + timedelta(microseconds=1)
            ),
        )
    else:
        s = replace(s, expires_ns=s.expires_ns + 1)
    change(case, 0, replace(record, stamp=s))
    assert assess(case).outcome_for(D.FRESHNESS) is O.BLOCKED


def test_schema_missing_does_not_accept_h1_false(native):
    configuration(native)
    native.schema = None
    assert assess(native).outcome_for(D.CONFIGURATION) is O.UNKNOWN


CONSISTENCY_DIMENSIONS = (D.ENVIRONMENT, D.SESSION, D.CONFIGURATION, D.SOURCE, D.FRESHNESS)


def explicit_report_findings():
    """Fictional completed summaries, not authenticated assessment receipts."""
    return tuple(
        a.Finding(d, O.CONSISTENT_UNVERIFIED, a.Code.CHECKED)
        if d in CONSISTENCY_DIMENSIONS
        else a.Finding(d, O.UNKNOWN, a.Code.UNAUTHENTICATED)
        for d in D
    )


def test_prr01_original_empty_report_reproduction():
    report = a.ReadinessReport(())
    public = json.loads(report.to_json())
    assert public["findings"] == []  # Serialization does not invent evaluated findings.
    assert public["outcomes"] == {d.value: O.UNKNOWN.value for d in D}
    for d in D:
        assert report.outcome_for(d) is O.UNKNOWN
    isolated(report)


@pytest.mark.parametrize("missing", list(D))
def test_prr01_each_single_missing_dimension(missing):
    report = a.ReadinessReport(
        tuple(f for f in explicit_report_findings() if f.dimension is not missing)
    )
    public = json.loads(report.to_json())
    assert report.outcome_for(missing) is O.UNKNOWN
    assert public["outcomes"][missing.value] == O.UNKNOWN.value
    assert missing.value not in {f["dimension"] for f in public["findings"]}
    for d in CONSISTENCY_DIMENSIONS:
        if d is not missing:
            assert report.outcome_for(d) is O.CONSISTENT_UNVERIFIED
    assert report.outcome_for(D.RUNTIME) is O.UNKNOWN
    isolated(report)


@pytest.mark.parametrize("mask", range(1 << len(D)))
def test_prr01_every_partial_report_subset(mask):
    findings = tuple(f for i, f in enumerate(explicit_report_findings()) if mask & (1 << i))
    report = a.ReadinessReport(findings)
    public = json.loads(report.to_json())
    included = {f.dimension for f in findings}
    assert len(public["findings"]) == len(findings)
    for d in D:
        expected = (
            O.CONSISTENT_UNVERIFIED if d in included and d in CONSISTENCY_DIMENSIONS else O.UNKNOWN
        )
        assert report.outcome_for(d) is expected
        assert public["outcomes"][d.value] == expected.value
    isolated(report)


@pytest.mark.parametrize("dimension", list(D))
@pytest.mark.parametrize("outcome", list(O))
def test_prr01_duplicate_dimension_findings_fail_closed(dimension, outcome):
    finding = a.Finding(
        dimension, outcome, a.Code.CHECKED if outcome is O.CONSISTENT_UNVERIFIED else a.Code.MISSING
    )
    report = a.ReadinessReport((finding, finding))
    assert report.outcome_for(dimension) is O.INVALID
    assert report.outcome_for(D.RUNTIME) is O.INVALID
    public = json.loads(report.to_json())
    assert public["outcomes"][dimension.value] == O.INVALID.value
    isolated(report)


@pytest.mark.parametrize("dimension", list(D))
@pytest.mark.parametrize("other", [O.UNKNOWN, O.BLOCKED, O.INVALID])
@pytest.mark.parametrize("reverse", [False, True])
def test_prr01_conflicting_dimension_findings_fail_closed(dimension, other, reverse):
    findings = (
        a.Finding(dimension, O.CONSISTENT_UNVERIFIED, a.Code.CHECKED),
        a.Finding(dimension, other, a.Code.MISSING),
    )
    report = a.ReadinessReport(findings[::-1] if reverse else findings)
    assert report.outcome_for(dimension) is O.INVALID
    assert json.loads(report.to_json())["outcomes"][D.RUNTIME.value] == O.INVALID.value
    isolated(report)


@pytest.mark.parametrize("outcome", [O.UNKNOWN, O.BLOCKED, O.INVALID])
@pytest.mark.parametrize("dimension", CONSISTENCY_DIMENSIONS)
def test_prr01_conservative_results_propagate_to_runtime(dimension, outcome):
    findings = tuple(
        a.Finding(f.dimension, outcome, a.Code.MISSING) if f.dimension is dimension else f
        for f in explicit_report_findings()
    )
    report = a.ReadinessReport(findings)
    assert report.outcome_for(dimension) is outcome
    assert report.outcome_for(D.RUNTIME) is outcome
    public = json.loads(report.to_json())
    assert public["outcomes"][dimension.value] == outcome.value
    assert public["outcomes"][D.RUNTIME.value] == outcome.value
    isolated(report)


@pytest.mark.parametrize(
    "mutation",
    [
        "list",
        "extra",
        "missing",
        "dimension",
        "outcome",
        "code",
        "finding_extra",
        "oversize",
        "subclass",
    ],
)
def test_prr01_invalid_or_mutated_reports_reject_all_readers(mutation):
    report = a.ReadinessReport(explicit_report_findings())
    finding = report.findings[0]
    if mutation == "list":
        object.__setattr__(report, "findings", list(report.findings))
    elif mutation == "extra":
        object.__setattr__(report, "private_path", "/fictional/secret")
    elif mutation == "missing":
        object.__delattr__(report, "findings")
    elif mutation in {"dimension", "outcome", "code"}:
        object.__setattr__(finding, mutation, "DU1234567")
    elif mutation == "finding_extra":
        object.__setattr__(finding, "source", "DU1234567")
    elif mutation == "oversize":
        object.__setattr__(report, "findings", (finding,) * 513)
    else:

        class OtherReport(a.ReadinessReport):
            pass

        report = OtherReport(report.findings)
    for read in (report.to_json, *(lambda d=d: report.outcome_for(d) for d in D)):
        with pytest.raises(ValueError) as error:
            read()
        assert "DU1234567" not in str(error.value)
        assert "/fictional/secret" not in str(error.value)
    for name in FLAGS:
        assert getattr(report, name) is False


@pytest.mark.parametrize("dimension", list(D))
def test_prr01_success_requires_explicit_completion_code(dimension):
    report = a.ReadinessReport((a.Finding(dimension, O.CONSISTENT_UNVERIFIED, a.Code.MISSING),))
    assert report.outcome_for(dimension) is O.INVALID
    assert report.outcome_for(D.RUNTIME) is O.INVALID
    isolated(report)


@pytest.mark.parametrize("dimension", [D.PAPER, D.RUNTIME])
def test_prr01_positive_claim_cannot_establish_identity_or_runtime(dimension):
    report = a.ReadinessReport((a.Finding(dimension, O.CONSISTENT_UNVERIFIED, a.Code.CHECKED),))
    assert report.outcome_for(dimension) is O.INVALID
    isolated(report)


def test_prr01_native_assessment_records_actual_completed_checks(native):
    configuration(native)
    report = assess(native)
    assert len(report.findings) == len(D)
    assert {f.dimension for f in report.findings} == set(D)
    for f in report.findings:
        if f.dimension in CONSISTENCY_DIMENSIONS:
            assert f.outcome is O.CONSISTENT_UNVERIFIED
            assert f.code is a.Code.CHECKED
    # A failed H1 check must produce a real conservative summary, not completion.
    configuration(native, True)
    denied = assess(native)
    assert len({f.dimension for f in denied.findings}) == len(denied.findings)
    assert denied.outcome_for(D.CONFIGURATION) is O.BLOCKED
    assert denied.outcome_for(D.RUNTIME) is O.BLOCKED
    assert all(
        f.code is not a.Code.CHECKED for f in denied.findings if f.dimension is D.CONFIGURATION
    )


def test_prr01_interrupted_assessment_never_invents_completion(case):
    case.bundle = replace(case.bundle, schema_version=999)
    report = assess(case)
    assert all(report.outcome_for(d) is O.INVALID for d in D)
    assert all(f.code is not a.Code.CHECKED for f in report.findings)
