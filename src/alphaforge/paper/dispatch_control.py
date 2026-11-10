"""Short-lived offline stop/handoff arbitration. No I/O, clocks or callbacks under G."""

from threading import Lock

from alphaforge.paper.models import identifier, require


class _StopTicket:
    __slots__ = ()


class DispatchControl:
    """Volatile arbitration, not a permit, account lease or durable stop receipt.

    Callers validate all owner/authorization facts under W/T/A/O before admission.
    Only native primitive values and identity tickets enter G. SQLite completion
    is attested by the coordinator after its canonical committed checkpoint check.
    """

    def __init__(self):
        self._lock = Lock()
        self._generation = 0
        self._stopped = True
        self._fenced = False
        self._pending = set()
        self._attempts = set()

    def register_stop(self):
        ticket = _StopTicket()
        with self._lock:
            self._generation += 1
            self._stopped = True
            self._pending.add(ticket)
        return ticket

    def _complete_stop(self, ticket, *, persisted: bool) -> bool:
        if type(ticket) is not _StopTicket or type(persisted) is not bool:
            return False
        with self._lock:
            if ticket not in self._pending:
                return False
            if not persisted:
                self._fenced = True
                return False
            self._pending.remove(ticket)
        return True

    def rearm(self, generation: int) -> bool:
        if type(generation) is not int:
            return False
        with self._lock:
            if self._pending or self._fenced or generation != self._generation:
                return False
            self._generation += 1
            self._stopped = False
        return True

    def admit(self, order_id: str) -> tuple:
        require(type(order_id) is str)  # Subclass hashing must not call back inside G.
        identifier(order_id)  # No validators or other callbacks inside G.
        with self._lock:
            admitted = not (
                self._stopped or self._fenced or self._pending or order_id in self._attempts
            )
            self._attempts.add(order_id)
            decision = (1, order_id, self._generation, admitted)
        return decision

    def fence(self) -> None:
        with self._lock:
            self._generation += 1
            self._stopped = self._fenced = True

    @property
    def status(self) -> tuple[int, bool, int, bool]:
        with self._lock:
            value = (self._generation, self._stopped, len(self._pending), self._fenced)
        return value
