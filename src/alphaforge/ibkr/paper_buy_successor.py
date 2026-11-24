"""One fresh attempt in the original canonical journal, using the unchanged BUY core."""

import uuid
from dataclasses import asdict
from datetime import datetime, timedelta
from pathlib import Path

from alphaforge.ibkr.observations import require
from alphaforge.ibkr.paper_buy import PaperBuySlot, RuntimeBinding, digest, replay_slot
from alphaforge.ibkr.paper_buy_financial import PROFILE as STRICT_FINANCIAL_PROFILE
from alphaforge.ibkr.paper_buy_financial import BuyProposal
from alphaforge.ibkr.paper_buy_presend import (
    ResolutionApproval,
    _no_native,
    replay_resolution,
    successor_content,
)
from alphaforge.ibkr.paper_buy_presend_evidence import proposal_from_content
from alphaforge.ibkr.runtime_lease import LocalClientLease
from alphaforge.paper.codec import dumps
from alphaforge.paper.models import utc
from alphaforge.paper.storage import StateStore


class _AttemptStore:
    """Adapt core commits into the original journal; no second Slot or reset."""

    def __init__(self, store: StateStore, root_state: dict, prefix: tuple) -> None:
        self.store, self.root_state = store, root_state
        self.prefix = prefix
        self.path = store.path
        self._failed = False

    def assert_revision(self) -> None:
        require(not self._failed, "successor_store_fenced")
        self.store.assert_revision()

    def append(self, kind: str, payload: dict, state: dict) -> None:
        require(not self._failed, "successor_store_fenced")
        require(kind in {"PREPARED", "BROKER"}, "successor_core_kind")
        attempt = self.root_state["successor_attempt"] | {"state": state}
        changes = {"successor_attempt": attempt}
        event = {
            "event": "successor_core",
            "kind": kind,
            "payload": payload,
            "_state_changes": changes,
        }
        updated = replay_successor(self.root_state, event, self.prefix)
        # Fence before the durable operation. An interruption after its return or
        # between the following assignments must also prohibit stale cleanup.
        self._failed = True
        self.store.append("RECOVERY", event, updated)
        self.root_state = updated
        self.prefix += (("RECOVERY", event),)
        self._failed = False

    def close(self) -> None:
        self.store.close()


def start_successor(
    path: Path,
    proposal: BuyProposal,
    binding: RuntimeBinding,
    lease: LocalClientLease,
    *,
    consent_at: datetime,
    clock,
    monotonic,
    financial_profile: str = STRICT_FINANCIAL_PROFILE,
) -> PaperBuySlot:
    """Private issuer handoff immediately after fresh controlling-TTY consents.

    No approval-file parser or resume entry. Claim and initial reservation are one
    durable append, before constructing a transport. A crash consumes the attempt.
    """
    lease.check()
    require(
        binding.lease_epoch == lease.epoch and proposal.client_id == lease.client_id,
        "successor_lease_binding",
    )
    utc(consent_at)
    store = StateStore(path, create=False, timeout=0.1, execution=True)
    try:
        header, entries, checkpoint = store.read()
        state = replay_slot(header, entries, checkpoint)
        _no_native(path)
        content = successor_content(state, proposal, financial_profile=financial_profile)
        slot = PaperBuySlot._prepare(
            proposal, binding, clock=clock, monotonic=monotonic, financial_profile=financial_profile
        )
        now = slot.state["created_at"]
        require(consent_at <= now < consent_at + timedelta(seconds=5), "successor_consent_expired")
        require(consent_at > state["resolution"]["closed_at"], "successor_consent_not_fresh")
        approval = ResolutionApproval(
            digest(content),
            uuid.uuid4().hex,
            consent_at,
            consent_at + timedelta(seconds=5),
            "CLAIM_SUCCESSOR",
        )
        claim = {"content": content, "approval": asdict(approval), "claimed_at": now}
        attempt = {"header": slot._header, "state": slot.state}
        changes = {"successor": claim, "successor_attempt": attempt}
        event = {"event": "successor_start", "_state_changes": changes}
        updated = replay_successor(state, event, entries)
        lease.check()
        store.append("RECOVERY", event, updated)
        slot._store = _AttemptStore(store, updated, entries + (("RECOVERY", event),))
        return slot
    except BaseException:
        store.close()
        raise


def replay_successor(state: dict, payload: dict, prefix: tuple) -> dict:
    """Verify original retirement, exact fresh claim, and every core transition."""
    changes = payload["_state_changes"]
    if payload["event"] == "successor_start":
        require(
            set(payload) == {"event", "_state_changes"}
            and set(changes) == {"successor", "successor_attempt"}
            and "successor_attempt" not in state,
            "successor_start_shape",
        )
        # Reuse the accepted fresh-identity/approval/one-claim transition grammar.
        claimed = replay_resolution(
            {},
            (),
            state,
            {
                "event": "claim_successor",
                "_state_changes": {"successor": changes["successor"]},
            },
        )
        attempt = changes["successor_attempt"]
        require(set(attempt) == {"header", "state"}, "successor_attempt_shape")
        header, initial = attempt["header"], attempt["state"]
        require(
            set(header)
            in (
                {"profile", "proposal", "binding", "initial_state"},
                {"profile", "proposal", "binding", "initial_state", "financial_profile"},
            ),
            "successor_header_shape",
        )
        proposal = proposal_from_content(header["proposal"])
        from alphaforge.ibkr.paper_local_recovery import PROFILE as LOCAL_PROFILE

        if claimed["successor"]["content"]["profile"] == LOCAL_PROFILE:
            require(
                header.get("financial_profile")
                == claimed["successor"]["content"]["financial_profile"],
                "local_recovery_functional_only",
            )
        RuntimeBinding(**header["binding"]).validate(proposal)
        require(
            header["proposal"] == claimed["successor"]["content"]["proposal"],
            "successor_proposal_binding",
        )
        now = initial["created_at"]
        utc(now)
        require(now == claimed["successor"]["claimed_at"], "successor_start_time")
        expected = {
            "orders": (),
            "transmission": "NOT_SENT",
            "status": "NOT_SENT",
            "reserved_cash": proposal.limit,
            "reserved_fees": proposal.fee_budget,
            "broker_acknowledged": False,
            "approval_consumed": False,
            "order_id": None,
            "created_at": now,
            "evidence": (),
            "recovery_only": False,
        }
        require(
            dumps(initial) == dumps(expected) and dumps(header["initial_state"]) == dumps(expected),
            "successor_initial_state",
        )
        replay_slot(header, (), initial)
        return claimed | {"successor_attempt": attempt}
    require(
        payload["event"] == "successor_core"
        and set(payload) == {"event", "kind", "payload", "_state_changes"}
        and set(changes) == {"successor_attempt"}
        and "successor_attempt" in state,
        "successor_core_shape",
    )
    attempt = changes["successor_attempt"]
    require(
        set(attempt) == {"header", "state"}
        and dumps(attempt["header"]) == dumps(state["successor_attempt"]["header"]),
        "successor_header_changed",
    )
    require(payload["kind"] in {"PREPARED", "BROKER"}, "successor_core_kind")
    entries = tuple(
        (item["kind"], item["payload"])
        for kind, item in prefix
        if kind == "RECOVERY" and item.get("event") == "successor_core"
    )
    entries += ((payload["kind"], payload["payload"]),)
    replay_slot(attempt["header"], entries, attempt["state"])
    return state | {"successor_attempt": attempt}
