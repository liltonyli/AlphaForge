"""Single-owner, non-revolving synthetic Paper register. No transport or legacy paths."""

import hashlib
import json
import os
import re
import stat
import uuid
from contextlib import closing, contextmanager
from decimal import Decimal
from pathlib import Path
from time import monotonic_ns

from alphaforge.backtesting.models import Side, decimal_math
from alphaforge.ibkr.activation_io import OperatorTerminal, _private_directory
from alphaforge.ibkr.observations import require
from alphaforge.ibkr.paper_buy import digest
from alphaforge.ibkr.paper_buy_financial import BuyProposal
from alphaforge.ibkr.paper_sell_history import SPY
from alphaforge.paper.codec import dumps, loads
from alphaforge.paper.models import amount
from alphaforge.paper.storage import StateStore

PROFILE = "reusable-ibkr-paper-v1-synthetic"
OPERATIONAL = "prospective-single-spy-paper-buy-v1"
DB = "register.sqlite3"
ATTEMPT = "attempt.sqlite3"
MARKER = "declaration"
CAP = Decimal(2000)


def _sync(path: Path):
    fd = _private_directory(path)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def _binding(account, client_id):
    require(type(account) is str and re.fullmatch(r"DU(?:R)?[0-9]{1,20}", account), "paper_account")
    require(type(client_id) is int and 0 < client_id < 2**31, "paper_client")


def _initial(header, profile=PROFILE):
    require(header["profile"] == profile, "register_profile")
    _binding(header["account"], header["client_id"])
    amount(header["opening_cash_holds"])
    require(
        type(header["opening_share_holds"]) is int and header["opening_share_holds"] >= 0,
        "opening_shares",
    )
    floor = header["previous_order_id"]
    require(type(floor) is int and 0 <= floor < 2**31, "opening_api_id")
    return {
        "orders": (),
        "active": None,
        "history": (),
        "inventory": 0,
        "retained": header["opening_cash_holds"],
        "last_order_id": floor,
        **({"pilot_consumed": False} if profile == OPERATIONAL else {}),
    }


def enroll_synthetic(
    root: Path,
    account: str,
    client_id: int,
    *,
    opening_cash_holds: Decimal,
    opening_share_holds: int,
    previous_order_id: int,
) -> None:
    """Create an exclusive new register under a private parent. Never open old slots."""
    header = dict(
        profile=PROFILE,
        account=account,
        client_id=client_id,
        opening_cash_holds=opening_cash_holds,
        opening_share_holds=opening_share_holds,
        previous_order_id=previous_order_id,
    )
    _create(root, header, PROFILE)


def _create(root, header, profile):
    state = _initial(header, profile)
    parent = _private_directory(root.parent)
    try:
        os.mkdir(root.name, 0o700, dir_fd=parent)
        os.fsync(parent)
    finally:
        os.close(parent)
    with closing(StateStore(root / DB, create=True, execution=True, timeout=0.1)) as store:
        store.initialize(header, state)
        _sync(root)


def _check_artifact(info):
    require(
        stat.S_ISREG(info.st_mode)
        and info.st_nlink == 1
        and info.st_uid == os.getuid()
        and stat.S_IMODE(info.st_mode) == 0o600,
        "unsafe_session_artifact",
    )


def _open_artifact(path):
    return os.fdopen(os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK), "rb")


def _files(folder: Path, *, active=False) -> dict:
    os.close(_private_directory(folder))
    result = {}
    allowed = {ATTEMPT, ATTEMPT + ".lock", MARKER, "native.sqlite3", "native.sqlite3.lock"}
    for path in folder.iterdir():
        require(path.name in allowed, "unexpected_session_artifact")
        info = path.lstat()
        _check_artifact(info)
        if active:
            # Active custody needs the inventory. Only SQLite opens working databases.
            result[path.name] = None
        else:
            with _open_artifact(path) as stream:
                opened = os.fstat(stream.fileno())
                require(os.path.samestat(info, opened), "archive_file_changed")
                _check_artifact(opened)
                result[path.name] = hashlib.file_digest(stream, "sha256").hexdigest()
    return result


@decimal_math
def _transition(header, state, kind, event):
    shapes = {
        "START": {"session", "key", "side", "limit", "fee_budget"},
        "BROKER": {"session"},
        "PREPARED": {"session", "order_id", "review_sha256"},
        "RECOVERY": {"session", "artifacts", "review_sha256"},
        "DONE": {"session", "perm_id", "exec_ids", "artifacts"},
    }
    snapshot = kind == "DONE" and "snapshot" in event
    if snapshot:
        shapes["DONE"] = {
            "session",
            "perm_id",
            "exec_ids",
            "snapshot",
            "snapshot_sha256",
            "snapshot_length",
            "snapshot_version",
        }
    if header["profile"] == OPERATIONAL:
        shapes["START"].update(("cutoff_sha256", "owner_review"))
    require(kind in shapes and set(event) == shapes[kind], "register_event_shape")
    if "review_sha256" in event:
        require(re.fullmatch(r"[0-9a-f]{64}", event["review_sha256"]), "register_approval_digest")
    active = state["active"]
    history = state["history"]
    if kind == "START":
        if header["profile"] == OPERATIONAL:
            require(
                not state["pilot_consumed"] and not history and active is None,
                "pilot_already_consumed",
            )
            pilot = header["pilot"]
            decision = event["owner_review"]
            require(
                event["side"] == Side.BUY.value
                and (event["limit"], event["fee_budget"]) == (pilot["limit"], pilot["fee_budget"])
                and re.fullmatch(r"[0-9a-f]{64}", event["cutoff_sha256"])
                and decision["status"] == "OWNER_REVIEWED"
                and decision["receipt_sha256"] == event["cutoff_sha256"]
                and re.fullmatch(r"[0-9a-f]{64}", decision["review_sha256"]),
                "pilot_exact_buy_required",
            )
        require(active is None, "previous_session_frozen")
        session, ref = event["session"], event["key"]
        prior = {x[k] for x in history for k in ("session", "key")}
        prior.update(header.get("legacy_identities", ()))
        require(
            all(type(v) is str and re.fullmatch(r"[a-f0-9]{32}", v) for v in (session, ref))
            and ref != session
            and not {session, ref} & prior,
            "session_identity_reused",
        )
        side = Side(event["side"])
        p = BuyProposal(
            header["account"],
            header["client_id"],
            session,
            SPY,
            1,
            event["limit"],
            event["fee_budget"],
            CAP,
            ref,
        )
        p.validate()
        amount(p.limit, positive=True, tick="cent")
        cash = p.fee_budget + (p.limit if side is Side.BUY else Decimal(0))
        if header["profile"] == OPERATIONAL:
            require(cash <= pilot["ceiling"], "pilot_order_ceiling")
        require(state["retained"] + cash <= CAP, "register_budget")
        require(state["inventory"] == int(side is Side.SELL), "register_inventory")
        if side is Side.SELL:
            require(header["opening_share_holds"] == 0, "share_already_reserved")
        return state | {
            **({"pilot_consumed": True} if header["profile"] == OPERATIONAL else {}),
            "active": event
            | {"phase": "ALLOCATED", "cash_hold": cash, "share_hold": int(side is Side.SELL)},
        }
    require(active is not None and event["session"] == active["session"], "wrong_active_session")
    if kind == "BROKER":
        require(active["phase"] == "ALLOCATED", "claim_allocation_required")
        return state | {"active": active | {"phase": "CLAIMED"}}
    if kind == "PREPARED":
        oid = event["order_id"]
        require(
            active["phase"] == "CLAIMED"
            and type(oid) is int
            and state["last_order_id"] < oid < 2**31,
            "declaration_identity",
        )
        return state | {
            "active": active | event | {"phase": "POTENTIALLY_SENT", "status": "UNKNOWN"},
            "last_order_id": oid,
        }
    if kind == "RECOVERY":
        require(header["profile"] == PROFILE, "operational_recovery_disabled")
        require(
            active["phase"] in {"ALLOCATED", "CLAIMED"} and MARKER not in event["artifacts"],
            "presend_proof_required",
        )
        record = active | event | {"phase": "RETIRED_NOT_SENT"}
        return state | {"active": None, "history": (*history, record)}
    require(kind == "DONE" and active["phase"] == "POTENTIALLY_SENT", "register_transition")
    if not snapshot:
        require(
            set(event["artifacts"])
            == {ATTEMPT, ATTEMPT + ".lock", MARKER, "native.sqlite3", "native.sqlite3.lock"},
            "archive_artifacts",
        )
    ids = event["exec_ids"]
    require(
        type(ids) is tuple
        and ids
        and all(type(v) is str and v for v in ids)
        and len(set(ids)) == len(ids)
        and type(event["perm_id"]) is int
        and event["perm_id"] > 0,
        "archive_native_identity",
    )
    require(
        event["perm_id"] not in header.get("legacy_perm_ids", ())
        and not set(ids).intersection(header.get("legacy_exec_ids", ())),
        "historical_native_identity_reused",
    )
    for previous in history:
        require(
            previous.get("perm_id") != event["perm_id"]
            and not set(ids).intersection(previous.get("exec_ids", ())),
            "native_identity_reused",
        )
    record = (
        active
        | {k: v for k, v in event.items() if k != "snapshot"}
        | {"phase": "ARCHIVED", "status": "FILLED_OBSERVED"}
    )
    if header["profile"] == OPERATIONAL:
        record.update(functional_signoff=False, independent_reconciliation="PENDING")
    return state | {
        "active": None,
        "history": (*history, record),
        "retained": state["retained"] + active["cash_hold"],
        "inventory": int(active["side"] == Side.BUY.value),
    }


class _Register:
    profile = PROFILE

    def declaration_bytes(self, session, *, completed=False):
        active = self.state["active"]
        require(active["session"] == session, "wrong_active_session")
        expected = dumps({k: active[k] for k in ("session", "order_id", "review_sha256")}).encode(
            "ascii"
        )
        folder = self.root / session
        if completed:
            files = _files(folder, active=True)
            require(
                set(files)
                == {ATTEMPT, ATTEMPT + ".lock", MARKER, "native.sqlite3", "native.sqlite3.lock"},
                "archive_artifacts",
            )
            require(
                all(
                    (folder / name).lstat().st_size == 0
                    for name in (ATTEMPT + ".lock", "native.sqlite3.lock")
                ),
                "unexpected_evidence_sidecar",
            )
        path = folder / MARKER
        info = path.lstat()
        _check_artifact(info)
        require(info.st_size == len(expected), "declaration_changed")
        with _open_artifact(path) as stream:
            require(os.path.samestat(info, os.fstat(stream.fileno())), "declaration_changed")
            raw = stream.read(len(expected) + 1)
        require(raw == expected, "declaration_changed")
        return raw

    def publish_snapshot(self, event, attempt, native, declaration):
        from alphaforge.ibkr.paper_archive import pack_snapshot

        encoded = dumps(event | pack_snapshot(attempt, native, declaration))
        # Validate precisely what append_done will commit, against both independent writer copies.
        decoded = loads(encoded)
        updated = self.transition(
            self.state, "DONE", decoded, originals=(attempt, native, declaration)
        )
        self.before_append("DONE", encoded)
        self.store.append_done(encoded, updated)
        self.after_append(updated)

    def before_append(self, kind, encoded):
        pass

    def after_append(self, updated):
        self.state = updated

    def transition(self, state, kind, event, *, historical=False, originals=None):
        if kind == "DONE" and not (historical and "artifacts" in event):
            from alphaforge.ibkr.paper_archive import verify_snapshot

            verify_snapshot(self.root, self.header, state, event, self.sdk, originals=originals)
        return _transition(self.header, state, kind, event)

    def __init__(self, root, store, account, client_id, *, sdk=None):
        self.sdk = sdk
        self.root, self.store = root, store
        self.header, entries, observed = store.read()
        state = _initial(self.header, self.profile)
        _binding(account, client_id)
        require(
            (account, client_id) == (self.header["account"], self.header["client_id"]),
            "register_account_client_mismatch",
        )
        for kind, event in entries:
            state = self.transition(state, kind, event, historical=True)
        require(dumps(state) == dumps(observed), "register_checkpoint_mismatch")
        self.state = state
        folders = {r["session"] for r in state["history"]}
        if state["active"] and (
            state["active"]["phase"] != "ALLOCATED" or (root / state["active"]["session"]).exists()
        ):
            folders.add(state["active"]["session"])
        require(
            {p.name for p in root.iterdir()} == folders | {DB, DB + ".lock"},
            "register_inventory_changed",
        )
        self.check_archives()
        if state["active"] and state["active"]["session"] in folders:
            active = state["active"]
            files = _files(root / active["session"], active=True)
            if active["phase"] == "POTENTIALLY_SENT":
                require(MARKER in files, "declaration_evidence_changed_frozen")
                self.declaration_bytes(active["session"])
            else:
                require(MARKER not in files, "unexpected_declaration_frozen")

    def check_archives(self):
        for archived in self.state["history"]:
            if "snapshot_version" in archived:
                continue
            require(
                _files(self.root / archived["session"]) == archived["artifacts"], "archive_changed"
            )

    def append(self, kind, event):
        require(kind != "DONE", "archive_writer_handoff_required")
        updated = self.transition(self.state, kind, event)
        self.before_append(kind, dumps(event))
        self.store.append(kind, event, updated)
        self.after_append(updated)

    def claim(self, side, limit, fee_budget, *, owner_review=None):
        require(type(side) is Side, "order_side")
        event = dict(
            session=uuid.uuid4().hex,
            key=uuid.uuid4().hex,
            side=side.value,
            limit=limit,
            fee_budget=fee_budget,
        )
        if owner_review is not None:
            event.update(cutoff_sha256=owner_review["receipt_sha256"], owner_review=owner_review)
        self.append("START", event)
        folder = self.root / event["session"]
        folder.mkdir(mode=0o700)
        _sync(self.root)
        self.append("BROKER", {"session": folder.name})
        return folder, BuyProposal(
            self.header["account"],
            self.header["client_id"],
            event["session"],
            SPY,
            1,
            limit,
            fee_budget,
            CAP,
            event["key"],
        )

    def declare(self, folder, review):
        event = dict(session=folder.name, order_id=review["order_id"], review_sha256=digest(review))
        _transition(self.header, self.state, "PREPARED", event)
        fd = os.open(folder / MARKER, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
        with os.fdopen(fd, "wb") as stream:
            stream.write(dumps(event).encode("ascii"))
            stream.flush()
            os.fsync(stream.fileno())
        _sync(folder)
        self.append("PREPARED", event)


@contextmanager
def _open(root, account, client_id, *, sdk=None):
    os.close(_private_directory(root))
    require((root / DB).is_file() and (root / (DB + ".lock")).is_file(), "missing_register")
    with closing(StateStore(root / DB, create=False, execution=True, timeout=0.1)) as store:
        yield _Register(root, store, account, client_id, sdk=sdk)


def inspect_register(root: Path, account: str, client_id: int) -> dict:
    with _open(root, account, client_id) as book:
        return book.state | {
            "profile": PROFILE,
            "funding_admitted": False,
            "settlement_verified": False,
            "retry_authorized": False,
            "trading_authorized": False,
        }


def _confirm(
    terminal,
    review,
    verb,
    deadline,
    *,
    foreground=False,
    evidence_text=None,
    accepted_clock=None,
    prompt_start_ns=None,
):
    require(type(terminal) is OperatorTerminal, "owner_tty_required")
    pin = digest(review)
    phrase = verb + " " + pin
    if foreground:
        OperatorTerminal.require_foreground(terminal)
        display = json.dumps(review, default=str, indent=2, sort_keys=True, ensure_ascii=True)
        if evidence_text is not None:
            display = (
                "Cutoff evidence and originals\n" + evidence_text + "\nOwner decision\n" + display
            )
    else:
        display = dumps(review)
    prompt = display + "\nType exactly: " + phrase + "\n"
    if foreground:
        if accepted_clock is None:
            answer = OperatorTerminal.read(terminal, prompt, secret=False, deadline_ns=deadline)
        else:
            require(
                prompt_start_ns is None or monotonic_ns() < prompt_start_ns,
                "paper_admission_expired",
            )
            answer, accepted = OperatorTerminal.read(
                terminal,
                prompt,
                secret=False,
                deadline_ns=deadline,
                accepted_clock=accepted_clock,
                prompt_start_ns=prompt_start_ns,
            )
        OperatorTerminal.require_foreground(terminal)
        require(digest(review) == pin, "owner_review_changed")
    else:
        answer = terminal.read(prompt, secret=False, deadline_ns=deadline)
    require(answer == phrase and monotonic_ns() < deadline, "owner_denied_or_expired")
    if foreground:
        return (pin, accepted) if accepted_clock is not None else pin


def retire_presend(root: Path, account: str, client_id: int, terminal: OperatorTerminal):
    """Close one proven pre-declaration identity. An interrupted close grants no order."""
    with _open(root, account, client_id) as book:
        active = book.state["active"]
        require(active and active["phase"] in {"ALLOCATED", "CLAIMED"}, "presend_proof_required")
        folder = root / active["session"]
        if active["phase"] == "ALLOCATED" and not folder.exists():
            folder.mkdir(mode=0o700)
            _sync(root)
        files = _files(folder)
        require(active["phase"] != "ALLOCATED" or not files, "allocation_ambiguous")
        require(set(files) in (set(), {ATTEMPT, ATTEMPT + ".lock"}), "presend_proof_required")
        if files:
            with closing(
                StateStore(folder / ATTEMPT, create=False, execution=True, timeout=0.1)
            ) as slot:
                header, entries, state = slot.read()
                require(
                    header["profile"] == PROFILE
                    and header["claim"] == active
                    and state["phase"] in {"CLAIMED", "APPROVED"}
                    and not state["approval_consumed"]
                    and state["transmission"] == "NOT_SENT",
                    "presend_slot_ambiguous",
                )
                for _, event in entries:
                    require(
                        event.get("event") not in {"send_declaration", "native_packet"}
                        and all(r["operation"] != "placeOrder" for r in event.get("wire", ())),
                        "presend_order_evidence",
                    )
        review = {
            "action": "retire_unsent",
            "binding": book.header,
            "claim": active,
            "artifacts": files,
        }
        _confirm(terminal, review, "RETIRE UNSENT", monotonic_ns() + 60_000_000_000)
        require(files == _files(folder), "presend_artifacts_changed")
        book.append(
            "RECOVERY", dict(session=folder.name, artifacts=files, review_sha256=digest(review))
        )
