"""Owned offline SDK dispatch around the unchanged synthetic collector.

COMPLETE refers only to a retained initial observation prefix after successful
offline cleanup. It never authenticates Paper, Read-Only configuration or TWS
request issuance, and never confers a current session or execution capability.
"""

import hashlib
import inspect
from collections.abc import Callable
from dataclasses import dataclass
from functools import wraps
from threading import RLock
from time import monotonic_ns
from types import MethodType
from typing import Literal, Self

from alphaforge.ibkr.bootstrap import PAIRS
from alphaforge.ibkr.collector import CollectorConfig, CollectorReport, PaperReadOnlyCollector
from alphaforge.ibkr.observations import ObservationError, require
from alphaforge.ibkr.runtime_lease import LocalClientLease
from alphaforge.ibkr.sdk_boundary import OfflineSDKBoundary


@dataclass(frozen=True, slots=True)
class Dispatch:
    operation: str
    after_callback: int
    observed_ns: int
    outcome: Literal[
        "encoded_in_memory",
        "written_to_transport",
        "failed",
        "memory_port_closed",
        "transport_closed",
    ]


@dataclass(frozen=True, slots=True)
class RuntimeReport:
    status: Literal["COMPLETE", "INCOMPLETE"]
    initial_snapshot: CollectorReport | None
    current: CollectorReport
    lease_epoch: str | None
    dispatches: tuple[Dispatch, ...]
    outbound_sha256: str
    problems: tuple[str, ...]
    finished: bool
    session_open: Literal[False] = False
    network_enabled: Literal[False] = False
    paper_verified: Literal[False] = False
    readonly_verified: Literal[False] = False
    evidence_kind: Literal["offline_sdk"] = "offline_sdk"


class ReadOnlyRuntimeAdapter:
    """No real connection entry point. SDK classes/callables must be trusted.

    start_offline dispatches actual supplied SDK methods only into a memory port.
    Arbitrary Python injection is not a sandbox; use OS/process network denial
    for verification. There is no authorization flag that enables a socket here.
    """

    def __init__(
        self,
        config: CollectorConfig,
        *,
        sdk_client_type: type | None = None,
        sdk_wrapper_type: type | None = None,
        server_version: int = 200,
        clock: Callable[[], int] = monotonic_ns,
    ) -> None:
        self._config = config
        self._collector = self._make_collector(config, clock)
        self._last_report = self._collector.poll()
        self._client_type = sdk_client_type
        self._wrapper_type = sdk_wrapper_type
        self._server_version = server_version
        self._clock = clock
        self._lease: LocalClientLease | None = None
        self._port: OfflineSDKBoundary | None = None
        self._wrapper: object | None = None
        self._cursor = 0
        self._busy = False
        self._finished = False
        self._native_close_seen = False
        self._closing = False
        self._started = False
        self._summary_pending = False
        self._positions_pending = False
        self._snapshot: CollectorReport | None = None
        self._faults: set[str] = set()
        self._dispatches: list[Dispatch] = []
        self._lock = RLock()

    @property
    def generation(self) -> int:
        return self._collector.callbacks.generation

    def connect(self) -> None:
        raise ObservationError("real_connection_not_authorized_or_authenticated")

    def _make_collector(
        self, config: CollectorConfig, clock: Callable[[], int]
    ) -> PaperReadOnlyCollector:
        return PaperReadOnlyCollector(config, clock=clock)

    def _make_wrapper(self) -> object:
        # Reuse the audited signature validation and complete EWrapper inventory.
        # Only redirect its callback entry point to the owned Collector ingress.
        wrapper = self._collector._bridge.wrapper(self._wrapper_type)

        def forward(name, original):
            @wraps(original)
            def callback(_wrapper, *args, **kwargs):
                self.receive(self.generation, name, *args, **kwargs)

            return callback

        for name, method in inspect.getmembers(type(wrapper), inspect.isfunction):
            if not name.startswith("_"):
                setattr(wrapper, name, MethodType(forward(name, method), wrapper))
        return wrapper

    def start_offline(self) -> None:
        with self._lock:
            require(not self._started and not self._finished, "runtime_already_used")
            require(
                self._client_type is not None and self._wrapper_type is not None,
                "sdk_types_required",
            )
            self._started = True
            try:
                self._lease = self._acquire_lease()
                self._wrapper = self._make_wrapper()
                self._port = self._make_boundary()
                self._collector.start()
                self._drain()
            except BaseException:
                self._faults.add("runtime_start_failed")
                self._finish()
                raise

    def _acquire_lease(self) -> LocalClientLease:
        return LocalClientLease(self._config.client_id)

    def _make_boundary(self) -> OfflineSDKBoundary:
        """Protected construction seam; the public runtime remains memory-only."""
        return OfflineSDKBoundary(
            self._client_type,
            self._wrapper,
            self._lease,
            deadline_ns=self._collector._bridge.observation().deadline_ns,
            server_version=self._server_version,
            clock=self._clock,
        )

    def _inspect(self) -> CollectorReport:
        report = self._collector.poll()
        self._last_report = report
        if report.stage == "invalid" and not self._finished:
            self._faults.add("collector_invalid")
        if self._port is not None and self._port.violated:
            self._faults.add("sdk_boundary_violation")
        if self._lease is not None and not self._finished:
            try:
                self._lease.check()
            except (OSError, ValueError):
                self._faults.add("lease_lost")
        return report

    def receive(self, generation: int, name: str, *args: object, **kwargs: object) -> None:
        with self._lock:
            # Never rewrite/drop a native callback, including during cleanup.
            try:
                self._collector.receive(generation, name, *args, **kwargs)
            except BaseException as exc:
                self._faults.add("callback_capture_failed")
                self._finish()
                if not isinstance(exc, Exception):
                    raise
                raise ObservationError("callback_capture_failed") from None
            if self._finished:
                if (
                    name == "connectionClosed"
                    and self._closing
                    and not self._native_close_seen
                    and getattr(self._port, "native_close_expected", False)
                ):
                    self._native_close_seen = True
                    return  # Actual SDK local shutdown callback; never synthesized.
                self._faults.add("callback_after_finish")
                return
            expected = {
                "connectAck": "startApi",
                "nextValidId": "startApi",
                "managedAccounts": "startApi",
                "accountSummary": "reqAccountSummary",
                "accountSummaryEnd": "reqAccountSummary",
                "position": "reqPositions",
                "positionEnd": "reqPositions",
                "openOrder": "reqAllOpenOrders",
                "orderStatus": "reqAllOpenOrders",
                "openOrderEnd": "reqAllOpenOrders",
            }
            canonical = PAIRS[name][1] if type(name) is str and name in PAIRS else name
            required = expected.get(canonical) if type(canonical) is str else None
            if required is not None and (
                self._port is None or not any(f.operation == required for f in self._port.frames)
            ):
                self._faults.add("callback_before_sdk_dispatch")
            self._inspect()
            if not self._busy:
                self._drain()

    def _call(self, operation: str, args: tuple = ()) -> None:
        require(self._port is not None, "sdk_port_missing")
        if operation in {"cancelAccountSummary", "cancelPositions"}:
            try:
                report = self._collector.poll()
            except Exception:
                self._faults.add("cleanup_clock_unavailable")
                report = self._last_report
        else:
            report = self._inspect()
            require(not self._faults, "runtime_invalid_before_dispatch")
        self._last_report = report
        require(len(self._dispatches) < 7, "dispatch_bound")
        try:
            self._port.invoke(operation, args)
        except BaseException:
            self._dispatches.append(
                Dispatch(
                    operation,
                    report.capture_count,
                    report.observed_ns,
                    "failed",
                )
            )
            raise
        self._dispatches.append(
            Dispatch(
                operation,
                report.capture_count,
                report.observed_ns,
                getattr(self._port, "delivery_outcome", "encoded_in_memory"),
            )
        )

    def _cancel_summary(self) -> None:
        if self._summary_pending:
            self._summary_pending = False  # One attempt; never silently retry a failed cancel.
            self._call("cancelAccountSummary", (self._config.summary_req_id,))

    def _cancel_positions(self) -> None:
        if self._positions_pending:
            self._positions_pending = False
            self._call("cancelPositions")

    def _drain(self) -> None:
        if self._busy or self._finished:
            return
        self._busy = True
        try:
            while True:
                report = self._inspect()
                if self._faults:
                    self._finish()
                    return
                if self._cursor == len(report.requests):
                    if report.status == "COMPLETE":
                        self._finish(candidate=report)
                    return
                request = report.requests[self._cursor]
                require(request.generation == self.generation, "request_generation")
                if request.operation == "disconnect":
                    self._faults.add("collector_disconnected")
                    self._finish()
                    return
                if request.operation == "connect":
                    self._call("startApi")  # No EClient.connect or fabricated acknowledgement.
                elif request.operation == "reqAccountSummary":
                    self._summary_pending = True
                    self._call(request.operation, request.args)
                elif request.operation == "reqPositions":
                    self._cancel_summary()
                    if self._faults:
                        continue
                    self._positions_pending = True
                    self._call(request.operation)
                elif request.operation == "reqAllOpenOrders":
                    self._cancel_positions()
                    if self._faults:
                        continue
                    self._call(request.operation)
                else:
                    raise ObservationError("runtime_operation_forbidden")
                self._cursor += 1
        except BaseException as exc:
            self._faults.add("sdk_dispatch_failed")
            self._finish()
            if not isinstance(exc, Exception):
                raise
        finally:
            self._busy = False

    def _finish(self, *, candidate: CollectorReport | None = None) -> None:
        if self._finished:
            return
        self._finished = True  # Prevent reentrant cleanup/auto-reconnect.
        for cleanup in (self._cancel_summary, self._cancel_positions):
            try:
                cleanup()
            except BaseException:
                self._faults.add("subscription_cleanup_failed")
        if self._port is not None:
            current = self._last_report  # Fencing must not depend on a working clock.
            try:
                self._closing = True
                self._port.close()
                self._dispatches.append(
                    Dispatch(
                        "disconnect",
                        current.capture_count,
                        current.observed_ns,
                        getattr(self._port, "close_outcome", "memory_port_closed"),
                    )
                )
            except BaseException:
                self._faults.add("sdk_close_failed")
                self._dispatches.append(
                    Dispatch(
                        "disconnect",
                        current.capture_count,
                        current.observed_ns,
                        "failed",
                    )
                )
            finally:
                self._closing = False
            if self._port.violated:
                self._faults.add("sdk_boundary_violation")
            require(self._port.closed, "sdk_port_not_fenced")
        try:
            self._collector.disconnect()  # Local invalidation, not a native callback.
        except BaseException:
            self._faults.add("collector_close_failed")
        finally:
            if self._lease is not None:
                self._lease.close()  # Only after outbound port is fenced.
        if getattr(self._port, "native_close_expected", False) and not self._native_close_seen:
            self._faults.add("native_close_missing")
        # A retained prefix cannot conceal evidence lost during native shutdown.
        # These three diagnostics are expected local invalidation, not evidence loss.
        if candidate is not None:
            final = self._collector.poll()
            if set(final.problems) - {
                "connection_closed",
                "local_disconnect",
                "reducer:incomplete_stream",
            }:
                self._faults.add("snapshot_evidence_incomplete")
        if candidate is not None and not self._faults:
            self._snapshot = candidate

    def close(self) -> None:
        with self._lock:
            if not self._finished:
                self._faults.add("local_stop")
                self._finish()

    def poll(self) -> RuntimeReport:
        with self._lock:
            self._drain()
            current = self._collector.poll()
            if self._port is not None and self._port.violated:
                self._faults.add("sdk_boundary_violation")
            if {"deadline", "invalid_clock"} & set(current.problems):
                self._faults.add("observation_expired_or_clock_invalid")
            digest = hashlib.sha256()
            if self._port is not None:
                for frame in self._port.frames:
                    for part in (
                        frame.operation.encode(),
                        str(frame.message_id).encode(),
                        frame.encoding.encode(),
                        frame.payload,
                    ):
                        digest.update(len(part).to_bytes(8, "big"))
                        digest.update(part)
            return RuntimeReport(
                "COMPLETE" if self._snapshot is not None and not self._faults else "INCOMPLETE",
                self._snapshot,
                current,
                self._lease.epoch if self._lease else None,
                tuple(self._dispatches),
                digest.hexdigest(),
                tuple(sorted(self._faults)),
                self._finished,
            )

    def __enter__(self) -> Self:
        self.start_offline()
        return self

    def __exit__(self, *_exc: object) -> None:
        self.close()
