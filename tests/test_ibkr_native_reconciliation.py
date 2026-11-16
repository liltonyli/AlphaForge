"""Fictional native observations and isolated journal files only."""

import json
import sqlite3
from dataclasses import FrozenInstanceError, replace
from datetime import timedelta
from decimal import Decimal as D
from decimal import localcontext
from pathlib import Path

import pytest
from test_ibkr_native_execution import POLICY, contract, execution, fee, fill, make, send
from test_ibkr_native_persistence import T, receipt, registration

from alphaforge.ibkr import execution_evidence as e
from alphaforge.ibkr import native_reconciliation as m
from alphaforge.ibkr.callback_bridge import NativeObservation
from alphaforge.ibkr.native_persistence import NativeEvidenceJournal, native_source_sha256
from alphaforge.paper.fake_models import Transmission
from alphaforge.paper.one_time_permit import _PermitRegistry
from alphaforge.paper.storage import StateStore, StorageError


@pytest.fixture
def binding(tmp_path):
    return registration(tmp_path)


def record(binding, bridge, *, coverage=True, changes=None):
    entry = receipt(bridge, binding, coverage=coverage)
    if changes:
        entry = changes(entry)
    with NativeEvidenceJournal.create(binding, POLICY) as journal:
        journal.record(entry, evaluated_at=T)
    return entry


def assess(binding, **kwargs):
    return m.reconcile_native_journal(binding, POLICY, evaluated_at=T, **kwargs)


def full_bridge():
    b = make()
    fill(b, shares=D(2), cumQty=D(2))
    fee(b)
    return b


def codes(report):
    return {f.code for f in report.findings}


def assert_no_authority(report):
    public = json.loads(report.to_json())
    for key in (
        "authenticated",
        "identity_admitted",
        "funding_admitted",
        "execution_authorized",
        "trading_authorized",
        "sell_authorized",
        "reservation_released",
        "history_coverage_verified",
        "fee_finality_verified",
        "inventory_verified",
        "settlement_verified",
    ):
        assert public[key] is False
    assert report.actual_remaining_quantity is None
    assert report.final_fee_total is None and report.all_fill_fee_upper_bound is None
    with pytest.raises(TypeError):
        bool(report)
    with pytest.raises(FrozenInstanceError):
        report.observed_quantity = D(900)
    registry = _PermitRegistry()
    assert registry.consume(report) is None


def test_full_observation_is_not_settlement_or_authority(binding):
    record(binding, full_bridge())
    before = Path(binding.path).read_bytes()
    report = assess(binding)
    assert report.observed_quantity == D(2)
    assert report.unobserved_order_quantity == 0
    assert report.observed_fee_total == D("0.12")
    for d in (
        m.Dimension.EVIDENCE,
        m.Dimension.IDENTITY,
        m.Dimension.FILLS,
        m.Dimension.CUMULATIVE,
        m.Dimension.COMMISSIONS,
    ):
        assert report.outcome_for(d) is m.Outcome.CONSISTENT_UNVERIFIED
    assert report.outcome is m.Outcome.INDETERMINATE
    assert report.reservation_claim == binding.reservation
    assert report.transmission_claim is Transmission.POTENTIALLY_SENT
    assert Path(binding.path).read_bytes() == before
    assert_no_authority(report)
    public = report.to_json()
    for secret in (binding.native_order.account, "fictional", "key-1", "0.12", binding.path):
        assert secret not in public


@pytest.mark.parametrize("reverse", [False, True])
def test_decimal_partial_fills_and_source_order(binding, reverse):
    b = make()
    rows = [("part-a.01", "0.1", "0.1"), ("part-b.01", "0.2", "0.3")]
    for key, shares, cumulative in reversed(rows) if reverse else rows:
        fill(b, execId=key, shares=D(shares), cumQty=D(cumulative))
        fee(b, key)
    entry = record(binding, b)
    with localcontext() as ctx:
        ctx.prec = 1
        r = assess(binding)
    assert r.observed_quantity == D("0.3")
    assert r.unobserved_order_quantity == D("1.7")
    assert r.outcome_for(m.Dimension.CUMULATIVE) is m.Outcome.CONSISTENT_UNVERIFIED
    assert r.native.observation.captures == entry.native.observation.captures
    assert m.Code.PARTIAL in codes(r)


def test_duplicate_requests_receipts_restart_and_fee(binding):
    b = full_bridge()
    fill(b, req_id=41, shares=D(2), cumQty=D(2))
    fee(b)
    entry = record(binding, b)
    with NativeEvidenceJournal.open(binding, POLICY) as j:
        assert j.record(entry, evaluated_at=T).receipts == 1
    r = assess(binding)
    assert r.observed_quantity == 2 and r.observed_fee_total == D("0.12")
    assert r.associated_fees == 1
    assert len(r.native.observation.snapshot.executions) == 1


@pytest.mark.parametrize("mode", ["before", "after_end", "missing", "zero", "orphan"])
def test_commission_arrival_and_absence(binding, mode):
    b = make()
    if mode == "before":
        fee(b)
    if mode != "orphan":
        fill(b, req_id=41)
    send(b, "execDetailsEnd", 41)
    if mode in ("after_end", "orphan", "zero"):
        fee(b, value=0.0 if mode == "zero" else 0.12)
    record(binding, b)
    r = assess(binding)
    assert r.observed_fee_total == (
        None if mode in ("missing", "orphan") else D(0) if mode == "zero" else D("0.12")
    )
    assert r.missing_fees == (1 if mode == "missing" else 0)
    assert r.orphan_fees == (1 if mode == "orphan" else 0)
    assert_no_authority(r)


def test_delayed_fees_do_not_release_claims(binding):
    b = make()
    fill(b)
    send(b, "execDetailsEnd", 41)
    record(binding, b, coverage=False)
    first = assess(binding)
    fee(b)
    with NativeEvidenceJournal.open(binding, POLICY) as j:
        j.record(receipt(b, binding, 2, coverage=False), evaluated_at=T)
    later = assess(binding)
    assert first.observed_fee_total is None and later.observed_fee_total == D("0.12")
    assert first.reservation_claim == later.reservation_claim == binding.reservation
    assert m.Code.STALE in codes(later)
    assert later.outcome_for(m.Dimension.HISTORY) is m.Outcome.INDETERMINATE


@pytest.mark.parametrize(
    "fault",
    [
        "execution",
        "fee",
        "correction",
        "fee_revision",
        "currency",
        "account",
        "client",
        "order",
        "perm",
        "contract",
        "side",
        "request",
        "generation",
        "price_revision",
        "negative",
        "excess",
    ],
)
def test_conflicts_quarantine_or_block(binding, fault):
    b = full_bridge()
    if fault == "execution":
        fill(b, shares=D(2), cumQty=D(2), price=99.5)
    elif fault == "fee":
        fee(b, value=0.9)
    elif fault == "fee_revision":
        fee(b, exec_id="fictional.fill.02")
    elif fault == "currency":
        fee(b, currency="EUR")
    elif fault == "contract":
        send(b, "execDetails", -1, contract(secType="OPT"), execution())
    elif fault == "request":
        fill(b, req_id=42)
    elif fault == "generation":
        b.receive(8, "execDetailsEnd", 41)
    else:
        changes = {
            "correction": {"execId": "fictional.fill.02"},
            "account": {"acctNumber": "DU7654321"},
            "client": {"clientId": 6},
            "order": {"orderId": 13},
            "perm": {"permId": 998878},
            "side": {"side": "SLD"},
            "price_revision": {"pendingPriceRevision": True},
            "negative": {"shares": D(-1)},
            "excess": {"execId": "extra.01", "shares": D(2), "cumQty": D(2)},
        }[fault]
        fill(b, **changes)
    record(binding, b)
    r = assess(binding)
    assert r.outcome is m.Outcome.BLOCKED
    assert r.reservation_claim == binding.reservation
    assert_no_authority(r)


@pytest.mark.parametrize("cumulative,code", [("1", m.Code.OVERLAP), ("2", m.Code.GAP)])
def test_cumulative_overlap_or_missing_history(binding, cumulative, code):
    b = make()
    fill(b, execId="a.01", shares=D("0.5"), cumQty=D(1))
    fill(b, execId="b.01", shares=D("0.5"), cumQty=D(cumulative))
    record(binding, b)
    assert code in codes(assess(binding))


def test_status_completion_cannot_fabricate_execution(binding):
    b = make()
    send(b, "orderStatus", 12, "Filled", D(2), D(0), 99.125, 998877, 0, 99.125, 5, "", 0.0)
    send(b, "execDetailsEnd", 41)
    record(binding, b)
    r = assess(binding)
    assert r.observed_quantity is None and r.observed_fee_total is None
    assert r.outcome_for(m.Dimension.FILLS) is m.Outcome.INDETERMINATE
    assert m.Code.STATUS in codes(r)


@pytest.mark.parametrize(
    "fault",
    ["session", "hash", "source", "registration", "key", "truncate", "lost", "stale", "checkpoint"],
)
def test_source_identity_and_recovery_fail_closed(binding, fault):
    def change(entry):
        if fault == "session":
            return replace(
                entry,
                provenance=replace(
                    entry.provenance, binding=replace(binding.owner, session="wrong-session")
                ),
            )
        if fault == "hash":
            return replace(entry, provenance=replace(entry.provenance, source_sha256="0" * 64))
        if fault == "source":
            raw = entry.native.observation
            native = NativeObservation(replace(raw, captures=raw.captures[:-1]))
            return replace(
                entry,
                native=native,
                provenance=replace(entry.provenance, source_sha256=native_source_sha256(native)),
            )
        return entry

    record(binding, full_bridge(), changes=change)
    expected = binding
    if fault == "registration":
        expected = replace(binding, owner=replace(binding.owner, session="wrong-session"))
    elif fault == "key":
        expected = replace(binding, prepared=replace(binding.prepared, idempotency_key="wrong-key"))
    elif fault == "truncate":
        Path(binding.path).write_bytes(b"truncated")
    elif fault == "lost":
        Path(binding.path).unlink()
    elif fault == "checkpoint":
        with sqlite3.connect(binding.path) as db:
            db.execute("UPDATE checkpoint SET payload = '{}' WHERE id=1")
    now = T + timedelta(seconds=30) if fault == "stale" else T
    r = m.reconcile_native_journal(expected, POLICY, evaluated_at=now)
    assert r.outcome is not m.Outcome.CONSISTENT_UNVERIFIED
    if fault == "stale":
        assert m.Code.STALE in codes(r)
    else:
        assert r.outcome in (m.Outcome.BLOCKED, m.Outcome.INVALID)
    assert_no_authority(r)


@pytest.mark.parametrize("committed", [False, True])
def test_interrupted_append_then_projection(binding, monkeypatch, committed):
    with NativeEvidenceJournal.create(binding, POLICY) as j:
        original = StateStore.append

        def interrupt(store, *args):
            if committed:
                original(store, *args)
            raise StorageError()

        with monkeypatch.context() as patch:
            patch.setattr(StateStore, "append", interrupt)
            with pytest.raises(StorageError):
                j.record(receipt(full_bridge(), binding), evaluated_at=T)
    r = assess(binding)
    assert r.observed_quantity == (D(2) if committed else None)
    assert r.reservation_claim == binding.reservation


def test_no_finding_is_not_success():
    r = m.ReconciliationReport(1, ())
    assert all(r.outcome_for(d) is m.Outcome.INDETERMINATE for d in m.Dimension)
    invalid = replace(
        r, findings=(m.Finding(m.Dimension.SELL, m.Outcome.CONSISTENT_UNVERIFIED, m.Code.CHECKED),)
    )
    assert invalid.outcome is m.Outcome.INVALID


@pytest.mark.parametrize(
    "mode",
    [
        "missing",
        "owned",
        "other",
        "external",
        "insufficient",
        "wrong",
        "stale",
        "unknown_ownership",
    ],
)
def test_sell_never_inherits_buy_authorization(binding, mode):
    entry = record(binding, full_bridge())
    contract = e.NativeContract(756733, "SPY", "STK", "USD", "SMART", "ARCA", "")
    p = entry.provenance
    position = e.PositionOwnership(p, contract, True, True, True, D(2), D(2), False)
    local = e.LocalReservations(p, True, True, False, D(0), D(0), contract, D(0), False)
    if mode == "other":
        local = replace(local, shares=D(1), other_share_reservations_present=True)
        position = replace(position, unreserved_shares=D(1))
    elif mode == "insufficient":
        position = replace(position, quantity=D(0), unreserved_shares=D(0))
    elif mode == "wrong":
        position = replace(position, contract=replace(contract, con_id=999))
    elif mode == "stale":
        position = replace(position, provenance=replace(p, expires_at=T))
    elif mode == "unknown_ownership":
        position = replace(position, ownership_supported=None)
    claims = None if mode == "missing" else m.SellClaims(D(2), position, local, mode == "external")
    r = assess(binding, sell=claims)
    expected = {
        "other": m.Code.OTHER,
        "external": m.Code.EXTERNAL,
        "insufficient": m.Code.INSUFFICIENT,
        "wrong": m.Code.IDENTITY,
        "stale": m.Code.STALE,
    }.get(mode, m.Code.OWNERSHIP)
    assert expected in codes(r)
    assert m.Code.APPROVAL in codes(r) and m.Code.CONTRACT in codes(r)
    assert_no_authority(r)


@pytest.mark.parametrize("encoding", ["classic", "protobuf"])
@pytest.mark.parametrize("scenario", ["zero", "missing", "delayed"])
def test_pinned_sdk_fake_socket_reconciliation(binding, request, encoding, scenario):
    from types import SimpleNamespace

    from test_ibkr_native_execution import IDENTITY, raw_fields

    from alphaforge.ibkr.callback_bridge import CallbackBridge
    from alphaforge.ibkr.wire import _WireBoundary

    try:
        sdk = request.getfixturevalue("pinned_readiness_sdk")
        fake_socket = request.getfixturevalue("readiness_fake_socket")
    except pytest.FixtureLookupError:
        pytest.skip("Use the existing verify_ibkr_supervised_lifecycle.py SDK fixture runner")
    b = CallbackBridge(POLICY, client_id=5, clock=lambda: 100)
    b._enable_bootstrap(sdk.wrapper, snapshot=True)
    wrapper = b.wrapper(sdk.wrapper)
    decoder = _WireBoundary._decoder_factory(SimpleNamespace(sdk=sdk), wrapper, 226)
    wrapper.connectAck()
    wrapper.managedAccounts(IDENTITY.account)

    def feed(code, payload):
        peer = fake_socket(fragment=7)
        frame = fake_socket.framed(code.to_bytes(4, "big") + payload)
        peer.push(frame)
        acquired = bytearray()
        while len(acquired) < len(frame):
            acquired.extend(peer.recv(len(frame) - len(acquired)))
        assert bytes(acquired) == frame
        assert peer.frames == [] and peer.endpoint is None and not peer.received
        b._begin_packet(code)
        valid = False
        try:
            if code > 200:
                decoder.processProtoBuf(bytes(acquired[8:]), code - 200)
            else:
                decoder.interpret(sdk.comm.read_fields(bytes(acquired[8:])), code)
            valid = True
        finally:
            b._end_packet(validated=valid)

    if encoding == "classic":
        payload = b"\0".join(raw_fields("execDetails", (41, contract(), execution()))) + b"\0"
        feed(11, payload)
        feed(55, b"1\x0041\0")
    else:
        from ibapi.protobuf.ExecutionDetails_pb2 import ExecutionDetails
        from ibapi.protobuf.ExecutionDetailsEnd_pb2 import ExecutionDetailsEnd

        message = ExecutionDetails(reqId=41)
        for key, value in {
            "conId": 756733,
            "symbol": "SPY",
            "secType": "STK",
            "currency": "USD",
            "exchange": "SMART",
        }.items():
            setattr(message.contract, key, value)
        values = vars(execution()).copy()
        values.pop("optExerciseOrLapseType")
        values["isLiquidation"] = bool(values.pop("liquidation"))
        values["isPriceRevisionPending"] = values.pop("pendingPriceRevision")
        for key, value in values.items():
            setattr(message.execution, key, str(value) if type(value) is D else value)
        feed(211, message.SerializeToString(deterministic=True))
        feed(255, ExecutionDetailsEnd(reqId=41).SerializeToString(deterministic=True))
    with NativeEvidenceJournal.create(binding, POLICY, wrapper_type=sdk.wrapper) as j:
        j.record(receipt(b, binding), evaluated_at=T)
    r = m.reconcile_native_journal(binding, POLICY, evaluated_at=T, wrapper_type=sdk.wrapper)
    assert r.observed_quantity == 1 and r.observed_fee_total is None
    if scenario != "missing":
        value = 0.0 if scenario == "zero" else 0.12
        if encoding == "classic":
            tokens = ["1", "fictional.fill.01", str(value), "USD", "0", "0", "0"]
            payload = b"\0".join(t.encode() for t in tokens) + b"\0"
            feed(59, payload)
            feed(59, payload)
        else:
            from ibapi.protobuf.CommissionAndFeesReport_pb2 import CommissionAndFeesReport

            message = CommissionAndFeesReport(
                execId="fictional.fill.01", commissionAndFees=value, currency="USD"
            )
            feed(259, message.SerializeToString(deterministic=True))
            feed(259, message.SerializeToString(deterministic=True))
        with NativeEvidenceJournal.open(binding, POLICY, wrapper_type=sdk.wrapper) as j:
            j.record(receipt(b, binding, 2), evaluated_at=T)
        r = m.reconcile_native_journal(binding, POLICY, evaluated_at=T, wrapper_type=sdk.wrapper)
        assert r.observed_fee_total == D(str(value)) and r.associated_fees == 1
    assert r.native.observation.captures == b.native_observation().observation.captures
    assert_no_authority(r)


@pytest.mark.parametrize("window", ["before", "uncommitted", "committed"])
def test_process_crash_projection(binding, window):
    import os
    import subprocess
    import sys

    with NativeEvidenceJournal.create(binding, POLICY):
        pass
    code = """
import os, sys
from pathlib import Path
from test_ibkr_native_persistence import registration, receipt, POLICY, T
from test_ibkr_native_reconciliation import full_bridge
from alphaforge.ibkr.native_persistence import NativeEvidenceJournal
b = registration(Path(sys.argv[1]))
j = NativeEvidenceJournal.open(b, POLICY)
window = sys.argv[2]
if window == 'before':
    j._store.append = lambda *args: os._exit(91)
else:
    connection = j._store._connection
    class Connection:
        def __getattr__(self, name):
            return getattr(connection, name)
        def execute(self, statement, *args):
            result = connection.execute(statement, *args)
            if window == 'uncommitted' and statement.startswith('UPDATE checkpoint'):
                os._exit(91)
            return result
        def commit(self):
            connection.commit()
            if window == 'committed':
                os._exit(91)
    j._store._connection = Connection()
j.record(receipt(full_bridge(), b), evaluated_at=T)
raise AssertionError('crash window not reached')
"""
    root = Path(__file__).resolve().parents[1]
    result = subprocess.run(
        [sys.executable, "-B", "-c", code, str(Path(binding.path).parent), window],
        cwd=root,
        capture_output=True,
        text=True,
        timeout=20,
        env={"PYTHONPATH": os.pathsep.join((str(root / "src"), str(root / "tests")))},
    )
    assert result.returncode == 91, result.stderr
    r = assess(binding)
    assert r.observed_quantity == (D(2) if window == "committed" else None)
    assert r.reservation_claim == binding.reservation
    assert_no_authority(r)


@pytest.mark.parametrize("field", ["cash", "fees"])
def test_attempted_reservation_release_cannot_change_registration(binding, field):
    record(binding, full_bridge())
    before = Path(binding.path).read_bytes()
    changed = replace(binding, reservation=replace(binding.reservation, **{field: D(0)}))
    assert assess(changed).outcome is m.Outcome.INVALID
    assert Path(binding.path).read_bytes() == before
    assert assess(binding).reservation_claim == binding.reservation


def test_sell_original_claim_is_retained(binding):
    from alphaforge.backtesting.models import Side
    from alphaforge.paper.fake_models import Reservation

    intent = binding.prepared.intent
    binding = replace(
        binding,
        prepared=replace(
            binding.prepared,
            intent=replace(intent, request=replace(intent.request, side=Side.SELL)),
        ),
        reservation=Reservation(D(0), 2, D(1)),
    )
    b = make()
    fill(b, side="SLD", shares=D(2), cumQty=D(2))
    fee(b)
    record(binding, b)
    r = assess(binding)
    assert r.observed_quantity == 2 and r.reservation_claim.shares == 2
    assert_no_authority(r)


def test_unknown_transmission_never_upgraded_and_not_sent_conflicts(binding):
    binding = replace(binding, transmission_claim=Transmission.NOT_SENT)
    record(binding, full_bridge())
    r = assess(binding)
    assert r.outcome is m.Outcome.BLOCKED
    assert r.transmission_claim is Transmission.NOT_SENT
    assert r.observed_quantity is None


@pytest.mark.parametrize("mode", ["overlap", "excess", "corrected_fee"])
def test_conflicts_never_expose_usable_totals(binding, mode):
    b = full_bridge()
    if mode == "corrected_fee":
        fee(b, exec_id="fictional.fill.02")
    else:
        fill(b, execId="other.01", shares=D(2) if mode == "excess" else D("0.5"), cumQty=D(2))
    record(binding, b)
    r = assess(binding)
    assert r.outcome is m.Outcome.BLOCKED
    assert r.observed_quantity is None and r.unobserved_order_quantity is None
    assert r.observed_fee_total is None
    assert r.native is not None
