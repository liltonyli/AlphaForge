"""Controlled synthetic GET orchestration using existing clients and parsers only.

No real transport/credentials can be supplied. The clock is trusted test code,
not sandboxed Python. This is not a production provenance or credential authority.
"""

import hashlib
from collections.abc import Callable
from datetime import datetime
from threading import RLock
from uuid import uuid4

from alphaforge.paper.alpaca_readonly import MAX_RESPONSE_BYTES, AlpacaPaperReadOnly
from alphaforge.paper.controlled_get_models import (
    DATA,
    PAPER,
    AcquisitionContext,
    CollectionOutcome,
    ControlledGETReport,
    GETReceipt,
    GETRequestFact,
    ScriptedGET,
)
from alphaforge.paper.evidence_bridge import (
    PaperEvidenceInputs,
    bridge_paper_observations,
    observation_fingerprint,
)
from alphaforge.paper.financial_admission import validate_contract
from alphaforge.paper.market_evidence import MarketEvidenceClient, MarketRequest
from alphaforge.paper.readiness_models import EvidenceKind, EvidenceStamp, ReadinessOutcome
from alphaforge.paper.readonly_models import (
    OrderSelection,
    OrdersQuery,
    PaperReadConfig,
    ReadErrorCode,
    ReadOnlyError,
    ReadRequest,
    check,
    text,
    utc_time,
)
from alphaforge.paper.reconciliation import _hash
from alphaforge.paper.reconciliation_models import RemoteSnapshot
from alphaforge.verification.alpaca import Credentials


def context_fingerprint(context: AcquisitionContext) -> str:
    validate_contract(context, AcquisitionContext)
    return _hash(context)


def request_fact(request: ReadRequest | MarketRequest) -> GETRequestFact:
    """Render only existing, validated GET request contracts; never a user URL."""
    check(type(request) in (ReadRequest, MarketRequest), ReadErrorCode.FORBIDDEN)
    request.__post_init__()
    if type(request) is ReadRequest:
        origin, path = PAPER, request.endpoint.value
    else:
        origin, path = "https://" + request.host, request.path
        check(origin in (PAPER, DATA), ReadErrorCode.FORBIDDEN)
    return GETRequestFact(origin, path, tuple(sorted(request.parameters().items())), "GET")


class _ScriptTransport:
    """Internal deterministic test seam, with no socket/HTTP implementation."""

    def __init__(self, collector):
        self._collector = collector

    def get(self, request, config):
        return self._collector._take(request_fact(request))


class ControlledPaperGET:
    """One volatile synthetic session. Default collect() is offline and reads nothing.

    Same-instance currentness checks the retained actual issued report digest,
    not a caller digest. Another collector/session has no authority to attest it.
    Re-creating all inputs can fabricate another UNVERIFIED simulation; it cannot
    authenticate anything. No process-persistent replay/revocation service exists.
    """

    def __init__(
        self,
        context: AcquisitionContext | None = None,
        responses: tuple[ScriptedGET, ...] = (),
        *,
        clock: Callable[[], datetime] | None = None,
    ):
        self._context, self._responses, self._clock = context, responses, clock
        self._gate = RLock()
        self._used = self._revoked = False
        self._issued = None
        self._context_hash = None
        self._started = self._last_at = None
        self._checked_at = None
        self._receipts = []
        self._cursor = 0
        self._seen = set()
        self._instance_id = uuid4().hex  # Volatile issuance namespace, not authentication.

    def _tick(self) -> datetime:
        at = utc_time(self._clock())
        c = self._context
        check(not self._revoked, ReadErrorCode.CONFIGURATION)
        check(self._last_at is None or at >= self._last_at, ReadErrorCode.CLOCK)
        check(
            c.registered_at <= at < min(c.expires_at, c.credential_expires_at), ReadErrorCode.CLOCK
        )
        if self._started is not None:
            check(at - self._started <= c.policy.max_collection_span, ReadErrorCode.CLOCK)
        self._last_at = at
        return at

    def _take(self, request: GETRequestFact) -> tuple[int, bytes]:
        c = self._context
        check(self._cursor < len(self._responses), ReadErrorCode.PAGINATION)
        step = self._responses[self._cursor]
        check(
            step.context_sha256 == self._context_hash
            and step.session_id == c.session_id
            and step.credential_context_id == c.credential_context_id
            and step.credential_epoch == c.credential_epoch,
            ReadErrorCode.IDENTITY,
        )
        check(step.request == request, ReadErrorCode.FORBIDDEN)
        check(step.response_id not in self._seen, ReadErrorCode.PAGINATION)
        started = self._tick()
        completed = self._tick()
        self._cursor += 1
        self._seen.add(step.response_id)
        self._receipts.append(
            GETReceipt(
                self._context_hash,
                c.session_id,
                c.credential_context_id,
                c.credential_epoch,
                step.response_id,
                request,
                started,
                completed,
                step.status,
                hashlib.sha256(step.body).hexdigest(),
                step.fault,
            )
        )
        if step.fault is not None:
            raise ReadOnlyError(step.fault)
        return step.status, step.body

    def _validate_script(self) -> None:
        check(type(self._responses) is tuple and len(self._responses) <= 32)
        size = 0
        for s in self._responses:
            check(type(s) is ScriptedGET)
            # Only ScriptedGET carries bytes; shared runtime validation remains
            # unchanged for reports/contexts and existing financial contracts.
            check(set(vars(s)) == set(ScriptedGET.__dataclass_fields__))
            for value in (s.context_sha256, s.session_id, s.credential_context_id, s.response_id):
                text(value)
            check(type(s.credential_epoch) is int and s.credential_epoch > 0)
            validate_contract(s.request, GETRequestFact)
            check(type(s.status) is int and 100 <= s.status <= 599)
            check(type(s.body) is bytes and len(s.body) <= MAX_RESPONSE_BYTES)
            check(s.fault is None or type(s.fault) is ReadErrorCode)
            size += len(s.body)
        check(size <= 8 * 1024 * 1024)

    def _failure(self, outcome, code=None) -> ControlledGETReport:
        # Do not publish partial observations as a complete usable bundle.
        return ControlledGETReport(
            1,
            None,
            outcome,
            code,
            self._started,
            self._last_at,
            None,
            tuple(self._receipts),
            (),
            None,
            None,
        )

    def collect(self) -> ControlledGETReport:
        with self._gate:
            if self._context is None:
                return self._failure(CollectionOutcome.OFFLINE, ReadErrorCode.OFFLINE)
            if self._used:
                return self._failure(CollectionOutcome.INVALID, ReadErrorCode.CONFIGURATION)
            self._used = True
            try:
                check(type(self) is ControlledPaperGET, ReadErrorCode.CONFIGURATION)
                self._context_hash = context_fingerprint(self._context)
                self._validate_script()
                check(callable(self._clock), ReadErrorCode.CLOCK)
                self._started = self._tick()
                c = self._context
                # Authored placeholders satisfy parser/secret-guard signatures.
                # No loader, key fingerprint, real credential or wire client.
                config = PaperReadConfig(
                    enabled=True,
                    account_id=c.expected_account_id,
                    credentials=Credentials(
                        "SYNTHETIC-CONTROLLED-KEY", "SYNTHETIC-CONTROLLED-SECRET"
                    ),
                    page_size=c.page_size,
                    max_pages=c.max_pages,
                )
                transport = _ScriptTransport(self)
                client = AlpacaPaperReadOnly(config, transport=transport, clock=self._tick)
                market = MarketEvidenceClient(
                    c.request.intent.request.symbol,
                    c.quote_feed,
                    config,
                    clock_basis=c.clock_basis,
                    paper_transport=transport,
                    quote_transport=transport,
                    clock=self._tick,
                )
                account = client.read_account()
                orders = client.read_orders(OrdersQuery(status=OrderSelection.OPEN))
                positions = client.read_positions()
                bracket = (account.page_hashes[0], account.page_hashes[0])
                check(orders.identity_hashes == positions.identity_hashes == bracket)
                captures = (market.read_asset(), market.read_quotation(), market.read_session())
                check(self._cursor == len(self._responses), ReadErrorCode.PAGINATION)
                remote = RemoteSnapshot(account, orders, positions, True)
                observations = (account, orders, positions)
                source = EvidenceStamp(
                    EvidenceKind.IMPORTED_UNVERIFIED,
                    "alpaca-paper",
                    PAPER,
                    min(o.started_at for o in observations),
                    max(o.completed_at for o in observations),
                    observation_fingerprint(remote),
                )
                inputs = PaperEvidenceInputs(
                    remote,
                    source,
                    *(x.evidence for x in captures),
                    fees=None,
                    funds=None,
                    local=None,
                )
                bridge = bridge_paper_observations(
                    c.request, inputs, c.policy, evaluated_at=self._tick()
                )
                check(bridge.evidence is not None and bridge.outcome is not ReadinessOutcome.ERROR)
                check(bridge.outcome is not ReadinessOutcome.READY_FOR_FUTURE_AUTHORIZATION)
                completed = self._tick()
                check(context_fingerprint(c) == self._context_hash, ReadErrorCode.IDENTITY)
                expiry = min(
                    c.expires_at,
                    c.credential_expires_at,
                    self._started + c.policy.limits.max_state_age,
                    bridge.readiness.expires_at,
                )
                result = ControlledGETReport(
                    1,
                    c,
                    CollectionOutcome.COLLECTED_UNVERIFIED,
                    None,
                    self._started,
                    completed,
                    expiry,
                    tuple(self._receipts),
                    captures,
                    bridge,
                    self._instance_id,
                )
                validate_contract(result, ControlledGETReport)
                issued = _hash(result)
                # Constructors, mapping, schema walks and hashing precede this
                # terminal sampled gate. Return is not a continuing owner lease.
                published = self._tick()
                check(published < expiry, ReadErrorCode.CLOCK)
                self._issued = issued
                return result
            except ReadOnlyError as error:
                outcome = (
                    CollectionOutcome.REVOKED
                    if self._revoked
                    else CollectionOutcome.EXPIRED
                    if error.code is ReadErrorCode.CLOCK
                    else CollectionOutcome.INVALID
                    if error.code
                    in {
                        ReadErrorCode.IDENTITY,
                        ReadErrorCode.CONFIGURATION,
                        ReadErrorCode.FORBIDDEN,
                        ReadErrorCode.DATA,
                        ReadErrorCode.JSON,
                        ReadErrorCode.SENSITIVE,
                    }
                    else CollectionOutcome.INCOMPLETE
                )
                return self._failure(outcome, error.code)
            except Exception:
                return self._failure(CollectionOutcome.INVALID, ReadErrorCode.DATA)

    def is_current(self, report: ControlledGETReport, *, evaluated_at: datetime) -> bool:
        """Volatile same-collector consistency, never authenticated admission."""
        with self._gate:
            try:
                validate_contract(report, ControlledGETReport)
                now = utc_time(evaluated_at)
                check(self._checked_at is None or now >= self._checked_at, ReadErrorCode.CLOCK)
                self._checked_at = now
                check(type(self) is ControlledPaperGET and self._issued is not None)
                check(not self._revoked)
                check(report.outcome is CollectionOutcome.COLLECTED_UNVERIFIED)
                check(report.collector_instance_id == self._instance_id)
                check(report.completed_at <= now < report.expires_at)
                check(self._last_at <= now)
                check(context_fingerprint(self._context) == self._context_hash)
                return _hash(report) == self._issued
            except (
                ValueError,
                TypeError,
                AttributeError,
                KeyError,
                ArithmeticError,
                RecursionError,
            ):
                return False

    def revoke(self) -> None:
        """Invalidate this synthetic session only; no external revocation authority."""
        with self._gate:
            self._revoked = True
