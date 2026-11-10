"""Volatile, synthetic-only response allocation identities; never journal data."""

from dataclasses import dataclass
from enum import StrEnum

from alphaforge.paper.durable_execution import ExecutionBinding
from alphaforge.paper.fake_models import FakeRequest
from alphaforge.paper.order_http_models import HTTPFault, HTTPReply, OrderHTTPRequest


class AttachmentState(StrEnum):
    OPENING = "OPENING"
    ACTIVE = "ACTIVE"
    CLOSING = "CLOSING"
    RETIRED = "RETIRED"


class ResponseState(StrEnum):
    RESERVED = "RESERVED"
    QUEUED = "QUEUED"
    CLAIMED = "CLAIMED"
    RESULT_READY = "RESULT_READY"
    DELIVERED = "DELIVERED"
    NO_REPLY = "NO_REPLY"
    INTERRUPTED = "INTERRUPTED"
    RETIRED = "RETIRED"


class ResponseSlot:
    """Opaque allocation identity. Registry identity membership is authoritative.

    A fresh/copied/reconstructed instance has no allocation. This is not a
    security boundary against Python code that can mutate private registries.
    """

    __slots__ = ()


@dataclass(frozen=True, repr=False)
class ResponseBinding:
    transport: object
    attachment: object
    adapter: object
    host: object
    database: ExecutionBinding
    owner: object
    epoch: int
    request: OrderHTTPRequest
    method: str
    target: str
    body: bytes | None
    attempt: int


@dataclass(eq=False, repr=False)
class ResponseAllocation:
    binding: ResponseBinding
    state: ResponseState = ResponseState.RESERVED
    reply: HTTPReply | HTTPFault | None = None
    record: object | None = None
    delivered: bool = False


@dataclass(frozen=True, repr=False)
class ResponseSlotView:
    """Detached synthetic diagnostics, not a capability or proof of broker truth."""

    slot: ResponseSlot
    binding: ResponseBinding
    state: ResponseState
    delivered: bool
    has_reply: bool
    record: object | None


@dataclass(eq=False, repr=False)
class HTTPAttachment:
    adapter: object
    host: object
    binding: ExecutionBinding
    state: AttachmentState
    sent: list[FakeRequest]
    exchange: object | None = None
    next_attempt: int = 0
    inflight: ResponseSlot | None = None
