"""Fictional Slot/history only; run with pinned SDK and socket audit denial."""

import hashlib
import json
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from decimal import Decimal

import pytest
from test_ibkr_paper_buy_financial import sample

from alphaforge.ibkr.paper_buy import digest, recover_slot
from alphaforge.ibkr.paper_buy_presend import (
    HISTORY_PREMISES,
    HistoryReview,
    ResolutionApproval,
    assess_presend,
    claim_successor,
    close_presend,
    successor_content,
)
from alphaforge.ibkr.paper_buy_presend_evidence import verify_legacy_failure
from alphaforge.paper.storage import StateStore


@pytest.fixture
def sdk(request):
    try:
        return request.getfixturevalue("pinned_readiness_sdk")
    except pytest.FixtureLookupError:
        pytest.skip("use pinned SDK/socket-denying lifecycle verifier")


def read_slot(path):
    store = StateStore(path, create=False, timeout=0.1, execution=True)
    try:
        return store.read()
    finally:
        store.close()


@pytest.fixture(params=("classic", "protobuf"))
def failed_slot(sdk, request, tmp_path, monkeypatch):
    import alphaforge.ibkr.paper_buy_runtime as runtime
    import alphaforge.ibkr.runtime_lease as leases
    from alphaforge.ibkr.activation_io import OperatorTerminal
    from alphaforge.ibkr.paper_buy_diagnostics import BuyStopped

    proposal = sample()[0]
    proposal = replace(proposal, contract=replace(proposal.contract, con_id=756733))
    monkeypatch.setattr(leases, "LEASE_ROOT", tmp_path / "leases")
    root = tmp_path / "private"
    root.mkdir(mode=0o700)
    fake = request.getfixturevalue("readiness_fake_socket")

    def reply(peer, code):
        if code == 271:
            return peer.classic(9, 1, 300) + peer.classic(15, 1, proposal.account)
        if code == 201:
            # One complete final frame prefix, with no unread suffix at teardown.
            if request.param == "protobuf":
                from ibapi.protobuf.AccountSummary_pb2 import AccountSummary
                from ibapi.protobuf.AccountSummaryEnd_pb2 import AccountSummaryEnd

                return b"".join(
                    sdk.comm.make_msg_proto(
                        263,
                        AccountSummary(
                            reqId=9001,
                            account=proposal.account,
                            tag=tag,
                            value="1000",
                            currency="USD",
                        ).SerializeToString(),
                    )
                    for tag in ("AvailableFunds", "BuyingPower", "TotalCashValue")
                ) + sdk.comm.make_msg_proto(264, AccountSummaryEnd(reqId=9001).SerializeToString())
            return b"".join(
                peer.classic(63, 1, 9001, proposal.account, tag, "1000", "USD")
                for tag in ("AvailableFunds", "BuyingPower", "TotalCashValue")
            ) + peer.classic(64, 1, 9001)
        return b""

    peer = fake(version=226, account=proposal.account, reply=reply)
    original = runtime._BuyActivation.__init__
    monkeypatch.setattr(
        runtime._BuyActivation,
        "__init__",
        lambda self, check: original(self, check, test_factory=lambda: peer),
    )
    terminal = OperatorTerminal.__new__(OperatorTerminal)
    monkeypatch.setattr(
        OperatorTerminal,
        "read",
        lambda self, prompt, **kwargs: (
            "CONNECT PAPER " + proposal.account
            if "CONNECT PAPER" in prompt
            else "ACCEPT PAPER PREMISES"
        ),
    )
    with pytest.raises(BuyStopped) as caught:
        runtime.run_once(
            proposal,
            sdk,
            root=root,
            source_sha256="a" * 64,
            deployment_sha256="b" * 64,
            terminal=terminal,
            source_check=lambda: None,
        )
    assert caught.value.code == "buy_summary_end"
    path = root / "slot.sqlite3"
    header, entries, _ = read_slot(path)
    through = verify_legacy_failure(header, entries, sdk)
    now = max(datetime.now(UTC), through + timedelta(seconds=1))
    start = header["initial_state"]["created_at"] - timedelta(seconds=1)
    originals = (
        b"SYNTHETIC all historical order pages: no rows",
        b"SYNTHETIC all historical execution pages: no rows",
    )
    manifest = {
        "profile": "owner-broker-history-review-v1",
        "account": proposal.account,
        "start": start.isoformat(),
        "end": now.isoformat(),
    }
    for category, raw in zip(("orders", "executions"), originals, strict=True):
        manifest[category] = {
            "scope": "ACCOUNT_ALL_CLIENTS_AND_MANUAL",
            "states": "ALL_HISTORICAL",
            "total_pages": 1,
            "pages": [{"number": 1, "sha256": hashlib.sha256(raw).hexdigest()}],
            "rows": [],
        }
    history = HistoryReview(
        proposal.account,
        start,
        now,
        now,
        originals,
        json.dumps(manifest).encode(),
        HISTORY_PREMISES,
    )
    return path, proposal, history, now


def approval(content, now, purpose="CLOSE_PRESEND", nonce="c" * 32):
    return ResolutionApproval(content, nonce, now, now + timedelta(seconds=30), purpose)


def test_legacy_exact_replay_resolution_successor_and_original_history(failed_slot, sdk):
    path, proposal, history, now = failed_slot
    before = read_slot(path)
    inode = path.stat().st_ino
    report = assess_presend(path, history, sdk, now=now)
    assert report.status == "ELIGIBLE_UNDER_OWNER_HISTORY_REVIEW"
    assert not report.broker_history_verified and not report.execution_authorized
    permit = approval(report.content_sha256, now)
    assert close_presend(path, history, sdk, permit, now=now).status == "CLOSED_PRESEND"
    assert path.stat().st_ino == inode
    after = read_slot(path)
    assert after[0] == before[0] and after[1][:-1] == before[1]
    state = recover_slot(path)
    assert state["reserved_cash"] == state["reserved_fees"] == Decimal(0)
    assert state["reservation_released"] and state["approval_consumed"]
    assert not state["execution_authorized"]
    assert close_presend(path, history, sdk, permit, now=now).status == "ALREADY_CLOSED"
    assert read_slot(path) == after
    fresh = replace(proposal, session="new-session", key="new-key")
    content = successor_content(state, fresh)
    later = now + timedelta(seconds=1)
    fresh_permit = approval(digest(content), later, "CLAIM_SUCCESSOR", "d" * 32)
    assert (
        claim_successor(path, fresh, fresh_permit, now=later).status
        == "SUCCESSOR_CLAIMED_EXECUTION_DISABLED"
    )
    state = recover_slot(path)
    assert state["successor"]["content"]["proposal"] == fresh.content()
    assert not state["successor_execution_authorized"]
    with pytest.raises(ValueError):
        claim_successor(path, fresh, fresh_permit, now=later)
    assert path.exists()  # The unmodified legacy launcher still rejects this Slot.


@pytest.mark.parametrize(
    "mutation",
    [
        "account",
        "coverage",
        "current_orders",
        "missing_page",
        "orders",
        "executions",
        "hash",
        "premises",
        "duplicate_json",
        "expired",
    ],
)
def test_history_insufficient_or_conflicting_never_releases(failed_slot, sdk, mutation):
    path, _, history, now = failed_slot
    before = path.read_bytes()
    manifest = json.loads(history.manifest)
    if mutation == "account":
        history = replace(history, account="DUOTHER")
    elif mutation == "coverage":
        history = replace(history, coverage_start=now)
    elif mutation == "current_orders":
        manifest["orders"]["states"] = "OPEN_ONLY"
    elif mutation == "missing_page":
        manifest["executions"]["total_pages"] = 2
    elif mutation in {"orders", "executions"}:
        manifest[mutation]["rows"] = [{"synthetic_activity": True}]
    elif mutation == "hash":
        history = replace(history, originals=(b"changed", history.originals[1]))
    elif mutation == "premises":
        history = replace(history, premises=HISTORY_PREMISES[:-1])
    elif mutation == "expired":
        now += timedelta(minutes=15)
    history = replace(history, manifest=json.dumps(manifest).encode())
    if mutation == "duplicate_json":
        history = replace(history, manifest=history.manifest[:-1] + b',"account":"DUOTHER"}')
    assert assess_presend(path, history, sdk, now=now).status == "BLOCKED"
    assert path.read_bytes() == before
    assert recover_slot(path)["reserved_cash"] > 0


@pytest.mark.parametrize(
    "mutation",
    [
        "write_partial",
        "write_removed",
        "write_label",
        "write_payload",
        "callback_removed",
        "callback_source",
        "callback_type",
        "callback_tail",
        "wire_tail",
        "extra_problem",
        "order_packet",
    ],
)
def test_native_source_mutations_reject_even_with_consistent_store(failed_slot, sdk, mutation):
    path, _, _, _ = failed_slot
    header, entries, _ = read_slot(path)
    evidence = entries[0][1]
    wire, callbacks = list(evidence["wire"]), list(evidence["callbacks"])
    if mutation == "write_partial":
        wire[1] = wire[1] | {"complete": False}
    elif mutation == "write_removed":
        wire.pop(0)
    elif mutation == "write_label":
        wire[0] = wire[0] | {"operation": "placeOrder"}
    elif mutation == "write_payload":
        outbound = next(
            i
            for i, row in enumerate(wire)
            if row["operation"] == "reqMktData" and row["direction"] == "outbound"
        )
        wire[outbound] = wire[outbound] | {"data": "00" * (len(wire[outbound]["data"]) // 2)}
    elif mutation == "callback_removed":
        callbacks.pop(2)
    elif mutation == "callback_source":
        callbacks[2] = callbacks[2] | {"source": "00"}
    elif mutation == "callback_type":
        callbacks[0] = callbacks[0] | {"generation": True}
    elif mutation == "callback_tail":
        callbacks.pop()
    elif mutation == "wire_tail":
        wire[-1] = wire[-1] | {"data": wire[-1]["data"] + "00"}
    elif mutation == "extra_problem":
        evidence = evidence | {
            "problems": evidence["problems"] + ("wire_pending_ingress_at_close",)
        }
    elif mutation == "order_packet":
        row = wire[-1]
        raw = bytes.fromhex(row["data"])
        raw = raw[:4] + (203).to_bytes(4, "big") + raw[8:]
        wire[-1] = row | {"data": raw.hex()}
    evidence = evidence | {"wire": tuple(wire), "callbacks": tuple(callbacks)}
    with pytest.raises((ValueError, StopIteration)):
        verify_legacy_failure(header, (("BROKER", evidence),), sdk)


def test_active_slot_client_native_and_approval_replays_block(failed_slot, sdk):
    from alphaforge.ibkr.runtime_lease import LocalClientLease

    path, proposal, history, now = failed_slot
    store = StateStore(path, create=False, timeout=0.1, execution=True)
    try:
        assert assess_presend(path, history, sdk, now=now).status == "BLOCKED"
    finally:
        store.close()
    with LocalClientLease(proposal.client_id):
        assert assess_presend(path, history, sdk, now=now).status == "BLOCKED"
    native = path.with_name("native.sqlite3")
    native.write_bytes(b"SYNTHETIC native evidence")
    assert assess_presend(path, history, sdk, now=now).status == "BLOCKED"
    native.unlink()  # Synthetic fixture only, never an application resolution operation.
    report = assess_presend(path, history, sdk, now=now)
    with pytest.raises(ValueError):
        close_presend(
            path, history, sdk, approval(report.content_sha256, now, "CLAIM_SUCCESSOR"), now=now
        )
    close_presend(path, history, sdk, approval(report.content_sha256, now), now=now)
    state = recover_slot(path)
    with pytest.raises(ValueError):
        successor_content(state, proposal)
    fresh = replace(proposal, session="new-session", key="new-key")
    content = successor_content(state, fresh)
    with pytest.raises(ValueError):
        claim_successor(path, fresh, approval(digest(content), now, "CLAIM_SUCCESSOR"), now=now)


def test_report_is_not_boolean_or_mutable_authority(failed_slot, sdk):
    path, _, history, now = failed_slot
    report = assess_presend(path, history, sdk, now=now)
    with pytest.raises(TypeError):
        bool(report)
    with pytest.raises(TypeError):
        replace(report, execution_authorized=True)


@pytest.mark.parametrize("phase", ["before_commit", "after_commit"])
def test_process_exit_resolution_is_atomic_and_release_occurs_once(failed_slot, sdk, phase):
    import os

    path, _, history, now = failed_slot
    report = assess_presend(path, history, sdk, now=now)
    permit = approval(report.content_sha256, now)
    original = StateStore.append
    pid = os.fork()
    if pid == 0:

        def crash(store, kind, payload, state):
            if phase == "after_commit":
                original(store, kind, payload, state)
            os._exit(73)

        StateStore.append = crash
        try:
            close_presend(path, history, sdk, permit, now=now)
        finally:
            os._exit(74)
    _, status = os.waitpid(pid, 0)
    assert os.waitstatus_to_exitcode(status) == 73
    state = recover_slot(path)
    assert state["reservation_released"] == (phase == "after_commit")
    assert not state["execution_authorized"]
    result = close_presend(path, history, sdk, permit, now=now)
    assert result.status == ("ALREADY_CLOSED" if phase == "after_commit" else "CLOSED_PRESEND")
    assert len(read_slot(path)[1]) == 2


def test_concurrent_resolution_has_one_commit(failed_slot, sdk):
    from concurrent.futures import ThreadPoolExecutor

    path, _, history, now = failed_slot
    report = assess_presend(path, history, sdk, now=now)
    permit = approval(report.content_sha256, now)

    def resolve():
        try:
            return close_presend(path, history, sdk, permit, now=now).status
        except ValueError:
            return "LOCKED"

    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(lambda _: resolve(), range(2)))
    assert results.count("CLOSED_PRESEND") == 1
    assert len(read_slot(path)[1]) == 2


@pytest.mark.parametrize(
    "change", ["UNKNOWN", "POTENTIALLY_SENT", "approval", "acknowledged", "prepared", "declaration"]
)
def test_unsafe_journal_or_checkpoint_never_eligible(failed_slot, sdk, change):
    path, _, history, now = failed_slot
    store = StateStore(path, create=False, timeout=0.1, execution=True)
    try:
        _, _, state = store.read()
        changes, event, kind = {}, "synthetic_conflict", "BROKER"
        if change == "UNKNOWN":
            changes = {"status": "UNKNOWN"}
        elif change == "POTENTIALLY_SENT":
            changes = {"transmission": "POTENTIALLY_SENT"}
        elif change == "approval":
            changes = {"approval_consumed": True}
        elif change == "acknowledged":
            changes = {"broker_acknowledged": True}
        elif change == "prepared":
            kind = "PREPARED"
        else:
            event = "send_declaration"
        store.append(kind, {"event": event, "_state_changes": changes}, state | changes)
    finally:
        store.close()
    assert assess_presend(path, history, sdk, now=now).status == "BLOCKED"


def test_dangling_native_evidence_blocks_successor(failed_slot, sdk):
    path, proposal, history, now = failed_slot
    report = assess_presend(path, history, sdk, now=now)
    close_presend(path, history, sdk, approval(report.content_sha256, now), now=now)
    state = recover_slot(path)
    fresh = replace(proposal, session="new-session", key="new-key")
    later = now + timedelta(seconds=1)
    permit = approval(digest(successor_content(state, fresh)), later, "CLAIM_SUCCESSOR", "d" * 32)
    path.with_name("native.sqlite3").symlink_to(path.parent / "synthetic-absent")
    with pytest.raises(ValueError, match="presend_native_evidence_present"):
        claim_successor(path, fresh, permit, now=later)
    assert "successor" not in recover_slot(path)


@pytest.mark.parametrize(
    "scope",
    ["connect_ack", "connect_ack_before_start_api", "application_packets", "all_before_close"],
)
def test_callbacks_cannot_predate_their_complete_wire_packet(failed_slot, sdk, scope):
    path, _, _, _ = failed_slot
    header, entries, _ = read_slot(path)
    evidence = entries[0][1]
    callbacks = list(evidence["callbacks"])
    if scope == "connect_ack_before_start_api":
        first_inbound = next(row for row in evidence["wire"] if row["direction"] == "inbound")
        callbacks[0] = callbacks[0] | {"received_ns": first_inbound["acquired_ns"]}
        selected = ()
    elif scope == "connect_ack":
        selected = range(1)
    elif scope == "application_packets":
        selected = range(1, len(callbacks) - 1)
    else:
        selected = range(len(callbacks) - 1)
    for index in selected:
        callbacks[index] = callbacks[index] | {"received_ns": 0}
    changed = evidence | {"callbacks": tuple(callbacks)}
    with pytest.raises(ValueError, match="presend_callback_before_packet"):
        verify_legacy_failure(header, (("BROKER", changed),), sdk)


@pytest.mark.parametrize("phase", ["before_hello", "after_start_api", "negative_ns"])
def test_handshake_requires_completed_hello_and_precedes_start_api(failed_slot, sdk, phase):
    path, _, _, _ = failed_slot
    header, entries, _ = read_slot(path)
    evidence = entries[0][1]
    original = evidence["wire"]
    wire = list(original)
    code = "presend_handshake_order"
    if phase == "negative_ns":
        wire[0] = wire[0] | {"acquired_ns": -1}
        code = "presend_wire_clock"
    else:
        start = next(i for i, row in enumerate(wire) if row["operation"] == "startApi")
        indices = {i for i, row in enumerate(wire) if i < start and row["direction"] == "inbound"}
        handshake = [row for i, row in enumerate(wire) if i in indices]
        wire = [row for i, row in enumerate(wire) if i not in indices]
        if phase == "before_hello":
            wire[0:0] = handshake
        else:
            after = (
                next(
                    i
                    for i, row in enumerate(wire)
                    if row["operation"] == "startApi" and row["direction"] == "outbound"
                )
                + 1
            )
            wire[after:after] = handshake
        wire = [
            row
            | {
                "sequence": i + 1,
                "acquired_ns": original[i]["acquired_ns"],
                "acquired_utc": original[i]["acquired_utc"],
            }
            for i, row in enumerate(wire)
        ]
    changed = evidence | {"wire": tuple(wire)}
    with pytest.raises(ValueError, match=code):
        verify_legacy_failure(header, (("BROKER", changed),), sdk)


@pytest.mark.parametrize("phase", ["late_initialization", "early_summary"])
def test_callbacks_respect_runtime_request_phase(failed_slot, sdk, phase):
    path, _, _, _ = failed_slot
    header, entries, _ = read_slot(path)
    evidence = entries[0][1]
    original = evidence["wire"]
    wire, callbacks = list(original), list(evidence["callbacks"])
    if phase == "late_initialization":
        at = next(
            row["acquired_ns"]
            for row in wire
            if row["operation"] == "reqMktData" and row["direction"] == "outbound"
        )
        for i, callback in enumerate(callbacks):
            if callback["packet_id"] in {1, 2}:
                callbacks[i] = callback | {"received_ns": at}
        code = "presend_initialization_window"
    else:
        market = next(
            i
            for i, row in enumerate(wire)
            if row["operation"] == "reqMktData" and row["direction"] == "outbound"
        )
        indices = {i for i, row in enumerate(wire) if i > market and row["direction"] == "inbound"}
        summary = [row for i, row in enumerate(wire) if i in indices]
        wire = [row for i, row in enumerate(wire) if i not in indices]
        after = (
            next(
                i
                for i, row in enumerate(wire)
                if row["operation"] == "reqAccountSummary" and row["direction"] == "outbound"
            )
            + 1
        )
        wire[after:after] = summary
        wire = [
            row
            | {
                "sequence": i + 1,
                "acquired_ns": original[i]["acquired_ns"],
                "acquired_utc": original[i]["acquired_utc"],
            }
            for i, row in enumerate(wire)
        ]
        for i, callback in enumerate(callbacks):
            if callback["name"].startswith("accountSummary"):
                callbacks[i] = callback | {
                    "received_ns": wire[after + len(summary) - 1]["acquired_ns"]
                }
        code = "presend_acquisition_window"
    changed = evidence | {"wire": tuple(wire), "callbacks": tuple(callbacks)}
    with pytest.raises(ValueError, match=code):
        verify_legacy_failure(header, (("BROKER", changed),), sdk)
