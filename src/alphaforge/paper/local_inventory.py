"""Pinned, quiescent SQLite inspection; no initialization, recovery or execution API.

Supported filesystem contract: trusted local POSIX directory, cooperating owners
using StateStore's stable lease, one externally registered canonical database.
Hostile same-user filesystem changes and distributed fencing are not supported.
"""

import fcntl
import hashlib
import json
import os
import re
import sqlite3
import stat
from collections.abc import Callable, Iterator
from contextlib import ExitStack, contextmanager
from dataclasses import dataclass
from datetime import datetime, timedelta
from decimal import Decimal
from enum import StrEnum
from pathlib import Path
from time import monotonic_ns

from alphaforge.backtesting.models import decimal_math
from alphaforge.paper.codec import dumps
from alphaforge.paper.coordination import _CoordinationCore
from alphaforge.paper.durable_execution import DurableExecutionCore, ExecutionBinding
from alphaforge.paper.fake_models import DispatchOutcome, Lifecycle
from alphaforge.paper.guarded_http import _GuardedHTTPCore
from alphaforge.paper.http_coordination import _HTTPCore
from alphaforge.paper.models import OPEN_STATES, OrderState, identifier
from alphaforge.paper.readiness_models import (
    EvidenceKind,
    EvidenceStamp,
    LocalReadinessEvidence,
)
from alphaforge.paper.readonly_models import check, utc_time
from alphaforge.paper.storage import read_rows, validate_rows


class InventoryProfile(StrEnum):
    FAKE = "offline-fake-execution-v1"
    COORDINATION = "offline-single-order-coordination-v1"
    HTTP = "offline-single-order-http-v1"
    HTTP_V2 = "offline-single-order-http-v2"


class InventoryCode(StrEnum):
    OBSERVED = "validated_local_snapshot"
    BLOCKED = "local_state_blocks_readiness"
    INCOMPLETE = "unfinished_journal_requires_separate_recovery"
    UNAVAILABLE = "local_snapshot_unavailable"
    INVALID = "invalid_local_snapshot_or_expectation"


@dataclass(frozen=True, repr=False)
class InventoryExpectation:
    """Externally retained exact anchor; never bootstrap this from the inspected DB.

    Caller assertions are not an authenticated registry. Exact pins detect a
    different/older file relative to this anchor, not a jointly rolled-back anchor
    and database or another host's copy. No defaults manufacture ownership proof.
    """

    binding: ExecutionBinding
    profile: InventoryProfile
    device: int
    inode: int
    lock_inode: int
    owner_id: str
    owner_epoch: int
    operator_id: str | None
    journal_sequence: int
    journal_sha256: str
    checkpoint_sha256: str
    verified_at: datetime
    expires_at: datetime
    max_collection_span: timedelta
    deployment: str

    def __post_init__(self) -> None:
        check(type(self.binding) is ExecutionBinding)
        self.binding.__post_init__()
        check(type(self.profile) is InventoryProfile)
        for value in (self.device, self.inode, self.lock_inode, self.owner_epoch):
            check(type(value) is int and value > 0)
        check(type(self.journal_sequence) is int and self.journal_sequence >= 0)
        identifier(self.owner_id)
        if self.operator_id is not None:
            identifier(self.operator_id)
        check((self.operator_id is None) == (self.profile is InventoryProfile.FAKE))
        for digest in (self.journal_sha256, self.checkpoint_sha256):
            check(type(digest) is str and re.fullmatch(r"[0-9a-f]{64}", digest) is not None)
        check(utc_time(self.verified_at) < utc_time(self.expires_at))
        check(
            type(self.max_collection_span) is timedelta
            and timedelta(0) < self.max_collection_span <= timedelta(seconds=5)
        )
        check(self.deployment == "trusted_local_single_database")


@dataclass(frozen=True, repr=False)
class InventoryReport:
    code: InventoryCode
    evidence: LocalReadinessEvidence | None

    @property
    def trading_authorized(self) -> bool:
        return False

    def __bool__(self):
        raise TypeError("local inventory is not execution authorization")

    def to_json(self) -> str:
        # IDs, balances, paths, hashes and raw journal/exception content stay private.
        return json.dumps(
            {
                "code": self.code.value,
                "evidence_available": self.evidence is not None,
                "trading_authorized": False,
                "reconciled": False,
                "limitations": [
                    "caller_supplied_registration_not_authenticated",
                    "quiescent_local_snapshot_not_account_wide_ownership",
                    "no_remote_inventory_or_settlement_proof",
                    "subsequent_owner_restart_invalidates_snapshot",
                ],
            },
            sort_keys=True,
        )


def _file_info(path: Path, fd: int) -> tuple:
    actual, opened = path.lstat(), os.fstat(fd)
    for info in (actual, opened):
        check(stat.S_ISREG(info.st_mode) and info.st_nlink == 1)
        check(info.st_uid == os.getuid() and stat.S_IMODE(info.st_mode) == 0o600)
    check((actual.st_dev, actual.st_ino) == (opened.st_dev, opened.st_ino))
    return (actual.st_dev, actual.st_ino, actual.st_size, actual.st_mtime_ns, actual.st_ctime_ns)


def _directory(path: Path) -> tuple[int, int]:
    check(path.is_absolute() and path == path.resolve(strict=True))
    info = path.parent.lstat()
    check(stat.S_ISDIR(info.st_mode) and info.st_uid == os.getuid())
    check(stat.S_IMODE(info.st_mode) == 0o700)
    return info.st_dev, info.st_ino


def _no_sidecars(path: Path) -> None:
    for suffix in ("-journal", "-wal", "-shm"):
        check(not os.path.lexists(str(path) + suffix))


def _file_digest(fd: int, size: int) -> str:
    check(100 <= size <= 64 * 1024 * 1024)  # Larger stores need a separately reviewed reader.
    digest = hashlib.sha256()
    for start in range(0, size, 1024 * 1024):
        block = os.pread(fd, min(1024 * 1024, size - start), start)
        check(len(block) == min(1024 * 1024, size - start))
        digest.update(block)
    return digest.hexdigest()


def _read_authorizer(action, first, second, database, trigger):
    if action in (sqlite3.SQLITE_SELECT, sqlite3.SQLITE_READ):
        return sqlite3.SQLITE_OK
    if action == sqlite3.SQLITE_TRANSACTION and first in ("BEGIN", "ROLLBACK"):
        return sqlite3.SQLITE_OK
    if (
        action == sqlite3.SQLITE_PRAGMA
        and second is None
        and first in ("quick_check", "application_id", "user_version", "journal_mode", "query_only")
    ):
        return sqlite3.SQLITE_OK
    return sqlite3.SQLITE_DENY


@contextmanager
def _snapshot(expected: InventoryExpectation) -> Iterator[tuple]:
    """Parse only a bounded fd-derived memory image, never a source SQLite path.

    The existing lease excludes cooperating writers through final verification
    and report construction. The caller must finish source verification before
    sampling completion time. SQLite never receives a filesystem destination.
    """
    path = Path(expected.binding.path)
    check(path.suffix == ".sqlite3")
    directory = _directory(path)
    with ExitStack() as stack:
        lock = path.with_name(path.name + ".lock")
        lease = os.open(lock, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
        stack.callback(os.close, lease)
        lock_info = _file_info(lock, lease)
        check(lock_info[:2] == (expected.device, expected.lock_inode))
        fcntl.flock(lease, fcntl.LOCK_EX | fcntl.LOCK_NB)
        fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
        stack.callback(os.close, fd)
        info = _file_info(path, fd)
        check(info[:2] == (expected.device, expected.inode))
        _no_sidecars(path)
        prefix = os.pread(fd, 100, 0)
        check(prefix[:16] == b"SQLite format 3\x00" and prefix[18:20] == b"\x01\x01")
        before = _file_digest(fd, info[2])
        image = os.pread(fd, info[2], 0)
        check(len(image) == info[2] and hashlib.sha256(image).hexdigest() == before)
        check(image[:100] == prefix)
        check(_file_info(path, fd) == info)
        # No URI, source pathname, /dev/fd alias, temporary file or immutable flag.
        # deserialize disconnects main and loads these bytes as an in-memory DB.
        connection = sqlite3.connect(":memory:", timeout=0, isolation_level=None)
        stack.callback(connection.close)
        connection.execute("PRAGMA query_only=ON")
        connection.execute("PRAGMA trusted_schema=OFF")
        connection.execute("PRAGMA temp_store=MEMORY")
        connection.deserialize(image)
        del image
        connection.set_authorizer(_read_authorizer)
        connection.execute("BEGIN")
        check(connection.execute("PRAGMA query_only").fetchone() == (1,))
        check(connection.execute("PRAGMA journal_mode").fetchone() == ("memory",))
        check(connection.execute("PRAGMA quick_check").fetchall() == [("ok",)])
        rows = read_rows(connection, 2)
        connection.execute("ROLLBACK")
        connection.close()

        def verify_source() -> None:
            # Hash first so changes during a slow digest are also checked below.
            check(_file_digest(fd, info[2]) == before)
            _no_sidecars(path)
            check(_directory(path) == directory)
            check(_file_info(path, fd) == info and _file_info(lock, lease) == lock_info)

        yield rows, before, verify_source


@dataclass(frozen=True)
class _PublicationCandidate:
    """Private return gate inputs, not an evidence or authorization contract."""

    report: InventoryReport
    started: datetime
    completed: datetime
    registration_expires: datetime
    owner_expires: datetime
    span: timedelta


@decimal_math
def _collect_local_inventory(
    expected: InventoryExpectation, *, clock: Callable[[], datetime]
) -> InventoryReport | _PublicationCandidate:
    """Observe persisted state only; never read a database without explicit pins.

    Evidence is complete for this exact local profile/revision only. Opening a
    future execution owner changes epoch/recovery state and invalidates it.
    """
    try:
        check(type(expected) is InventoryExpectation and callable(clock))
        expected.__post_init__()
        started = utc_time(clock())
        check(utc_time(expected.verified_at) <= started < utc_time(expected.expires_at))
        with _snapshot(expected) as (rows, digest, verify_source):
            header, entries, checkpoint, head = validate_rows(rows)
            check(len(entries) == expected.journal_sequence and head == expected.journal_sha256)
            check(hashlib.sha256(rows[1].encode("ascii")).hexdigest() == expected.checkpoint_sha256)
            cls = {
                InventoryProfile.FAKE: DurableExecutionCore,
                InventoryProfile.COORDINATION: _CoordinationCore,
                InventoryProfile.HTTP: _HTTPCore,
                InventoryProfile.HTTP_V2: _GuardedHTTPCore,
            }[expected.profile]
            check(header.get("operator") == expected.operator_id)
            replica, interrupted = cls._inspect_history(
                expected.binding, header, entries, checkpoint
            )
            if interrupted:
                verify_source()
                return InventoryReport(InventoryCode.INCOMPLETE, None)
            adapter = replica._adapter
            owner = adapter._owner
            check(owner.owner_id == expected.owner_id and replica._epoch == expected.owner_epoch)
            check(owner.epoch == expected.owner_epoch)
            check(owner.account_id == expected.binding.account_id)
            check(owner.database_id == expected.binding.database_id)
            blocked = (
                replica._fresh_required
                or adapter._blocked()
                or adapter._risk.recovery_required
                # This projection cannot establish readiness for a non-flat
                # local account; separate position/balance reconciliation is absent.
                or bool(adapter._risk._account.holdings)
                or owner.account_id in adapter._authority._fenced
            )
            represented = {e.risk_order.order_id: e.risk_order for e in adapter._entries.values()}
            check(len(represented) == len(adapter._entries))
            for order in adapter._risk.orders:
                if order.order_id in represented:
                    check(order == represented[order.order_id])
                else:
                    # Ordinary failed prechecks may leave a rejected risk record
                    # without a prepared execution entry. Never omit an obligation.
                    check(order.state is OrderState.REJECTED)
                    check(not (order.reserved_cash or order.reserved_fees or order.reserved_shares))
            check(set(represented) <= {o.order_id for o in adapter._risk.orders})
            outstanding, unresolved, shares = [], [], {}
            cash = fees = Decimal(0)
            for entry in adapter._entries.values():
                reservation = adapter.reservation(entry.prepared)
                cash += reservation.cash
                fees += reservation.fees
                if reservation.shares:
                    symbol = entry.prepared.intent.request.symbol
                    shares[symbol] = shares.get(symbol, 0) + reservation.shares
                if (
                    entry.risk_order.state in OPEN_STATES | {OrderState.CREATED}
                    or reservation.cash
                    or reservation.fees
                    or reservation.shares
                ):
                    outstanding.append(entry.prepared.order_id)
                if (
                    entry.quarantine is not None
                    or (entry.claimed and entry.result is None)
                    or (
                        entry.result is not None
                        and (
                            entry.result.outcome
                            in (DispatchOutcome.UNCERTAIN, DispatchOutcome.MALFORMED)
                            or entry.result.lifecycle is Lifecycle.CANCEL_PENDING
                        )
                    )
                ):
                    unresolved.append(entry.prepared.order_id)
            # Finish all inventory traversal and fingerprint work before the
            # final filesystem verification. A trusted clock is sampled on both
            # sides of verification to detect rollback and include its duration.
            outstanding = tuple(sorted(outstanding))
            unresolved = tuple(sorted(unresolved))
            share_inventory = tuple(sorted(shares.items()))
            fingerprint = hashlib.sha256(
                dumps((expected.binding.database_id, head, digest)).encode()
            ).hexdigest()
            mapped_at = utc_time(clock())
            check(started <= mapped_at < utc_time(expected.expires_at))
            check(mapped_at - started <= expected.max_collection_span)
            verify_source()
            completed = utc_time(clock())
            check(mapped_at <= completed < utc_time(expected.expires_at))
            check(completed - started <= expected.max_collection_span)
            check(utc_time(adapter._last_at) <= completed)
            check(owner.owner_id == expected.owner_id and owner.epoch == expected.owner_epoch)
            blocked = blocked or completed >= utc_time(owner.expires_at)
            evidence = LocalReadinessEvidence(
                expected.binding.account_id,
                len(entries) + 1,
                True,
                not blocked and not unresolved,
                adapter.kill_switch or adapter._stops.is_set(),
                outstanding,
                unresolved,
                cash,
                fees,
                share_inventory,
                None if adapter._needs_baseline else (),
                EvidenceStamp(
                    EvidenceKind.IMPORTED_UNVERIFIED,
                    "local-inventory",
                    "offline-local-inventory",
                    started,
                    completed,
                    fingerprint,
                ),
            )
            code = (
                InventoryCode.BLOCKED
                if (
                    blocked
                    or outstanding
                    or unresolved
                    or cash
                    or fees
                    or shares
                    or not evidence.kill_switch_enabled
                )
                else InventoryCode.OBSERVED
            )
            candidate = _PublicationCandidate(
                InventoryReport(code, evidence),
                started,
                completed,
                utc_time(expected.expires_at),
                utc_time(owner.expires_at),
                expected.max_collection_span,
            )
            # Constructors/typed validation can take time or raise. Revalidate
            # the source AFTER all candidate construction, while still leased.
            verify_source()
            check(adapter._owner is owner and replica._epoch == expected.owner_epoch)
            check(owner.owner_id == expected.owner_id and owner.epoch == expected.owner_epoch)
            check(owner.account_id == expected.binding.account_id)
            check(owner.database_id == expected.binding.database_id)
            check(owner.account_id not in adapter._authority._fenced)
            check(utc_time(owner.expires_at) == candidate.owner_expires)
            return candidate
    except (OSError, sqlite3.OperationalError):
        return InventoryReport(InventoryCode.UNAVAILABLE, None)
    except Exception:
        # Fixed public diagnostics; invalid data/program failures never yield evidence.
        return InventoryReport(InventoryCode.INVALID, None)


def inspect_local_inventory(
    expected: InventoryExpectation, *, clock: Callable[[], datetime]
) -> InventoryReport:
    """Publish a preconstructed snapshot only after the terminal validity gate.

    All acquisition, constructors, source verification, fd/lease cleanup and
    Decimal-context exit precede this gate. Success is the direct return below:
    only built-in scalar comparisons follow the last clock sample, with no
    callbacks, constructors, serialization or resource cleanup. This is not a
    real-time scheduling guarantee or a lease on the snapshot after return.
    """
    invalid = InventoryReport(InventoryCode.INVALID, None)
    try:
        began = monotonic_ns()
        candidate = _collect_local_inventory(expected, clock=clock)
        if type(candidate) is not _PublicationCandidate:
            return candidate if candidate.evidence is None else invalid
        report = candidate.report
        started, completed = candidate.started, candidate.completed
        registration_expires, owner_expires = (
            candidate.registration_expires,
            candidate.owner_expires,
        )
        span = candidate.span
        # Exact integer arithmetic; no rounding of the inclusive duration bound.
        unit = timedelta(microseconds=1)
        span_ns = (span // unit) * 1000
        registration_ns = ((registration_expires - started) // unit) * 1000
        owner_ns = ((owner_expires - started) // unit) * 1000
        # UTC normalization may invoke tzinfo; complete it BEFORE the final
        # monotonic sample, which also accounts for a slow supplied clock.
        clock_started = monotonic_ns()
        published = utc_time(clock())
        ended = monotonic_ns()
        elapsed = ended - began
        clock_latency = ended - clock_started
        if not (
            started <= completed <= published < registration_expires
            and published < owner_expires
            and published - started <= span
            and 0 <= elapsed <= span_ns
            and elapsed < registration_ns
            and elapsed < owner_ns
            and began <= clock_started <= ended
            # A clock/tzinfo callback can sample early and then stall. Charge
            # its entire latency conservatively, rather than trusting a stale
            # UTC sample returned by a slow callback as the publication time.
            and clock_latency < ((registration_expires - published) // unit) * 1000
            and clock_latency < ((owner_expires - published) // unit) * 1000
            and ((published - started) // unit) * 1000 + clock_latency <= span_ns
        ):
            return invalid
        return report
    except Exception:
        return invalid
