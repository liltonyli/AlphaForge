"""Single-owner local SQLite journal. No network, credentials or financial ledger."""

import fcntl
import hashlib
import os
import sqlite3
import stat
from contextlib import ExitStack, closing, contextmanager, suppress
from functools import wraps
from pathlib import Path
from threading import Lock, RLock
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


@contextmanager
def preserving_failure(resource):
    """Give an already raised body exception priority while running normal resource cleanup."""
    entered = resource.__enter__()
    try:
        yield entered
    except BaseException as primary:
        with suppress(BaseException):
            resource.__exit__(type(primary), primary, primary.__traceback__)
        raise
    else:
        resource.__exit__(None, None, None)


@contextmanager
def release_after(release, *args):
    try:
        yield
    except BaseException:
        with suppress(BaseException):
            release(*args)
        raise
    else:
        release(*args)


@contextmanager
def reserve_evidence(connection):
    """Hold a bounded SQLite writer reservation without changing any evidence pages."""
    require(not connection.in_transaction)
    connection.execute("BEGIN IMMEDIATE")
    with release_after(connection.rollback):
        require(connection.in_transaction)
        require(connection.execute("PRAGMA journal_mode").fetchone() == ("delete",))
        yield
        require(connection.in_transaction)
    require(not connection.in_transaction)


@contextmanager
def _bounded(lock):
    if not lock.acquire(timeout=4):
        raise StorageError()
    try:
        yield
    finally:
        lock.release()


def _serialized(method):
    """No public connection operation can be re-entered, including via SQLite callbacks."""

    @wraps(method)
    def call(self, *args, **kwargs):
        with _bounded(self._lock):
            if self._busy:
                raise StorageError()
            self._busy = True
            try:
                return method(self, *args, **kwargs)
            finally:
                self._busy = False

    return call


class StateStore:
    """Advisory lifetime lease plus bounded SQLite transactions on one local file.

    Cooperating owners use the same stable path/lock file. This is not a hostile
    filesystem sandbox or cryptographically authenticated evidence store.
    """

    def _init_locks(self):
        self._attempt_lock = Lock()
        self._lock = RLock()
        self._busy = False
        self._write_failed = False
        self._sealed = False

    def attempt_access(self):
        return _bounded(self._attempt_lock)

    def _idle_connection(self):
        if self._closed or self._connection is None:
            raise StorageError()
        if self._connection.in_transaction:
            self._write_failed = True
            raise StorageError()

    @_serialized
    def enable_fullfsync(self):
        self._idle_connection()
        self._connection.execute("PRAGMA fullfsync=ON")
        require(self._connection.execute("PRAGMA fullfsync").fetchone() == (1,))

    @_serialized
    def seal(self, state=None):
        self._sealed = True  # Irreversible for this handle, including on failed verification.
        try:
            self._idle_connection()
            self._check_sealed_revision(state)
        except BaseException:
            self._write_failed = True
            raise

    def _check_sealed_revision(self, state):
        require(self._sealed and not self._write_failed and self._rows() == self._expected)
        if state is not None:
            require(dumps(state) == self._expected[1])

    @_serialized
    def sealed_image(self, state, *, maximum: int) -> bytes:
        """Copy this writer's accepted revision. Release its reservation before handoff."""
        try:
            self._idle_connection()
            with reserve_evidence(self._connection):
                # data_version changes on commits by other connections, even if rows are restored.
                require(
                    self._connection.execute("PRAGMA data_version").fetchone()
                    == getattr(self, "_writer_version", None)
                )
                self._check_sealed_revision(state)
                (pages,) = self._connection.execute("PRAGMA page_count").fetchone()
                (size,) = self._connection.execute("PRAGMA page_size").fetchone()
                require(0 < pages * size <= maximum)
                image = self._connection.serialize()
                require(len(image) == pages * size)
                # Compare the actual immutable copy, including its materialized tables.
                with closing(sqlite3.connect(":memory:")) as copy:
                    copy.deserialize(image)
                    copy.execute("PRAGMA trusted_schema=OFF")
                    copy.execute("PRAGMA query_only=ON")
                    require(copy.execute("PRAGMA quick_check").fetchall() == [("ok",)])
                    require(read_rows(copy, self._version) == self._expected)
            return image
        except BaseException:
            self._write_failed = True
            raise

    def __init__(
        self, path: Path, *, create: bool, timeout: float, execution: bool = False
    ) -> None:
        self._init_locks()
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
            with suppress(BaseException):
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
        store._init_locks()
        store._connection = store._lease = None
        store._closed, store._version = False, 2
        store._pinned = _PinnedAcquisition.__new__(_PinnedAcquisition)
        store._pinned.fd = None
        try:
            store._pinned.__init__(store, anchor, clock, timeout)
            return store
        except BaseException as error:
            with suppress(BaseException):
                store.close()
            if not isinstance(error, Exception):
                raise
            raise StorageError() from None

    @_serialized
    def read_candidate(self):
        try:
            return self._pinned.read()
        except Exception:
            raise StorageError() from None

    @_serialized
    def _accept_candidate(self, candidate):
        try:
            self._pinned.accept(candidate)
        except Exception:
            raise StorageError() from None

    @_serialized
    def assert_revision(self, expected=None):
        try:
            self._idle_connection()
            require(not self._write_failed)
            require(self._rows() == (self._expected if expected is None else expected))
        except Exception:
            self._write_failed = True
            raise StorageError() from None

    @_serialized
    def initialize(self, header: dict, state: dict) -> None:
        with self._transaction() as c:
            self._writer_version = c.execute("PRAGMA data_version").fetchone()
            for statement in SCHEMA:
                c.execute(statement)
            c.execute(f"PRAGMA user_version = {self._version}")
            c.execute(f"PRAGMA application_id = {APPLICATION_ID}")
            c.execute("INSERT INTO header VALUES (1, ?)", (dumps(header),))
            c.execute("INSERT INTO checkpoint VALUES (1, ?)", (dumps(state),))
        self._read()

    @contextmanager
    def _transaction(self):
        self._idle_connection()
        require(not self._write_failed and not self._sealed)
        c = self._connection
        owned = committing = False
        try:
            c.execute("BEGIN IMMEDIATE")
            owned = True
            yield c
            require(c.in_transaction)
            committing = True
            c.commit()
            require(not c.in_transaction)
        except BaseException as error:
            if committing or (not owned and c.in_transaction):
                self._write_failed = True
            if owned and c.in_transaction:
                try:
                    c.rollback()
                    require(not c.in_transaction)
                except BaseException:
                    self._write_failed = True
            if not isinstance(error, Exception):
                raise
            raise StorageError() from None

    def _rows(self):
        self._check_path()
        return read_rows(self._connection, self._version)

    @_serialized
    def read(self) -> tuple[dict, tuple, dict]:
        self._idle_connection()
        return self._read()

    def _read(self):
        try:
            require(self._connection.execute("PRAGMA quick_check").fetchall() == [("ok",)])
            rows = self._rows()
            header, decoded, state, previous = validate_rows(rows)
            if hasattr(self, "_expected") and rows != self._expected:
                self._write_failed = True
                raise StorageError()
            if hasattr(self, "_pinned"):
                require(self._pinned.accepted)
            self._expected, self._head = rows, previous
            return header, decoded, state
        except Exception:
            raise StorageError() from None

    def append_note(self, event, state) -> bool:
        """False only for a verified non-commit; uncertainty must fence later writes."""
        require(event.get("event") in ("primary_failure", "cleanup_failure"))
        # Keep the before/after proof and the one public append under the same
        # connection lock. append itself rejects re-entry by an active operation.
        with _bounded(self._lock):
            if self._busy:
                raise StorageError()
            self._idle_connection()
            require(not self._write_failed and not self._sealed)
            previous, head = self._expected, self._head
            try:
                self.append("BROKER", event, state)
            except BaseException:
                self.assert_revision(previous)
                require(
                    not self._write_failed and self._expected == previous and self._head == head
                )
                return False
            return True

    @_serialized
    def append(self, kind: str, payload: dict, state: dict) -> None:
        """Journal, complete checkpoint, orders, keys and reservations commit together."""
        self._append(kind, payload, state)

    @_serialized
    def append_done(self, encoded: str, state: dict) -> None:
        """Commit the exact event verified and witnessed by the register."""
        self._append("DONE", None, state, encoded=encoded)

    def _append(self, kind, payload, state, *, encoded=None):
        with self._transaction() as c:
            if self._rows() != self._expected:
                self._write_failed = True
                raise StorageError()
            sequence = len(self._expected[2]) + 1
            encoded = dumps(payload) if encoded is None else encoded
            checkpoint = dumps(state)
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
            expected = (
                self._expected[0],
                checkpoint,
                self._expected[2] + ((sequence, kind, encoded, digest),),
                order_rows(state),
            )
        try:
            require(self._rows() == expected)
            self._expected, self._head = expected, digest
        except BaseException:
            self._write_failed = True
            raise

    @_serialized
    def close(self) -> None:
        self._closed = True
        with ExitStack() as resources:
            if self._lease is not None:
                resources.enter_context(release_after(os.close, self._lease))
                self._lease = None
            if hasattr(self, "_pinned"):
                resources.enter_context(release_after(self._pinned.close))
            if self._connection is not None:
                self._connection.close()
