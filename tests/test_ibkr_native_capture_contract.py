"""Fictional M5-RA-01 capture/derived-state correspondence; no broker or authority."""

import json
from dataclasses import FrozenInstanceError, fields, replace
from decimal import Decimal as D
from types import SimpleNamespace

import pytest
from test_ibkr_native_execution import IDENTITY, POLICY, execution, fee, fill, make
from test_ibkr_native_persistence import T, receipt, registration
from test_ibkr_native_reconciliation import assert_no_authority, assess, full_bridge, record
from test_ibkr_native_report_contract import assert_invalid

from alphaforge.ibkr import native_reconciliation as m
from alphaforge.ibkr import observations as o
from alphaforge.ibkr.callback_bridge import DEFAULT_LIMITS, CallbackBridge, Limits
from alphaforge.ibkr.native_persistence import NativeEvidenceJournal
from alphaforge.ibkr.wire import _WireBoundary


@pytest.fixture
def normal(tmp_path):
    binding = registration(tmp_path)
    record(binding, full_bridge())
    return assess(binding)


def altered_source(report, mode):
    source = report.native.observation
    other = make()
    fill(other)
    fee(other)
    different = other.native_observation().observation
    if mode in ("captures", "events", "snapshot"):
        return replace(source, **{mode: getattr(different, mode)})
    if mode == "events_and_snapshot":
        return replace(source, events=different.events, snapshot=different.snapshot)
    if mode in ("missing_execution", "missing_commission"):
        excluded = "execDetails" if mode == "missing_execution" else "commissionAndFeesReport"
        captures = tuple(c for c in source.captures if c.name != excluded)
        return replace(source, captures=captures)
    if mode in ("duplicate", "conflict"):
        bridge = full_bridge()
        fee(bridge, value=0.12 if mode == "duplicate" else 0.99)
        return replace(source, captures=bridge.native_observation().observation.captures)
    if mode in ("bytes", "generation", "capture_problem", "packet", "sequence"):
        index = next(i for i, c in enumerate(source.captures) if c.name == "execDetails")
        capture = source.captures[index]
        changes = {
            "bytes": {"source": b"damaged synthetic capture"},
            "generation": {"generation": POLICY.generation + 1},
            "capture_problem": {"problem": "event_bound_evidence_loss"},
            "packet": {"packet_id": 999},
            "sequence": {"sequence": 999},
        }[mode]
        captures = list(source.captures)
        captures[index] = replace(capture, **changes)
        return replace(source, captures=tuple(captures))
    if mode == "client":
        return replace(source, connection_client_id=6)
    if mode == "policy":
        identity = replace(IDENTITY, account="DU7654321")
        return replace(
            source, policy=replace(POLICY, account=identity.account, native_orders=(identity,))
        )
    if mode == "source_generation":
        return replace(source, policy=replace(POLICY, generation=POLICY.generation + 1))
    if mode == "loss":
        return replace(source, problems=("event_bound_evidence_loss",))
    if mode == "deadline":
        return replace(source, deadline_ns=source.deadline_ns + 1)
    if mode == "boolean_snapshot":
        return replace(source, snapshot=replace(source.snapshot, connected=1))
    if mode == "decimal_representation":
        events = tuple(
            replace(event, callback=replace(event.callback, shares=D("2.00")))
            if type(event.callback) is o.NativeExecution
            else event
            for event in source.events
        )
        return replace(source, events=events, snapshot=o.replay(POLICY, events, complete=False))
    raise AssertionError(mode)


@pytest.mark.parametrize("method", ["constructor", "replace", "object_mutation"])
@pytest.mark.parametrize(
    "mode",
    [
        "captures",
        "events",
        "snapshot",
        "events_and_snapshot",
        "missing_execution",
        "missing_commission",
        "duplicate",
        "conflict",
        "bytes",
        "generation",
        "capture_problem",
        "packet",
        "sequence",
        "client",
        "policy",
        "source_generation",
        "loss",
        "deadline",
        "boolean_snapshot",
        "decimal_representation",
    ],
)
def test_unsupported_cached_state_fails_every_public_read(normal, mode, method):
    source = altered_source(normal, mode)
    changed_native = replace(normal.native, observation=source)
    if method == "constructor":
        values = {f.name: getattr(normal, f.name) for f in fields(normal)}
        changed = m.ReconciliationReport(**(values | {"native": changed_native}))
    elif method == "replace":
        changed = replace(normal, native=changed_native)
    else:
        changed = replace(normal)
        object.__setattr__(changed.native, "observation", source)
    assert_invalid(changed)
    assert changed.native.observation is source  # Validation never repairs/replaces evidence.
    assert changed.native.observation.captures == source.captures


@pytest.mark.parametrize(
    "mode", ["full", "partial", "missing", "zero", "orphan", "duplicate", "conflict", "nan"]
)
def test_legitimate_reopen_and_diagnostics_are_preserved(tmp_path, mode):
    binding = registration(tmp_path)
    bridge = make()
    fill(
        bridge,
        shares=D(1) if mode == "partial" else D(2),
        cumQty=D(1) if mode == "partial" else D(2),
    )
    if mode != "missing":
        fee(bridge, value=0.0 if mode == "zero" else float("nan") if mode == "nan" else 0.12)
    if mode in ("duplicate", "conflict", "orphan"):
        fee(
            bridge,
            value=0.99 if mode == "conflict" else 0.12,
            exec_id="orphan.01" if mode == "orphan" else "fictional.fill.01",
        )
    record(binding, bridge)
    first, reopened = assess(binding), assess(binding)
    assert first.to_json() == reopened.to_json()
    assert json.loads(reopened.to_json())["report_valid"] is True
    assert first.native.observation.captures == reopened.native.observation.captures
    assert first.native.observation.problems == reopened.native.observation.problems
    if mode in ("conflict", "nan"):
        assert reopened.outcome is m.Outcome.BLOCKED
        assert reopened.observed_quantity is None and reopened.observed_fee_total is None
        assert reopened.native.status == "QUARANTINED"
    assert_no_authority(reopened)
    assert_invalid(
        replace(
            reopened,
            native=replace(reopened.native, observation=altered_source(reopened, "captures")),
        )
    )


def test_custom_limits_remain_attached_to_report(tmp_path):
    limits = Limits(timeout_ns=2_000_000_000, record_bytes=4096, total_bytes=16384)
    binding = registration(tmp_path)
    bridge = make(limits=limits)
    fill(bridge, shares=D(2), cumQty=D(2))
    fee(bridge)
    with NativeEvidenceJournal.create(binding, POLICY, limits=limits) as journal:
        journal.record(receipt(bridge, binding), evaluated_at=T)
    report = assess(binding, limits=limits)
    assert report.replay_limits is limits
    assert json.loads(report.to_json())["report_valid"] is True
    assert report.outcome_for(m.Dimension.FILLS) is m.Outcome.CONSISTENT_UNVERIFIED
    for wrong in (DEFAULT_LIMITS, replace(limits, record_bytes=256), None):
        assert_invalid(replace(report, replay_limits=wrong))
    assert assess(binding).outcome is m.Outcome.INVALID  # Registered journal context mismatch.


def test_immutable_report_and_nested_mutation_are_rechecked(normal):
    with pytest.raises(FrozenInstanceError):
        normal.native = None
    object.__setattr__(normal.native.observation.snapshot, "connected", 1)
    assert_invalid(normal)


@pytest.mark.parametrize(
    "mode", ["valid", "missing_context", "wrong_context", "corrupt", "swapped_events"]
)
def test_pinned_protobuf_replay_context(tmp_path, request, mode):
    try:
        sdk = request.getfixturevalue("pinned_readiness_sdk")
    except pytest.FixtureLookupError:
        pytest.skip("Use the existing pinned SDK fixture runner")
    from ibapi.protobuf.CommissionAndFeesReport_pb2 import CommissionAndFeesReport
    from ibapi.protobuf.ExecutionDetails_pb2 import ExecutionDetails

    binding = registration(tmp_path)
    bridge = CallbackBridge(POLICY, client_id=5, clock=lambda: 100)
    bridge._enable_bootstrap(sdk.wrapper, snapshot=True)
    wrapper = bridge.wrapper(sdk.wrapper)
    decoder = _WireBoundary._decoder_factory(SimpleNamespace(sdk=sdk), wrapper, 226)
    wrapper.connectAck()
    wrapper.managedAccounts(IDENTITY.account)
    message = ExecutionDetails(reqId=-1)
    for key, value in {
        "conId": IDENTITY.conId,
        "symbol": "SPY",
        "secType": "STK",
        "currency": "USD",
        "exchange": "SMART",
    }.items():
        setattr(message.contract, key, value)
    values = vars(execution(shares=D(2), cumQty=D(2))).copy()
    values.pop("optExerciseOrLapseType")
    values["isLiquidation"] = bool(values.pop("liquidation"))
    values["isPriceRevisionPending"] = values.pop("pendingPriceRevision")
    for key, value in values.items():
        setattr(message.execution, key, str(value) if type(value) is D else value)
    commission = CommissionAndFeesReport(
        execId="fictional.fill.01", commissionAndFees=0.12, currency="USD"
    )
    for code, payload in ((211, message), (259, commission)):
        bridge._begin_packet(code)
        decoder.processProtoBuf(payload.SerializeToString(deterministic=True), code - 200)
        bridge._end_packet(validated=True)
    with NativeEvidenceJournal.create(binding, POLICY, wrapper_type=sdk.wrapper) as journal:
        journal.record(receipt(bridge, binding), evaluated_at=T)
    report = assess(binding, wrapper_type=sdk.wrapper)
    assert report.replay_wrapper_type is sdk.wrapper
    assert report.outcome_for(m.Dimension.FILLS) is m.Outcome.CONSISTENT_UNVERIFIED
    assert report.outcome_for(m.Dimension.COMMISSIONS) is m.Outcome.CONSISTENT_UNVERIFIED
    assert json.loads(report.to_json())["report_valid"] is True
    if mode == "valid":
        assert_no_authority(report)
    elif mode in ("missing_context", "wrong_context"):
        assert_invalid(
            replace(report, replay_wrapper_type=None if mode == "missing_context" else object)
        )
    else:
        source = report.native.observation
        if mode == "corrupt":
            captures = tuple(
                replace(c, source=b"corrupt") if c.name == "executionDetailsProtoBuf" else c
                for c in source.captures
            )
            source = replace(source, captures=captures)
        else:
            different = make()
            fill(different)
            fee(different)
            events = different.native_observation().observation.events
            assert events != source.events
            source = replace(source, events=events)
        assert_invalid(replace(report, native=replace(report.native, observation=source)))
