"""Offline evidence journal, not an execution core, reservation owner or ledger.

Fresh isolated StateStore v2 profile, unchanged SQL/codec. One supplied intent,
key and native identity per file. Replays never query a broker, book a fill,
release a reservation, rearm a Kill Switch or authorize/resend an order.
"""

import hashlib
import json
import os
import stat
from dataclasses import asdict, dataclass, fields
from datetime import datetime, timedelta
from pathlib import Path
from threading import RLock
from typing import Self

from alphaforge.backtesting.models import Side, decimal_math
from alphaforge.ibkr import observations as o
from alphaforge.ibkr.activation_io import _private_directory
from alphaforge.ibkr.callback_bridge import (
    DEFAULT_LIMITS,
    Capture,
    Limits,
    NativeObservation,
    Observation,
    _encode,
    replay_native_captures,
)
from alphaforge.ibkr.execution_evidence import Binding, Provenance, SourceKind
from alphaforge.ibkr.paper_sell_callbacks import SellEchoTerms
from alphaforge.paper.codec import dumps
from alphaforge.paper.fake_models import PreparedOrder, Reservation, Transmission
from alphaforge.paper.financial_admission import validate_contract
from alphaforge.paper.models import OrderRecord, OrderState, amount, identifier
from alphaforge.paper.storage import StateStore, StorageError

PROFILE = "offline-ibkr-native-evidence-v1"
MAX_RECEIPTS = 32
MAX_JOURNAL_BYTES = 8_000_000


@dataclass(frozen=True, repr=False)
class NativeJournalBinding:
    schema_version: int
    path: str
    owner: Binding
    prepared: PreparedOrder
    native_order: o.NativeOrderIdentity
    reservation: Reservation
    transmission_claim: Transmission
    acquisition_started_at: datetime
    history_from: datetime
    max_age: timedelta


def sell_echo_terms(binding: NativeJournalBinding) -> SellEchoTerms | None:
    owner, prepared, identity = binding.owner, binding.prepared, binding.native_order
    request = prepared.intent.request
    if (
        owner.database == "paper-sell-slot"
        and owner.policy_version == "paper-sell-v1"
        and binding.transmission_claim is Transmission.POTENTIALLY_SENT
        and (identity.conId, identity.symbol) == (756733, "SPY")
        and request.side is Side.SELL
        and request.quantity == 1
        and prepared.order_id == prepared.client_order_id == prepared.idempotency_key
    ):
        return SellEchoTerms(
            identity.account,
            identity.clientId,
            identity.orderId,
            prepared.idempotency_key,
            prepared.intent.limit_price,
        )
    return None


@dataclass(frozen=True, repr=False)
class NativeReceipt:
    schema_version: int
    provenance: Provenance
    native: NativeObservation
    history_complete: bool | None = None
    covered_from: datetime | None = None
    covered_through: datetime | None = None


@dataclass(frozen=True, repr=False)
class RecoveryReport:
    native: NativeObservation | None
    reservation_claim: Reservation
    transmission_claim: Transmission
    receipts: int
    quarantine: tuple[str, ...]
    incomplete: tuple[str, ...]

    @property
    def status(self) -> str:
        if self.quarantine:
            return "QUARANTINED"
        if self.incomplete or self.native is None:
            return "INCOMPLETE"
        return self.native.status

    @property
    def execution_authorized(self) -> bool:
        return False

    @property
    def execution_fenced(self) -> bool:
        return True

    @property
    def recovery_required(self) -> bool:
        return True

    def __bool__(self) -> bool:
        raise TypeError("persisted evidence is not recovery or execution authority")

    def to_json(self) -> str:
        return json.dumps(
            {
                "schema_version": 1,
                "profile": PROFILE,
                "status": self.status,
                "receipts": self.receipts,
                "execution_authorized": False,
                "execution_fenced": True,
                "recovery_required": True,
                "reservation_released": False,
                "history_coverage_verified": False,
                "broker_outcome_verified": False,
                "fee_finality_verified": False,
            },
            sort_keys=True,
        )


def _utc(value: datetime) -> None:
    validate_contract(value, datetime)
    o.require(value.utcoffset() == timedelta(0), "journal_utc")


@decimal_math
def _validate_binding(binding: NativeJournalBinding) -> None:
    o.require(
        type(binding) is NativeJournalBinding
        and binding.schema_version == 1
        and type(binding.schema_version) is int,
        "journal_binding",
    )
    o.require(set(vars(binding)) == {f.name for f in fields(binding)}, "journal_binding")
    validate_contract(binding.owner, Binding)
    validate_contract(binding.prepared, PreparedOrder)
    validate_contract(binding.reservation, Reservation)
    o._native_identity(binding.native_order)
    for f in fields(binding.owner):
        value = getattr(binding.owner, f.name)
        if type(value) is str:
            o.text(value, 128)
    o.require(
        binding.owner.client_id == binding.native_order.clientId
        and binding.owner.account == binding.native_order.account
        and binding.owner.owner_epoch > 0,
        "journal_identity",
    )
    o.require(
        type(binding.path) is str
        and Path(binding.path).is_absolute()
        and Path(binding.path).suffix == ".sqlite3",
        "journal_path",
    )
    o.require(".." not in Path(binding.path).parts, "journal_path")
    for value in (
        binding.prepared.order_id,
        binding.prepared.client_order_id,
        binding.prepared.idempotency_key,
    ):
        identifier(value)
    o.require(
        binding.prepared.intent.request.symbol == binding.native_order.symbol, "journal_intent"
    )
    o.require(type(binding.transmission_claim) is Transmission, "journal_transmission")
    for value in (
        binding.acquisition_started_at,
        binding.history_from,
        binding.prepared.prepared_at,
    ):
        _utc(value)
    o.require(
        binding.history_from <= binding.prepared.prepared_at <= binding.acquisition_started_at,
        "journal_interval",
    )
    o.require(
        type(binding.max_age) is timedelta
        and timedelta(0) < binding.max_age <= timedelta(minutes=5),
        "journal_age",
    )
    # Reuse the existing conservative reservation projection; this object is an
    # expectation only, never imported into an execution core as a submitted order.
    order = OrderRecord(
        binding.prepared.order_id,
        binding.prepared.idempotency_key,
        binding.prepared.intent,
        OrderState.SUBMITTED,
        binding.prepared.prepared_at,
    )
    amount(order.reserved_cash)
    o.require(
        binding.reservation.cash >= order.reserved_cash
        and binding.reservation.shares >= order.reserved_shares
        and binding.reservation.fees >= order.reserved_fees,
        "journal_reservation",
    )


def _binding_data(binding: NativeJournalBinding) -> dict:
    return {
        **vars(binding),
        "owner": asdict(binding.owner),
        "native_order": asdict(binding.native_order),
    }


def _policy_data(policy: o.Policy) -> dict:
    o.replay(policy, (), complete=False)
    return asdict(policy)


def _source_data(native: NativeObservation) -> dict:
    o.require(
        type(native) is NativeObservation and type(native.observation) is Observation,
        "journal_source",
    )
    source = native.observation
    o.require(
        type(source.captures) is tuple and all(type(c) is Capture for c in source.captures),
        "journal_source",
    )
    o.require(
        len(source.captures) <= 4096
        and all(type(c.source) is bytes and len(c.source) <= 262_144 for c in source.captures)
        and sum(len(c.source) for c in source.captures) <= 4_194_304,
        "journal_source_bound",
    )
    return {
        "policy": _policy_data(source.policy),
        "client_id": source.connection_client_id,
        "scope": source.order_scope,
        "started_ns": source.started_ns,
        "observed_ns": source.observed_ns,
        "deadline_ns": source.deadline_ns,
        "problems": source.problems,
        "captures": tuple({**asdict(c), "source": c.source.hex()} for c in source.captures),
    }


def native_source_sha256(native: NativeObservation) -> str:
    """Content binding only; never source authentication."""
    return hashlib.sha256(dumps(_source_data(native)).encode("ascii")).hexdigest()


def _receipt_data(receipt: NativeReceipt, evaluated_at: datetime) -> dict:
    o.require(
        type(receipt) is NativeReceipt
        and type(receipt.schema_version) is int
        and receipt.schema_version == 1,
        "journal_receipt",
    )
    validate_contract(receipt.provenance, Provenance)
    o.require(type(receipt.history_complete) in (bool, type(None)), "journal_coverage")
    for at in (receipt.covered_from, receipt.covered_through):
        if at is not None:
            _utc(at)
    _utc(evaluated_at)
    return {
        "schema_version": 1,
        "provenance": {**asdict(receipt.provenance), "kind": receipt.provenance.kind.value},
        "source": _source_data(receipt.native),
        "history_complete": receipt.history_complete,
        "covered_from": receipt.covered_from,
        "covered_through": receipt.covered_through,
        "evaluated_at": evaluated_at,
    }


class NativeEvidenceJournal:
    """Single-writer, one-intent evidence file. No send/authorize/rearm API.

    Reservations are immutable externally supplied claims, not this file's funds.
    Every recovery remains fenced, even after internally consistent full replay.
    """

    @classmethod
    def create(
        cls,
        binding: NativeJournalBinding,
        policy: o.Policy,
        *,
        limits: Limits = DEFAULT_LIMITS,
        wrapper_type: type | None = None,
    ) -> Self:
        return cls._open(binding, policy, limits, wrapper_type, create=True)

    @classmethod
    def open(
        cls,
        binding: NativeJournalBinding,
        policy: o.Policy,
        *,
        limits: Limits = DEFAULT_LIMITS,
        wrapper_type: type | None = None,
    ) -> Self:
        return cls._open(binding, policy, limits, wrapper_type, create=False)

    @classmethod
    def _open(
        cls,
        binding: NativeJournalBinding,
        policy: o.Policy,
        limits: Limits,
        wrapper_type: type | None,
        *,
        create: bool,
    ) -> Self:
        instance = cls.__new__(cls)
        instance._store = None
        instance._failed = True
        instance._lock = RLock()
        try:
            instance._configure(binding, policy, limits, wrapper_type)
            o.require(Path(binding.path) == Path(binding.path).resolve(), "journal_path")
            directory = _private_directory(Path(binding.path).parent)
            os.close(directory)
            if not create:
                o.require(
                    Path(binding.path).stat().st_size <= 32 * 1024 * 1024, "journal_file_bound"
                )
            instance._store = StateStore(
                Path(binding.path), create=create, timeout=0.1, execution=True
            )
            instance._private_files()
            instance._state = instance._initial()
            if create:
                instance._store.initialize(instance._header, instance._state)
                fd = _private_directory(Path(binding.path).parent)
                try:
                    os.fsync(fd)
                finally:
                    os.close(fd)
            else:
                instance._replay_rows(*instance._store.read())
            instance._failed = False
            return instance
        except BaseException as error:
            instance.close()
            if not isinstance(error, Exception):
                raise
            raise StorageError() from None

    def _configure(self, binding, policy, limits, wrapper_type):
        _validate_binding(binding)
        o.require(
            policy.native_orders == (binding.native_order,)
            and policy.account == binding.owner.account
            and policy.clientIds == (binding.owner.client_id,),
            "journal_policy",
        )
        # Validate limits and optional verified generated message types before I/O.
        replay_native_captures(
            policy,
            client_id=binding.owner.client_id,
            limits=limits,
            started_ns=0,
            observed_ns=0,
            captures=(),
            problems=(),
            wrapper_type=wrapper_type,
        )
        self._binding, self._policy, self._limits = binding, policy, limits
        self._wrapper_type = wrapper_type
        self._payloads, self._native = (), None
        self._header = {
            "schema_version": 1,
            "profile": PROFILE,
            "binding": _binding_data(binding),
            "policy": _policy_data(policy),
            "limits": asdict(limits),
            "protobuf": wrapper_type is not None,
        }

    def _replay_rows(self, header, entries, checkpoint):
        o.require(dumps(header) == dumps(self._header), "journal_registration")
        o.require(len(entries) <= MAX_RECEIPTS, "journal_bound")
        for kind, payload in entries:
            o.require(kind == "BROKER", "journal_kind")
            self._state, self._native = self._apply(payload)
            self._payloads += (payload,)
        o.require(dumps(checkpoint) == dumps(self._state), "journal_replay_mismatch")

    @classmethod
    def replay_sealed(cls, binding, policy, limits, wrapper_type, rows, evaluated_at):
        """Use only the supplied, structurally validated archive rows for receipt recovery."""
        replay = cls.__new__(cls)
        replay._configure(binding, policy, limits, wrapper_type)
        replay._state = replay._initial()
        replay._replay_rows(*rows)
        replay._failed = False
        return replay._recovery_report(evaluated_at)

    def seal(self):
        with self._lock:
            o.require(not self._failed, "journal_fenced")
            self._private_files()
            self._store.seal(self._state)

    def sealed_image(self, maximum):
        with self._lock:
            o.require(not self._failed, "journal_fenced")
            self._private_files()
            return self._store.sealed_image(self._state, maximum=maximum)

    def _initial(self) -> dict:
        return {
            "orders": (),
            "schema_version": 1,
            "receipts": 0,
            "quarantine": (),
            "incomplete": ("no_committed_receipt",),
            "facts_sha256": None,
        }

    def _private_files(self) -> None:
        directory = _private_directory(Path(self._binding.path).parent)
        os.close(directory)
        for path in (
            Path(self._binding.path),
            self._store.path.with_name(self._store.path.name + ".lock"),
        ):
            info = path.lstat()
            o.require(
                stat.S_ISREG(info.st_mode)
                and info.st_nlink == 1
                and info.st_uid == os.getuid()
                and stat.S_IMODE(info.st_mode) == 0o600,
                "journal_private_file",
            )
        self._store._check_path()

    def _apply(self, payload: dict) -> tuple[dict, NativeObservation]:
        o.require(
            type(payload) is dict
            and set(payload)
            == {
                "schema_version",
                "provenance",
                "source",
                "history_complete",
                "covered_from",
                "covered_through",
                "evaluated_at",
            }
            and type(payload["schema_version"]) is int
            and payload["schema_version"] == 1,
            "journal_payload",
        )
        o.require(
            len(self._payloads) < MAX_RECEIPTS
            and sum(len(dumps(p)) for p in (*self._payloads, payload)) <= MAX_JOURNAL_BYTES,
            "journal_bound",
        )
        source = payload["source"]
        o.require(
            type(source) is dict
            and set(source)
            == {
                "policy",
                "client_id",
                "scope",
                "started_ns",
                "observed_ns",
                "deadline_ns",
                "problems",
                "captures",
            },
            "journal_source",
        )
        provenance = Provenance(
            **{
                **payload["provenance"],
                "kind": SourceKind(payload["provenance"]["kind"]),
                "binding": Binding(**payload["provenance"]["binding"]),
            }
        )
        validate_contract(provenance, Provenance)
        now = payload["evaluated_at"]
        _utc(now)
        for at in (provenance.started_at, provenance.completed_at, provenance.expires_at):
            _utc(at)
        o.require(type(payload["history_complete"]) in (bool, type(None)), "journal_coverage")
        quarantine = list(self._state["quarantine"])
        incomplete = []

        def flag(condition: bool, code: str) -> None:
            if condition and code not in quarantine:
                quarantine.append(code)

        flag(provenance.schema_version != 1 or provenance.sdk_version != "1052.1", "source_version")
        flag(provenance.binding != self._binding.owner, "source_binding_mismatch")
        flag(
            provenance.kind not in {SourceKind.SYNTHETIC, SourceKind.BROKER_OBSERVED},
            "unsupported_origin",
        )
        flag(
            provenance.started_at != self._binding.acquisition_started_at
            or not provenance.started_at <= provenance.completed_at <= now < provenance.expires_at,
            "source_interval_or_expiry",
        )
        flag(now - provenance.started_at >= self._binding.max_age, "stale_at_acquisition")
        flag(
            provenance.source_sha256 != hashlib.sha256(dumps(source).encode("ascii")).hexdigest(),
            "source_hash_mismatch",
        )
        flag(
            dumps(source["policy"]) != dumps(_policy_data(self._policy))
            or type(source["client_id"]) is not int
            or source["client_id"] != self._binding.owner.client_id
            or source["scope"] != "api_client",
            "callback_scope_mismatch",
        )
        flag(
            source["deadline_ns"] != source["started_ns"] + self._limits.timeout_ns,
            "callback_deadline_mismatch",
        )
        if self._payloads:
            prior = self._payloads[-1]
            old = prior["source"]
            flag(
                source["captures"][: len(old["captures"])] != old["captures"]
                or source["started_ns"] != old["started_ns"]
                or source["observed_ns"] < old["observed_ns"],
                "capture_prefix_conflict",
            )
            flag(now < prior["evaluated_at"], "acquisition_clock_rollback")
        flag(
            any(p["provenance"]["evidence_id"] == provenance.evidence_id for p in self._payloads),
            "receipt_id_reuse",
        )
        captures = tuple(
            Capture(**{**c, "source": bytes.fromhex(c["source"])}) for c in source["captures"]
        )
        native = replay_native_captures(
            self._policy,
            client_id=self._binding.owner.client_id,
            limits=self._limits,
            started_ns=source["started_ns"],
            observed_ns=source["observed_ns"],
            captures=captures,
            problems=source["problems"],
            wrapper_type=self._wrapper_type,
            sell_terms=sell_echo_terms(self._binding),
        )
        flag(native.status == "QUARANTINED", "native_quarantine")
        snapshot = native.observation.snapshot
        if snapshot is not None:
            expected_side = (
                "BOT" if self._binding.prepared.intent.request.side is Side.BUY else "SLD"
            )
            flag(
                any(
                    x.side != expected_side
                    or x.cumQty > self._binding.prepared.intent.request.quantity
                    for x in snapshot.executions
                ),
                "intent_execution_conflict",
            )
            flag(
                bool(snapshot.executions)
                and self._binding.transmission_claim is Transmission.NOT_SENT,
                "not_sent_with_execution",
            )
        if native.status == "INCOMPLETE":
            incomplete.append("native_incomplete")
        start, through = payload["covered_from"], payload["covered_through"]
        for at in (start, through):
            if at is not None:
                _utc(at)
        if payload["history_complete"] is not True or start is None or through is None:
            incomplete.append("history_coverage_unknown")
        else:
            flag(start > through or through > provenance.completed_at, "coverage_interval_invalid")
            if start > self._binding.history_from or through < provenance.completed_at:
                incomplete.append("history_coverage_gap")
        facts = _encode(asdict(snapshot), 4_194_304) if snapshot is not None else b""
        return {
            "orders": (),
            "schema_version": 1,
            "receipts": len(self._payloads) + 1,
            "quarantine": tuple(quarantine),
            "incomplete": tuple(incomplete),
            "facts_sha256": hashlib.sha256(facts).hexdigest(),
        }, native

    def record(self, receipt: NativeReceipt, *, evaluated_at: datetime) -> RecoveryReport:
        with self._lock:
            try:
                o.require(not self._failed, "journal_fenced")
                payload = _receipt_data(receipt, evaluated_at)
                self._private_files()
                self._store.assert_revision()
                if self._payloads and {k: v for k, v in payload.items() if k != "evaluated_at"} == {
                    k: v for k, v in self._payloads[-1].items() if k != "evaluated_at"
                }:
                    return self.report(evaluated_at=evaluated_at)
                state, native = self._apply(payload)
                self._store.append("BROKER", payload, state)
                self._payloads += (payload,)
                self._state, self._native = state, native
                return self.report(evaluated_at=evaluated_at)
            except BaseException as error:
                self._failed = True
                if not isinstance(error, Exception):
                    raise
                raise StorageError() from None

    def report(self, *, evaluated_at: datetime) -> RecoveryReport:
        with self._lock:
            _utc(evaluated_at)
            if not self._failed:
                try:
                    self._private_files()
                    self._store.assert_revision()
                except Exception:
                    self._failed = True
            return self._recovery_report(evaluated_at)

    def _recovery_report(self, evaluated_at):
        _utc(evaluated_at)
        incomplete = list(self._state["incomplete"])
        quarantine = list(self._state["quarantine"])
        if self._failed:
            quarantine.append("journal_fenced")
        if self._payloads:
            last = self._payloads[-1]
            if evaluated_at < last["evaluated_at"]:
                quarantine.append("current_clock_rollback")
            if (
                evaluated_at - self._binding.acquisition_started_at >= self._binding.max_age
                or evaluated_at >= last["provenance"]["expires_at"]
            ):
                incomplete.append("stale_current_evidence")
        return RecoveryReport(
            self._native,
            self._binding.reservation,
            self._binding.transmission_claim,
            len(self._payloads),
            tuple(quarantine),
            tuple(incomplete),
        )

    def close(self) -> None:
        with self._lock:
            self._failed = True
            if self._store is not None:
                self._store.close()

    def __enter__(self) -> Self:
        return self

    def __exit__(self, *_exc: object) -> None:
        self.close()
