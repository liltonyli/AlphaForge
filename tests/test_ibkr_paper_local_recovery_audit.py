"""Independent synthetic adversarial review; never use Owner or Broker evidence."""

import importlib.util
from copy import deepcopy
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from pathlib import Path
from time import monotonic_ns

import pytest
from test_ibkr_paper_buy_presend import failed_slot as failed_slot
from test_ibkr_paper_buy_presend import read_slot
from test_ibkr_paper_buy_presend import sdk as sdk
from test_ibkr_paper_local_recovery import close, consent, start
from test_ibkr_paper_local_recovery import local_slot as local_slot

from alphaforge.ibkr.paper_buy import RuntimeBinding, recover_slot, replay_slot
from alphaforge.ibkr.paper_buy_financial import FUNCTIONAL_PROFILE
from alphaforge.ibkr.paper_buy_presend_evidence import verify_legacy_failure
from alphaforge.ibkr.paper_buy_successor import start_successor
from alphaforge.ibkr.paper_local_recovery import candidate, resolve_local_with_terminal
from alphaforge.ibkr.runtime_lease import LocalClientLease
from alphaforge.paper.storage import StateStore


def test_audit_source_change_after_owner_answer_never_commits(local_slot, sdk, monkeypatch):
    path, proposal, prior = local_slot
    before = path.read_bytes()
    checks = []

    def source_check():
        checks.append(True)
        if len(checks) == 2:
            raise ValueError("synthetic_source_changed_after_consent")

    terminal = consent(monkeypatch, proposal.account)
    with pytest.raises(ValueError, match="synthetic_source_changed"):
        resolve_local_with_terminal(path.parent, sdk, prior, terminal, source_check=source_check)
    assert len(checks) == 2 and path.read_bytes() == before


@pytest.mark.parametrize("suffix", ["", ".lock", "-wal", "-shm", "-journal"])
def test_audit_native_appearance_while_owner_reviews_blocks(local_slot, sdk, monkeypatch, suffix):
    path, _, _ = local_slot
    before = path.read_bytes()

    def introduce_native():
        (path.parent / ("native.sqlite3" + suffix)).write_bytes(b"SYNTHETIC evidence")

    with pytest.raises(ValueError, match="presend_native_evidence_present"):
        close(local_slot, sdk, monkeypatch, hook=introduce_native)
    assert path.read_bytes() == before


def test_audit_exact_answer_after_deadline_still_rejected(local_slot, sdk, monkeypatch):
    import alphaforge.ibkr.paper_local_recovery as recovery

    path, _, _ = local_slot
    before = path.read_bytes()
    samples = iter((1_000, 120_000_001_000))
    monkeypatch.setattr(recovery, "monotonic_ns", lambda: next(samples))
    with pytest.raises(ValueError, match="local_recovery_owner_denied_or_expired"):
        close(local_slot, sdk, monkeypatch)
    assert path.read_bytes() == before


def test_audit_current_anchor_does_not_accept_same_inode_byte_drift(local_slot, sdk, monkeypatch):
    path, _, _ = local_slot
    before = path.read_bytes()
    inode = path.stat().st_ino

    def change_unused_header_byte():
        # SQLite application data is unchanged, but the preserved byte anchor differs.
        data = bytearray(before)
        data[60:64] = (123).to_bytes(4, "big")  # user_version is checked too.
        path.write_bytes(data)

    with pytest.raises(ValueError):
        close(local_slot, sdk, monkeypatch, hook=change_unused_header_byte)
    assert path.stat().st_ino == inode
    path.write_bytes(before)  # Restore this fictional fixture only.
    assert "resolution" not in recover_slot(path)


@pytest.mark.parametrize("field,value", [("account", "DU9999999"), ("client_id", 18)])
def test_audit_successor_cannot_change_historical_identity(
    local_slot, sdk, monkeypatch, field, value
):
    path, proposal, _ = local_slot
    close(local_slot, sdk, monkeypatch)
    before = path.read_bytes()
    proposal = replace(proposal, session="audit-fresh", key="audit-new-key", **{field: value})
    with pytest.raises(ValueError):
        start(path, proposal)
    assert path.read_bytes() == before


@pytest.mark.parametrize("where", ["claim", "header", "both"])
def test_audit_replay_rejects_strict_profile_substitution(local_slot, sdk, monkeypatch, where):
    path, proposal, _ = local_slot
    close(local_slot, sdk, monkeypatch)
    start(path, replace(proposal, session="audit-fresh", key="audit-new-key"))
    header, entries, checkpoint = deepcopy(read_slot(path))
    changes = entries[-1][1]["_state_changes"]
    if where in {"claim", "both"}:
        changes["successor"]["content"]["financial_profile"] = "paper-buy-cash-v1"
    if where in {"header", "both"}:
        changes["successor_attempt"]["header"]["financial_profile"] = "paper-buy-cash-v1"
    checkpoint.update(changes)
    with pytest.raises(ValueError, match="local_recovery_functional_only"):
        replay_slot(header, entries, checkpoint)


def test_audit_cli_invalid_policy_combinations_fail_before_home_or_io(monkeypatch, capsys):
    import alphaforge.ibkr.paper_buy_workflow as workflow

    spec = importlib.util.spec_from_file_location(
        "independent_local_launcher", Path(__file__).parents[1] / "tools/ibkr_paper_buy_workflow.py"
    )
    launcher = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(launcher)

    def forbidden():
        pytest.fail("invalid/default CLI resolved the Owner's home")

    monkeypatch.setattr(workflow, "canonical_root", forbidden)
    for args in (
        ["--paper-local-presend-recovery"],
        ["--original-slot-sha256", "a" * 64],
        [
            "--execute-successor",
            "--paper-local-presend-recovery",
            "--original-slot-sha256",
            "a" * 64,
        ],
        [
            "--resolve-presend",
            "--paper-local-presend-recovery",
            "--original-slot-sha256",
            "a" * 64,
            "--orders-history",
            "synthetic.txt",
        ],
        ["--resolve-presend", "--paper-functional-acceptance"],
    ):
        with pytest.raises(SystemExit) as error:
            launcher.main(args)
        assert error.value.code == 2
    assert launcher.main([]) == launcher.main(["--describe"]) == 0
    assert '"default": "DISABLED"' in capsys.readouterr().out


@pytest.mark.parametrize(
    "committed,interrupt_at",
    [(False, "store_return"), (True, "store_return"), (True, "root_state"), (True, "prefix")],
)
def test_audit_interrupted_append_cannot_write_stale_cleanup(
    local_slot, sdk, monkeypatch, committed, interrupt_at
):
    from alphaforge.ibkr.paper_buy_successor import _AttemptStore

    path, proposal, _ = local_slot
    close(local_slot, sdk, monkeypatch)
    proposal = replace(proposal, session="audit-interrupted", key="audit-interrupted-key")
    original_append = StateStore.append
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
            financial_profile=FUNCTIONAL_PROFILE,
        )
        calls = []

        def interrupt_append(store, kind, payload, state):
            calls.append(payload)
            if committed:
                original_append(store, kind, payload, state)
            if interrupt_at == "store_return":
                raise KeyboardInterrupt("synthetic uncertain commit")

        original_setattr = _AttemptStore.__setattr__
        interrupted = []

        def interrupt_bookkeeping(self, name, value):
            if name == interrupt_at and not interrupted:
                interrupted.append(name)
                raise KeyboardInterrupt("synthetic interruption after durable return")
            original_setattr(self, name, value)

        monkeypatch.setattr(StateStore, "append", interrupt_append)
        monkeypatch.setattr(_AttemptStore, "__setattr__", interrupt_bookkeeping)
        try:
            with pytest.raises(KeyboardInterrupt):
                slot.record_evidence({"synthetic": "first callback batch"})
            with pytest.raises(ValueError, match="successor_store_fenced"):
                slot.record_evidence({"synthetic": "stale cleanup"})
            assert len(calls) == 1
        finally:
            slot.close()
    recovered = recover_slot(path)
    assert recovered["transmission"] == "NOT_SENT"
    assert not recovered["execution_authorized"] and not recovered["reservation_released"]
    _, entries, _ = read_slot(path)
    assert sum(payload.get("event") == "successor_core" for _, payload in entries) == committed


def test_audit_wall_clock_rollback_during_owner_review_blocks(local_slot, sdk, monkeypatch):
    import alphaforge.ibkr.paper_local_recovery as recovery

    path, _, _ = local_slot
    header, _, _ = read_slot(path)
    before = path.read_bytes()
    rolled_back = []

    class SyntheticClock(datetime):
        @classmethod
        def now(cls, tz=None):
            if rolled_back:
                return header["initial_state"]["created_at"] - timedelta(seconds=1)
            return datetime.now(tz)

    monkeypatch.setattr(recovery, "datetime", SyntheticClock)
    with pytest.raises(ValueError, match="local_recovery_"):
        close(local_slot, sdk, monkeypatch, hook=lambda: rolled_back.append(True))
    assert path.read_bytes() == before


def test_audit_exact_teardown_clock_boundary_is_valid(local_slot, sdk, monkeypatch):
    import alphaforge.ibkr.paper_local_recovery as recovery

    path, _, prior = local_slot
    header, entries, _ = read_slot(path)
    through = verify_legacy_failure(header, entries, sdk)

    class SyntheticClock(datetime):
        @classmethod
        def now(cls, tz=None):
            return through

    monkeypatch.setattr(recovery, "datetime", SyntheticClock)
    store = StateStore(path, create=False, timeout=0.1, execution=True)
    try:
        assert candidate(store, sdk, prior)["local_evidence"]["strict_history_policy_pass"] is False
    finally:
        store.close()
    close(local_slot, sdk, monkeypatch)
    assert recover_slot(path)["resolution"]["closed_at"] == through


def test_audit_replay_rejects_closure_before_teardown_even_with_valid_approval(
    local_slot, sdk, monkeypatch
):
    path, _, _ = local_slot
    close(local_slot, sdk, monkeypatch)
    header, entries, checkpoint = deepcopy(read_slot(path))
    through = verify_legacy_failure(header, entries[:1], sdk)
    resolution = entries[-1][1]["_state_changes"]["resolution"]
    premature = through - timedelta(microseconds=1)
    resolution["closed_at"] = premature
    resolution["approval"]["approved_at"] = premature
    resolution["approval"]["expires_at"] = premature + timedelta(seconds=5)
    checkpoint["resolution"] = resolution
    with pytest.raises(ValueError, match="local_recovery_"):
        replay_slot(header, entries, checkpoint)
