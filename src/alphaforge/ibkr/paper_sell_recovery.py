"""One controlled Mac, one original SELL database, one non-resumable successor."""

import fcntl
import hashlib
import os
import re
import stat
import uuid
from contextlib import contextmanager
from dataclasses import asdict, dataclass
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from pathlib import Path
from time import monotonic_ns

from alphaforge.ibkr.activation_io import OperatorTerminal, _private_directory
from alphaforge.ibkr.observations import require
from alphaforge.ibkr.paper_buy import digest
from alphaforge.ibkr.paper_buy_workflow import _read_original
from alphaforge.ibkr.paper_sell import SellSlot
from alphaforge.ibkr.paper_sell_history import (
    BuyLink,
    load_buy_history,
    pinned_materials,
    read_snapshot,
    require_quiescent,
)
from alphaforge.ibkr.paper_sell_presend import verify_failure
from alphaforge.paper.codec import dumps
from alphaforge.paper.storage import StateStore

PROFILE = "ibkr-single-mac-paper-sell-v1.2"
POLICY = (
    "Personal Paper account only. I inspected TWS, other clients and the original local evidence. "
    "Enrollment completes when closure and transfer commit in the original Slot. Before that, "
    "rollback can hide previous history. If a crash leaves only a provisional marker, restoring "
    "that marker directory alone can erase this approval. No successor send is possible then. "
    "After committed enrollment a simultaneous "
    "restore of the journal and enrollment can hide closure, consumption or a real Paper send "
    "and permit a duplicate. I accept both risks. Local hashes and SQLite cannot detect all such "
    "restores. I have exclusive control through the final write, including all manual clients, "
    "old launchers, other Macs, mobile sessions and automation. Local locks cannot exclude them. "
    "On interruption preserve even a provisional marker and the held share. There is no resume."
)
MATERIALS = {
    "AlphaForge_First_Paper_BUY.xml",
    "preserved-buy.sqlite3",
    "sell.sqlite3",
    "sell.sqlite3.lock",
}


def _enroll(path, review_hash):
    # An occupied or incomplete sibling permanently blocks normal re-entry, even
    # if only the V1 directory is restored. No supported cleanup or resume.
    path.mkdir(mode=0o700)
    parent = os.open(path.parent, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        os.fsync(parent)
    finally:
        os.close(parent)
    directory = _private_directory(path)
    try:
        fd = os.open(
            "claim", os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600, dir_fd=directory
        )
        try:
            data = review_hash.encode("ascii")
            require(os.write(fd, data) == len(data), "sell_enrollment_short_write")
            os.fsync(fd)
            if hasattr(fcntl, "F_FULLFSYNC"):
                fcntl.fcntl(fd, fcntl.F_FULLFSYNC)
        finally:
            os.close(fd)
        os.fsync(directory)
    finally:
        os.close(directory)


class _SuccessorJournal:
    def __init__(self, store, closed, enrollment, receipt):
        self.store, self.closed = store, closed
        self.enrollment, self.receipt = enrollment, receipt

    def assert_revision(self):
        require(
            _read_original(self.enrollment / "claim") == self.receipt.encode("ascii"),
            "sell_enrollment_changed",
        )
        self.store.assert_revision()

    def append(self, kind, event, state):
        self.assert_revision()
        self.store.append(
            "RECOVERY",
            {"successor_event": kind, "payload": event},
            self.closed | {"successor": state},
        )

    def close(self):
        pass  # The outer recovery context owns the exclusive lease through teardown.


class TransferredSlot(SellSlot):
    def __init__(self, recovery, p, link, binding):
        p.validate(link)
        binding.validate(p)
        require(
            (p.session, p.key) == recovery.identities
            and link == recovery.link
            and not recovery.claimed,
            "sell_successor_already_claimed",
        )
        recovery.claimed = True
        self.store = recovery.journal
        self._initialize_fences()
        self.state = self._claimed_state(p.fee_budget)
        self.commit(
            "CLAIM",
            {
                "profile": PROFILE,
                "proposal": asdict(p),
                "binding": asdict(binding),
                "closure_sha256": recovery.journal.receipt,
            },
        )


@dataclass
class Transfer:
    journal: _SuccessorJournal
    link: BuyLink
    identities: tuple[str, str]
    old_fees: Decimal
    claimed: bool = False


@contextmanager
def approved_transfer(
    root: Path,
    sdk,
    terminal,
    *,
    check_source,
    source_sha256,
    deployment_sha256,
    xml_pin,
    slot_pin,
    original_sell_pin,
    old_deployment,
):
    require(type(terminal) is OperatorTerminal, "sell_tty_required")
    os.close(_private_directory(root))
    path = root / "sell.sqlite3"
    enrollment = root.parent / "PaperSellV12Enrollment"
    require(
        not os.path.lexists(enrollment) and {p.name for p in root.iterdir()} == MATERIALS,
        "sell_occupied_or_incomplete",
    )
    lock = (root / "sell.sqlite3.lock").lstat()
    require(
        stat.S_ISREG(lock.st_mode)
        and lock.st_uid == os.getuid()
        and lock.st_nlink == 1
        and stat.S_IMODE(lock.st_mode) == 0o600,
        "sell_original_lock",
    )
    require_quiescent(path)
    store = StateStore(path, create=False, execution=True, timeout=0.1)
    try:
        store._connection.execute("PRAGMA fullfsync=ON")
        require(store._connection.execute("PRAGMA fullfsync").fetchone() == (1,), "sell_fullfsync")
        require(os.path.samestat(lock, (root / "sell.sqlite3.lock").lstat()), "sell_original_lock")
        require_quiescent(path)
        raw = _read_original(path, max_bytes=64 * 1024 * 1024)
        require(hashlib.sha256(raw).hexdigest() == original_sell_pin, "sell_original_pin")
        header, entries, state = store.read()
        pinned = read_snapshot(raw)
        require(
            dumps(pinned[:3]) == dumps((header, entries, state)) and pinned[3] == store._head,
            "sell_original_changed",
        )
        require(
            all(re.fullmatch("[0-9a-f]{64}", v) for v in (source_sha256, deployment_sha256))
            and source_sha256 != header["binding"]["source_sha256"]
            and deployment_sha256 != old_deployment,
            "sell_stale_deployment",
        )
        check_source()
        link, buy_at = load_buy_history(root, sdk, xml_pin, slot_pin)
        old = verify_failure(
            sdk,
            header,
            entries,
            state,
            link,
            old_deployment,
            buy_at=buy_at,
            as_of=datetime.now(UTC),
        )
        identities = (uuid.uuid4().hex, uuid.uuid4().hex)
        require(
            len({*identities, old.session, old.key, link.session, link.order_ref}) == 6,
            "sell_identity_collision",
        )
        now = datetime.now(UTC)
        end_ns = monotonic_ns() + 60_000_000_000
        review = {
            "profile": PROFILE,
            "policy": POLICY,
            "original_proposal": asdict(old),
            "original_binding": header["binding"],
            "original_sell_sha256": original_sell_pin,
            "original_head": store._head,
            "unused_shares_to_transfer": 1,
            "retained_old_sell_fees": old.fee_budget,
            "buy_link": asdict(link),
            "session": identities[0],
            "order_reference": identities[1],
            "source_sha256": source_sha256,
            "deployment_sha256": deployment_sha256,
            "issued_at": now,
            "expires_at": now + timedelta(seconds=60),
        }
        receipt = digest(review)
        phrase = "CLOSE NOT_SENT AND TRANSFER ONE PAPER SHARE " + receipt
        answer = terminal.read(
            dumps(review) + "\nType exactly: " + phrase + "\n", secret=False, deadline_ns=end_ns
        )
        require(answer == phrase, "sell_closure_denied")
        check_source()
        pinned_materials(root, xml_pin, slot_pin)
        store.assert_revision()
        approved = datetime.now(UTC)
        require(
            now <= approved < review["expires_at"] and monotonic_ns() < end_ns,
            "sell_closure_expired",
        )
        _enroll(enrollment, receipt)
        check_source()
        pinned_materials(root, xml_pin, slot_pin)
        require(
            approved <= datetime.now(UTC) < review["expires_at"] and monotonic_ns() < end_ns,
            "sell_closure_expired",
        )
        closed = state | {
            "phase": "CLOSED_NOT_SENT",
            "reserved_shares": 0,
            "successor_session": identities[0],
            "successor_order_ref": identities[1],
            "successor": {"phase": "TRANSFERRED", "reserved_shares": 1},
        }
        store.append(
            "RECOVERY",
            {
                "event": "close_and_transfer",
                "review": review,
                "owner_approval": receipt,
                "approved_at": approved,
            },
            closed,
        )
        journal = _SuccessorJournal(store, closed, enrollment, receipt)
        journal.assert_revision()
        yield Transfer(journal, link, identities, old.fee_budget)
    finally:
        store.close()
