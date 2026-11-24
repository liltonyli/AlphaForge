"""Offline candidate for explicit pre-send resolution and successor reservation.

No launcher, transport, broker query, execution permit or automatic retry lives
here. Existing launchers continue rejecting every existing canonical Slot.
"""

import hashlib
import json
from dataclasses import asdict, dataclass
from datetime import datetime, timedelta
from decimal import Decimal
from pathlib import Path

from alphaforge.ibkr.observations import require
from alphaforge.ibkr.paper_buy import RuntimeBinding, digest, replay_slot
from alphaforge.ibkr.paper_buy_financial import BuyProposal
from alphaforge.ibkr.paper_buy_presend_evidence import proposal_from_content, verify_legacy_failure
from alphaforge.ibkr.runtime_lease import LocalClientLease
from alphaforge.ibkr.wire import SDKBindings
from alphaforge.paper.codec import dumps
from alphaforge.paper.models import utc
from alphaforge.paper.storage import StateStore

PROFILE = "paper-buy-presend-resolution-v1"
HISTORY_PREMISES = (
    "reviewed_original_source_deployment_and_capture_completeness",
    "personally_reviewed_original_broker_history_sources",
    "exact_paper_account_all_clients_manual_and_api_activity",
    "all_order_states_including_completed_cancelled_rejected_and_expired",
    "all_executions_corrections_and_allocations",
    "full_attempt_interval_no_filters_gaps_truncation_or_missing_pages",
    "empty_current_open_orders_is_not_historical_evidence",
    "no_orders_or_executions_in_the_reviewed_history",
    "no_unreported_native_evidence_or_other_running_attempt",
    "retire_old_identity_and_authorizations_permanently",
)
WORKFLOW_HISTORY_PREMISES = HISTORY_PREMISES + (
    "all_original_documents_and_all_pages_personally_inspected",
    "artifact_inventory_is_not_a_verified_page_count",
)


@dataclass(frozen=True)
class HistoryReview:
    """Explicit Owner adjudication, not machine-authenticated Broker history.

    The manifest is an offline review transcription, never a Broker export.
    Original sources are retained in full; no text extractor or hash claims to
    authenticate them. Missing Owner premises can never be inferred.
    """

    account: str
    coverage_start: datetime
    coverage_end: datetime
    reviewed_at: datetime
    originals: tuple[bytes, ...]
    manifest: bytes
    premises: tuple[str, ...]


@dataclass(frozen=True)
class ResolutionApproval:
    content_sha256: str
    nonce: str
    approved_at: datetime
    expires_at: datetime
    purpose: str


@dataclass(frozen=True)
class ResolutionReport:
    status: str
    code: str
    content_sha256: str | None = None

    @property
    def execution_authorized(self) -> bool:
        return False

    @property
    def broker_history_verified(self) -> bool:
        return False

    def __bool__(self) -> bool:
        raise TypeError("Resolution reports are not execution permits")


def _history(history: HistoryReview, header: dict, through: datetime, now: datetime) -> dict:
    require(type(history) is HistoryReview, "presend_history_missing")
    for at in (history.coverage_start, history.coverage_end, history.reviewed_at, now):
        utc(at)
    require(history.account == header["binding"]["account"], "presend_history_account")
    require(
        history.coverage_start <= header["initial_state"]["created_at"]
        and through < history.coverage_end <= history.reviewed_at <= now
        and now - history.reviewed_at < timedelta(minutes=15),
        "presend_history_coverage",
    )
    require(
        type(history.originals) is tuple and 2 <= len(history.originals) <= 32,
        "presend_history_sources",
    )
    require(
        all(type(raw) is bytes and 0 < len(raw) <= 1_048_576 for raw in history.originals),
        "presend_history_sources",
    )
    require(sum(map(len, history.originals)) <= 8_000_000, "presend_history_sources")
    hashes = tuple(hashlib.sha256(raw).hexdigest() for raw in history.originals)
    require(len(set(hashes)) == len(hashes), "presend_history_duplicate_source")
    require(
        type(history.manifest) is bytes and len(history.manifest) <= 65_536,
        "presend_history_manifest",
    )

    def unique(pairs):
        result = {}
        for key, value in pairs:
            require(key not in result, "presend_history_duplicate_field")
            result[key] = value
        return result

    manifest = json.loads(history.manifest, object_pairs_hook=unique)
    require(
        type(manifest) is dict
        and set(manifest) == {"profile", "account", "start", "end", "orders", "executions"}
        and manifest["profile"]
        in {"owner-broker-history-review-v1", "owner-broker-history-review-v2"}
        and manifest["account"] == history.account
        and manifest["start"] == history.coverage_start.isoformat()
        and manifest["end"] == history.coverage_end.isoformat(),
        "presend_history_manifest",
    )
    version_two = manifest["profile"] == "owner-broker-history-review-v2"
    require(
        history.premises == (WORKFLOW_HISTORY_PREMISES if version_two else HISTORY_PREMISES),
        "presend_history_review_required",
    )
    used = []
    for category in ("orders", "executions"):
        section = manifest[category]
        if version_two:
            require(
                type(section) is dict
                and set(section) == {"scope", "states", "artifacts", "rows"}
                and section["scope"] == "ACCOUNT_ALL_CLIENTS_AND_MANUAL"
                and section["states"] == "ALL_HISTORICAL"
                and type(section["artifacts"]) is list
                and section["artifacts"]
                and section["rows"] == [],
                "presend_history_scope_or_activity",
            )
            for source in section["artifacts"]:
                require(type(source) is str and source in hashes, "presend_history_artifact")
                used.append(source)
            continue
        require(
            type(section) is dict
            and set(section) == {"scope", "states", "pages", "total_pages", "rows"}
            and section["scope"] == "ACCOUNT_ALL_CLIENTS_AND_MANUAL"
            and section["states"] == "ALL_HISTORICAL"
            and type(section["total_pages"]) is int
            and section["total_pages"] > 0
            and type(section["pages"]) is list
            and len(section["pages"]) == section["total_pages"]
            and section["rows"] == [],
            "presend_history_scope_or_activity",
        )
        for number, page in enumerate(section["pages"], 1):
            require(
                type(page) is dict
                and set(page) == {"number", "sha256"}
                and type(page["number"]) is int
                and page["number"] == number
                and page["sha256"] in hashes,
                "presend_history_page",
            )
            used.append(page["sha256"])
    require(sorted(used) == sorted(hashes), "presend_history_page_inventory")
    return _history_content(history)


def _history_content(history: HistoryReview) -> dict:
    return asdict(history) | {
        "originals": tuple(raw.hex() for raw in history.originals),
        "manifest": history.manifest.hex(),
    }


def _approval(approval: ResolutionApproval, content: str, purpose: str, now: datetime) -> None:
    require(type(approval) is ResolutionApproval, "presend_fresh_approval_required")
    utc(now)
    utc(approval.approved_at)
    utc(approval.expires_at)
    require(
        approval.content_sha256 == content
        and approval.purpose == purpose
        and type(approval.nonce) is str
        and len(approval.nonce) == 32
        and all(c in "0123456789abcdef" for c in approval.nonce)
        and approval.approved_at
        <= now
        < approval.expires_at
        <= approval.approved_at + timedelta(minutes=5),
        "presend_approval_scope_or_expiry",
    )


def _no_native(path: Path) -> None:
    # Any journal, lock or recovery sidecar means this narrow no-native profile
    # is insufficient. No file is opened, removed, renamed or repaired here.
    for suffix in ("", ".lock", "-wal", "-shm", "-journal"):
        candidate = path.with_name("native.sqlite3" + suffix)
        require(
            not candidate.exists() and not candidate.is_symlink(),
            "presend_native_evidence_present",
        )


def _local_candidate(store: StateStore, sdk: SDKBindings) -> tuple[dict, datetime]:
    header, entries, checkpoint = store.read()
    state = replay_slot(header, entries, checkpoint)
    require(
        state["transmission"] == "NOT_SENT"
        and state["status"] == "CONFLICT"
        and state["approval_consumed"] is False
        and state["broker_acknowledged"] is False
        and state["order_id"] is None
        and not state["orders"]
        and "resolution" not in state,
        "presend_not_unapproved_failure",
    )
    RuntimeBinding(**header["binding"]).validate(proposal_from_content(header["proposal"]))
    initial = header["initial_state"]
    expected_initial = {
        "orders": (),
        "transmission": "NOT_SENT",
        "status": "NOT_SENT",
        "reserved_cash": header["proposal"]["limit"],
        "reserved_fees": header["proposal"]["fee_budget"],
        "broker_acknowledged": False,
        "approval_consumed": False,
        "order_id": None,
        "created_at": initial["created_at"],
        "evidence": (),
        "recovery_only": False,
    }
    require(dumps(initial) == dumps(expected_initial), "presend_initial_state")
    _no_native(store.path)
    through = verify_legacy_failure(header, entries, sdk)
    evidence = {k: v for k, v in entries[0][1].items() if k != "_state_changes"}
    require(
        entries[0][1]["_state_changes"]
        == {"status": "CONFLICT", "broker_acknowledged": False, "evidence": (digest(evidence),)},
        "presend_evidence_projection",
    )
    return {
        "profile": PROFILE,
        "slot_sha256": digest((header, entries, checkpoint)),
        "retired_identity": (header["proposal"]["session"], header["proposal"]["key"]),
        "client_id": header["binding"]["client_id"],
        "reserved_cash": state["reserved_cash"],
        "reserved_fees": state["reserved_fees"],
    }, through


def _candidate(store: StateStore, history: HistoryReview, sdk: SDKBindings, now: datetime) -> dict:
    content, through = _local_candidate(store, sdk)
    header, _, _ = store.read()
    return content | {"history": _history(history, header, through, now)}


def assess_presend(
    path: Path, history: HistoryReview, sdk: SDKBindings, *, now: datetime
) -> ResolutionReport:
    """Application-level inspection with exclusive Slot and client ownership."""
    store = None
    try:
        store = StateStore(path, create=False, timeout=0.1, execution=True)
        header, _, _ = store.read()
        with LocalClientLease(header["binding"]["client_id"]) as lease:
            content = _candidate(store, history, sdk, now)
            lease.check()
            store.assert_revision()
            return ResolutionReport(
                "ELIGIBLE_UNDER_OWNER_HISTORY_REVIEW", "presend_candidate", digest(content)
            )
    except Exception:
        return ResolutionReport("BLOCKED", "presend_evidence_or_ownership_incomplete")
    finally:
        if store is not None:
            store.close()


def close_presend(
    path: Path,
    history: HistoryReview,
    sdk: SDKBindings,
    approval: ResolutionApproval,
    *,
    now: datetime,
) -> ResolutionReport:
    """Candidate API: exact Owner approval; one atomic append, never a new BUY.

    Not connected to any CLI. Software tests call this only on synthetic files.
    Every failure requires reopening and inspection; no automatic retry occurs.
    """
    store = StateStore(path, create=False, timeout=0.1, execution=True)
    try:
        header, entries, checkpoint = store.read()
        state = replay_slot(header, entries, checkpoint)
        with LocalClientLease(header["binding"]["client_id"]) as lease:
            if "resolution" in state:
                resolution = state["resolution"]
                require(
                    resolution["approval"] == asdict(approval)
                    and resolution["content"]["history"] == _history_content(history),
                    "presend_resolution_conflict",
                )
                return ResolutionReport(
                    "ALREADY_CLOSED", "presend_no_second_release", digest(resolution["content"])
                )
            content = _candidate(store, history, sdk, now)
            _approval(approval, digest(content), "CLOSE_PRESEND", now)
            lease.check()
            _no_native(path)
            resolution = {"content": content, "approval": asdict(approval), "closed_at": now}
            changes = {
                "status": "CLOSED_PRESEND",
                "reserved_cash": Decimal(0),
                "reserved_fees": Decimal(0),
                "approval_consumed": True,
                "recovery_only": True,
                "resolution": resolution,
            }
            store.append(
                "RECOVERY", {"event": "close_presend", "_state_changes": changes}, state | changes
            )
            return ResolutionReport(
                "CLOSED_PRESEND", "presend_retired_no_execution", digest(content)
            )
    finally:
        store.close()


def successor_content(
    state: dict, proposal: BuyProposal, *, financial_profile: str | None = None
) -> dict:
    proposal.validate()
    require("resolution" in state and "successor" not in state, "presend_successor_unavailable")
    original = state["resolution"]
    from alphaforge.ibkr.paper_buy_financial import FUNCTIONAL_PROFILE
    from alphaforge.ibkr.paper_local_recovery import PROFILE as LOCAL_PROFILE

    local = original["content"]["profile"] == LOCAL_PROFILE
    if local:
        require(financial_profile == FUNCTIONAL_PROFILE, "local_recovery_functional_only")
    account = (
        original["content"]["local_evidence"]["account"]
        if local
        else original["content"]["history"]["account"]
    )
    session, key = original["content"]["retired_identity"]
    require(
        proposal.account == account
        and proposal.client_id == original["content"]["client_id"]
        and proposal.session != session
        and proposal.key != key,
        "presend_successor_identity",
    )
    return {
        "profile": LOCAL_PROFILE if local else PROFILE,
        "purpose": "CLAIM_SUCCESSOR",
        "resolution_sha256": digest(original),
        "proposal": proposal.content(),
        **({"financial_profile": FUNCTIONAL_PROFILE} if local else {}),
    }


def claim_successor(
    path: Path, proposal: BuyProposal, approval: ResolutionApproval, *, now: datetime
) -> ResolutionReport:
    """Reserve exactly one new identity in the original Slot; grants no send path.

    A later launcher must validate this same durable claim and consume its own
    fresh exact runtime consent. This candidate intentionally has no such issuer.
    """
    store = StateStore(path, create=False, timeout=0.1, execution=True)
    try:
        header, entries, checkpoint = store.read()
        state = replay_slot(header, entries, checkpoint)
        with LocalClientLease(header["binding"]["client_id"]) as lease:
            _no_native(path)
            content = successor_content(state, proposal)
            _approval(approval, digest(content), "CLAIM_SUCCESSOR", now)
            previous = state["resolution"]["approval"]
            require(
                approval.nonce != previous["nonce"]
                and approval.approved_at > state["resolution"]["closed_at"],
                "presend_successor_fresh_approval",
            )
            lease.check()
            claim = {"content": content, "approval": asdict(approval), "claimed_at": now}
            changes = {"successor": claim}
            store.append(
                "RECOVERY", {"event": "claim_successor", "_state_changes": changes}, state | changes
            )
            return ResolutionReport(
                "SUCCESSOR_CLAIMED_EXECUTION_DISABLED",
                "presend_no_launcher_authority",
                digest(content),
            )
    finally:
        store.close()


def replay_resolution(header: dict, entries: tuple, state: dict, payload: dict) -> dict:
    """Closed transition grammar for recovery; never trust arbitrary state patches."""
    if payload.get("event") == "close_local_presend":
        from alphaforge.ibkr.paper_local_recovery import replay_local_resolution

        return replay_local_resolution(header, entries, state, payload)
    require(set(payload) == {"event", "_state_changes"}, "presend_transition")
    changes = payload["_state_changes"]
    if payload["event"] == "close_presend":
        require("resolution" not in state and len(entries) == 1, "presend_duplicate_resolution")
        require(
            state["transmission"] == "NOT_SENT"
            and state["status"] == "CONFLICT"
            and state["approval_consumed"] is False
            and state["broker_acknowledged"] is False
            and state["order_id"] is None,
            "presend_unsafe_resolution",
        )
        resolution = changes["resolution"]
        require(set(resolution) == {"content", "approval", "closed_at"}, "presend_resolution_shape")
        content = resolution["content"]
        require(
            set(content)
            == {
                "profile",
                "slot_sha256",
                "history",
                "retired_identity",
                "client_id",
                "reserved_cash",
                "reserved_fees",
            },
            "presend_resolution_content",
        )
        require(
            content["profile"] == PROFILE
            and content["slot_sha256"] == digest((header, entries, state))
            and content["reserved_cash"] == state["reserved_cash"]
            and content["reserved_fees"] == state["reserved_fees"]
            and content["client_id"] == header["binding"]["client_id"]
            and content["retired_identity"]
            == (header["proposal"]["session"], header["proposal"]["key"]),
            "presend_resolution_binding",
        )
        _approval(
            ResolutionApproval(**resolution["approval"]),
            digest(content),
            "CLOSE_PRESEND",
            resolution["closed_at"],
        )
        history_content = content["history"]
        history = HistoryReview(
            **(
                history_content
                | {
                    "originals": tuple(bytes.fromhex(raw) for raw in history_content["originals"]),
                    "manifest": bytes.fromhex(history_content["manifest"]),
                }
            )
        )
        wire_tail = entries[0][1]["wire"][-1]
        callback_tail = entries[0][1]["callbacks"][-1]
        elapsed_ns = callback_tail["received_ns"] - wire_tail["acquired_ns"]
        require(0 <= elapsed_ns <= 60_000_000_000, "presend_teardown_clock")
        through = datetime.fromisoformat(wire_tail["acquired_utc"]) + timedelta(
            microseconds=(elapsed_ns + 999) // 1000
        )
        require(
            _history(history, header, through, resolution["closed_at"]) == history_content,
            "presend_history_replay",
        )
        expected = {
            "status": "CLOSED_PRESEND",
            "reserved_cash": Decimal(0),
            "reserved_fees": Decimal(0),
            "approval_consumed": True,
            "recovery_only": True,
            "resolution": resolution,
        }
    else:
        require(
            payload["event"] == "claim_successor" and set(changes) == {"successor"},
            "presend_transition",
        )
        from alphaforge.ibkr.paper_buy_presend_evidence import proposal_from_content

        claim = changes["successor"]
        require(set(claim) == {"content", "approval", "claimed_at"}, "presend_successor_shape")
        expected_content = successor_content(
            state,
            proposal_from_content(claim["content"]["proposal"]),
            financial_profile=claim["content"].get("financial_profile"),
        )
        require(claim["content"] == expected_content, "presend_successor_binding")
        approval = ResolutionApproval(**claim["approval"])
        _approval(approval, digest(expected_content), "CLAIM_SUCCESSOR", claim["claimed_at"])
        require(
            approval.nonce != state["resolution"]["approval"]["nonce"]
            and approval.approved_at > state["resolution"]["closed_at"],
            "presend_successor_fresh_approval",
        )
        expected = {"successor": claim}
    require(dumps(changes) == dumps(expected), "presend_transition_changes")
    return state | expected
