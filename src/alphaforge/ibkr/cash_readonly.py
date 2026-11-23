"""Default-disabled, one-shot Paper cash diagnostics; no execution authority.

The separate launcher requires fresh scope-bound controlling-terminal consent.
Only handshake and one selected bounded diagnostic download plus its cancellation
may reach the transport. Account Updates is an explicit opt-in diagnostic mode.
"""

import json
import re
import socket
import uuid
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import asdict, dataclass
from datetime import UTC, datetime
from time import monotonic_ns, sleep
from types import MethodType

from alphaforge.ibkr.activation_io import OperatorTerminal, PrivateEvidence
from alphaforge.ibkr.callback_bridge import Capture
from alphaforge.ibkr.cash_diagnostics import (
    CashEvidenceBinding,
    _Callbacks,
    analyze_cash_evidence,
)
from alphaforge.ibkr.live_quote_probe import Endpoint, digest
from alphaforge.ibkr.observations import require
from alphaforge.ibkr.paper_buy_financial import TAGS
from alphaforge.ibkr.runtime_lease import LocalClientLease
from alphaforge.ibkr.sdk_source import SOURCE_HASH
from alphaforge.ibkr.wire import SDKBindings, _WireBoundary
from alphaforge.ibkr.wire_transport import Packet

PROFILE = "ibkr-paper-cash-readonly-v1"
UPDATES_PROFILE = "ibkr-paper-account-updates-diagnostic-v1"
REQUEST_ID = 9001
SUMMARY_SECONDS = 10
SIGNATURES = {
    "startApi": (),
    "reqAccountSummary": ("reqId", "groupName", "tags"),
    "cancelAccountSummary": ("reqId",),
    "disconnect": (),
}
MESSAGE_IDS = {"startApi": 71, "reqAccountSummary": 62, "cancelAccountSummary": 63}


@dataclass(frozen=True)
class CashConfig:
    account: str
    client_id: int
    endpoint: Endpoint = Endpoint()
    account_updates: bool = False

    def validate(self) -> None:
        require(type(self) is CashConfig, "cash_config_type")
        require(type(self.account_updates) is bool, "cash_mode_type")
        require(
            type(self.account) is str and re.fullmatch(r"DU(?:R)?[0-9]{1,28}", self.account),
            "cash_account_syntax",
        )
        require(
            type(self.client_id) is int and 1 <= self.client_id <= 2_147_483_647,
            "cash_client_id",
        )
        require(type(self.endpoint) is Endpoint and self.endpoint == Endpoint(), "cash_endpoint")


class _CashActivation:
    def __init__(self, check: Callable[[], None]) -> None:
        self.check = check
        self.opened = False

    def open_socket(self) -> socket.socket:
        self.check()
        require(not self.opened, "cash_socket_reuse")
        self.opened = True
        return socket.socket(socket.AF_INET, socket.SOCK_STREAM)

    @contextmanager
    def authorized_io(self) -> Iterator[None]:
        self.check()
        yield


class _CashBoundary(_WireBoundary):
    _signatures = SIGNATURES
    _message_ids = MESSAGE_IDS
    _frame_limit = 3

    def __init__(self, *args: object, **kwargs: object) -> None:
        updates = kwargs["config"].account_updates
        if updates:
            self._signatures = {
                "startApi": (),
                "reqAccountUpdates": ("subscribe", "acctCode"),
                "disconnect": (),
            }
            self._message_ids = {
                "startApi": 71,
                "reqAccountUpdates": 6,
                "unsubscribeAccountUpdates": 6,
            }
        super().__init__(*args, **kwargs)
        self.config.validate()
        self.lifecycle: list[dict] = []
        self.requests = {
            "startApi": (),
            "reqAccountSummary": (REQUEST_ID, "All", ",".join(TAGS)),
            "cancelAccountSummary": (REQUEST_ID,),
        }
        helpers = {
            "startApi": ("createStartApiRequestProto", (self.config.client_id, "")),
            "reqAccountSummary": (
                "createAccountSummaryRequestProto",
                self.requests["reqAccountSummary"],
            ),
            "cancelAccountSummary": (
                "createCancelAccountSummaryRequestProto",
                self.requests["cancelAccountSummary"],
            ),
        }
        if updates:
            self.requests = {
                "startApi": (),
                "reqAccountUpdates": (True, self.config.account),
                "unsubscribeAccountUpdates": (False, self.config.account),
            }
            # Two distinct once-only receipts share one official SDK method.
            # Neither direct SDK access nor an arbitrary second subscription is allowed.
            self._methods["unsubscribeAccountUpdates"] = self.sdk.client.reqAccountUpdates
            self._signatures = self._signatures | {"unsubscribeAccountUpdates": ()}
            original = self.sdk.client.reqAccountUpdatesProtoBuf

            def account_proto(client, message):
                if self._active not in {"reqAccountUpdates", "unsubscribeAccountUpdates"}:
                    self._deny("cash_updates_helper_denied")
                return original(client, message)

            self._client.reqAccountUpdatesProtoBuf = MethodType(account_proto, self._client)
            helpers = {
                "startApi": ("createStartApiRequestProto", (self.config.client_id, "")),
                "reqAccountUpdates": ("createAccountDataRequestProto", (True, self.config.account)),
                "unsubscribeAccountUpdates": (
                    "createAccountDataRequestProto",
                    (False, self.config.account),
                ),
            }
        self.payloads = {
            operation: getattr(
                self.sdk.client,
                "reqAccountUpdates" if operation == "unsubscribeAccountUpdates" else operation,
            )
            .__globals__[name](*values)
            .SerializeToString()
            for operation, (name, values) in helpers.items()
        }

    def invoke(self, operation: str, args: tuple = ()) -> None:
        try:
            self.activation.check()
            require(
                operation in self.requests and args == self.requests[operation],
                "cash_request_denied",
            )
            super().invoke(operation, args)
        except BaseException:
            self.fail("cash_dispatch_failed")
            raise

    def _capture(self, message_id: int, payload: str | bytes, protobuf: bool) -> None:
        try:
            self.activation.check()
            require(
                self.negotiated_version is not None and 219 <= self.negotiated_version <= 226,
                "cash_server_version",
            )
            require(
                protobuf is True
                and type(payload) is bytes
                and payload == self.payloads.get(self._active),
                "cash_payload_denied",
            )
            super()._capture(message_id, payload, protobuf)
        except BaseException:
            self.fail("cash_payload_failed")
            raise

    def record_lifecycle(self, operation: str, *, complete: bool = True) -> None:
        require(
            operation
            in {
                "connect_attempt",
                "connect_returned",
                "physical_close_attempt",
                "physical_close_confirmed",
                "physical_close_failed",
            }
            and len(self.lifecycle) < 16,
            "cash_lifecycle_bound",
        )
        self.lifecycle.append(
            {
                "operation": operation,
                "complete": complete,
                "acquired_ns": self.trace.now(),
                "acquired_utc": datetime.now(UTC).isoformat(),
            }
        )


class _CashCapture(_Callbacks):
    """Retain every decoder source; field adequacy is decided by offline replay."""

    def __init__(
        self, sdk: SDKBindings, config: CashConfig, lease: LocalClientLease, generation: str
    ) -> None:
        super().__init__(sdk)
        self.config, self.lease, self.generation = config, lease, generation
        self.epoch = lease.epoch
        self.boundary: _CashBoundary | None = None
        self.packet: Packet | None = None
        self.captures: list[Capture] = []
        self.accounts = False
        self.next_id = False
        self.summary_ended = False
        self.failed = False
        self.closed = False
        self.native_close_seen = False
        self.information_codes: set[int] = set()

    def check_binding(self) -> None:
        self.lease.check()
        b = self.boundary
        require(
            b is not None
            and b.lease is self.lease
            and b.config is self.config
            and b.generation == self.generation
            and self.lease.epoch == self.epoch
            and (
                b._client.clientId == self.config.client_id or (b.closed and self.native_close_seen)
            ),
            "cash_binding_changed",
        )

    def receive(self, name: str, args: tuple, kwargs: dict) -> None:
        try:
            self.check_binding()
            b = self.boundary
            lifecycle = (name == "connectAck" and b.connecting) or (
                name == "connectionClosed" and b.closing
            )
            require(
                not self.closed and (lifecycle or (self.packet is not None and b._decoding)),
                "cash_callback_without_packet",
            )
            super().receive(name, args, kwargs)
            self.captures.append(
                Capture(
                    1,
                    len(self.captures) + 1,
                    monotonic_ns(),
                    name,
                    self.rows[-1][3],
                    None,
                    self.packet_id or None,
                    self.message_id or None,
                )
            )
            if name.endswith("ProtoBuf"):
                return  # Complete native/classic correspondence is replayed before reporting.
            require(not kwargs, "cash_callback_keywords")
            if name == "connectAck":
                require(args == (), "cash_connect_callback")
            elif name == "connectionClosed":
                require(args == () and not self.native_close_seen, "cash_duplicate_close")
                self.native_close_seen = True
            elif name == "managedAccounts":
                require(not self.accounts and args == (self.config.account,), "cash_account")
                self.accounts = True
            elif name == "nextValidId":
                require(
                    not self.next_id and len(args) == 1 and type(args[0]) is int and args[0] > 0,
                    "cash_session",
                )
                self.next_id = True  # Session observation only; never an order allocation.
            elif self.config.account_updates and name in {
                "updateAccountValue",
                "updatePortfolio",
                "updateAccountTime",
                "accountDownloadEnd",
            }:
                if name == "accountDownloadEnd":
                    require(args == (self.config.account,), "cash_download_account")
                    self.summary_ended = True
            elif not self.config.account_updates and name == "accountSummary":
                pass  # Preserve missing/wrong/duplicate/negative fields for diagnostic comparison.
            elif not self.config.account_updates and name == "accountSummaryEnd":
                require(args == (REQUEST_ID,), "cash_end_request")
                self.summary_ended = True
            elif name == "error":
                require(args[0] == -1 and args[2] in {2104, 2106, 2158}, "cash_broker_error")
                self.information_codes.add(args[2])
            else:
                raise ValueError("cash_callback_out_of_scope")
        except BaseException:
            self.failed = True
            raise


def _pump(boundary: _CashBoundary, capture: _CashCapture) -> bool:
    try:
        capture.check_binding()
        require(
            not boundary.problems and not boundary.violated and not capture.failed,
            "cash_session_fault",
        )
        packet = boundary.queue.take()
        if packet is None:
            return False
        capture.packet_id += 1
        capture.message_id = boundary._message(packet)[0]
        code = capture.message_id - 200 if capture.message_id > 200 else capture.message_id
        allowed = {4, 9, 15, 6, 7, 8, 54} if boundary.config.account_updates else {4, 9, 15, 63, 64}
        require(code in allowed, "cash_inbound_denied")
        operation = (
            "startApi"
            if code in {9, 15}
            else "reqAccountUpdates"
            if code in {6, 7, 8, 54}
            else "reqAccountSummary"
            if code in {63, 64}
            else None
        )
        if operation:
            receipt = boundary.connection.writes.get(operation)
            require(
                receipt is not None
                and receipt.completed_record is not None
                and packet.first_record > receipt.completed_record,
                "cash_early_response",
            )
        capture.packet = packet
        before = len(capture.captures)
        try:
            boundary.decode(packet)
            require(len(capture.captures) > before, "cash_packet_without_callback")
        finally:
            capture.packet = None
            capture.message_id = 0
        return True
    except BaseException:
        capture.failed = True
        boundary.fail("cash_receive_failed")
        raise


def _wait(
    boundary: _CashBoundary, capture: _CashCapture, predicate: Callable[[], bool], deadline: int
) -> None:
    while not predicate():
        require(monotonic_ns() < deadline, "cash_collection_timeout")
        if not _pump(boundary, capture):
            sleep(0.005)


def run_once(
    config: CashConfig,
    sdk: SDKBindings,
    *,
    evidence: PrivateEvidence,
    terminal: OperatorTerminal,
    source_sha256: str,
    deployment_sha256: str,
    source_check: Callable[[], None],
) -> dict:
    """One fresh attempt: source/lease/dual clocks guard open/connect/write.

    Receive uses the existing lease and monotonic deadline checks. Final reporting
    rechecks source/binding; disconnect remains unconditional to permit cleanup.
    Tests substitute terminal/socket only in an isolated network-denied harness;
    production has no fake transport or approval parameter.
    """
    config.validate()
    profile = UPDATES_PROFILE if config.account_updates else PROFILE
    request = "reqAccountUpdates" if config.account_updates else "reqAccountSummary"
    cancel = "unsubscribeAccountUpdates" if config.account_updates else "cancelAccountSummary"
    require(
        type(terminal) is OperatorTerminal and type(evidence) is PrivateEvidence,
        "cash_owner_entry_required",
    )
    for value in (source_sha256, deployment_sha256):
        require(type(value) is str and re.fullmatch(r"[0-9a-f]{64}", value), "cash_digest")
    source_check()
    generation = uuid.uuid4().hex
    lease = LocalClientLease(config.client_id)
    boundary = capture = None
    faults: set[str] = set()
    cancel_completed = cleanup = transport_fenced = collection_completed = False
    cleanup_details = {
        "socket_fenced": False,
        "reader_joined": False,
        "native_close_seen": False,
        "residual_ingress": None,
    }
    phase = "CONSENT"
    result = {
        "profile": profile,
        "status": "NOT_COMPLETED",
        "execution_authorized": False,
        "funding_admitted": False,
        "authenticated": False,
        "upstream_cause": "UPSTREAM_INDETERMINATE",
        "fields": "NOT_OBSERVED",
        "receipt_freshness": "UNKNOWN",
    }
    try:
        scope = {
            "profile": profile,
            "config": asdict(config),
            "generation": generation,
            "lease_epoch": lease.epoch,
            "source_sha256": source_sha256,
            "deployment_sha256": deployment_sha256,
            "sdk_source_sha256": SOURCE_HASH,
            "sdk_version": "1052.1",
            "protobuf_version": "7.36.2",
            "python_version": "3.12.16",
            "summary_request_id": None if config.account_updates else REQUEST_ID,
            "tags": None if config.account_updates else TAGS,
            "account_updates": config.account_updates,
            "unsubscribe_acknowledgment": "NOT_PROVIDED_BY_PROTOCOL",
            "summary_timeout_seconds": SUMMARY_SECONDS,
            "tws_settings": "UNCHANGED_NOT_READBACK",
            "execution_authorized": False,
        }
        evidence.write("intent.json", scope)
        phrase = (
            "OBSERVE ACCOUNT UPDATES READ ONLY "
            if config.account_updates
            else "OBSERVE CASH READ ONLY "
        ) + digest(scope)
        operation_scope = (
            "One single-account subscription, bounded initial download and unsubscribe only. "
            "Account/portfolio/update-time callbacks are retained. SettledCashByDate is diagnostic "
            "only and will not be converted to current settled cash. "
            if config.account_updates
            else "One summary and cancellation only. "
        )
        answer = terminal.read(
            json.dumps(scope, sort_keys=True)
            + "\nInspect CURRENT Paper TWS login and the exact account above, "
            "127.0.0.1:7497 and this generated client ID unused. Keep current TWS settings "
            "unchanged: this tool neither reads back nor changes API write permissions. Its "
            "closed request allowlist permits no orders even if API write access is enabled. "
            "Confirm current account data ready; "
            "no reset/stale display. Confirm separate approval of this reviewed source/deployment. "
            "These are your present attestations; DU/DUR syntax, port and callback equality "
            "do not independently authenticate Paper. "
            + operation_scope
            + "No order, settings, subscription purchase, retry or BUY permission. "
            "Type exactly and press Enter: " + phrase + "\n",
            secret=True,
            deadline_ns=monotonic_ns() + 60_000_000_000,
        )
        require(answer == phrase, "cash_owner_denied")
        approved_ns, approved_at = monotonic_ns(), datetime.now(UTC)
        epoch = lease.epoch
        evidence.write(
            "approval.json",
            {
                "scope_sha256": digest(scope),
                "approved_at_utc": approved_at.isoformat(),
                "paper_identity_and_data_ready": "OPERATOR_ATTESTED",
                "tws_settings": "UNCHANGED_NOT_READBACK",
                "execution_authorized": False,
            },
        )
        phase = "ACQUISITION"
        deadline = approved_ns + 30_000_000_000

        def check() -> None:
            lease.check()
            require(lease.epoch == epoch, "cash_lease_changed")
            source_check()
            now = monotonic_ns()
            elapsed = (datetime.now(UTC) - approved_at).total_seconds()
            require(
                approved_ns <= now < deadline
                and 0 <= elapsed < 30
                and abs(elapsed - (now - approved_ns) / 1e9) < 0.5,
                "cash_approval_expired",
            )

        started_ns, started_at = monotonic_ns(), datetime.now(UTC)
        capture = _CashCapture(sdk, config, lease, generation)
        boundary = _CashBoundary(
            sdk,
            capture.wrapper,
            lease,
            config=config,
            activation=_CashActivation(check),
            deadline_ns=deadline,
            clock=monotonic_ns,
        )
        boundary.generation = generation
        capture.boundary = boundary
        boundary.invoke("startApi")
        _wait(
            boundary,
            capture,
            lambda: capture.accounts and capture.next_id,
            monotonic_ns() + 3_000_000_000,
        )
        boundary.invoke(request, boundary.requests[request])
        _wait(
            boundary,
            capture,
            lambda: capture.summary_ended,
            monotonic_ns() + SUMMARY_SECONDS * 1_000_000_000,
        )
        collection_completed = True
    except BaseException as exc:
        faults.add(
            "operator_interrupted"
            if isinstance(exc, KeyboardInterrupt)
            else "consent_not_completed"
            if phase == "CONSENT"
            else "collection_failed"
        )
    finally:
        if boundary is not None:
            if request in boundary._invoked:
                try:
                    boundary.invoke(cancel, boundary.requests[cancel])
                    receipt = boundary.connection.writes.get(cancel)
                    cancel_completed = receipt is not None and receipt.completed_record is not None
                    tail_deadline = monotonic_ns() + 100_000_000
                    while monotonic_ns() < tail_deadline:
                        if not _pump(boundary, capture):
                            sleep(0.005)
                except BaseException:
                    faults.add("cancel_or_tail_failed")
            try:
                boundary.close()
            except BaseException:
                faults.add("disconnect_failed")
            faults.update(boundary.problems)
        try:
            if boundary is not None:
                try:
                    capture.check_binding()
                    source_check()
                except BaseException:
                    faults.add("final_binding_or_source_failed")
                counts = {
                    name: sum(r["operation"] == name for r in boundary.lifecycle)
                    for name in (
                        "physical_close_attempt",
                        "physical_close_confirmed",
                        "physical_close_failed",
                    )
                }
                cleanup_details = {
                    "socket_fenced": boundary.connection is not None and boundary.connection.fenced,
                    "reader_joined": boundary.reader is None or boundary.reader_joined,
                    "native_close_seen": capture.native_close_seen,
                    "residual_ingress": boundary.queue.residual()
                    | {
                        "buffered_bytes": len(boundary.connection._buffer)
                        if boundary.connection is not None
                        else 0,
                    },
                }
                transport_fenced = (
                    boundary.closed
                    and cleanup_details["reader_joined"]
                    and capture.native_close_seen
                    and counts["physical_close_confirmed"] >= 1
                    and counts["physical_close_attempt"] == counts["physical_close_confirmed"]
                    and counts["physical_close_failed"] == 0
                    and not boundary.queue.pending()
                    and boundary.connection is not None
                    and not boundary.connection.has_buffered_bytes
                )
                cleanup = transport_fenced and cancel_completed
                if not cleanup:
                    faults.add("cleanup_unproven")
                if capture.failed:
                    faults.add("capture_failed")
                capture.closed = True
                completed_ns, completed_at = monotonic_ns(), datetime.now(UTC)
                binding = CashEvidenceBinding(
                    config.account,
                    config.client_id,
                    generation,
                    1,
                    started_ns,
                    completed_ns,
                    started_at,
                    completed_at,
                )
                analyzer = analyze_cash_evidence
                if config.account_updates:
                    from alphaforge.ibkr.account_updates_diagnostics import analyze_account_updates

                    analyzer = analyze_account_updates
                diagnostic = analyzer(
                    sdk=sdk,
                    records=tuple(boundary.trace.records),
                    captures=tuple(capture.captures),
                    binding=binding,
                    expected=binding,
                    now=completed_at,
                )
                raw = {
                    "scope": scope,
                    "binding": asdict(binding)
                    | {
                        "started_at": started_at.isoformat(),
                        "completed_at": completed_at.isoformat(),
                    },
                    "callbacks": [asdict(c) | {"source": c.source.hex()} for c in capture.captures],
                    "wire": [asdict(r) | {"data": r.data.hex()} for r in boundary.trace.records],
                    "lifecycle": boundary.lifecycle,
                    "problems": sorted(faults),
                    "cancel_write_completed": cancel_completed,
                    "cleanup_complete": cleanup,
                    "transport_fenced": transport_fenced,
                    **cleanup_details,
                }
                evidence.write("raw.json", raw)
                field_failures = {
                    "CASH_SCOPE_OR_ORDER_CONFLICT",
                    "ACCOUNT_BINDING_CONFLICT",
                    "SUMMARY_END_MISSING",
                    "REQUIRED_CASH_MISSING",
                    "NATIVE_EVIDENCE_INVALID",
                }
                if config.account_updates:
                    field_failures.update(
                        set(diagnostic.findings)
                        - {
                            "ACCOUNT_UPDATES_OBSERVED_ONLY",
                            "SETTLEMENT_DATES_NOT_INTERPRETED",
                            "PORTFOLIO_OBSERVED_ONLY",
                            "ACCOUNT_UPDATE_TIME_OBSERVED_ONLY",
                            "BROKER_INFORMATION_OBSERVED",
                        }
                    )
                result.update(
                    {
                        "diagnostic": json.loads(diagnostic.to_json()),
                        "fields": "INCOMPLETE_OR_CONFLICT"
                        if field_failures & set(diagnostic.findings)
                        else "OBSERVED_ONLY",
                        "receipt_freshness": "STALE_OR_UNKNOWN"
                        if diagnostic.status != "DIAGNOSTIC_READY"
                        or "EVIDENCE_STALE_OR_FUTURE" in diagnostic.findings
                        else "CURRENT_RECEIPT_ONLY",
                        "information_codes": sorted(capture.information_codes),
                        "raw_sha256": digest(raw),
                        "wire_sha256": boundary.trace.digest(),
                        "paper_identity": "OPERATOR_ATTESTED_AND_CALLBACK_MATCHED"
                        if capture.accounts
                        else "UNCONFIRMED",
                    }
                )
                if not faults and collection_completed and diagnostic.status == "DIAGNOSTIC_READY":
                    result["status"] = "DIAGNOSTIC_READY"
        finally:
            # A close flag alone cannot release ownership after an unconfirmed
            # physical close, unfinished reader, or retained pending ingress.
            # Construction opens no transport; the first open is startApi below consent.
            if boundary is None or transport_fenced:
                lease.close()
    result.update(
        {
            "collection": "COMPLETED" if collection_completed else "NOT_COMPLETED",
            "cleanup_complete": cleanup,
            "transport_fenced": transport_fenced,
            **cleanup_details,
            "cancel_write_completed": cancel_completed,
            "unsubscribe_write_completed": cancel_completed if config.account_updates else False,
            "unsubscribe_acknowledged": False,
            "problems": sorted(faults),
            "finished_at_utc": datetime.now(UTC).isoformat(),
        }
    )
    evidence.write("result.json", result)
    return result
