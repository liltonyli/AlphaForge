"""Explicitly fictional local custody, Slots, SDK streams and terminal decisions."""

import hashlib
import os
import re
from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from time import monotonic_ns

import pytest
from test_ibkr_paper_buy_presend import failed_slot as failed_slot
from test_ibkr_paper_buy_presend import read_slot
from test_ibkr_paper_buy_presend import sdk as sdk
from test_ibkr_paper_buy_workflow import _run_terminal_process, terminal_reader

from alphaforge.ibkr.activation_io import OperatorTerminal
from alphaforge.ibkr.paper_buy import RuntimeBinding, digest, recover_slot, replay_slot
from alphaforge.ibkr.paper_buy_financial import FUNCTIONAL_PROFILE
from alphaforge.ibkr.paper_buy_presend import successor_content
from alphaforge.ibkr.paper_buy_successor import start_successor
from alphaforge.ibkr.paper_local_recovery import (
    ORIGINAL_DEPLOYMENT,
    ORIGINAL_SOURCE,
    PROFILE,
    assess_local,
    candidate,
    resolve_local_with_terminal,
)
from alphaforge.ibkr.runtime_lease import LocalClientLease
from alphaforge.paper.storage import StateStore


def write_synthetic(path, header, entries, checkpoint):
    store = StateStore(path, create=True, timeout=0.1, execution=True)
    try:
        store.initialize(header, header["initial_state"])
        for kind, payload in entries:
            store.append(kind, payload, checkpoint)
    finally:
        store.close()


@pytest.fixture
def local_slot(failed_slot, tmp_path, monkeypatch):
    import alphaforge.ibkr.paper_buy_workflow as workflow

    path, proposal, _, _ = failed_slot
    header, entries, checkpoint = read_slot(path)
    header["binding"]["source_sha256"] = ORIGINAL_SOURCE
    header["binding"]["deployment_sha256"] = ORIGINAL_DEPLOYMENT
    root = tmp_path / "synthetic-local-canonical"
    root.mkdir(mode=0o700)
    path = root / "slot.sqlite3"
    write_synthetic(path, header, entries, checkpoint)
    monkeypatch.setattr(workflow, "canonical_root", lambda: root)
    return path, proposal, hashlib.sha256(path.read_bytes()).hexdigest()


def consent(monkeypatch, account, *, failure=None, hook=lambda: None):
    reader = terminal_reader(account)

    def read(self, prompt, **kwargs):
        if prompt.startswith("OFFLINE PAPER LOCAL"):
            assert "Broker account-global history" in prompt
            assert "not merely a risk waiver" in prompt
            hook()
            if failure == "decline":
                return "NO"
            if failure == "interrupt":
                raise KeyboardInterrupt()
            if failure == "timeout":
                raise ValueError("operator_approval_expired")
            return (
                "CLOSE LOCAL PRESEND " + re.search(r"CLOSE LOCAL PRESEND ([a-f0-9]{64})", prompt)[1]
            )
        return reader(self, prompt, **kwargs)

    monkeypatch.setattr(OperatorTerminal, "read", read)
    return OperatorTerminal.__new__(OperatorTerminal)


def close(local_slot, sdk, monkeypatch, **kwargs):
    path, proposal, prior = local_slot
    terminal = consent(monkeypatch, proposal.account, **kwargs)
    result = resolve_local_with_terminal(
        path.parent, sdk, prior, terminal, source_check=lambda: None
    )
    return result, terminal


def start(path, proposal, profile=FUNCTIONAL_PROFILE):
    with LocalClientLease(proposal.client_id) as lease:
        binding = RuntimeBinding(
            proposal.account,
            proposal.client_id,
            proposal.session,
            lease.epoch,
            "a" * 64,
            "b" * 64,
            "PAPER",
        )
        slot = start_successor(
            path,
            proposal,
            binding,
            lease,
            consent_at=datetime.now(UTC),
            clock=lambda: datetime.now(UTC),
            monotonic=monotonic_ns,
            financial_profile=profile,
        )
        slot.close()


def test_local_closure_preserves_history_and_consumes_only_once(local_slot, sdk, monkeypatch):
    path, proposal, prior = local_slot
    before = read_slot(path)
    inode = path.stat().st_ino
    report = assess_local(path.parent, sdk, prior)
    assert report.status == "READY_FOR_OWNER_REVIEW"
    assert not report.execution_authorized and not report.broker_history_verified
    assert read_slot(path) == before
    result, _ = close(local_slot, sdk, monkeypatch)
    assert result.status == "CLOSED_PRESEND" and not result.execution_authorized
    after = read_slot(path)
    assert after[0] == before[0] and after[1][:-1] == before[1]
    assert path.stat().st_ino == inode
    state = recover_slot(path)
    assert state["recovery_profile"] == PROFILE and state["broker_history_status"] == "NOT_VERIFIED"
    assert state["strict_history_policy_pass"] is False
    assert state["reserved_cash"] == state["reserved_fees"] == 0
    assert state["reservation_released"] and not state["execution_authorized"]
    with pytest.raises(ValueError, match="local_recovery_not_original_failure"):
        close(local_slot, sdk, monkeypatch)
    assert read_slot(path) == after
    proposal = replace(proposal, session="new-synthetic", key="new-key")
    with pytest.raises(ValueError, match="local_recovery_functional_only"):
        successor_content(state, proposal)
    start(path, proposal)
    state = recover_slot(path)
    assert state["reserved_cash"] == proposal.limit and not state["reservation_released"]
    assert state["original_reservation_released"]
    with pytest.raises(ValueError, match="presend_successor_unavailable"):
        start(path, proposal)


@pytest.mark.parametrize("failure", ["decline", "interrupt", "timeout"])
def test_no_closure_without_exact_fresh_owner_decision(local_slot, sdk, monkeypatch, failure):
    path, _, _ = local_slot
    before = path.read_bytes()
    with pytest.raises((ValueError, KeyboardInterrupt)):
        close(local_slot, sdk, monkeypatch, failure=failure)
    assert path.read_bytes() == before
    assert not recover_slot(path)["reservation_released"]


@pytest.mark.parametrize("anchor", [None, "", "A" * 64, "0" * 64])
def test_missing_or_wrong_prior_anchor_blocks(local_slot, sdk, anchor):
    path, _, _ = local_slot
    before = path.read_bytes()
    with pytest.raises(
        ValueError, match="local_recovery_(prior_checksum_required|original_bytes_changed)"
    ):
        assess_local(path.parent, sdk, anchor)
    assert path.read_bytes() == before


@pytest.mark.parametrize(
    "mutation",
    [
        "source",
        "deployment",
        "live",
        "approval",
        "order",
        "unknown",
        "prepared",
        "declaration",
        "partial",
        "missing_wire",
        "wrong_error",
        "native",
        "future",
    ],
)
def test_unsafe_classifications_never_become_local_failure(local_slot, sdk, tmp_path, mutation):
    path, _, _ = local_slot
    header, entries, state = deepcopy(read_slot(path))
    evidence = entries[0][1]
    expected = None
    if mutation in {"source", "deployment"}:
        header["binding"][mutation + "_sha256"] = "e" * 64
        expected = "local_recovery_original_deployment"
    elif mutation == "live":
        header["binding"]["environment"] = "LIVE"
        expected = "buy_paper_only"
    elif mutation == "approval":
        state["approval_consumed"] = True
        expected = "local_recovery_not_original_failure"
    elif mutation == "order":
        state["order_id"] = 300
        expected = "local_recovery_not_original_failure"
    elif mutation == "unknown":
        state["status"] = "UNKNOWN"
        expected = "local_recovery_not_original_failure"
    elif mutation in {"prepared", "declaration"}:
        entries += (
            (
                "PREPARED" if mutation == "prepared" else "BROKER",
                {"event": "send_declaration", "_state_changes": {}},
            ),
        )
        expected = "local_recovery_not_original_failure"
    elif mutation == "partial":
        evidence["wire"][0]["complete"] = False
        expected = "presend_wire_record"
    elif mutation == "missing_wire":
        evidence["wire"] = evidence["wire"][:-1]
        expected = "presend_"
    elif mutation == "wrong_error":
        evidence["problems"] = ("some_other_failure",)
        expected = "local_recovery_not_original_failure"
    elif mutation == "future":
        header["initial_state"]["created_at"] += timedelta(days=1)
        state["created_at"] += timedelta(days=1)
        for row in evidence["wire"]:
            row["acquired_utc"] = (
                datetime.fromisoformat(row["acquired_utc"]) + timedelta(days=1)
            ).isoformat()
        expected = "local_recovery_future_evidence"
    else:
        expected = "presend_native_evidence_present"
    if mutation in {"partial", "missing_wire", "future"}:
        evidence["_state_changes"]["evidence"] = (
            digest({k: v for k, v in evidence.items() if k != "_state_changes"}),
        )
        state["evidence"] = evidence["_state_changes"]["evidence"]
    target = tmp_path / "synthetic-mutated.sqlite3"
    write_synthetic(target, header, entries, state)
    if mutation == "native":
        (tmp_path / "native.sqlite3").write_bytes(b"SYNTHETIC conflicting native evidence")
    store = StateStore(target, create=False, timeout=0.1, execution=True)
    try:
        with pytest.raises(ValueError, match=expected):
            candidate(store, sdk, hashlib.sha256(target.read_bytes()).hexdigest())
    finally:
        store.close()


def test_evidence_replacement_after_review_is_rejected(local_slot, sdk, monkeypatch):
    path, _, _ = local_slot
    before = path.read_bytes()

    def replace_file():
        replacement = path.with_name("synthetic-replacement")
        replacement.write_bytes(before)
        replacement.replace(path)

    with pytest.raises(ValueError):
        close(local_slot, sdk, monkeypatch, hook=replace_file)
    assert path.read_bytes() == before
    assert not recover_slot(path)["reservation_released"]


@pytest.mark.parametrize("phase", ["before", "after"])
@pytest.mark.parametrize("transition", ["closure", "successor"])
def test_crash_before_after_atomic_commit(local_slot, sdk, monkeypatch, phase, transition):
    path, proposal, _ = local_slot
    if transition == "successor":
        close(local_slot, sdk, monkeypatch)
        proposal = replace(proposal, session="fresh", key="fresh")
    original = StateStore.append
    pid = os.fork()
    if pid == 0:

        def crash(store, kind, payload, state):
            if phase == "after":
                original(store, kind, payload, state)
            os._exit(73)

        StateStore.append = crash
        try:
            if transition == "closure":
                close(local_slot, sdk, monkeypatch)
            else:
                start(path, proposal)
        finally:
            os._exit(74)
    _, status = os.waitpid(pid, 0)
    assert os.waitstatus_to_exitcode(status) == 73
    state = recover_slot(path)
    field = "resolution" if transition == "closure" else "successor_attempt"
    assert (field in state) == (phase == "after")
    assert state["reserved_cash"] == (
        0 if (transition == "closure") == (phase == "after") else proposal.limit
    )
    assert not state["execution_authorized"]


@pytest.mark.parametrize("transition", ["closure", "successor"])
def test_competing_owners_only_one_commit(local_slot, sdk, monkeypatch, transition):
    path, proposal, prior = local_slot
    terminal = consent(monkeypatch, proposal.account)
    if transition == "successor":
        close(local_slot, sdk, monkeypatch)
        proposal = replace(proposal, session="fresh", key="fresh")

    def attempt(_):
        try:
            if transition == "closure":
                resolve_local_with_terminal(
                    path.parent, sdk, prior, terminal, source_check=lambda: None
                )
            else:
                start(path, proposal)
            return "COMMITTED"
        except ValueError:
            return "BLOCKED"

    with ThreadPoolExecutor(max_workers=2) as pool:
        assert sorted(pool.map(attempt, range(2))) == ["BLOCKED", "COMMITTED"]
    _, entries, _ = read_slot(path)
    event = "close_local_presend" if transition == "closure" else "successor_start"
    assert sum(payload.get("event") == event for _, payload in entries) == 1


@pytest.mark.parametrize(
    "mutation", ["policy", "broker_claim", "premises", "purpose", "prefix", "profile"]
)
def test_replay_binds_policy_evidence_and_successor_profile(local_slot, sdk, monkeypatch, mutation):
    path, proposal, _ = local_slot
    close(local_slot, sdk, monkeypatch)
    if mutation == "profile":
        start(path, replace(proposal, session="fresh", key="fresh"))
    header, entries, state = deepcopy(read_slot(path))
    resolution = entries[1][1]["_state_changes"]["resolution"]
    if mutation == "policy":
        resolution["content"]["profile"] = "paper-buy-presend-resolution-v1"
    elif mutation == "broker_claim":
        resolution["content"]["local_evidence"]["broker_history_status"] = "VERIFIED"
    elif mutation == "premises":
        resolution["content"]["local_evidence"]["premises"] = ()
    elif mutation == "purpose":
        resolution["approval"]["purpose"] = "CLAIM_SUCCESSOR"
    elif mutation == "prefix":
        entries[0][1]["callbacks"][0]["received_ns"] += 1
    else:
        del entries[2][1]["_state_changes"]["successor_attempt"]["header"]["financial_profile"]
    with pytest.raises(ValueError):
        replay_slot(header, entries, state)


@pytest.mark.parametrize("interrupt_final", [False, True])
def test_actual_launcher_local_closure_and_functional_successor(tmp_path, request, interrupt_final):
    try:
        source = request.getfixturevalue("pinned_sdk_source")
    except pytest.FixtureLookupError:
        pytest.skip("requires pinned SDK and socket-denying verifier")
    root = tmp_path / "synthetic-workflow-local"
    root.mkdir(mode=0o700)
    (root / "SYNTHETIC_ONLY").write_bytes(b"no real account or evidence\n")
    kwargs = {"functional": True, "local_recovery": True}
    _run_terminal_process(root, source, "create", **kwargs)
    header, prefix, _ = read_slot(root / "slot.sqlite3")
    _run_terminal_process(root, source, "resolve", **kwargs)
    _run_terminal_process(root, source, "execute", interrupt_final=interrupt_final, **kwargs)
    path = root / "slot.sqlite3"
    state = recover_slot(path)
    assert state["status"] == ("UNKNOWN" if interrupt_final else "FILLED_OBSERVED")
    assert state["broker_history_status"] == "NOT_VERIFIED"
    assert state["settlement_status"] == state["financing_status"] == "NOT_VERIFIED"
    assert state["strict_history_policy_pass"] is state["strict_contract_pass"] is False
    assert not state["reservation_released"] and state["reserved_cash"] == Decimal(100)
    after_header, after_entries, _ = read_slot(path)
    assert after_header == header and after_entries[: len(prefix)] == prefix


@pytest.mark.parametrize("failed_slot", ["classic"], indirect=True)
@pytest.mark.parametrize("boundary_case", ["declaration", "partial"])
def test_local_successor_unknown_send_cannot_recover_again(
    local_slot, sdk, request, monkeypatch, boundary_case
):
    from test_ibkr_paper_buy_wire import full_peer

    import alphaforge.ibkr.paper_buy_runtime as runtime
    import alphaforge.ibkr.paper_functional_acceptance as functional
    from alphaforge.ibkr.paper_buy_financial import FUNCTIONAL_TAGS

    path, original, prior = local_slot
    _, terminal = close(local_slot, sdk, monkeypatch)
    proposal = replace(original, session="fresh-unknown", key="fresh-unknown")
    actual_rth = functional.require_rth
    monkeypatch.setattr(
        functional, "require_rth", lambda _: actual_rth(datetime(2026, 11, 23, 15, tzinfo=UTC))
    )
    peer = full_peer(
        sdk,
        request.getfixturevalue("readiness_fake_socket"),
        proposal,
        mode="submitted",
        summary_tags=FUNCTIONAL_TAGS,
    )
    previous_init = runtime._BuyActivation.__init__

    def initialize(self, check):
        previous_init(self, check)
        self.test_factory = lambda: peer

    monkeypatch.setattr(runtime._BuyActivation, "__init__", initialize)
    original_send, partial = peer.send, []

    def send(data):
        if partial:
            raise OSError("synthetic physical write failure")
        if len(data) >= 8 and int.from_bytes(data[4:8], "big") == 203:
            partial.append(data[:1])
            return original_send(data[:1])
        return original_send(data)

    if boundary_case == "partial":
        monkeypatch.setattr(peer, "send", send)
    else:
        original_append = StateStore.append

        def declare_then_fail(store, kind, payload, state):
            original_append(store, kind, payload, state)
            if payload.get("payload", {}).get("event") == "send_declaration":
                raise OSError("synthetic crash after declaration commit")

        monkeypatch.setattr(StateStore, "append", declare_then_fail)
    with pytest.raises(ValueError):
        runtime.run_successor_once(
            proposal,
            sdk,
            root=path.parent,
            source_sha256="a" * 64,
            deployment_sha256="b" * 64,
            terminal=terminal,
            source_check=lambda: None,
            financial_profile=FUNCTIONAL_PROFILE,
        )
    state = recover_slot(path)
    assert state["transmission"] == "POTENTIALLY_SENT"
    assert state["reserved_cash"] == proposal.limit and not state["reservation_released"]
    assert not [frame for frame in peer.frames if frame[0] == 203]
    assert len(partial) == (boundary_case == "partial")
    with pytest.raises(ValueError, match="local_recovery_not_original_failure"):
        assess_local(path.parent, sdk, prior)


@pytest.mark.parametrize("profile", [None, "paper-buy-cash-v1", "LIVE", "unknown"])
def test_strict_and_foreign_profiles_cannot_start(local_slot, sdk, monkeypatch, profile):
    path, proposal, _ = local_slot
    close(local_slot, sdk, monkeypatch)
    before = path.read_bytes()
    with pytest.raises(ValueError, match="local_recovery_functional_only"):
        start(path, replace(proposal, session="fresh", key="fresh"), profile)
    assert path.read_bytes() == before
