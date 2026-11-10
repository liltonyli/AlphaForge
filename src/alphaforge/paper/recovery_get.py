"""Single-thread, one-attempt synthetic order lookup. No durable integration or wire IO."""

import hashlib
import os
from collections.abc import Callable
from dataclasses import replace
from datetime import datetime, timedelta
from threading import Thread, current_thread, main_thread
from uuid import uuid4

from alphaforge.backtesting.models import OrderRequest
from alphaforge.paper.alpaca_readonly import _json
from alphaforge.paper.durable_execution import ExecutionBinding
from alphaforge.paper.http_coordination import _response_snapshot
from alphaforge.paper.models import OrderIntent
from alphaforge.paper.order_http import PaperOrderHTTPClient, SyntheticOrderHTTP
from alphaforge.paper.order_http_models import (
    HTTPCode,
    HTTPReply,
    Operation,
    OrderHTTPConfig,
    OrderHTTPRequest,
    PaperOrder,
)
from alphaforge.paper.readonly_models import ReadErrorCode, ReadOnlyError, check
from alphaforge.paper.reconciliation import _hash
from alphaforge.paper.recovery_get_models import (
    RecoveryFinding as F,
)
from alphaforge.paper.recovery_get_models import (
    RecoveryGETResponse,
    RecoveryLookupContext,
    RecoveryLookupReport,
    date,
    validate_report,
)
from alphaforge.paper.recovery_get_models import (
    RecoveryOutcome as O,
)
from alphaforge.verification.alpaca import Credentials


class _Expired(ValueError):
    pass


class _ProcessChanged(ValueError):
    def __init__(self):
        super().__init__("recovery_get_process_changed")


def context_fingerprint(context: RecoveryLookupContext) -> str:
    check(type(context) is RecoveryLookupContext)
    context.__post_init__()
    return _hash(context)  # Scope consistency only, never authentication.


def _order_copy(order: PaperOrder) -> PaperOrder:
    intent, request = order.intent, order.intent.request
    return PaperOrder(
        order.account_id,
        order.asset_id,
        order.client_order_id,
        OrderIntent(
            OrderRequest(request.symbol, request.side, request.quantity),
            intent.limit_price,
            intent.fee_budget,
        ),
    )


def _context_copy(context: RecoveryLookupContext) -> RecoveryLookupContext:
    check(type(context) is RecoveryLookupContext)
    context.__post_init__()
    db = context.database
    return replace(
        context,
        order=_order_copy(context.order),
        database=ExecutionBinding(db.account_id, db.database_id, db.path),
    )


def _response_copy(response: RecoveryGETResponse) -> RecoveryGETResponse:
    check(type(response) is RecoveryGETResponse)
    response.__post_init__()
    return RecoveryGETResponse(
        1,
        response.context_sha256,
        response.response_id,
        OrderHTTPRequest(
            Operation.LOOKUP, _order_copy(response.request.order), response.request.origin
        ),
        _response_snapshot(response.reply),
    )


def _ns(span: timedelta) -> int:
    return span // timedelta(microseconds=1) * 1000


class ControlledRecoveryGET:
    """Process/thread-confined collector, no arbitrary transport/credential seam.

    Independent current context plus retained private acquisition facts rebuild
    expected report content. Volatile issuer identity is not Broker provenance.
    """

    def __init__(
        self,
        context: RecoveryLookupContext | None = None,
        responses: tuple[RecoveryGETResponse, ...] = (),
        *,
        clock: Callable[[], datetime] | None = None,
        monotonic: Callable[[], int] | None = None,
    ):
        self._process_id = os.getpid()  # Actual OS origin; never supplied/adopted by callers.
        self._thread, self._instance_id = current_thread(), uuid4().hex
        self._clock, self._mono = clock, monotonic
        self._offline, self._invalid = context is None, not self._same_thread()
        self._used = self._busy = self._revoked = self._clock_fault = False
        self._context = self._response = self._proof = self._started = self._last = None
        if not self._offline and not self._invalid:
            try:
                self._context = _context_copy(context)
                check(type(responses) is tuple and len(responses) <= 1)
                self._response = _response_copy(responses[0]) if responses else None
                if self._response is not None:
                    check(
                        self._response.context_sha256 == context_fingerprint(self._context),
                        ReadErrorCode.IDENTITY,
                    )
                    check(self._response.request == self._request(), ReadErrorCode.FORBIDDEN)
                check(callable(clock) and callable(monotonic), ReadErrorCode.CLOCK)
            except Exception:
                self._invalid = True
                self._context = self._response = None
        if not self._same_process() or not self._same_thread():
            self._invalid = True
            self._context = self._response = None

    def __copy__(self):
        raise TypeError("recovery GET collectors require explicit local initialization")

    def __deepcopy__(self, memo):
        raise TypeError("recovery GET collectors require explicit local initialization")

    def __reduce_ex__(self, protocol):
        raise TypeError("recovery GET collectors cannot be serialized")

    def __reduce__(self):
        raise TypeError("recovery GET collectors cannot be serialized")

    def _same_process(self):
        return os.getpid() == getattr(self, "_process_id", None)

    def _require_process(self):
        if not self._same_process():
            raise _ProcessChanged()

    def _same_thread(self) -> bool:
        owner = self._thread
        # Dummy/foreign threads and custom Thread subclasses have no supported
        # lifecycle contract here. A recycled numeric ident is never ownership.
        return (
            (type(owner) is Thread or owner is main_thread())
            and current_thread() is owner
            and owner.is_alive()
        )

    def _require_owner(self) -> None:
        self._require_process()  # Check PID before touching inherited thread state.
        check(self._same_thread(), ReadErrorCode.CONFIGURATION)

    def _request(self):
        c = self._context
        return OrderHTTPRequest(Operation.LOOKUP, c.order, c.paper_origin)

    def _sample(self):
        self._require_owner()
        try:
            before = self._mono()
            self._require_owner()
            at = date(self._clock())
            self._require_owner()
            after = self._mono()
            self._require_owner()
            check(type(before) is int and type(after) is int)
            check(0 <= before <= after <= 2**63 - 1)
            if self._last is not None:
                check(self._last[0] <= at and self._last[1] <= before)
            self._last = (at, after)
            return at, before, after
        except _ProcessChanged:
            raise
        except Exception:
            self._require_owner()
            self._clock_fault = True
            raise ReadOnlyError(ReadErrorCode.CLOCK) from None

    def _live(self, at, mono, *, collecting):
        self._require_owner()
        check(not self._revoked, ReadErrorCode.CONFIGURATION)
        c = self._context
        check(c.registered_at <= at, ReadErrorCode.CLOCK)
        expiry = min(c.expires_at, c.credential_expires_at)
        if self._started is not None:
            expiry = min(expiry, self._started[0] + c.max_observation_age)
        if at >= expiry:
            raise _Expired()
        if self._started is not None:
            start, start_ns = self._started
            if mono - start_ns >= _ns(expiry - start):
                raise _Expired()
            if collecting:
                check(at - start <= c.max_collection_span, ReadErrorCode.CLOCK)
                check(mono - start_ns <= _ns(c.max_collection_span), ReadErrorCode.CLOCK)

    def _failure(self, outcome, finding):
        return RecoveryLookupReport(
            1,
            None,
            None,
            outcome,
            (finding,),
            None,
            None,
            None,
            None,
            None,
            None,
            None,
            None,
            None,
            None,
            None,
        )

    def _build(self, proof):
        """Pure revalidation against privately retained inputs, not candidate fields.

        A fresh one-response parser re-evaluates the captured interval. This is
        deterministic in-memory validation, not another collection/recovery GET.
        """
        self._require_owner()
        start, completed, start_ns, end_ns = proof
        c, step = self._context, self._response
        # The placeholders satisfy the existing audited parser/secret guard;
        # caller credential context is an unauthenticated label, never key material.
        credentials = Credentials("SYNTHETIC-RECOVERY-KEY", "SYNTHETIC-RECOVERY-SECRET")
        config = OrderHTTPConfig(
            c.expected_account_id, c.max_observation_age, c.max_collection_span, credentials
        )
        raw = step.reply if step is not None else None
        synthetic = SyntheticOrderHTTP((raw,) if raw is not None else ())
        times = iter((start, completed))
        client = PaperOrderHTTPClient(config, clock=lambda: next(times), transport=synthetic)
        result = client.lookup(c.order, expected_broker_id=c.expected_broker_id)
        check(synthetic.requests == (self._request(),), ReadErrorCode.FORBIDDEN)
        observed = None
        if step is None:
            outcome, finding = O.INCOMPLETE, F.MISSING_REPLY
        elif result.code is HTTPCode.NOT_FOUND:
            outcome, finding = O.NOT_FOUND, F.NOT_FOUND
        elif result.evidence is None:
            if result.code is HTTPCode.STALE:
                outcome, finding = O.EXPIRED, F.STALE
            elif result.code in (
                HTTPCode.TIMEOUT,
                HTTPCode.CONNECTION,
                HTTPCode.TLS,
                HTTPCode.RATE_LIMIT,
                HTTPCode.SERVER,
                HTTPCode.AUTHENTICATION,
                HTTPCode.AUTHORIZATION,
                HTTPCode.HTTP,
            ):
                outcome, finding = O.INCOMPLETE, F.WIRE
            else:
                outcome, finding = O.INVALID, F.INVALID
        else:
            # Reuse the existing strict JSON decoder only for the additional
            # mandatory account-presence / simple-order metadata contract.
            data = _json(raw.body, credentials)
            if "account_id" not in data:
                outcome, finding = O.INCOMPLETE, F.MISSING_ACCOUNT
            elif data["account_id"] != c.expected_account_id or data.get("order_class") != "simple":
                outcome, finding = O.INVALID, F.BINDING
            else:
                outcome, finding = O.OBSERVED_UNVERIFIED, F.UNVERIFIED
                observed = result.evidence.order
        detached = _context_copy(c)
        response = _response_snapshot(raw) if raw is not None else None
        return RecoveryLookupReport(
            1,
            detached,
            OrderHTTPRequest(Operation.LOOKUP, detached.order, detached.paper_origin),
            outcome,
            (finding,),
            step.response_id if step is not None else None,
            response,
            hashlib.sha256(raw.body).hexdigest() if type(raw) is HTTPReply else None,
            result.code,
            observed,
            start,
            completed,
            start_ns,
            end_ns,
            min(c.expires_at, c.credential_expires_at, start + c.max_observation_age),
            self._instance_id if outcome in (O.OBSERVED_UNVERIFIED, O.NOT_FOUND) else None,
        )

    def collect(self) -> RecoveryLookupReport:
        if not self._same_process() or not self._same_thread():
            return self._failure(O.INVALID, F.INVALID)
        if self._revoked:
            return self._failure(O.REVOKED, F.REVOKED)
        if type(self) is not ControlledRecoveryGET or self._busy or self._invalid:
            return self._failure(O.INVALID, F.INVALID)
        if self._offline:
            return self._failure(O.OFFLINE, F.MISSING_REPLY)
        if self._used:
            return self._failure(O.INVALID, F.USED)
        self._used, self._busy = True, True  # Irreversible even on interruption.
        try:
            start, before, after = self._sample()
            self._started = (start, before)
            self._live(start, after, collecting=True)
            completed, _, end_ns = self._sample()
            self._live(completed, end_ns, collecting=True)
            proof = (start, completed, before, end_ns)
            candidate = self._build(proof)
            # All copying, parsing, constructors and report validation precede
            # publication's final clock gate. No transformation follows the gate.
            at, _, mono = self._sample()
            self._live(at, mono, collecting=True)
            if at >= candidate.expires_at or mono - before >= _ns(candidate.expires_at - start):
                raise _Expired()
            self._require_owner()  # Terminal publication gate; no adoption/recollection.
            if candidate.outcome in (O.OBSERVED_UNVERIFIED, O.NOT_FOUND):
                self._proof = proof
            return candidate
        except _Expired:
            return self._failure(
                O.REVOKED if self._revoked else O.EXPIRED, F.REVOKED if self._revoked else F.STALE
            )
        except ReadOnlyError as error:
            return self._failure(
                O.REVOKED
                if self._revoked
                else O.INCOMPLETE
                if error.code is ReadErrorCode.CLOCK
                else O.INVALID,
                F.REVOKED
                if self._revoked
                else F.CLOCK
                if error.code is ReadErrorCode.CLOCK
                else F.INVALID,
            )
        except Exception:
            return self._failure(O.INVALID, F.INVALID)
        except BaseException:
            return self._failure(O.INCOMPLETE, F.WIRE)
        finally:
            if self._same_process() and self._same_thread():
                self._busy = False

    def is_current(
        self, report: RecoveryLookupReport, current_context: RecoveryLookupContext
    ) -> bool:
        """Fresh same-instance consistency only; never safe-to-retry or authorization."""
        if (
            type(self) is not ControlledRecoveryGET
            or not self._same_process()
            or not self._same_thread()
            or self._busy
            or self._revoked
            or self._clock_fault
            or self._proof is None
        ):
            return False
        self._busy = True
        try:
            # A caller must independently supply current journal/owner/account/
            # credential/session facts. Candidate values never build the oracle.
            current = _context_copy(current_context)
            check(current == self._context)
            validate_report(report)
            self._require_owner()
            expected = self._build(self._proof)
            check(report == expected)
            at, _, mono = self._sample()
            self._live(at, mono, collecting=False)
            check(not self._clock_fault and report.completed_at <= at < expected.expires_at)
            check(mono - self._proof[2] < _ns(expected.expires_at - expected.started_at))
            self._require_owner()
            return True
        except BaseException:
            return False
        finally:
            if self._same_process() and self._same_thread():
                self._busy = False

    def revoke(self) -> None:
        """Local collector revocation only. No durable/broker state or authority."""
        self._require_owner()
        self._revoked = True
