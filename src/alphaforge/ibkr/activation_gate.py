"""Explicit terminal authorization for one future Paper handshake-only attempt.

Importing this module is inert. The CLI requires isolated macOS Python, verified
SDK sources, private preflight/evidence files, a reserved lease and fresh human
confirmation. No boolean/flag/env variable supplies approval. OBSERVED does not
authenticate Paper, verify Read-Only or authorize financial/trading operations.
"""

import argparse
import hashlib
import json
import time
import uuid
from collections.abc import Callable
from dataclasses import asdict
from datetime import UTC, datetime
from pathlib import Path
from time import monotonic_ns

from alphaforge.ibkr.activation_io import OperatorTerminal, PrivateEvidence, read_preflight
from alphaforge.ibkr.callback_bridge import Limits, _decode
from alphaforge.ibkr.collector import CollectorConfig, PaperEndpoint
from alphaforge.ibkr.handshake import (
    _APPROVAL_SEAL,
    OperatorPreflight,
    PaperHandshakeOnlyAdapter,
    _HandshakeApproval,
)
from alphaforge.ibkr.observations import ObservationError, require
from alphaforge.ibkr.runtime_lease import LocalClientLease
from alphaforge.ibkr.sdk_source import SOURCE_HASH, stage_sdk
from alphaforge.ibkr.wire import PaperReadOnlyWireAdapter, SDKBindings
from alphaforge.ibkr.wire_transport import _SEAL, _Activation, _scope

OPERATION = "ibkr_paper_handshake_only"
# A failed physical close must retain strong ownership while this process lives.
# The CLI stops here for operator intervention; it never retries/unlocks the run.
_RETAINED: list[PaperReadOnlyWireAdapter] = []


def _pairs(pairs: list[tuple[str, object]]) -> dict:
    require(len({key for key, _ in pairs}) == len(pairs), "duplicate_preflight_field")
    return dict(pairs)


def _parse(data: bytes) -> tuple[CollectorConfig, OperatorPreflight]:
    value = json.loads(data, object_pairs_hook=_pairs)
    require(
        type(value) is dict
        and set(value)
        == {
            "operation",
            "host",
            "port",
            "profile",
            "account",
            "client_id",
            "timeout_ns",
            "observed_at_utc",
            "tws_build",
            "paper_session",
            "readonly_api",
            "automatic_binding_disabled",
            "client_id_checked",
        },
        "preflight_fields",
    )
    require(value["operation"] == OPERATION, "handshake_operation_required")
    endpoint = PaperEndpoint(value["host"], value["port"], value["profile"])
    config = CollectorConfig(
        endpoint,
        value["account"],
        value["client_id"],
        0,
        (value["client_id"],),
        limits=Limits(timeout_ns=value["timeout_ns"]),
    )
    require(
        type(value["timeout_ns"]) is int and 0 < value["timeout_ns"] <= 10_000_000_000,
        "handshake_timeout_bound",
    )
    observed = datetime.fromisoformat(value["observed_at_utc"])
    preflight = OperatorPreflight(
        _scope(config),
        hashlib.sha256(data).hexdigest(),
        observed,
        value["tws_build"],
        value["paper_session"],
        value["readonly_api"],
        True,
        value["automatic_binding_disabled"],
        value["client_id_checked"],
    )
    preflight._validate(config, datetime.now(UTC))
    return config, preflight


def _raw(adapter: PaperReadOnlyWireAdapter) -> dict:
    observation = adapter._collector._bridge.observation()
    port = adapter._port
    return {
        "generation": adapter.generation,
        "wire": [{**asdict(r), "data": r.data.hex()} for r in port.trace.records] if port else [],
        "callbacks": [{**asdict(c), "source": c.source.hex()} for c in observation.captures],
    }


def _account_match(adapter: PaperReadOnlyWireAdapter) -> str:
    matches = []
    for capture in adapter._collector._bridge.observation().captures:
        if capture.name == "managedAccounts" and capture.generation == adapter.generation:
            try:
                args, kwargs = _decode(capture.source)
                account = args[0] if args else kwargs["accountsList"]
                matches.append(type(account) is str and account == adapter._config.account)
            except Exception:
                return "UNKNOWN"
    return "UNKNOWN" if not matches else "MATCH" if all(matches) else "MISMATCH"


def _run_gate(
    data: bytes,
    sdk: SDKBindings,
    terminal: OperatorTerminal,
    evidence: PrivateEvidence,
    attempt_id: str,
    *,
    _test_socket_factory: Callable | None = None,
) -> dict:
    """Private test seam; the public CLI never accepts an injected factory/input."""
    require(not _RETAINED, "unresolved_retained_run")
    config, preflight = _parse(data)
    lease = LocalClientLease(config.client_id)  # Reserve before presenting approval.
    adapter = None
    try:
        issued = monotonic_ns()
        approval_end = issued + 120_000_000_000
        expires_utc = datetime.now(UTC).timestamp() + 120
        intent = {
            "attempt_id": attempt_id,
            "operation": OPERATION,
            "config": asdict(config),
            "config_sha256": _scope(config),
            "preflight": json.loads(data),
            "sdk_source_sha256": SOURCE_HASH,
            "lease_epoch": lease.epoch,
            "approval_expires_utc": datetime.fromtimestamp(expires_utc, UTC).isoformat(),
            "approval_deadline_ns": approval_end,
        }
        scope_hash = hashlib.sha256(json.dumps(intent, sort_keys=True).encode()).hexdigest()
        evidence.write("intent.json", intent)  # Durable scope before human approval/socket.
        account = terminal.read(
            "Confirm the exact pinned Paper account (hidden; never credentials): ",
            secret=True,
            deadline_ns=approval_end,
        )
        require(account == config.account, "operator_account_mismatch")
        phrase = f"APPROVE ONE PAPER HANDSHAKE {attempt_id} {scope_hash}"
        response = terminal.read(
            f"Verify current Paper TWS, configured build, Read-Only ON, binding OFF; "
            f"endpoint 127.0.0.1:7497, clientId {config.client_id}, one attempt, "
            f"timeout {config.limits.timeout_ns / 1e9:g}s. No data/config/order queries. "
            f"Approval expires {intent['approval_expires_utc']}.\nType exactly:\n{phrase}\n> ",
            secret=False,
            deadline_ns=approval_end,
        )
        now = monotonic_ns()
        require(type(response) is str and response == phrase, "operator_approval_missing")
        require(issued <= now < approval_end, "operator_approval_expired")
        preflight._validate(config, datetime.now(UTC))
        lease.check()
        # Construct acquisition only after the operator's potentially long review.
        adapter = PaperHandshakeOnlyAdapter(config, sdk=sdk)
        expires = min(approval_end, now + config.limits.timeout_ns)
        evidence.write(
            "approval.json",
            {
                "attempt_id": attempt_id,
                "scope_sha256": scope_hash,
                "approved_at_utc": datetime.now(UTC).isoformat(),
                "expires_ns": expires,
                "generation": adapter.generation,
                "lease_epoch": lease.epoch,
            },
        )
        approval = _HandshakeApproval(
            _APPROVAL_SEAL,
            config=config,
            generation=adapter.generation,
            preflight=preflight,
            operator_approved=True,
            activation=_Activation(
                _SEAL,
                config,
                preflight.evidence_sha256,
                test_factory=_test_socket_factory,
                purpose="handshake_only",
                generation=adapter.generation,
            ),
            issued_ns=now,
            expires_ns=expires,
            lease_epoch=lease.epoch,
        )
        try:
            adapter._start_with_approval(approval, reserved_lease=lease)
            while not adapter.pump().wire.finished:
                time.sleep(0.005)
        except (Exception, KeyboardInterrupt):
            adapter._faults.add("activation_attempt_failed")
        finally:
            try:
                adapter.close()
            except Exception:
                pass  # The physical fence/retained lease is reported below.
        report = adapter.poll()
        public = {
            "attempt_id": attempt_id,
            "operation": OPERATION,
            "status": report.status,
            "server_version": report.wire.server_version,
            "generation": report.generation,
            "lease_epoch": report.lease_epoch,
            "connect_attempts": report.connect_attempts,
            "connect_returns": report.connect_returns,
            "close_attempts": report.close_attempts,
            "close_confirmations": report.close_confirmations,
            "close_failures": report.close_failures,
            "transport_closed": report.transport_closed,
            "lease_released": report.lease_released,
            "account_match": _account_match(adapter),
            "problems": report.wire.problems,
            "callback_count": report.wire.current.capture_count,
            "wire_sha256": report.wire.wire_sha256,
            "paper_identity": "UNKNOWN",
            "readonly_api": "UNKNOWN",
            "financial_complete": False,
            "execution_authorized": False,
        }
        evidence.write("raw.json", _raw(adapter))
        evidence.write("result.json", public)
        return public
    finally:
        if adapter is None or adapter._port is None or adapter._port.closed:
            lease.close()
        else:
            _RETAINED.append(adapter)  # No release, reconnect or new authorization.


class _Parser(argparse.ArgumentParser):
    def error(self, message: str) -> None:
        raise ObservationError("invalid_arguments")  # Never echo arbitrary argv/path/account.


def _hold_unfenced(terminal: OperatorTerminal, *, prompt: str | None = None) -> None:
    while _RETAINED:
        try:
            terminal.read(
                prompt
                or (
                    "Physical closure unproven; lease retained. Investigate manually. "
                    "Ctrl+C explicitly terminates this process; no retry or unlock is performed.\n"
                ),
                secret=False,
                deadline_ns=monotonic_ns() + 120_000_000_000,
            )
        except Exception:
            time.sleep(1)  # A lost terminal must not silently release an unfenced run.
            continue


def _launch_gate(
    argv: list[str] | None, *, runner: Callable, description: str, success_status: str
) -> int:
    """Shared production CLI: real terminal, pinned SDK, private evidence, fence hold."""
    terminal = evidence = None
    try:
        parser = _Parser(description=description)
        parser.add_argument("--preflight", type=Path, required=True)
        parser.add_argument("--sdk-source", type=Path, required=True)
        parser.add_argument("--evidence-dir", type=Path, required=True)
        args = parser.parse_args(argv)
        terminal = OperatorTerminal()  # A real controlling terminal is mandatory.
        data = read_preflight(args.preflight)
        attempt = uuid.uuid4().hex
        evidence = PrivateEvidence(args.evidence_dir, attempt)
        with stage_sdk(args.sdk_source) as sdk:
            result = runner(data, sdk, terminal, evidence, attempt)
        print(json.dumps(result, sort_keys=True))
        return 0 if result["status"] == success_status else 1
    except (Exception, KeyboardInterrupt):
        failure = {
            "status": "BLOCKED",
            "reason": "activation_failed_or_denied",
            "execution_authorized": False,
        }
        if evidence is not None:
            try:
                evidence.write("result.json", failure)
            except Exception:
                pass  # Never overwrite an existing result or prevent physical fencing.
        print(json.dumps(failure))
        return 1
    finally:
        if _RETAINED and terminal is not None:
            try:
                _hold_unfenced(terminal)
            except KeyboardInterrupt:
                pass  # Explicit operator termination; OS closes process descriptors.
        if evidence is not None:
            evidence.close()
        if terminal is not None:
            terminal.close()


def main(argv: list[str] | None = None) -> int:
    return _launch_gate(
        argv,
        runner=_run_gate,
        description="One explicitly approved IBKR Paper handshake only",
        success_status="OBSERVED",
    )


if __name__ == "__main__":
    raise SystemExit(main())
