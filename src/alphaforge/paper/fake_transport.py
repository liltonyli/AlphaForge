"""Concrete scripted transport: no URLs, credentials, HTTP, sockets or live mode."""

from collections import deque
from dataclasses import dataclass
from decimal import Decimal
from enum import StrEnum
from threading import Event, RLock
from uuid import NAMESPACE_OID, uuid5

from alphaforge.paper.fake_models import FakeObservation, FakeRequest, check


class FakeFailure(StrEnum):
    REJECT = "reject"
    TIMEOUT = "timeout"
    ACCEPT_THEN_TIMEOUT = "accept_then_timeout"
    CONNECTION = "connection_interrupted"


class FakeTransportError(Exception):
    """A fixed synthetic failure; never carry a response/exception body."""


class FakePause:
    """Bounded deterministic test barrier. Trusted test code controls resume."""

    def __init__(self, timeout: float = 5.0) -> None:
        check(type(timeout) in (float, int) and 0 < timeout <= 10)
        self.entered, self.resume = Event(), Event()
        self._timeout = timeout

    def wait(self) -> None:
        self.entered.set()
        if not self.resume.wait(self._timeout):
            raise FakeTransportError()


@dataclass(frozen=True, repr=False)
class FakeStep:
    """None means authored acceptance; arbitrary objects exercise malformed replies."""

    response: object = None


class FakeExecutionTransport:
    """One attach, one send per adapter attempt; queries never resubmit.

    Script observations are authored cumulative facts. Nothing here knows a host,
    HTTP method or credential. Trusted Python mutation is not sandboxed.
    """

    def __init__(
        self,
        submissions: tuple[FakeStep, ...] = (),
        observations: tuple[FakeStep, ...] = (),
        *,
        before_handoff: FakePause | None = None,
        during_emission: FakePause | None = None,
    ) -> None:
        check(type(submissions) is tuple and type(observations) is tuple)
        check(all(type(s) is FakeStep for s in submissions + observations))
        check(before_handoff is None or type(before_handoff) is FakePause)
        check(during_emission is None or type(during_emission) is FakePause)
        self._submissions, self._observations = deque(submissions), deque(observations)
        self._before, self._during = before_handoff, during_emission
        self._lock = RLock()
        self._attached = False
        self._sent: list[FakeRequest] = []
        self._remote: dict[str, FakeObservation] = {}

    @property
    def requests(self) -> tuple[FakeRequest, ...]:
        with self._lock:
            return tuple(self._sent)

    def _attach(self) -> None:
        with self._lock:
            check(not self._attached)
            self._attached = True

    def _setup(self) -> None:
        if self._before is not None:
            self._before.wait()  # Always before the coordinator's last-chance check.

    def _send(self, request: FakeRequest) -> object:
        # The adapter already owns this RLock before its final authorization check.
        # Re-entry here cannot introduce an unchecked queue/wait before handoff.
        with self._lock:
            self._sent.append(request)  # Exact fake handoff/linearization point.
            step = self._submissions.popleft() if self._submissions else FakeStep()
            order = request.order
            response = step.response
            if response is None or response in (
                FakeFailure.REJECT,
                FakeFailure.ACCEPT_THEN_TIMEOUT,
            ):
                intent = order.intent
                response = FakeObservation(
                    f"fake-{len(self._sent)}",
                    request.account_id,
                    order.client_order_id,
                    str(uuid5(NAMESPACE_OID, request.account_id + order.client_order_id)),
                    intent.request.symbol,
                    intent.request.side,
                    intent.request.quantity,
                    intent.limit_price,
                    "rejected" if response is FakeFailure.REJECT else "accepted",
                    0,
                    Decimal(0),
                    Decimal(0) if response is FakeFailure.REJECT else None,
                    request.at,
                )
                self._remote[order.client_order_id] = response
            if self._during is not None:
                self._during.wait()
            if type(step.response) is FakeFailure and step.response is not FakeFailure.REJECT:
                raise FakeTransportError()
            if type(response) is FakeObservation:
                self._remote[order.client_order_id] = response
            return response

    def _query(self, client_order_id: str) -> object:
        with self._lock:
            if self._observations:
                return self._observations.popleft().response
            return self._remote.get(client_order_id)  # Missing is unknown, never rejection.
