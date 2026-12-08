"""Single-owner local SQLite journal. No network, credentials or financial ledger."""

import fcntl
import hashlib
import os
import sqlite3
import stat
from pathlib import Path
from urllib.parse import quote

from alphaforge.paper.codec import dumps, loads
from alphaforge.paper.models import Code, PaperError, require

VERSION = 1
APPLICATION_ID = 0x41465033
SCHEMA = (
    "CREATE TABLE header (id INTEGER PRIMARY KEY CHECK (id = 1), payload TEXT NOT NULL)",
    "CREATE TABLE journal (sequence INTEGER PRIMARY KEY, kind TEXT NOT NULL, "
    "payload TEXT NOT NULL, digest TEXT NOT NULL UNIQUE)",
    "CREATE TABLE checkpoint (id INTEGER PRIMARY KEY CHECK (id = 1), payload TEXT NOT NULL)",
    "CREATE TABLE orders (order_id TEXT PRIMARY KEY, client_key TEXT NOT NULL UNIQUE, "
    "record TEXT NOT NULL, reserved_cash TEXT NOT NULL, reserved_shares INTEGER NOT NULL, "
    "reserved_fees TEXT NOT NULL)",
)


class StorageError(PaperError):
    """Fixed safe diagnostic; never expose SQL, file content or exception payloads."""

    def __init__(self) -> None:
        super().__init__(Code.STORAGE_FAILURE)


def _digest(previous: str, sequence: int, kind: str, payload: str) -> str:
    return hashlib.sha256(dumps((previous, sequence, kind, payload)).encode("ascii")).hexdigest()


def order_rows(state: dict) -> tuple:
    return tuple(
        (
            o.order_id,
            o.idempotency_key,
            dumps(o),
            str(o.reserved_cash),
            o.reserved_shares,
            str(o.reserved_fees),
        )
        for o in state["orders"]
    )


def read_rows(connection: sqlite3.Connection, version: int) -> tuple:
    """Shared SQL shape checks; caller owns the connection, locks and transaction."""
    c = connection
    require(c.execute("PRAGMA user_version").fetchone()[0] == version)
    require(c.execute("PRAGMA application_id").fetchone()[0] == APPLICATION_ID)
    actual = tuple(
        r[0] for r in c.execute("SELECT sql FROM sqlite_master WHERE type != 'index' ORDER BY name")
    )
    require(sorted(actual) == sorted(SCHEMA))
    header = c.execute("SELECT id, payload FROM header").fetchall()
    checkpoint = c.execute("SELECT id, payload FROM checkpoint").fetchall()
    require(len(header) == len(checkpoint) == 1 and header[0][0] == checkpoint[0][0] == 1)
    journal = tuple(c.execute("SELECT * FROM journal ORDER BY sequence"))
    orders = tuple(c.execute("SELECT * FROM orders ORDER BY rowid"))
    return header[0][1], checkpoint[0][1], journal, orders


def validate_rows(rows: tuple) -> tuple[dict, tuple, dict, str]:
    """Shared codec, chain and materialization checks, without storage side effects."""
    header, checkpoint, journal, orders = rows
    previous = hashlib.sha256(header.encode("ascii")).hexdigest()
    decoded = []
    for expected, (sequence, kind, payload, digest) in enumerate(journal, 1):
        require(
            sequence == expected
            and kind in ("START", "PREPARED", "BROKER", "DONE", "INTERRUPTED", "RECOVERY")
        )
        require(digest == _digest(previous, sequence, kind, payload))
        decoded.append((kind, loads(payload)))
        previous = digest
    state = loads(checkpoint)
    require(orders == order_rows(state))
    return loads(header), tuple(decoded), state, previous


class StateStore:
    """Advisory lifetime lease plus bounded SQLite transactions on one local file.

    Cooperating owners use the same stable path/lock file. This is not a hostile
    filesystem sandbox or cryptographically authenticated evidence store.
    """

    def __init__(
        self, path: Path, *, create: bool, timeout: float, execution: bool = False
    ) -> None:
        self._connection = None
        self._lease = None
        self._closed = False
        try:
            require(type(execution) is bool)
            self._version = 2 if execution else VERSION
            require(type(timeout) in (float, int) and 0 <= timeout <= 5)
            self.path = Path(path).absolute()
            require(self.path.suffix == ".sqlite3")
            lock_path = self.path.with_name(self.path.name + ".lock")
            self._lease = os.open(lock_path, os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW, 0o600)
            require(stat.S_ISREG(os.fstat(self._lease).st_mode))
            fcntl.flock(self._lease, fcntl.LOCK_EX | fcntl.LOCK_NB)
            if create:
                fd = os.open(self.path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
                os.close(fd)
            info = self.path.lstat()
            require(stat.S_ISREG(info.st_mode) and info.st_nlink == 1)
            self._identity = (info.st_dev, info.st_ino)
            uri = "file:" + quote(str(self.path), safe="/") + "?mode=rw"
            self._connection = sqlite3.connect(
                uri, uri=True, timeout=timeout, isolation_level=None, check_same_thread=False
            )
            self._connection.execute("PRAGMA trusted_schema = OFF")
            self._connection.execute("PRAGMA synchronous = FULL")
            require(self._connection.execute("PRAGMA journal_mode").fetchone()[0] == "delete")
        except BaseException as error:
            self.close()
            if not isinstance(error, Exception):
                raise
            raise StorageError() from None

    def _check_path(self) -> None:
        require(not self._closed)
        info = self.path.lstat()
        require(stat.S_ISREG(info.st_mode) and (info.st_dev, info.st_ino) == self._identity)
        require(info.st_nlink == 1)
        lock = self.path.with_name(self.path.name + ".lock").lstat()
        lease = os.fstat(self._lease)
        require(
            stat.S_ISREG(lock.st_mode)
            and (lock.st_dev, lock.st_ino) == (lease.st_dev, lease.st_ino)
        )

    @classmethod
    def acquire_pinned(cls, anchor, *, clock, timeout=0.1):
        from alphaforge.paper.pinned_storage import _PinnedAcquisition

        store = cls.__new__(cls)
        store._connection = store._lease = None
        store._closed, store._version = False, 2
        store._pinned = _PinnedAcquisition.__new__(_PinnedAcquisition)
        store._pinned.fd = None
        try:
            store._pinned.__init__(store, anchor, clock, timeout)
            return store
        except BaseException as error:
            store.close()
            if not isinstance(error, Exception):
                raise
            raise StorageError() from None

    def read_candidate(self):
        try:
            return self._pinned.read()
        except Exception:
            raise StorageError() from None

    def _accept_candidate(self, candidate):
        try:
            self._pinned.accept(candidate)
        except Exception:
            raise StorageError() from None

    def assert_revision(self, expected=None):
        try:
            require(self._rows() == (self._expected if expected is None else expected))
        except Exception:
            raise StorageError() from None

    def initialize(self, header: dict, state: dict) -> None:
        try:
            self._check_path()
            self._connection.execute("BEGIN IMMEDIATE")
            for statement in SCHEMA:
                self._connection.execute(statement)
            self._connection.execute(f"PRAGMA user_version = {self._version}")
            self._connection.execute(f"PRAGMA application_id = {APPLICATION_ID}")
            self._connection.execute("INSERT INTO header VALUES (1, ?)", (dumps(header),))
            self._connection.execute("INSERT INTO checkpoint VALUES (1, ?)", (dumps(state),))
            self._connection.commit()
            self.read()
        except BaseException as error:
            self._rollback()
            if not isinstance(error, Exception):
                raise
            raise StorageError() from None

    def _rows(self):
        self._check_path()
        return read_rows(self._connection, self._version)

    def read(self) -> tuple[dict, tuple, dict]:
        try:
            require(self._connection.execute("PRAGMA quick_check").fetchall() == [("ok",)])
            rows = self._rows()
            header, decoded, state, previous = validate_rows(rows)
            if hasattr(self, "_pinned"):
                require(self._pinned.accepted and rows == self._expected)
            self._expected, self._head = rows, previous
            return header, decoded, state
        except Exception:
            raise StorageError() from None

    def append_note(self, event, state) -> bool:
        """False only for a verified non-commit; uncertainty must fence later writes."""
        require(event.get("event") in ("primary_failure", "cleanup_failure"))
        previous, head = self._expected, self._head
        try:
            self.append("BROKER", event, state)
        except BaseException:
            require(self._connection is not None and not self._connection.in_transaction)
            self.assert_revision(previous)
            require(self._expected == previous and self._head == head)
            return False
        return True

    def append(self, kind: str, payload: dict, state: dict) -> None:
        """Journal, complete checkpoint, orders, keys and reservations commit together."""
        try:
            c = self._connection
            c.execute("BEGIN IMMEDIATE")
            require(self._rows() == self._expected)
            sequence = len(self._expected[2]) + 1
            encoded, checkpoint = dumps(payload), dumps(state)
            digest = _digest(self._head, sequence, kind, encoded)
            c.execute("INSERT INTO journal VALUES (?, ?, ?, ?)", (sequence, kind, encoded, digest))
            if (
                kind == "BROKER"
                and isinstance(payload, dict)
                and payload.get("event") in ("primary_failure", "cleanup_failure")
            ):
                require(checkpoint == self._expected[1] and order_rows(state) == self._expected[3])
            else:
                c.execute("UPDATE checkpoint SET payload = ? WHERE id = 1", (checkpoint,))
                c.execute("DELETE FROM orders")
                c.executemany("INSERT INTO orders VALUES (?, ?, ?, ?, ?, ?)", order_rows(state))
            c.commit()
            self._head = digest
            self._expected = (
                self._expected[0],
                checkpoint,
                self._expected[2] + ((sequence, kind, encoded, digest),),
                order_rows(state),
            )
        except BaseException as error:
            self._rollback()
            if not isinstance(error, Exception):
                raise
            raise StorageError() from None

    def _rollback(self) -> None:
        if self._connection is not None:
            try:
                self._connection.rollback()
            except sqlite3.Error:
                pass  # Owner is fenced by the caller; no further work is permitted.

    def close(self) -> None:
        self._closed = True
        try:
            if self._connection is not None:
                self._connection.close()
        finally:
            try:
                if hasattr(self, "_pinned"):
                    self._pinned.close()
            finally:
                if self._lease is not None:
                    os.close(self._lease)  # Do not unlink a shared lease path.
                    self._lease = None
