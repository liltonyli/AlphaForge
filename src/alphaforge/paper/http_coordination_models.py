"""Persistable synthetic HTTP evidence; no secrets, raw payloads or permissions."""

from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum

from alphaforge.paper.fake_models import FakeClockDomain, check
from alphaforge.paper.models import utc
from alphaforge.paper.order_http_models import (
    HTTPCode,
    HTTPDisposition,
    HTTPOutcome,
    Operation,
    OrderHTTPEvidence,
    OrderHTTPResult,
    PaperOrder,
)


@dataclass(frozen=True, repr=False)
class HTTPExchange:
    operation: Operation
    order: PaperOrder
    result: OrderHTTPResult
    acquired_at: datetime
    response_sha256: str | None
    request_sha256: str

    def __post_init__(self) -> None:
        check(type(self.operation) is Operation and type(self.order) is PaperOrder)
        self.order.__post_init__()
        utc(self.acquired_at)
        for digest in (self.response_sha256, self.request_sha256):
            if digest is not None:
                check(type(digest) is str and len(digest) == 64)
                check(all(c in "0123456789abcdef" for c in digest))
        check(self.request_sha256 is not None)
        r = self.result
        check(type(r) is OrderHTTPResult and r.operation is self.operation)
        check(type(r.code) is HTTPCode and type(r.outcome) is HTTPOutcome)
        check(type(r.disposition) is HTTPDisposition)
        check(r.status is None or (type(r.status) is int and 100 <= r.status <= 599))
        check(
            (r.evidence is not None)
            == (
                r.outcome
                in (
                    HTTPOutcome.ACCEPTED,
                    HTTPOutcome.OBSERVED,
                    HTTPOutcome.REJECTED,
                )
            )
        )
        if r.evidence is not None:
            check(type(r.evidence) is OrderHTTPEvidence)
            r.evidence.order.__post_init__()


class HTTPFailureStage(StrEnum):
    RESPONSE = "response_processing_failed"
    HANDLING = "post_response_handling_failed"


@dataclass(frozen=True, repr=False)
class HTTPAttempt:
    """Handling envelope; the original HTTPExchange encoding stays unchanged.

    A received response remains evidence even when subsequent handling fails.
    Failure is not a broker rejection or proof that no request was sent.
    Clock labels are authored simulation assumptions, never authentication.
    """

    exchange: HTTPExchange
    clock_domain: FakeClockDomain
    failure: HTTPFailureStage | None = None

    def __post_init__(self) -> None:
        check(type(self.exchange) is HTTPExchange)
        self.exchange.__post_init__()
        check(type(self.clock_domain) is FakeClockDomain)
        check(self.failure is None or type(self.failure) is HTTPFailureStage)
        if self.failure is HTTPFailureStage.RESPONSE:
            r = self.exchange.result
            check(
                r.outcome is HTTPOutcome.UNCERTAIN
                and r.code is HTTPCode.MALFORMED
                and r.disposition is HTTPDisposition.POTENTIALLY_SENT
                and r.evidence is None
                and r.status is None
            )


@dataclass(frozen=True, repr=False)
class HTTPAttemptV2(HTTPAttempt):
    """Closed codec tag for broker-event ordering across legacy receipt records.

    The record class is the version discriminator. Fields, original clock label
    and handling-failure semantics are unchanged. V1 validation outcomes must be
    replayed as recorded, including old hard faults; no silent state migration.
    """
