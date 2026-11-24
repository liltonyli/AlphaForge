"""Explicit personal Paper recovery under trusted local provenance and custody.

Not Broker history authentication. Hashes bind bytes, not their origin. Only the
reviewed legacy acquisition failure can retire, once, in the existing journal.
"""

import hashlib
import uuid
from dataclasses import asdict
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from pathlib import Path
from time import monotonic_ns

from alphaforge.ibkr.activation_io import OperatorTerminal
from alphaforge.ibkr.observations import require
from alphaforge.ibkr.paper_buy import RuntimeBinding, digest, replay_slot
from alphaforge.ibkr.paper_buy_financial import FUNCTIONAL_PROFILE, validate_functional_proposal
from alphaforge.ibkr.paper_buy_presend import (
    ResolutionApproval,
    ResolutionReport,
    _approval,
    _local_candidate,
    _no_native,
)
from alphaforge.ibkr.paper_buy_presend_evidence import proposal_from_content
from alphaforge.ibkr.runtime_lease import LocalClientLease
from alphaforge.ibkr.wire import SDKBindings
from alphaforge.paper.codec import dumps
from alphaforge.paper.storage import StateStore

PROFILE = "paper-local-presend-recovery-v1"
ORIGINAL_COMMIT = "025cbb534304ad25c1a4bd7c25b5a8b7da356d65"
ORIGINAL_SOURCE = "d515156a42b4863144ce9ed533d39f8741150b742945a7b1931797b7dcc37063"
ORIGINAL_DEPLOYMENT = "08f7fa93e84561dde1e36c6ee25e11dac41e3acafddb03ad3ae00791da8c5674"
PREMISES = (
    "I know this original Slot came from the reviewed isolated Python 3.12.16 launcher, "
    "pinned SDK 1052.1 and protobuf 7.36.2 at the displayed original deployment.",
    "I personally verified original runtime/source provenance, not merely hash formatting.",
    "The supplied original Slot hash is from a preserved prior inspection, not generated "
    "from today's candidate to make it pass.",
    "Since acquisition no relevant Slot/capture/sidecar was deleted, replaced, rolled back, "
    "rebuilt, edited or omitted; the retained evidence is complete.",
    "There was no bypass or parallel incarnation of this AlphaForge attempt, and no old "
    "sender remains alive; I have no conflicting evidence about this attempt.",
    "This conclusion concerns this local attempt only. Broker account-global history "
    "and other clients/manual activity remain NOT_VERIFIED.",
    "I accept only the bounded personal Paper functional experiment; no strict-policy "
    "pass, settlement/financing proof or Live permission results.",
    "Retire this identity and its authorizations permanently. A successor needs separate "
    "fresh authorization, current evidence and final order approval; this is not a retry.",
)


def _binding(header: dict, entries: tuple, state: dict) -> None:
    require(
        set(header) == {"profile", "proposal", "binding", "initial_state"},
        "local_recovery_original_header",
    )
    proposal = proposal_from_content(header["proposal"])
    validate_functional_proposal(proposal)
    RuntimeBinding(**header["binding"]).validate(proposal)
    require(
        header["binding"]["source_sha256"] == ORIGINAL_SOURCE
        and header["binding"]["deployment_sha256"] == ORIGINAL_DEPLOYMENT,
        "local_recovery_original_deployment",
    )
    require(
        len(entries) == 1
        and entries[0][0] == "BROKER"
        and set(entries[0][1])
        == {"problems", "capture_failed", "callbacks", "wire", "_state_changes"}
        and entries[0][1]["problems"] == ("buy_receive_validation_failed",)
        and entries[0][1]["capture_failed"] is True
        and state["transmission"] == "NOT_SENT"
        and state["status"] == "CONFLICT"
        and state["approval_consumed"] is False
        and state["broker_acknowledged"] is False
        and state["order_id"] is None
        and not state["orders"]
        and "resolution" not in state
        and "successor" not in state,
        "local_recovery_not_original_failure",
    )


def _checksum(value: str) -> None:
    require(
        type(value) is str and len(value) == 64 and all(c in "0123456789abcdef" for c in value),
        "local_recovery_prior_checksum_required",
    )


def _evidence(header: dict, original_sha256: str) -> dict:
    _checksum(original_sha256)
    return {
        "account": header["binding"]["account"],
        "original_commit": ORIGINAL_COMMIT,
        "source_sha256": ORIGINAL_SOURCE,
        "deployment_sha256": ORIGINAL_DEPLOYMENT,
        "original_file_sha256": original_sha256,
        "classification": "PROVEN_LOCAL_PRESEND_FAILURE_UNDER_TRUSTED_PREMISES",
        "broker_history_status": "NOT_VERIFIED",
        "strict_history_policy_pass": False,
        "allowed_successor_profile": FUNCTIONAL_PROFILE,
        "premises": PREMISES,
    }


def candidate(store: StateStore, sdk: SDKBindings, original_sha256: str) -> dict:
    """Prior checksum is an integrity anchor, never consent or an authenticity seal."""
    _checksum(original_sha256)
    if hasattr(store, "_expected"):
        store.assert_revision()
    header, entries, state = store.read()
    _binding(header, entries, state)
    require(
        hashlib.sha256(store.path.read_bytes()).hexdigest() == original_sha256,
        "local_recovery_original_bytes_changed",
    )
    content, through = _local_candidate(store, sdk)
    require(through <= datetime.now(UTC), "local_recovery_future_evidence")
    store.assert_revision()
    return content | {"profile": PROFILE, "local_evidence": _evidence(header, original_sha256)}


def assess_local(root: Path, sdk: SDKBindings, original_sha256: str) -> ResolutionReport:
    """Offline preview; no attestation is inferred from passing local checks."""
    from alphaforge.ibkr.paper_buy_workflow import canonical_root

    require(root == canonical_root(), "local_recovery_canonical_required")
    store = StateStore(root / "slot.sqlite3", create=False, timeout=0.1, execution=True)
    try:
        header, _, _ = store.read()
        with LocalClientLease(header["binding"]["client_id"]) as lease:
            content = candidate(store, sdk, original_sha256)
            lease.check()
            return ResolutionReport(
                "READY_FOR_OWNER_REVIEW", "local_custody_not_attested", digest(content)
            )
    finally:
        store.close()


def resolve_local_with_terminal(
    root: Path,
    sdk: SDKBindings,
    original_sha256: str,
    terminal: OperatorTerminal,
    *,
    source_check,
) -> ResolutionReport:
    """Separate exact closure consent under both existing locks; no transport."""
    from alphaforge.ibkr.paper_buy_workflow import canonical_root

    require(root == canonical_root(), "local_recovery_canonical_required")
    require(type(terminal) is OperatorTerminal, "buy_real_terminal_required")
    source_check()
    store = StateStore(root / "slot.sqlite3", create=False, timeout=0.1, execution=True)
    try:
        header, entries, checkpoint = store.read()
        state = replay_slot(header, entries, checkpoint)
        with LocalClientLease(header["binding"]["client_id"]) as lease:
            content = candidate(store, sdk, original_sha256)
            identifier = digest(content)
            prompt = (
                "OFFLINE PAPER LOCAL PRE-SEND RECOVERY. NO CONNECTION OR ORDER AUTHORITY.\n"
                f"Policy: {PROFILE}; sole allowed successor: {FUNCTIONAL_PROFILE}\n"
                f"Paper account: {header['binding']['account']}\n"
                f"Original source: {ORIGINAL_SOURCE}\n"
                f"Original deployment: {ORIGINAL_DEPLOYMENT}\n"
                f"Prior preserved Slot checksum: {original_sha256}\n"
                "Hashes do not authenticate history or prevent wholesale replacement.\n"
                "Every following statement must be personally known true, not merely a "
                "risk waiver. If uncertain, decline and preserve blocking.\n"
                + "\n".join(PREMISES)
                + "\nOnly the old reservation is released once. No new order is authorized.\n"
                + f"Within 120 seconds type exactly CLOSE LOCAL PRESEND {identifier} then Enter:\n"
            )
            deadline = monotonic_ns() + 120_000_000_000
            answer = terminal.read(prompt, secret=True, deadline_ns=deadline)
            require(
                monotonic_ns() < deadline and answer == "CLOSE LOCAL PRESEND " + identifier,
                "local_recovery_owner_denied_or_expired",
            )
            source_check()
            lease.check()
            require(
                digest(candidate(store, sdk, original_sha256)) == identifier,
                "local_recovery_review_changed",
            )
            now = datetime.now(UTC)
            approval = ResolutionApproval(
                identifier, uuid.uuid4().hex, now, now + timedelta(seconds=5), "CLOSE_LOCAL_PRESEND"
            )
            resolution = {"content": content, "approval": asdict(approval), "closed_at": now}
            changes = _changes(resolution)
            event = {"event": "close_local_presend", "_state_changes": changes}
            updated = replay_local_resolution(header, entries, state, event)
            _no_native(store.path)
            lease.check()
            store.append("RECOVERY", event, updated)
            return ResolutionReport(
                "CLOSED_PRESEND", "local_retired_functional_successor_only", identifier
            )
    finally:
        store.close()


def _changes(resolution: dict) -> dict:
    return {
        "status": "CLOSED_PRESEND",
        "reserved_cash": Decimal(0),
        "reserved_fees": Decimal(0),
        "approval_consumed": True,
        "recovery_only": True,
        "resolution": resolution,
    }


def replay_local_resolution(header: dict, entries: tuple, state: dict, payload: dict) -> dict:
    """Revalidate the bound transition; replay never creates fresh authorization."""
    _binding(header, entries, state)
    require(
        set(payload) == {"event", "_state_changes"} and payload["event"] == "close_local_presend",
        "local_recovery_transition",
    )
    resolution = payload["_state_changes"]["resolution"]
    require(set(resolution) == {"content", "approval", "closed_at"}, "local_recovery_resolution")
    content = resolution["content"]
    expected = {
        "profile": PROFILE,
        "slot_sha256": digest((header, entries, state)),
        "retired_identity": (header["proposal"]["session"], header["proposal"]["key"]),
        "client_id": header["binding"]["client_id"],
        "reserved_cash": state["reserved_cash"],
        "reserved_fees": state["reserved_fees"],
        "local_evidence": _evidence(header, content["local_evidence"]["original_file_sha256"]),
    }
    require(dumps(content) == dumps(expected), "local_recovery_resolution_binding")
    _approval(
        ResolutionApproval(**resolution["approval"]),
        digest(content),
        "CLOSE_LOCAL_PRESEND",
        resolution["closed_at"],
    )
    wire_tail = entries[0][1]["wire"][-1]
    elapsed_ns = entries[0][1]["callbacks"][-1]["received_ns"] - wire_tail["acquired_ns"]
    require(0 <= elapsed_ns <= 60_000_000_000, "local_recovery_teardown_clock")
    through = datetime.fromisoformat(wire_tail["acquired_utc"]) + timedelta(
        microseconds=(elapsed_ns + 999) // 1000
    )
    require(through <= resolution["closed_at"], "local_recovery_closure_before_evidence")
    require(
        dumps(payload["_state_changes"]) == dumps(_changes(resolution)), "local_recovery_changes"
    )
    return state | _changes(resolution)
