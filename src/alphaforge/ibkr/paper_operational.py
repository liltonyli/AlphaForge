"""Admission of the consumed first SPY round trip on one Owner-controlled Mac."""

import hashlib
import os
import re
import stat
import sys
from contextlib import closing, contextmanager
from dataclasses import asdict, dataclass
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from pathlib import Path
from time import monotonic_ns

from alphaforge.backtesting.models import decimal_math
from alphaforge.ibkr.activation_io import OperatorTerminal, _private_directory
from alphaforge.ibkr.live_quote_probe import source_digest
from alphaforge.ibkr.observations import require
from alphaforge.ibkr.paper_buy import digest
from alphaforge.ibkr.paper_buy_workflow import _read_original, canonical_root
from alphaforge.ibkr.paper_execution_register import (
    ATTEMPT,
    CAP,
    DB,
    MARKER,
    OPERATIONAL,
    _binding,
    _confirm,
    _create,
    _files,
    _Register,
    _sync,
    _transition,
)
from alphaforge.ibkr.paper_operational_history import verify_buy, verify_sell_snapshot
from alphaforge.ibkr.paper_sell import locked_journal
from alphaforge.ibkr.paper_sell_history import load_buy_history, read_snapshot, require_quiescent
from alphaforge.ibkr.paper_sell_postfill import inspect_postfill
from alphaforge.ibkr.paper_sell_presend import verify_failure
from alphaforge.paper.codec import dumps
from alphaforge.paper.storage import StateStore, _digest

SOURCE_ROOT = Path(__file__).resolve().parents[3]
REGISTER = "PaperOperationalV11"
ENROLLMENT = "PaperOperationalV11Enrollment"
CUSTODY = (
    "I have inspected all Paper orders, executions, fees and activity across clients and manual "
    "trading since the pinned history. The first round trip and this register account for all "
    "activity and holds. There are no unknown orders, other obligations or pending corrections.",
    "I control this Mac and Paper TWS exclusively. Other launchers and clients are stopped. "
    "The clock is synchronized. Restoring all local history or external trades can hide an order.",
)


def require_operational_release():
    """No intake currently verifies the independent evidence required for release."""
    raise ValueError("operational_release_blocked_pending_independent_evidence")


@dataclass(frozen=True)
class HistoryPins:
    buy_journal: str
    buy_confirmation: str
    sell_journal: str
    sell_confirmation: str

    def validate(self):
        require(
            all(type(p) is str and re.fullmatch(r"[0-9a-f]{64}", p) for p in asdict(self).values()),
            "independent_history_pins_required",
        )


def _base():
    path = canonical_root().parent
    require(path == path.resolve(strict=True), "operational_path_redirected")
    os.close(_private_directory(path))
    return path


def _witness(base):
    # Outside the application data tree, so moving/restoring that entire tree cannot re-enroll.
    return base.parent / "AlphaForgePaperV11Custody"


def refuse_legacy_issuer():
    base = canonical_root().parent
    require(
        not any(
            os.path.lexists(path) for path in (base / REGISTER, base / ENROLLMENT, _witness(base))
        ),
        "legacy_operational_enrollment_present",
    )


def _sha(raw):
    return hashlib.sha256(raw).hexdigest()


def _deployment(source):
    require(source_digest(SOURCE_ROOT) == source, "operational_source_changed")
    with Path(sys.executable).open("rb") as stream:
        executable = hashlib.file_digest(stream, "sha256").hexdigest()
    return digest(
        (str(SOURCE_ROOT), source, sys.executable, str(Path(sys.executable).resolve()), executable)
    )


def _inventory(base):
    buy = base / "PaperBuyV1"
    sell = base / "PaperSellV1"
    known = (
        REGISTER,
        ENROLLMENT,
        "PaperBuyV1",
        "PaperSellV1",
        "PaperSellV12Enrollment",
        "PaperSellPostFill",
    )
    signatures = (
        DB,
        "0",
        "slot.sqlite3",
        "sell.sqlite3",
        "native.sqlite3",
        "claim",
        "AlphaForge_First_Paper_BUY.xml",
        "AlphaForge_First_Paper_SELL.xml",
        "preserved-buy.sqlite3",
    )
    for sibling in base.iterdir():
        if sibling.name not in known:
            require(
                not sibling.name.startswith(known)
                and not any(os.path.lexists(sibling / name) for name in signatures),
                "ambiguous_register_sibling",
            )
    for folder in (buy, sell, base / "PaperSellV12Enrollment", base / "PaperSellPostFill"):
        os.close(_private_directory(folder))
    require(
        {p.name for p in sell.iterdir()}
        == {
            "AlphaForge_First_Paper_BUY.xml",
            "preserved-buy.sqlite3",
            "sell.sqlite3",
            "sell.sqlite3.lock",
        }
        and {p.name for p in (base / "PaperSellV12Enrollment").iterdir()} == {"claim"}
        and {p.name for p in (base / "PaperSellPostFill").iterdir()}
        == {"AlphaForge_First_Paper_SELL.xml"}
        and {p.name for p in buy.iterdir()}
        <= {
            "slot.sqlite3",
            "slot.sqlite3.lock",
            "config",
            "OWNER_OFFLINE_PREPARATION.md",
            "OWNER_REVIEW_COMMANDS.md",
            "final-proposal-preparation-20261120.json",
            "offline-preparation.json",
            "validate-proposal-offline.py",
        },
        "unexpected_legacy_artifacts",
    )
    for path in (buy / "slot.sqlite3", sell / "preserved-buy.sqlite3", sell / "sell.sqlite3"):
        require_quiescent(path)


def _check_bytes(base, pins, enrollment):
    _inventory(base)
    sell = base / "PaperSellV1"
    for path, pin in (
        (base / "PaperBuyV1/slot.sqlite3", pins.buy_journal),
        (sell / "preserved-buy.sqlite3", pins.buy_journal),
        (sell / "AlphaForge_First_Paper_BUY.xml", pins.buy_confirmation),
        (sell / "sell.sqlite3", pins.sell_journal),
        (base / "PaperSellPostFill/AlphaForge_First_Paper_SELL.xml", pins.sell_confirmation),
    ):
        require(_sha(_read_original(path, max_bytes=64 * 1024 * 1024)) == pin, "legacy_changed")
    require(
        _read_original(base / "PaperSellV12Enrollment/claim") == enrollment.encode(),
        "legacy_enrollment_changed",
    )


@decimal_math
def _cash_holds(holds):
    return sum(
        (holds[k] for k in ("buy_cash", "buy_fees", "old_sell_fees", "successor_sell_fees")),
        Decimal(0),
    )


@contextmanager
def _history(base, sdk, pins):
    pins.validate()
    sell = base / "PaperSellV1"
    _inventory(base)
    with (
        locked_journal(base / "PaperBuyV1/slot.sqlite3") as (buy_raw, check_buy_lock),
        locked_journal(sell / "sell.sqlite3") as (sell_raw, check_sell_lock),
    ):
        require(
            (_sha(buy_raw), _sha(sell_raw)) == (pins.buy_journal, pins.sell_journal),
            "legacy_journal_pin",
        )
        link, buy_at = load_buy_history(sell, sdk, pins.buy_confirmation, pins.buy_journal)
        finding = inspect_postfill(sell, sdk, pins.sell_journal, pins.sell_confirmation)
        bh, buy_entries, bs, _ = read_snapshot(buy_raw)
        verify_buy(sdk, bh, buy_entries, bs)
        sh, entries, ss, _ = read_snapshot(sell_raw)
        verify_sell_snapshot(sdk, entries)
        old = sh["proposal"]
        successor = ss["successor"]
        sell_at = datetime.fromisoformat(finding["trade_utc"])
        require(
            dumps(sh["buy_link"]) == dumps(asdict(link))
            and bh["proposal"]["account"] == link.account
            and bh["proposal"]["client_id"] == link.client_id
            and finding["broker_correlation"] == "MATCHED"
            and finding["local_status"] == "CONFLICT"
            and finding["trade_authorized"] is finding["retry_authorized"] is False
            and buy_at <= sell_at + timedelta(seconds=1)
            and sell_at <= datetime.now(UTC)
            and -link.fees_held <= link.commission <= 0
            and bs["reserved_cash"] == bs["reserved_fees"] == 0
            and bs["status"] == "CLOSED_PRESEND"
            and not bs["orders"],
            "legacy_round_trip_conflict",
        )
        original_state = {k: v for k, v in ss.items() if not k.startswith("successor")}
        verify_failure(
            sdk,
            sh,
            entries[:2],
            original_state | {"phase": "CLAIMED", "reserved_shares": 1},
            link,
            sh["binding"]["deployment_sha256"],
            buy_at=buy_at,
            as_of=datetime.now(UTC),
        )
        holds = dict(
            buy_cash=link.cash_held,
            buy_fees=link.fees_held,
            old_sell_fees=ss["reserved_fees"],
            successor_sell_fees=successor["reserved_fees"],
            old_sell_shares=ss["reserved_shares"],
            successor_sell_shares=successor["reserved_shares"],
            reserved_lot_buy_ref=link.order_ref,
            reserved_lot_sell_ref=finding["order_reference"],
        )
        identities = (
            bh["proposal"]["session"],
            bh["proposal"]["key"],
            link.session,
            link.order_ref,
            old["session"],
            old["key"],
            finding["session"],
            finding["order_reference"],
        )
        require(len(set(identities)) == len(identities), "legacy_identity_collision")
        header = dict(
            profile=OPERATIONAL,
            account=link.account,
            client_id=link.client_id,
            pins=asdict(pins),
            historical_holds=holds,
            matched=finding,
            legacy_identities=identities,
            legacy_exec_ids=(link.broker_exec_id, finding["broker_exec_id"]),
            legacy_perm_ids=(finding["wire_perm_id"],),
            previous_order_id=finding["api_order_id"],
            opening_cash_holds=_cash_holds(holds),
            # This count concerns claims on subsequently acquired inventory only.
            opening_share_holds=0,
        )
        require(header["opening_cash_holds"] <= CAP, "historical_budget_exhausted")

        def check():
            require(_base() == base, "canonical_custody_changed")
            _check_bytes(base, pins, finding["enrollment_receipt"])
            check_buy_lock()
            check_sell_lock()

        check()
        yield header, check


def _mark(directory, n, head):
    fd = os.open(directory / str(n), os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "wb") as stream:
        stream.write(head.encode("ascii"))
        stream.flush()
        os.fsync(stream.fileno())
    _sync(directory)


def _inode(path):
    info = path.lstat()
    return info.st_dev, info.st_ino


def enroll_operational(sdk, terminal: OperatorTerminal, pins: HistoryPins, *, source_sha256: str):
    """One offline enrollment at the OS user's fixed path, independent of account/client inputs."""
    require_operational_release()
    base = _base()
    root, anchor = base / REGISTER, base / ENROLLMENT
    witness = _witness(base)
    require(
        not any(os.path.lexists(p) for p in (root, anchor, witness)), "operational_already_enrolled"
    )
    deployment = _deployment(source_sha256)
    with _history(base, sdk, pins) as (history, check):
        review = history | dict(
            source_sha256=source_sha256, deployment_sha256=deployment, custody=CUSTODY
        )
        _confirm(terminal, review, "ENROLL PAPER HISTORY", monotonic_ns() + 60_000_000_000)
        check()
        require(_deployment(source_sha256) == deployment, "deployment_changed")
        witness.mkdir(mode=0o700)
        parent_fd = os.open(witness.parent, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
        try:
            os.fsync(parent_fd)
        finally:
            os.close(parent_fd)
        anchor.mkdir(mode=0o700)
        _sync(base)
        header = review | {"anchor_inode": _inode(anchor), "witness_inode": _inode(witness)}
        _create(root, header, OPERATIONAL)
        for directory in (witness, anchor):
            _mark(directory, 0, digest((header, _inode(root))))
        return history["historical_holds"]


class _OperationalRegister(_Register):
    profile = OPERATIONAL

    def check_files(self, *, native_stage):
        root = self.root
        _private_db(root)
        sessions = {record["session"] for record in self.state["history"]}
        active = self.state["active"]
        if active:
            sessions.add(active["session"])
            folder = root / active["session"]

            files = _files(folder)
            expected = {ATTEMPT, ATTEMPT + ".lock"}
            if active["phase"] == "POTENTIALLY_SENT":
                expected.add(MARKER)
                declaration = {k: active[k] for k in ("session", "order_id", "review_sha256")}
                require(files.get(MARKER) == digest(declaration), "declaration_changed")
                if native_stage == "completed" or (
                    native_stage == "inspection" and "native.sqlite3" in files
                ):
                    expected.update(("native.sqlite3", "native.sqlite3.lock"))
            require(set(files) == expected, "unexpected_attempt_files")
        require(
            {p.name for p in root.iterdir()} == sessions | {DB, DB + ".lock"},
            "register_inventory_changed",
        )

    def check_custody(self, *, native_stage="before"):
        self.check_history()
        self.check_files(native_stage=native_stage)
        self.check_anchor()
        self.store.assert_revision()

    def check_anchor(self):
        anchor = self.root.parent / ENROLLMENT
        witness = _witness(self.root.parent)
        require(
            self.root == _base() / REGISTER
            and self.header["anchor_inode"] == _inode(anchor)
            and self.header["witness_inode"] == _inode(witness),
            "operational_anchor_mismatch",
        )
        for directory in (witness, anchor):
            os.close(_private_directory(directory))
            require(
                {p.name for p in directory.iterdir()} == {str(n) for n in range(self.sequence + 1)}
                and _read_original(directory / "0")
                == digest((self.header, _inode(self.root))).encode()
                and all(
                    _read_original(directory / str(i)) == row[3].encode("ascii")
                    for i, row in enumerate(self.store._expected[2], 1)
                ),
                "operational_anchor_mismatch",
            )

    def append(self, kind, event):
        require(kind != "RECOVERY", "operational_recovery_disabled")
        if kind == "DONE":
            self.check_custody(native_stage="completed")
            self.check_archives()
            require(_files(self.root / event["session"]) == event["artifacts"], "archive_changed")
        updated = _transition(self.header, self.state, kind, event)
        self.check_anchor()
        self.store.assert_revision()
        seq = self.sequence + 1
        head = _digest(self.store._head, seq, kind, dumps(event))
        # An interrupted pair leaves a higher independent watermark and blocks reopening.
        for directory in (_witness(self.root.parent), self.root.parent / ENROLLMENT):
            _mark(directory, seq, head)
        self.store.append(kind, event, updated)
        self.sequence, self.state = seq, updated


def _private_db(root):
    os.close(_private_directory(root))
    for name in (DB, DB + ".lock"):
        info = (root / name).lstat()
        require(
            stat.S_ISREG(info.st_mode)
            and info.st_nlink == 1
            and info.st_uid == os.getuid()
            and stat.S_IMODE(info.st_mode) == 0o600,
            "unsafe_operational_database",
        )
    require_quiescent(root / DB)


@contextmanager
def _open_operational(sdk, source_sha256):
    base = _base()
    root = base / REGISTER
    os.close(_private_directory(root))
    require(
        all((root / name).is_file() for name in (DB, DB + ".lock")), "missing_operational_register"
    )
    _private_db(root)
    deployment = _deployment(source_sha256)
    with closing(StateStore(root / DB, create=False, execution=True, timeout=0.1)) as store:
        header, entries, _ = store.read()
        require(
            header["profile"] == OPERATIONAL and header["deployment_sha256"] == deployment,
            "operational_deployment",
        )
        with _history(base, sdk, HistoryPins(**header["pins"])) as (history, check):
            expected = history | dict(
                source_sha256=source_sha256,
                deployment_sha256=deployment,
                custody=CUSTODY,
                anchor_inode=_inode(base / ENROLLMENT),
                witness_inode=_inode(_witness(base)),
            )
            require(dumps(header) == dumps(expected), "operational_history_changed")
            _binding(header["account"], header["client_id"])
            book = _OperationalRegister(root, store, header["account"], header["client_id"])
            book.check_history, book.sequence = check, len(entries)
            book.check_custody(native_stage="inspection")
            yield book


def inspect_operational(sdk, source_sha256):
    """Return reviewed custody, retained claims and pending identity for local inspection."""
    with _open_operational(sdk, source_sha256) as book:
        return dict(
            profile=book.profile,
            historical_holds=book.header["historical_holds"],
            retained=book.state["retained"],
            active=book.state["active"],
            history=book.state["history"],
            retry_authorized=False,
            trading_authorized=False,
        )
