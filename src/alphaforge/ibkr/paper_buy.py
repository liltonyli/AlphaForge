"""One durable Paper BUY slot. No reconnect, retry, release, SELL or ledger.

Uses the existing StateStore and Stop arbitration. A send declaration commits
before handoff; SQLite and the socket are explicitly NOT atomic. Recovery only
reads and fences. Native evidence and reconciliation remain separate journals.
"""

import hashlib
import os
from collections.abc import Callable
from dataclasses import asdict, dataclass
from datetime import datetime, timedelta
from decimal import Decimal
from pathlib import Path
from threading import RLock

from alphaforge.backtesting.models import decimal_math
from alphaforge.ibkr.observations import require
from alphaforge.ibkr.paper_buy_financial import (
    FUNCTIONAL_PROFILE,
    BuyProposal,
    CashObservation,
    PaperPremises,
    assess_paper_cash,
    profile_terms,
    validate_functional_proposal,
)
from alphaforge.ibkr.paper_buy_financial import (
    PROFILE as STRICT_FINANCIAL_PROFILE,
)
from alphaforge.paper.codec import dumps
from alphaforge.paper.dispatch_control import DispatchControl
from alphaforge.paper.models import amount, utc
from alphaforge.paper.storage import StateStore

PROFILE = "ibkr-paper-buy-slot-v1"


def digest(value: object) -> str:
    return hashlib.sha256(dumps(value).encode()).hexdigest()


@dataclass(frozen=True)
class RuntimeBinding:
    account: str
    client_id: int
    session: str
    lease_epoch: str
    source_sha256: str
    deployment_sha256: str
    environment: str

    def validate(self, proposal: BuyProposal) -> None:
        require(type(self) is RuntimeBinding and self.environment == "PAPER", "buy_paper_only")
        require(
            (self.account, self.client_id, self.session)
            == (proposal.account, proposal.client_id, proposal.session),
            "buy_runtime_binding",
        )
        require(type(self.lease_epoch) is str and len(self.lease_epoch) == 32, "buy_lease")
        for value in (self.source_sha256, self.deployment_sha256):
            require(
                type(value) is str
                and len(value) == 64
                and all(c in "0123456789abcdef" for c in value),
                "buy_deployment",
            )


@dataclass(frozen=True)
class QuoteObservation:
    contract_id: int
    bid: Decimal
    ask: Decimal
    observed_at: datetime
    source_sha256: str

    @decimal_math
    def validate(self, proposal: BuyProposal, now: datetime) -> None:
        utc(self.observed_at)
        require(self.contract_id == proposal.contract.con_id, "buy_quote_contract")
        require(timedelta(0) <= now - self.observed_at < timedelta(seconds=30), "buy_quote_stale")
        amount(self.bid, positive=True)
        amount(self.ask, positive=True)
        require(
            self.bid <= self.ask and proposal.limit <= self.ask * Decimal("1.01"), "buy_quote_risk"
        )
        require(
            type(self.source_sha256) is str
            and len(self.source_sha256) == 64
            and all(c in "0123456789abcdef" for c in self.source_sha256),
            "buy_quote_source",
        )


@dataclass(frozen=True)
class OwnerApproval:
    """Exact per-order consent, issued by the separate controlling-terminal path.

    Content equality is not human authentication. Arbitrary Python is outside
    the trusted single-owner deployment model; no JSON approval import exists.
    """

    content_sha256: str
    approved_at: datetime
    expires_at: datetime


class PaperBuySlot:
    @classmethod
    def create(
        cls,
        path: Path,
        proposal: BuyProposal,
        binding: RuntimeBinding,
        *,
        clock: Callable[[], datetime],
        monotonic: Callable[[], int],
        financial_profile: str = STRICT_FINANCIAL_PROFILE,
    ):
        self = cls._prepare(
            proposal, binding, clock=clock, monotonic=monotonic, financial_profile=financial_profile
        )
        try:
            self._store = StateStore(path, create=True, timeout=0.1, execution=True)
            self._store.initialize(self._header, self._state)
            fd = os.open(path.parent, os.O_RDONLY | os.O_DIRECTORY)
            try:
                os.fsync(fd)
            finally:
                os.close(fd)
            return self
        except BaseException:
            if self._store is not None:
                self._store.close()
            raise

    @classmethod
    def _prepare(
        cls,
        proposal: BuyProposal,
        binding: RuntimeBinding,
        *,
        clock: Callable[[], datetime],
        monotonic: Callable[[], int],
        financial_profile: str = STRICT_FINANCIAL_PROFILE,
    ):
        """Shared fresh in-memory core; persistence owners must bind before use."""
        proposal.validate()
        profile_terms(financial_profile)
        if financial_profile == FUNCTIONAL_PROFILE:
            validate_functional_proposal(proposal)
        binding.validate(proposal)
        self = cls.__new__(cls)
        self._store = None
        self._lock = RLock()
        self._control = DispatchControl()
        self._clock, self._mono = clock, monotonic
        self._last = None
        self._pid = os.getpid()
        self._proposal, self._binding = proposal, binding
        self._financial_profile = financial_profile
        self._approval = None
        self._attempted = False
        self._closed = False
        now, _ = self._sample()
        self._header = {
            "profile": PROFILE,
            "proposal": proposal.content(),
            "binding": asdict(binding),
        }
        if financial_profile == FUNCTIONAL_PROFILE:
            self._header["financial_profile"] = financial_profile
        self._state = {
            "orders": (),
            "transmission": "NOT_SENT",
            "status": "NOT_SENT",
            "reserved_cash": proposal.limit,
            "broker_acknowledged": False,
            "reserved_fees": proposal.fee_budget,
            "approval_consumed": False,
            "order_id": None,
            "created_at": now,
            "evidence": (),
            "recovery_only": False,
        }
        self._header["initial_state"] = self._state.copy()
        return self

    def _sample(self) -> tuple[datetime, int]:
        require(os.getpid() == self._pid and not self._closed, "buy_process_or_closed")
        now, ns = self._clock(), self._mono()
        utc(now)
        require(type(ns) is int and ns >= 0, "buy_clock")
        if self._last is not None:
            at, previous = self._last
            elapsed = (now - at) // timedelta(microseconds=1) * 1000
            require(
                now >= at and ns >= previous and abs(elapsed - (ns - previous)) <= 1_000_000,
                "buy_clock",
            )
        self._last = now, ns
        return now, ns

    def review(
        self,
        observation: CashObservation,
        premises: PaperPremises,
        quote: QuoteObservation,
        order_id: int,
        known_order_ids: tuple[int, ...],
    ) -> dict:
        now, _ = self._sample()
        require(
            self._financial_profile
            == self._header.get("financial_profile", STRICT_FINANCIAL_PROFILE),
            "buy_profile_changed",
        )
        self._store.assert_revision()
        self._binding.validate(self._proposal)
        require(
            type(order_id) is int
            and order_id > 0
            and type(known_order_ids) is tuple
            and all(type(v) is int and v >= 0 for v in known_order_ids)
            and order_id > max(known_order_ids, default=-1),
            "buy_order_id_conflict",
        )
        if self._financial_profile == FUNCTIONAL_PROFILE:
            from alphaforge.ibkr.paper_functional_acceptance import require_rth

            require_rth(now)
        quote.validate(self._proposal, now)
        financial = assess_paper_cash(
            self._proposal,
            observation,
            premises,
            retained_reservations=Decimal(0),
            now=now,
            profile=self._financial_profile,
        )
        # This slot's own reservation is included in planned_debit, not subtracted twice.
        # The fixed database path is exclusive and any existing file denies creation.
        review = {
            "profile": PROFILE,
            "binding": asdict(self._binding),
            "proposal": self._proposal.content(),
            "order_id": order_id,
            "order_terms": {
                "action": "BUY",
                "orderType": "LMT",
                "tif": "DAY",
                "outsideRth": False,
                "transmit": True,
            },
            "financial": asdict(financial),
            "quote": asdict(quote),
            "d2_proof": "INDETERMINATE",
            "d4_proof": "INDETERMINATE",
            "fee_semantics": "NOT_A_FEE_UPPER_BOUND",
        }

        if self._financial_profile == FUNCTIONAL_PROFILE:
            review.update(
                financial_profile=FUNCTIONAL_PROFILE,
                acceptance_scope="PAPER_FUNCTIONAL_ONLY",
                settlement_status="NOT_VERIFIED",
                financing_status="NOT_VERIFIED",
                strict_contract_pass=False,
                native_funds=observation.summary,
                funding_semantics="CURRENT_NATIVE_CAPACITY_ONLY_NOT_SETTLED_CASH",
            )
        return review

    def approve(self, review: dict, approval: OwnerApproval) -> None:
        with self._lock:
            now, ns = self._sample()
            require(self._approval is None and not self._attempted, "buy_approval_used")
            require(
                type(approval) is OwnerApproval and approval.content_sha256 == digest(review),
                "buy_approval_content",
            )
            utc(approval.approved_at)
            utc(approval.expires_at)
            require(
                approval.approved_at
                <= now
                < approval.expires_at
                <= approval.approved_at + timedelta(seconds=15),
                "buy_approval_expired",
            )
            require(
                approval.expires_at <= review["financial"]["expires_at"]
                and approval.expires_at <= review["quote"]["observed_at"] + timedelta(seconds=30),
                "buy_approval_outlives_evidence",
            )
            self._approval = approval
            self._approval_ns = ns + (approval.expires_at - now) // timedelta(microseconds=1) * 1000
            self._commit(
                "PREPARED",
                {"review": review, "approval": asdict(approval)},
                order_id=review["order_id"],
            )
            require(self._control.rearm(self._control.status[0]), "buy_killed")

    def dispatch(self, review: Callable[[], dict], send: Callable[[int], None]) -> None:
        """Only the owned issuer supplies these callbacks; no public transport factory.

        The Stop/admit decision linearizes handoff. A Stop winning afterwards
        cannot recall bytes already admitted; outcome remains potentially sent.
        """
        with self._lock:
            require(not self._attempted and self._approval is not None, "buy_unapproved_or_used")
            self._attempted = True  # Any failure consumes this process's attempt.
            try:
                current = review()
                self._check_approval(current)
                self._commit(
                    "BROKER",
                    {"event": "send_declaration", "review": current},
                    transmission="POTENTIALLY_SENT",
                    status="UNKNOWN",
                    approval_consumed=True,
                )
                # Revalidate after durable I/O, immediately before shared Stop arbitration.
                self._check_approval(review())
                require(self._control.admit(self._proposal.key)[3], "buy_killed")
                send(self._state["order_id"])
                # Socket return is NOT a broker acknowledgment or a fill.
                self._commit("BROKER", {"event": "socket_returned"})
            except BaseException:
                self._control.fence()
                raise

    def _check_approval(self, review: dict) -> None:
        now, ns = self._sample()
        self._store.assert_revision()
        if self._financial_profile == FUNCTIONAL_PROFILE:
            from alphaforge.ibkr.paper_functional_acceptance import require_rth

            require_rth(now)
        require(self._approval.content_sha256 == digest(review), "buy_approval_changed")
        require(now < self._approval.expires_at and ns < self._approval_ns, "buy_approval_expired")

    def _commit(self, kind: str, payload: dict, **changes) -> None:
        state = {**self._state, **changes}
        self._store.append(kind, {**payload, "_state_changes": changes}, state)
        self._state = state

    def record_evidence(
        self, evidence: dict, *, status: str = "UNKNOWN", broker_acknowledged: bool = False
    ) -> None:
        with self._lock:
            require(
                status
                in {
                    "UNKNOWN",
                    "OPEN/PENDING",
                    "PARTIAL",
                    "FILLED_FEES_PENDING",
                    "FILLED_OBSERVED",
                    "REJECTED_OR_CANCELLED",
                    "CONFLICT",
                },
                "buy_status",
            )
            # Reservations NEVER change here, including after a matching reconciliation.
            self._commit(
                "BROKER",
                evidence,
                status=status,
                broker_acknowledged=self._state["broker_acknowledged"] or broker_acknowledged,
                evidence=self._state["evidence"] + (digest(evidence),),
            )

    def stop(self) -> None:
        self._control.fence()

    @property
    def state(self) -> dict:
        from copy import deepcopy

        return deepcopy(self._state)

    def close(self) -> None:
        self.stop()
        self._closed = True
        self._store.close()


def replay_slot(header: dict, entries: tuple, state: dict) -> dict:
    """Shared journal/checkpoint validation; resolution is a closed append grammar."""
    require(header.get("profile") == PROFILE and bool(state), "buy_recovery_profile")
    financial_profile = header.get("financial_profile", STRICT_FINANCIAL_PROFILE)
    profile_terms(financial_profile)
    if financial_profile == FUNCTIONAL_PROFILE:
        from alphaforge.ibkr.paper_buy_presend_evidence import proposal_from_content

        validate_functional_proposal(proposal_from_content(header["proposal"]))
    projected = header["initial_state"].copy()
    prefix = ()
    for kind, payload in entries:
        if kind == "RECOVERY":
            if payload.get("event") in {"successor_start", "successor_core"}:
                from alphaforge.ibkr.paper_buy_successor import replay_successor

                projected = replay_successor(projected, payload, prefix)
            else:
                from alphaforge.ibkr.paper_buy_presend import replay_resolution

                projected = replay_resolution(header, prefix, projected, payload)
        else:
            require("resolution" not in projected, "buy_retired_slot")
            require(
                kind in {"PREPARED", "BROKER"} and type(payload.get("_state_changes")) is dict,
                "buy_recovery_transition",
            )
            require(
                not {"resolution", "successor"}.intersection(payload["_state_changes"]),
                "buy_recovery_transition",
            )
            if "review" in payload:
                review = payload["review"]
                require(
                    review.get("financial_profile", STRICT_FINANCIAL_PROFILE) == financial_profile,
                    "buy_profile_changed",
                )
                if financial_profile == FUNCTIONAL_PROFILE:
                    require(
                        review.get("settlement_status") == "NOT_VERIFIED"
                        and review.get("financing_status") == "NOT_VERIFIED"
                        and review.get("strict_contract_pass") is False,
                        "functional_claims",
                    )
            projected.update(payload["_state_changes"])
            require(
                projected["reserved_cash"] == header["initial_state"]["reserved_cash"]
                and projected["reserved_fees"] == header["initial_state"]["reserved_fees"],
                "buy_recovery_reservation",
            )
        prefix += ((kind, payload),)
    require(dumps(projected) == dumps(state), "buy_recovery_checkpoint")
    declared = any(
        kind == "BROKER" and payload.get("event") == "send_declaration" for kind, payload in entries
    )
    require(
        (state["transmission"] == "POTENTIALLY_SENT") == declared,
        "buy_recovery_declaration_conflict",
    )
    return projected


def recover_slot(path: Path) -> dict:
    """Read-only application API; every original or resolved identity stays fenced."""
    store = StateStore(path, create=False, timeout=0.1, execution=True)
    try:
        header, entries, checkpoint = store.read()
        state = replay_slot(header, entries, checkpoint)
        effective_header = state.get("successor_attempt", {}).get("header", header)
        labels = {}
        if (
            state.get("resolution", {}).get("content", {}).get("profile")
            == "paper-local-presend-recovery-v1"
        ):
            labels.update(
                recovery_profile="paper-local-presend-recovery-v1",
                broker_history_status="NOT_VERIFIED",
                strict_history_policy_pass=False,
                allowed_successor_profile=FUNCTIONAL_PROFILE,
            )
        if effective_header.get("financial_profile") == FUNCTIONAL_PROFILE:
            labels |= {
                "financial_profile": FUNCTIONAL_PROFILE,
                "settlement_status": "NOT_VERIFIED",
                "financing_status": "NOT_VERIFIED",
                "strict_contract_pass": False,
            }
        if "successor_attempt" in state:
            active = state["successor_attempt"]["state"]
            return {
                **state,
                **active,
                **labels,
                "original_status": state["status"],
                "original_reservation_released": True,
                "recovery_only": True,
                "execution_authorized": False,
                "reservation_released": False,
                "successor_execution_authorized": False,
            }
        return {
            **state,
            **labels,
            "recovery_only": True,
            "execution_authorized": False,
            "reservation_released": "resolution" in state,
            "successor_execution_authorized": False,
        }
    finally:
        store.close()
