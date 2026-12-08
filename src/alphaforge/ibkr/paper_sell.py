"""Single fixed Paper SELL attempt. Admission, durable approval and physical-write fence."""

import os
import re
from contextlib import contextmanager
from dataclasses import asdict, dataclass, field
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from pathlib import Path
from threading import Lock
from time import monotonic_ns

from alphaforge.backtesting.models import OrderRequest, Side, decimal_math
from alphaforge.ibkr.execution_evidence import NativeContract
from alphaforge.ibkr.observations import require
from alphaforge.ibkr.paper_buy import OwnerApproval, RuntimeBinding, digest
from alphaforge.ibkr.paper_functional_acceptance import require_rth
from alphaforge.ibkr.paper_sell_history import HISTORY, SPY, BuyLink
from alphaforge.paper.dispatch_control import DispatchControl
from alphaforge.paper.models import Holding, OrderIntent, PaperLimits, Quote, amount, utc
from alphaforge.paper.risk import check_projection
from alphaforge.paper.storage import StateStore, release_after

PROFILE = "ibkr-paper-sell-v1"
PREMISES = (
    "I verified the current Paper TWS login/account and loopback port 7497. "
    "API write permission was separately authorized.",
    "I verified custody, previous hashes of the Broker export and quiescent successor copy, "
    "New York Flex reporting time, synchronized clock and the historical local runtime.",
    "I inspected all accounts, clients, manual/mobile orders, algos, allocations, pending "
    "instructions and local journals. I am the sole operator through the final write.",
    "Since this BUY there was no other trade, transfer, adjustment, reset, correction or "
    "external activity affecting this share. The original cash/fee reservation remains held.",
    "No hidden or unreported claim exists. I entered all other committed or uncertain share "
    "reservations. I will stop if exclusive operation or my knowledge changes.",
    "reqPositions and reqAllOpenOrders are bounded snapshots. Neither they nor a client lease "
    "establish global exclusion. Fees are a planning allowance and may change.",
)


@dataclass(frozen=True)
class SellProposal:
    account: str
    client_id: int
    session: str
    key: str
    limit: Decimal
    fee_budget: Decimal
    contract: NativeContract = field(default=SPY, init=False)
    quantity: int = field(default=1, init=False)

    def validate(self, link: BuyLink):
        require(
            type(self) is SellProposal and self.contract == SPY and self.quantity == 1, "sell_scope"
        )
        require(
            self.account == link.account
            and type(self.client_id) is int
            and self.client_id == link.client_id
            and self.client_id > 0,
            "sell_binding",
        )
        require(
            all(re.fullmatch(r"[a-f0-9]{32}", x) for x in (self.session, self.key))
            and len({self.key, self.session, link.order_ref, link.session}) == 4,
            "sell_fresh_identity",
        )
        amount(self.limit, positive=True, tick="price")
        amount(self.fee_budget, positive=True, tick="cent")


@dataclass(frozen=True)
class Snapshot:
    account: str
    client_id: int
    session: str
    position: Decimal
    open_order_ids: tuple[int, ...]
    available_funds: Decimal
    bid: Decimal
    ask: Decimal
    started_at: datetime
    quote_at: datetime
    source_sha256: str


@decimal_math
def assess(
    p: SellProposal,
    link: BuyLink,
    snap: Snapshot,
    reserved: Decimal,
    now: datetime,
    *,
    held_fees=Decimal(0),
) -> dict:
    p.validate(link)
    amount(held_fees)
    return assess_sell_inventory(
        p, snap, reserved, now, link.cash_held + link.fees_held + held_fees
    )


@decimal_math
def assess_sell_inventory(p, snap: Snapshot, reserved: Decimal, now: datetime, retained: Decimal):
    """Shared one-share risk arithmetic after the caller binds its inventory provenance."""
    require_rth(now)
    utc(snap.started_at)
    utc(snap.quote_at)
    require(
        (snap.account, snap.client_id, snap.session) == (p.account, p.client_id, p.session),
        "sell_snapshot_binding",
    )
    require(re.fullmatch(r"[0-9a-f]{64}", snap.source_sha256), "sell_snapshot_source")
    require(
        snap.started_at <= snap.quote_at <= now < snap.started_at + timedelta(seconds=60)
        and now < snap.quote_at + timedelta(seconds=30),
        "sell_stale_snapshot",
    )
    require(
        type(snap.position) is Decimal and snap.position == 1 and snap.open_order_ids == (),
        "sell_inventory_conflict",
    )
    amount(reserved)
    available = snap.position - reserved
    require(available >= p.quantity, "sell_reserved_or_unknown")
    for v in (snap.bid, snap.ask):
        amount(v, positive=True)
    require(snap.bid <= snap.ask and p.limit >= snap.bid * Decimal("0.99"), "sell_limit_risk")
    # AvailableFunds is observed capacity. Deduct the original held cash and fee claims
    # conservatively. Never credit expected sale proceeds or release the BUY reservation.
    amount(snap.available_funds)
    amount(retained)
    capacity = snap.available_funds - retained
    ceiling = Decimal(2000)
    limits = PaperLimits(ceiling, ceiling, ceiling, ("SPY",), timedelta(seconds=30))
    check_projection(
        OrderIntent(OrderRequest("SPY", Side.SELL, 1), p.limit, p.fee_budget),
        limits,
        positions=(Holding("SPY", 1),),
        quotations=(Quote("SPY", snap.bid, snap.quote_at),),
        pending=(),
        buying_power=capacity,
        equity=Decimal(0),
    )
    return {
        "position": snap.position,
        "other_reserved_shares": reserved,
        "available_before_this_sell": available,
        "observed_funds_less_retained_buy": capacity,
        "minimum_limit": p.limit,
        "fee_allowance": p.fee_budget,
    }


class SellSlot:
    def __init__(self, root: Path, p: SellProposal, link: BuyLink, binding: RuntimeBinding):
        p.validate(link)
        binding.validate(p)
        self._initialize_fences()
        self.state = self._claimed_state(p.fee_budget)
        self.store = StateStore(root / "sell.sqlite3", create=True, timeout=0.1, execution=True)
        try:
            self.store.initialize(
                {
                    "profile": PROFILE,
                    "binding": asdict(binding),
                    "proposal": asdict(p),
                    "buy_link": asdict(link),
                    **HISTORY,
                },
                self.state,
            )
            fd = os.open(root, os.O_RDONLY | os.O_DIRECTORY)
            try:
                os.fsync(fd)
            finally:
                os.close(fd)
        except BaseException:
            self.store.close()
            raise

    def _initialize_fences(self):
        self.control = DispatchControl()
        self.write_lock = Lock()
        self.storage_fenced = False
        self.approval = None
        self.last = None
        self.pid = os.getpid()

    def _claimed_state(self, fees):
        return {
            "orders": (),
            "created_at": self.now(),
            "phase": "CLAIMED",
            "status": "NOT_SENT",
            "transmission": "NOT_SENT",
            "approval_consumed": False,
            "reserved_shares": 1,
            "reserved_fees": fees,
            "broker_acknowledged": False,
            "retry_authorized": False,
        }

    def now(self):
        now, ns = datetime.now(UTC), monotonic_ns()
        require(os.getpid() == self.pid, "sell_process_changed")
        if self.last:
            at, previous = self.last
            elapsed = (now - at) // timedelta(microseconds=1) * 1000
            require(
                now >= at and ns >= previous and abs(ns - previous - elapsed) <= 1_000_000,
                "sell_clock",
            )
        self.last = now, ns
        return now

    def commit(self, kind, event, **changes):
        require(not self.storage_fenced, "sell_uncertain_commit")
        self.storage_fenced = True
        state = self.state | changes
        self.store.append(kind, event, state)
        self.state = state
        self.storage_fenced = False

    def approve(self, review, approval: OwnerApproval, *, accepted_ns=None, expires_ns=None):
        now = self.now()
        require(
            self.state["phase"] == "CLAIMED"
            and approval.content_sha256 == digest(review)
            and approval.approved_at
            <= now
            < approval.expires_at
            <= approval.approved_at + timedelta(seconds=10)
            and approval.expires_at <= review["expires_at"],
            "sell_approval",
        )
        self.approval = approval
        self.expires_ns = (
            self.last[1] + (approval.expires_at - now) // timedelta(microseconds=1) * 1000
        )
        evidence = {"review": review, "approval": asdict(approval)}
        if accepted_ns is not None:
            require(accepted_ns <= self.last[1] < expires_ns, "sell_approval_expired")
            self.expires_ns = min(self.expires_ns, expires_ns)
            evidence.update(accepted_ns=accepted_ns, expires_ns=self.expires_ns)
        self.commit("PREPARED", evidence, phase="APPROVED")
        require(self.control.rearm(0), "sell_killed")

    def check(self, review):
        self.store.assert_revision()
        require(
            not self.control.status[1]
            and self.approval
            and digest(review) == self.approval.content_sha256,
            "sell_approval_changed_or_stopped",
        )
        require_rth(self.now())
        self.check_deadline()

    def check_deadline(self):
        now = self.now()
        require(
            self.approval and now < self.approval.expires_at and self.last[1] < self.expires_ns,
            "sell_approval_expired",
        )

    def declare(self, review):
        self.check(review)
        require(
            self.state["phase"] == "APPROVED" and self.control.admit(review["proposal"]["key"])[3],
            "sell_approval_used",
        )
        self.commit(
            "BROKER",
            {"event": "send_declaration", "approved_review": digest(review)},
            phase="DECLARED",
            transmission="POTENTIALLY_SENT",
            status="UNKNOWN",
            approval_consumed=True,
        )

    @contextmanager
    def physical_write(self, check):
        # Shared with Stop through socket.send return, once per physical short write.
        with self.write_lock:
            require(
                self.state["phase"] == "DECLARED" and self.state["approval_consumed"],
                "sell_undeclared",
            )
            check()
            require(not self.control.status[1], "sell_killed")
            # Resample after all blocking work, including ingress inspection. The
            # owner-approved UTC deadline also bounds this session's exact close.
            self.check_deadline()
            yield

    def stop(self):
        self.control.fence()
        with self.write_lock:
            pass  # Wait for an already admitted bounded physical write to finish.

    def record_evidence(self, evidence, *, status="UNKNOWN", broker_acknowledged=False):
        self.commit(
            "BROKER",
            evidence
            | {"lifecycle": {"status": status, "broker_acknowledged": broker_acknowledged}},
            status=status,
            broker_acknowledged=self.state["broker_acknowledged"] or broker_acknowledged,
        )

    def close(self):
        try:
            self.stop()
        finally:
            self.store.close()


@contextmanager
def locked_journal(path: Path):
    import fcntl
    import stat

    from alphaforge.ibkr.paper_buy_workflow import _read_original
    from alphaforge.ibkr.paper_sell_history import require_quiescent

    lock = path.with_name(path.name + ".lock")
    fd = os.open(lock, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK | os.O_CLOEXEC)
    with release_after(os.close, fd):
        info = os.fstat(fd)
        require(
            stat.S_ISREG(info.st_mode)
            and info.st_uid == os.getuid()
            and info.st_nlink == 1
            and stat.S_IMODE(info.st_mode) == 0o600,
            "sell_recovery_lock",
        )
        try:
            fcntl.flock(fd, fcntl.LOCK_SH | fcntl.LOCK_NB)
        except BlockingIOError:
            raise ValueError("sell_active_slot") from None
        require_quiescent(path)
        raw = _read_original(path, max_bytes=64 * 1024 * 1024)

        def check():
            require_quiescent(path)
            require(os.path.samestat(info, lock.lstat()), "sell_recovery_lock_changed")

        check()
        yield raw, check
        check()


@contextmanager
def locked_journal_bytes(path: Path):
    with locked_journal(path) as (raw, _):
        yield raw


def locked_sell_bytes(root: Path):
    return locked_journal_bytes(root / "sell.sqlite3")


def _read_sell_snapshot(root: Path):
    from alphaforge.ibkr.paper_sell_history import read_snapshot

    with locked_sell_bytes(root) as raw:
        return read_snapshot(raw)


def _order_write(wire, reviewed_packet: bytes | None):
    order = [r for r in wire if r["operation"] == "placeOrder"]
    if not order:
        return None
    require(
        reviewed_packet is not None
        and 1 <= len(order) <= 2
        and order[0]["direction"] == "write_begin"
        and order[0]["data"] == ""
        and order[0]["written_bytes"] is None,
        "sell_recovery_write_begin",
    )
    if len(order) == 1:
        return None
    receipt = order[1]
    n = receipt["written_bytes"]
    require(
        receipt["direction"] == "outbound"
        and type(receipt["complete"]) is bool
        and receipt["data"] == reviewed_packet.hex()
        and type(n) is int
        and 0 <= n <= len(reviewed_packet)
        and (not receipt["complete"] or n == len(reviewed_packet))
        and receipt["sequence"] > order[0]["sequence"],
        "sell_recovery_outbound",
    )
    return receipt


def refuse_unanchored_sell() -> None:
    # V1 consumed its only first attempt. Its two BUY input pins survive a
    # rollback of the SELL journal and cannot certify a fresh claim.
    raise ValueError("sell_independent_recovery_anchor_unavailable")


def assess_sell_presend(root: Path) -> dict:
    """Explicit, local read-only assessment for the legacy first SELL."""
    try:
        inspection = inspect_sell(root)
    except Exception:
        # Arbitrary damaged input must produce the same non-authorizing public result.
        return {
            "decision": "NO_GO",
            "reason": "sell_snapshot_unavailable_or_invalid",
            "presend_recovery_eligible": False,
            "successor_authorized": False,
            "sell_authorized": False,
        }
    return inspection | {"decision": "NO_GO", "reason": "independent_recovery_anchor_unavailable"}


def inspect_sell(root: Path) -> dict:
    """Verify quiescent transmission evidence and report the journaled native assessment."""
    header, entries, state, _ = _read_sell_snapshot(root)
    require(
        header["profile"] == PROFILE
        and header["sell_authorized"] is False
        and type(state["reserved_shares"]) is int
        and state["reserved_shares"] == 1
        and state["reserved_fees"] == header["proposal"]["fee_budget"]
        and state["retry_authorized"] is False,
        "sell_recovery_scope",
    )
    phase = "CLAIMED"
    approved = source_prefix = prefix = reviewed_packet = None
    status, acknowledged = "NOT_SENT", False
    started = sealed = assessed = False
    write = None
    for kind, payload in entries:
        event = payload.get("event")
        if kind == "START":
            require(
                not started
                and not sealed
                and phase == "CLAIMED"
                and payload["premises"] == PREMISES
                and payload["reserved"] == 0,
                "sell_recovery_start",
            )
            started = True
        elif kind == "INTERRUPTED":
            require(not sealed and phase == "CLAIMED", "sell_recovery_interrupted")
            sealed = True
        elif kind == "BROKER" and event == "admission_sources":
            require(
                started and not sealed and phase == "CLAIMED" and prefix is None,
                "sell_recovery_sources",
            )
            prefix = {"wire": payload["wire"], "callbacks": payload["callbacks"]}
            _order_write(prefix["wire"], None)
            source_prefix = digest(prefix)
        elif kind == "PREPARED":
            review = payload["review"]
            approved = digest(review)
            require(
                not sealed
                and phase == "CLAIMED"
                and source_prefix
                and review["admission_sources_sha256"] == source_prefix
                and review["proposal"] == header["proposal"]
                and review["binding"] == header["binding"]
                and review["buy_link"] == header["buy_link"]
                and review["history"] == HISTORY
                and review["profile"] == PROFILE
                and review["order_terms"]
                == {
                    "action": "SELL",
                    "orderType": "LMT",
                    "tif": "DAY",
                    "outsideRth": False,
                    "transmit": True,
                }
                and payload["approval"]["content_sha256"] == approved,
                "sell_recovery_approval",
            )
            body = bytes.fromhex(review["order_payload_hex"])
            require(0 < len(body) <= 65536, "sell_recovery_payload")
            reviewed_packet = (len(body) + 4).to_bytes(4, "big") + (203).to_bytes(4, "big") + body
            phase = "APPROVED"
        elif kind == "BROKER" and event == "send_declaration":
            require(
                not sealed and phase == "APPROVED" and payload["approved_review"] == approved,
                "sell_recovery_declaration",
            )
            phase, status = "DECLARED", "UNKNOWN"
        elif kind == "BROKER" and event == "native_packet":
            require(
                not sealed
                and phase == "DECLARED"
                and bytes.fromhex(payload["bytes"])
                and 0 < payload["first_record"] <= payload["last_record"],
                "sell_recovery_unsolicited_packet",
            )
        elif kind == "BROKER" and "wire" in payload:
            require(
                started and not sealed and "callbacks" in payload and "stage" in payload,
                "sell_recovery_final_sources",
            )
            if prefix is not None:
                require(
                    all(payload[k][: len(v)] == v for k, v in prefix.items()),
                    "sell_recovery_source_prefix",
                )
            write = _order_write(payload["wire"], reviewed_packet if phase == "DECLARED" else None)
            sealed = True
        elif kind == "BROKER" and "lifecycle" in payload:
            require(sealed and not assessed and phase == "DECLARED", "sell_recovery_lifecycle")
            status = payload["lifecycle"]["status"]
            acknowledged = payload["lifecycle"]["broker_acknowledged"]
            require(
                type(acknowledged) is bool
                and status
                in {
                    "UNKNOWN",
                    "CONFLICT",
                    "PARTIAL",
                    "FILLED_FEES_PENDING",
                    "FILLED_OBSERVED",
                    "OPEN/PENDING",
                    "REJECTED_OR_CANCELLED",
                },
                "sell_recovery_status",
            )
            if payload.get("native") == "NO_CONFIRMED_PERMID":
                require(
                    not acknowledged and status in {"UNKNOWN", "CONFLICT"},
                    "sell_recovery_no_identity",
                )
            else:
                require(
                    "native_binding" in payload
                    and "reconciliation" in payload
                    and write
                    and write["complete"],
                    "sell_recovery_native_assessment",
                )
            assessed = True
        else:
            raise ValueError("sell_recovery_transition")
    declared = phase == "DECLARED"
    require(
        state["phase"] == phase
        and state["approval_consumed"] is declared
        and state["transmission"] == ("POTENTIALLY_SENT" if declared else "NOT_SENT")
        and state["status"] == status
        and state["broker_acknowledged"] is acknowledged,
        "sell_recovery_checkpoint",
    )
    return {
        **{
            k: state[k]
            for k in (
                "phase",
                "transmission",
                "status",
                "approval_consumed",
                "reserved_shares",
                "broker_acknowledged",
                "retry_authorized",
            )
        },
        "presend_recovery_eligible": False,
        "successor_authorized": False,
        "sell_authorized": False,
        "write_recorded": write is not None,
        "written_bytes": None if write is None else write["written_bytes"],
        "complete_write": None if write is None else write["complete"],
    }
