"""Writer-owned pinned preflight. Observer leases are never adopted or transferred."""

import fcntl
import hashlib
import os
import re
import sqlite3
from dataclasses import dataclass
from datetime import datetime, timedelta
from pathlib import Path
from time import monotonic_ns
from urllib.parse import quote

from alphaforge.paper.models import identifier, require
from alphaforge.paper.readonly_models import identity, utc_time
from alphaforge.paper.storage import read_rows, validate_rows

PROFILES = frozenset(
    {
        "offline-fake-execution-v1",
        "offline-single-order-coordination-v1",
        "offline-single-order-http-v1",
        "offline-single-order-http-v2",
    }
)


@dataclass(frozen=True, repr=False)
class ExecutionOpenAnchor:
    """Independent caller pins, never execution authority or an anti-rollback service."""

    schema_version: int
    profile: str
    account_id: str
    database_id: str
    path: str
    device: int
    inode: int
    lock_device: int
    lock_inode: int
    operator_id: str | None
    deployment: str | None
    owner_id: str
    owner_epoch: int
    journal_sequence: int
    journal_sha256: str
    checkpoint_sha256: str
    account_revision: int
    verified_at: datetime
    expires_at: datetime
    max_collection_span: timedelta

    def __post_init__(self):
        require(self.schema_version == 2 and self.profile in PROFILES)
        identity(self.account_id)
        require(re.fullmatch(r"[0-9a-f]{32}", self.database_id) is not None)
        require(Path(self.path).is_absolute() and Path(self.path).suffix == ".sqlite3")
        for value in (
            self.device,
            self.inode,
            self.lock_device,
            self.lock_inode,
            self.owner_epoch,
            self.account_revision,
        ):
            require(type(value) is int and value > 0)
        require(type(self.journal_sequence) is int and self.journal_sequence >= 0)
        identifier(self.owner_id)
        if self.operator_id is not None:
            identifier(self.operator_id)
        require(utc_time(self.verified_at) < utc_time(self.expires_at))
        require(timedelta(0) < self.max_collection_span <= timedelta(seconds=5))
        for digest in (self.journal_sha256, self.checkpoint_sha256):
            require(re.fullmatch(r"[0-9a-f]{64}", digest) is not None)


@dataclass(frozen=True, repr=False, eq=False)
class _Candidate:
    rows: tuple


class _PinnedAcquisition:
    def __init__(self, store, anchor, clock, timeout):
        # Imports are deliberately late: the existing observer is unchanged and
        # shares these filesystem/memory-SQLite defenses, never its lease handle.
        from alphaforge.paper.financial_admission import validate_contract
        from alphaforge.paper.local_inventory import _directory, _file_info, _no_sidecars

        validate_contract(anchor, ExecutionOpenAnchor)
        require(callable(clock) and type(timeout) in (float, int) and 0 <= timeout <= 5)
        self.store, self.anchor, self.clock, self.timeout = store, anchor, clock, timeout
        self.began = monotonic_ns()
        self.started = self.last = utc_time(clock())
        self.candidate = None
        self.fd = None
        self.accepted = False
        require(anchor.verified_at <= self.started < anchor.expires_at)
        store.path = Path(anchor.path)
        self.directory = _directory(store.path)
        lock = store.path.with_name(store.path.name + ".lock")
        store._lease = os.open(lock, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
        self.lock_info = _file_info(lock, store._lease)
        require(self.lock_info[:2] == (anchor.lock_device, anchor.lock_inode))
        fcntl.flock(store._lease, fcntl.LOCK_EX | fcntl.LOCK_NB)
        self.fd = os.open(store.path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
        self.info = _file_info(store.path, self.fd)
        require(self.info[:2] == (anchor.device, anchor.inode))
        store._identity = self.info[:2]
        _no_sidecars(store.path)
        require(os.pread(self.fd, 100, 0)[:16] == b"SQLite format 3\x00")
        require(os.pread(self.fd, 2, 18) == b"\x01\x01")

    def _time(self):
        point = utc_time(self.clock())
        elapsed = monotonic_ns() - self.began
        a = self.anchor
        require(self.last <= point < a.expires_at)
        require(point - self.started <= a.max_collection_span)
        require(0 <= elapsed <= (a.max_collection_span // timedelta(microseconds=1)) * 1000)
        self.last = point

    def _verify(self):
        from alphaforge.paper.local_inventory import _directory, _file_info, _no_sidecars

        _no_sidecars(self.store.path)
        require(_directory(self.store.path) == self.directory)
        require(_file_info(self.store.path, self.fd) == self.info)
        lock = self.store.path.with_name(self.store.path.name + ".lock")
        require(_file_info(lock, self.store._lease) == self.lock_info)

    def read(self):
        from alphaforge.paper.local_inventory import _file_digest, _read_authorizer

        require(self.candidate is None and not self.accepted)
        self.digest = _file_digest(self.fd, self.info[2])
        image = os.pread(self.fd, self.info[2], 0)
        require(len(image) == self.info[2] and hashlib.sha256(image).hexdigest() == self.digest)
        self._verify()
        connection = sqlite3.connect(":memory:", isolation_level=None)
        try:
            connection.execute("PRAGMA query_only=ON")
            connection.execute("PRAGMA trusted_schema=OFF")
            connection.execute("PRAGMA temp_store=MEMORY")
            connection.deserialize(image)
            connection.set_authorizer(_read_authorizer)
            require(connection.execute("PRAGMA quick_check").fetchall() == [("ok",)])
            rows = read_rows(connection, 2)
        finally:
            connection.close()
        header, entries, state, head = validate_rows(rows)
        a = self.anchor
        require(header["profile"] == a.profile)
        require(
            header["binding"]
            == {
                "account": a.account_id,
                "database": a.database_id,
                "path": a.path,
                "mode": "offline_canonical_single_instance",
            }
        )
        require(
            header.get("operator") == a.operator_id and header.get("deployment") == a.deployment
        )
        require(state["epoch"] == a.owner_epoch and a.owner_id == f"incarnation-{a.owner_epoch}")
        require(state["risk"]["account"].revision == a.account_revision)
        require(state["last_at"] <= a.verified_at)
        require(len(entries) == a.journal_sequence and head == a.journal_sha256)
        require(hashlib.sha256(rows[1].encode("ascii")).hexdigest() == a.checkpoint_sha256)
        self._verify()
        self._time()
        self.candidate = _Candidate(rows)
        return self.candidate

    def accept(self, candidate):
        from alphaforge.paper.local_inventory import _file_digest

        require(candidate is self.candidate and not self.accepted)
        require(_file_digest(self.fd, self.info[2]) == self.digest)
        self._verify()
        self._time()
        # Promotion follows full independent-anchor AND caller's deterministic
        # replay validation. Writable SQLite is opened only after acceptance.
        self.accepted = True
        s = self.store
        uri = "file:" + quote(str(s.path), safe="/") + "?mode=rw"
        s._connection = sqlite3.connect(
            uri, uri=True, timeout=self.timeout, isolation_level=None, check_same_thread=False
        )
        s._connection.execute("PRAGMA trusted_schema=OFF")
        s._connection.execute("PRAGMA synchronous=FULL")
        require(s._connection.execute("PRAGMA journal_mode").fetchone()[0] == "delete")
        self._verify()
        require(s._rows() == candidate.rows)
        _, _, _, head = validate_rows(candidate.rows)
        self._time()
        s._expected, s._head = candidate.rows, head

    def close(self):
        if self.fd is not None:
            os.close(self.fd)
            self.fd = None
