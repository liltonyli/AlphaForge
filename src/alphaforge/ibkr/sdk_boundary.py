"""Reviewed EClient calls into bounded memory; no socket transport exists here.

SDK classes are trusted code, not a Python sandbox. Verify supplied official
sources separately and run opt-in SDK verification under network denial.
"""

import inspect
import os
from collections.abc import Callable
from dataclasses import dataclass
from enum import IntEnum
from time import monotonic_ns

from alphaforge.ibkr.observations import ObservationError, require
from alphaforge.ibkr.runtime_lease import LocalClientLease

SIGNATURES = {
    "startApi": (),
    "reqAccountSummary": ("reqId", "groupName", "tags"),
    "reqPositions": (),
    "reqAllOpenOrders": (),
    "cancelAccountSummary": ("reqId",),
    "cancelPositions": (),
    "disconnect": (),
}
MESSAGE_IDS = {
    "startApi": 71,
    "reqAccountSummary": 62,
    "reqPositions": 61,
    "reqAllOpenOrders": 16,
    "cancelAccountSummary": 63,
    "cancelPositions": 64,
}


@dataclass(frozen=True, slots=True)
class SDKFrame:
    operation: str
    message_id: int
    encoding: str
    payload: bytes


class OfflineSDKBoundary:
    """Capture actual SDK method payloads behind method AND message-ID gates.

    No callable can replace the memory sink; client.conn stays None. A future
    socket boundary is a different implementation requiring separate approval.
    """

    _frame_limit = 6
    _signatures = SIGNATURES
    _message_ids = MESSAGE_IDS

    def __init__(
        self,
        client_type: type,
        wrapper: object,
        lease: LocalClientLease,
        *,
        deadline_ns: int,
        server_version: int = 200,
        clock: Callable[[], int] = monotonic_ns,
    ) -> None:
        require(client_type.__name__ == "EClient", "incompatible_sdk_client")
        require(
            type(server_version) is int and 67 <= server_version <= 214,
            "unsupported_offline_server_version",
        )
        for name, fields in self._signatures.items():
            method = getattr(client_type, name, None)
            require(
                callable(method)
                and tuple(inspect.signature(method).parameters) == ("self", *fields),
                "incompatible_sdk_signature",
            )
        lease.check()
        require(type(deadline_ns) is int and deadline_ns >= 0, "invalid_sdk_deadline")
        self._deadline = deadline_ns
        self._clock = clock
        self._last_time = 0
        self._lease = lease
        self._pid = os.getpid()
        self._closed = False
        self._begun = False
        self._violation = False
        self._active: str | None = None
        self._invoked: set[str] = set()
        self._frames: list[SDKFrame] = []
        self._bytes = 0
        self._methods = {name: getattr(client_type, name) for name in self._signatures}
        self._constructing = True

        def deny(_client, *args, **kwargs):
            self._deny("sdk_method_forbidden")

        def protobuf_helper(name, original):
            def guarded(client, *args, **kwargs):
                if self._active != name:
                    self._deny("sdk_method_forbidden")
                return original(client, *args, **kwargs)

            return guarded

        def helper(original):
            def guarded(client, *args, **kwargs):
                if not self._constructing and self._active not in self._signatures:
                    self._deny("sdk_method_forbidden")
                return original(client, *args, **kwargs)

            return guarded

        helpers = {"reset", "setConnState", "serverVersion", "useProtoBuf"}
        overrides = {
            name: deny
            for name, _ in inspect.getmembers(client_type, inspect.isfunction)
            if not name.startswith("_") and name not in helpers
        }
        for name in helpers:
            original = getattr(client_type, name, None)
            if callable(original):
                overrides[name] = helper(original)
        for name in self._message_ids:
            proto = name + "ProtoBuf"
            method = getattr(client_type, proto, None)
            if callable(method):
                overrides[proto] = protobuf_helper(name, method)
        overrides.update(
            {
                "connect": deny,
                "run": deny,
                "logRequest": lambda *_args, **_kwargs: None,
                "isConnected": lambda _client: self._begun and not self._closed,
                "sendMsg": lambda _client, msgId, msg: self._capture(msgId, msg, False),
                "sendMsgProtoBuf": lambda _client, msgId, msg: self._capture(msgId, msg, True),
            }
        )
        try:
            self._client = type("OfflineReadOnlyEClient", (client_type,), overrides)(wrapper)
        finally:
            self._constructing = False
        require(self._client.conn is None, "sdk_unexpected_connection")
        self._client.clientId = lease.client_id
        self._client.serverVersion_ = server_version  # Explicit simulation, not a handshake fact.

    @property
    def frames(self) -> tuple[SDKFrame, ...]:
        return tuple(self._frames)

    @property
    def closed(self) -> bool:
        return self._closed

    @property
    def violated(self) -> bool:
        return self._violation

    def _deny(self, code: str) -> None:
        self._violation = True
        raise ObservationError(code)

    def _capture(self, message_id: int, payload: str | bytes, protobuf: bool) -> None:
        self._lease.check()
        if self._closed or self._violation or self._active not in self._message_ids:
            self._deny("outbound_operation_denied")
        if self._active not in {"cancelAccountSummary", "cancelPositions"}:
            now = self._clock()
            if type(now) is not int or now < self._last_time or now >= self._deadline:
                self._deny("outbound_deadline_or_clock")
            self._last_time = now
        expected = self._message_ids[self._active] + (200 if protobuf else 0)
        # Official classic OUT constants are IntEnum; protobuf ID addition is int.
        if (
            not (type(message_id) is int or isinstance(message_id, IntEnum))
            or message_id != expected
        ):
            self._deny("outbound_message_denied")
        if (
            type(payload) is not (bytes if protobuf else str)
            or len(payload) > 65_536
            or len(self._frames) >= self._frame_limit
        ):
            self._deny("outbound_bound")
        body = payload if protobuf else payload.encode("utf-8")
        if len(body) > 65_536 or self._bytes + len(body) > 262_144:
            self._deny("outbound_bound")
        self._bytes += len(body)
        self._frames.append(
            SDKFrame(
                self._active,
                message_id,
                "protobuf" if protobuf else "classic",
                body,
            )
        )

    def invoke(self, operation: str, args: tuple = ()) -> None:
        self._lease.check()
        if (
            type(operation) is not str
            or operation not in self._message_ids
            or self._closed
            or self._violation
            or self._active is not None
            or operation in self._invoked
        ):
            self._deny("sdk_operation_denied")
        require(operation == "startApi" or self._begun, "sdk_handshake_not_started")
        self._invoked.add(operation)  # An exception is not permission to retry.
        self._active = operation
        before = len(self._frames)
        if operation == "startApi":
            self._begun = True
        try:
            self._methods[operation](self._client, *args)
            require(
                not self._violation and len(self._frames) == before + 1, "sdk_dispatch_incomplete"
            )
        finally:
            self._active = None

    def close(self) -> None:
        # The memory fence closes even if lease validation or SDK disconnect fails.
        self._closed = True
        if os.getpid() != self._pid:
            raise ObservationError("sdk_process_changed")
        self._active = "disconnect"
        try:
            self._methods["disconnect"](self._client)
            require(self._client.conn is None, "sdk_unexpected_connection")
        finally:
            self._active = None
