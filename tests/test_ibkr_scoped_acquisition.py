"""Explicitly synthetic offline admission and packet atomicity fixtures."""

import socket
from dataclasses import replace
from types import SimpleNamespace

import pytest
from test_ibkr_handshake import preflight
from test_ibkr_runtime import CONFIG, Clock

from alphaforge.ibkr.handshake import _APPROVAL_SEAL, _HandshakeApproval
from alphaforge.ibkr.observations import ObservationError
from alphaforge.ibkr.scoped_acquisition import PaperScopedReadOnlyAdapter, _requests
from alphaforge.ibkr.sdk_boundary import SDKFrame
from alphaforge.ibkr.wire import PaperReadOnlyWireAdapter
from alphaforge.ibkr.wire_transport import Packet, WireTrace, WriteReceipt, _controlled_activation


def test_scoped_default_entry_points_are_inert(monkeypatch):
    def denied(*args, **kwargs):
        pytest.fail("Offline default attempted a real socket or DNS")

    for name in ("socket", "create_connection", "getaddrinfo"):
        monkeypatch.setattr(socket, name, denied)
    adapter = PaperScopedReadOnlyAdapter(CONFIG, clock=Clock())
    report = adapter.poll()
    assert report.evidence_kind == "disabled" and report.status == "INCOMPLETE"
    for action in (adapter.connect, adapter.start_offline, adapter.__enter__):
        with pytest.raises(ObservationError):
            action()
    with pytest.raises(ObservationError, match="operator_approval_required"):
        adapter._start_with_activation(_controlled_activation(CONFIG, denied))
    for approval in (None, True, {"approved": True}):
        with pytest.raises(ObservationError, match="operator_approval_required"):
            adapter._start_with_approval(approval, reserved_lease=None)
    assert adapter.poll() == report
    assert not (report.paper_verified or report.readonly_verified or report.execution_authorized)


def test_wire_callback_intents_wait_for_complete_packet_validation(monkeypatch):
    adapter = PaperReadOnlyWireAdapter(CONFIG, clock=Clock())
    calls = []
    monkeypatch.setattr(
        adapter, "_call", lambda operation, args=(): calls.append((operation, args))
    )
    adapter._collector.start()
    adapter._cursor = 1  # Synthetic startApi already dispatched, with retained provenance.
    adapter._port = SimpleNamespace(
        frames=(SDKFrame("startApi", 71, "classic", b"Synthetic startApi"),),
        violated=False,
        connection=SimpleNamespace(writes={"startApi": WriteReceipt(0, 1)}),
        connecting=False,
        closing=False,
        problems=set(),
        negotiated_version=200,
        trace=WireTrace(Clock(), max_records=10, max_bytes=1024),
    )
    adapter._packet_inflight = Packet(b"Synthetic SDK packet", 2, 2)
    for name, args in (
        ("connectAck", ()),
        ("nextValidId", (300,)),
        ("managedAccounts", (CONFIG.account,)),
    ):
        adapter.receive(adapter.generation, name, *args)
        adapter.poll()  # Reentrant polling must also respect packet ownership.
        assert calls == []
    assert adapter._collector.poll().stage == "summary"
    assert adapter._collector.poll().requests[-1].operation == "reqAccountSummary"
    adapter._packet_inflight = None
    adapter._drain()
    assert calls == [("reqAccountSummary", _requests(CONFIG)["reqAccountSummary"])]


def test_scope_includes_exact_summary_request_and_native_cancellations():
    cfg = replace(CONFIG, required_summary=(("NetLiquidation", "USD"), ("TotalCashValue", "USD")))
    assert _requests(cfg) == {
        "startApi": (),
        "reqAccountSummary": (cfg.summary_req_id, "All", "NetLiquidation,TotalCashValue"),
        "cancelAccountSummary": (cfg.summary_req_id,),
        "reqPositions": (),
        "cancelPositions": (),
        "reqAllOpenOrders": (),
    }


@pytest.mark.parametrize("change", ["generation", "scope", "epoch", "real_transport"])
def test_scoped_handoff_requires_exact_generation_scope_and_reserved_lease(change):
    adapter = PaperScopedReadOnlyAdapter(CONFIG, clock=Clock())
    approval = _HandshakeApproval(
        _APPROVAL_SEAL,
        config=CONFIG,
        generation=adapter.generation,
        preflight=preflight(CONFIG),
        operator_approved=True,
        activation=_controlled_activation(CONFIG, lambda: None, generation=adapter.generation),
        issued_ns=100,
        expires_ns=100 + CONFIG.limits.timeout_ns,
        lease_epoch="synthetic",
        purpose="snapshot",
    )
    if change == "generation":
        approval._generation += 1
    elif change == "scope":
        adapter._config = replace(CONFIG, summary_req_id=42)
    elif change == "real_transport":
        approval._activation._purpose = "handshake_only"
    with pytest.raises(ObservationError):
        adapter._start_with_approval(approval, reserved_lease=None)
    assert adapter._port is None
    assert approval._used
    with pytest.raises(ObservationError, match="reused"):
        adapter._start_with_approval(approval, reserved_lease=None)


def test_snapshot_activation_generation_is_not_transferable():
    activation = _controlled_activation(CONFIG, lambda: None, generation=9)
    with pytest.raises(ObservationError, match="scope_or_reuse"):
        activation.claim(CONFIG, generation=10)
    activation.claim(CONFIG, generation=9)
    with pytest.raises(ObservationError, match="scope_or_reuse"):
        activation.claim(CONFIG, generation=9)
