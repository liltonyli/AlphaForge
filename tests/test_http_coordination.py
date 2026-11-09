"""Offline D5 integration, with synthetic HTTP and an existing readiness fixture."""

import http.client
import json
import os
import socket
import sqlite3
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from datetime import timedelta
from decimal import Decimal as D
from pathlib import Path
from threading import Event
from unittest.mock import patch

import pytest
import test_coordination as fixture

from alphaforge.paper import order_http as wire
from alphaforge.paper.codec import dumps, loads
from alphaforge.paper.coordination import PaperCoordinator
from alphaforge.paper.coordination_models import CoordinationOutcome as O
from alphaforge.paper.durable_execution import ExecutionBinding
from alphaforge.paper.fake_models import FakeCode, Transmission
from alphaforge.paper.fake_transport import FakeExecutionTransport, FakePause
from alphaforge.paper.http_coordination import FakePaperHTTP, HTTPPaperCoordinator
from alphaforge.paper.order_http import PaperOrderHTTPTransport, SyntheticOrderHTTP
from alphaforge.paper.order_http_models import HTTPCode, HTTPFault, HTTPReply
from alphaforge.paper.storage import StateStore, StorageError
from alphaforge.verification import alpaca


@pytest.fixture(autouse=True)
def offline(monkeypatch):
    def forbidden(*args, **kwargs):
        pytest.fail("network or credential access forbidden")

    monkeypatch.setattr(socket, "create_connection", forbidden)
    monkeypatch.setattr(socket.socket, "connect", forbidden)
    monkeypatch.setattr(socket.socket, "connect_ex", forbidden)
    monkeypatch.setattr(http.client, "HTTPSConnection", forbidden)
    monkeypatch.setattr(alpaca, "load_credentials", forbidden)
    monkeypatch.setattr(wire, "_wire_exchange", forbidden)
    monkeypatch.setattr(PaperOrderHTTPTransport, "exchange", forbidden)
    original = Path.open

    def open_file(path, *args, **kwargs):
        if path.name.startswith(".env"):
            forbidden()
        return original(path, *args, **kwargs)

    monkeypatch.setattr(Path, "open", open_file)


class Setup(fixture.Setup):
    def __init__(self, path, transport=None):
        with patch.object(fixture, "PaperCoordinator", HTTPPaperCoordinator):
            super().__init__(path, transport or FakePaperHTTP())

    def reopen(self, transport=None):
        self.core.close()
        self.transport = transport or self.transport
        self.core = HTTPPaperCoordinator.open(
            self.path,
            binding=self.registration,
            clock=lambda: self.at,
            transport=self.transport,
        )
        return self.core

    def reply(self, binding, **changes):
        at = self.at.isoformat()
        values = {
            "id": fixture.BROKER,
            "client_order_id": binding.order.client_order_id,
            "asset_id": fixture.ASSET,
            "asset_class": "us_equity",
            "symbol": "SPY",
            "side": "buy",
            "type": "limit",
            "time_in_force": "day",
            "order_class": "simple",
            "extended_hours": False,
            "qty": "2",
            "filled_qty": "0",
            "filled_avg_price": None,
            "limit_price": "100",
            "status": "accepted",
            "created_at": at,
            "submitted_at": at,
            "updated_at": at,
            "filled_at": None,
            "canceled_at": None,
            "expired_at": None,
            "failed_at": None,
            "replaced_at": None,
            **changes,
        }
        return HTTPReply(200, json.dumps(values).encode())


def held(report):
    assert report.reservation.cash == D(200)
    assert report.reservation.fees == D(1)
    assert report.trading_authorized is False


def test_complete_workflow_is_durable_but_never_authorizes_network(tmp_path):
    s = Setup(tmp_path / "http.sqlite3")
    binding, permit = s.ready()
    s.transport.script(submissions=(s.reply(binding),))
    report = s.core.dispatch(binding, permit)
    assert report.outcome is O.COMPLETED, report.to_json()
    assert report.transmission is Transmission.BROKER_CONFIRMED
    assert s.core.http_evidence[0].result.durably_confirmed is False
    assert s.transport.http_requests[0].method == "POST"
    assert json.loads(s.transport.http_requests[0].body)["qty"] == "2"
    held(report)
    saved = s.core.http_evidence
    for _ in range(3):
        s.reopen()
        assert s.core.http_evidence == saved
        assert s.core.inspect().kill_switch and s.core.inspect().recovery_required
        assert s.core.dispatch(binding, permit).outcome is O.BLOCKED
        held(s.core.inspect())
    assert len(s.transport.http_requests) == 1
    assert loads(dumps(saved)) == saved
    s.core.close()


@pytest.mark.parametrize("code", [HTTPCode.TIMEOUT, HTTPCode.CONNECTION, HTTPCode.TLS])
@pytest.mark.parametrize("possibly_sent", [True, False])
def test_failure_then_404_never_proves_order_not_sent(tmp_path, code, possibly_sent):
    s = Setup(tmp_path / "http.sqlite3")
    binding, permit = s.ready()
    s.transport.script(
        submissions=(HTTPFault(code, possibly_sent),), lookups=(HTTPReply(404, b""),)
    )
    first = s.core.dispatch(binding, permit)
    assert first.transmission is Transmission.POTENTIALLY_SENT and first.kill_switch
    report = s.core.refresh(binding)
    assert report.transmission is Transmission.POTENTIALLY_SENT and report.recovery_required
    assert s.core.http_evidence[-1].result.status == 404
    held(report)
    s.reopen()
    assert s.core.set_kill_switch(False).outcome is O.BLOCKED
    assert s.core.dispatch(binding, permit).outcome is O.BLOCKED
    assert [r.method for r in s.transport.http_requests] == ["POST", "GET"]
    s.core.close()


def test_lost_response_can_resolve_zero_fill_but_never_rearms_operator(tmp_path):
    s = Setup(tmp_path / "http.sqlite3")
    binding, permit = s.ready()
    s.transport.script(
        submissions=(HTTPFault(HTTPCode.TIMEOUT, True),), lookups=(s.reply(binding),)
    )
    s.core.dispatch(binding, permit)
    report = s.core.refresh(binding)
    assert report.transmission is Transmission.BROKER_CONFIRMED
    assert report.kill_switch
    assert not report.permit_issued_in_process
    held(report)
    s.reopen()
    assert s.core.inspect().kill_switch
    assert len(s.transport.http_requests) == 2
    s.core.close()


@pytest.mark.parametrize("status", ["partially_filled", "filled", "pending_cancel", "canceled"])
def test_partial_and_terminal_evidence_never_imports_balances_or_releases(tmp_path, status):
    s = Setup(tmp_path / "http.sqlite3")
    binding, permit = s.ready()
    qty = "2" if status == "filled" else "1"
    s.transport.script(
        submissions=(s.reply(binding, status=status, filled_qty=qty, filled_avg_price="99"),)
    )
    report = s.core.dispatch(binding, permit)
    assert report.transmission is Transmission.POTENTIALLY_SENT
    assert report.kill_switch and report.recovery_required
    held(report)
    assert s.core.http_evidence[0].result.evidence.order.filled_quantity == D(qty)
    s.reopen()
    held(s.core.inspect())
    s.core.close()


@pytest.mark.parametrize(
    "changes",
    [
        {"filled_qty": "0", "status": "accepted", "filled_avg_price": None},
        {"filled_qty": "1", "status": "partially_filled", "filled_avg_price": "98"},
        {"id": "44444444-4444-4444-8444-444444444444"},
    ],
)
def test_later_contradictions_retain_previous_evidence_and_quarantine(tmp_path, changes):
    s = Setup(tmp_path / "http.sqlite3")
    binding, permit = s.ready()
    base = dict(status="partially_filled", filled_qty="1", filled_avg_price="99")
    s.transport.script(
        submissions=(s.reply(binding, **base),), lookups=(s.reply(binding, **(base | changes)),)
    )
    s.core.dispatch(binding, permit)
    report = s.core.refresh(binding)
    assert report.evidence_quarantined and report.kill_switch
    assert report.transmission is not Transmission.BROKER_CONFIRMED
    assert len(s.core.http_evidence) == 2
    assert s.core.http_evidence[0].result.evidence.order.filled_quantity == 1
    assert s.core.set_kill_switch(False).outcome is O.BLOCKED
    held(report)
    s.reopen()
    assert len(s.core.http_evidence) == 2
    s.core.close()


@pytest.mark.parametrize(
    "kind,after,sent",
    [
        ("START", True, 0),
        ("PREPARED", False, 0),
        ("PREPARED", True, 0),
        ("BROKER", False, 1),
        ("BROKER", True, 1),
        ("DONE", False, 1),
    ],
)
def test_dispatch_crash_windows(tmp_path, monkeypatch, kind, after, sent):
    s = Setup(tmp_path / "http.sqlite3")
    binding, permit = s.ready()
    s.transport.script(submissions=(s.reply(binding),))
    fixture.interrupt(monkeypatch, kind, after)
    with pytest.raises(fixture.Crash):
        s.core.dispatch(binding, permit)
    for _ in range(2):
        s.reopen()
        held(s.core.inspect())
        assert s.core.inspect().kill_switch
        assert s.core.dispatch(binding, permit).outcome is O.BLOCKED
    assert len(s.transport.requests) == sent
    s.core.close()


@pytest.mark.parametrize(
    "kind,after,accepted",
    [
        ("START", True, False),
        ("PREPARED", False, False),
        ("PREPARED", True, True),
    ],
)
def test_acceptance_crash_windows(tmp_path, monkeypatch, kind, after, accepted):
    s = Setup(tmp_path / "http.sqlite3")
    s.core.set_kill_switch(False)
    fixture.interrupt(monkeypatch, kind, after)
    with pytest.raises(fixture.Crash):
        s.core.prepare(s.request, s.evidence, s.policy, "key")
    s.reopen()
    assert (s.core.binding is not None) == accepted
    assert s.core.inspect().kill_switch
    assert not s.transport.http_requests
    s.core.close()


@pytest.mark.parametrize("body", [b"broken", b'{"id":1,"id":2}', b'{"x":"\\ud800"}'])
def test_malformed_broker_commit_survives_repeated_restart(tmp_path, monkeypatch, body):
    s = Setup(tmp_path / "http.sqlite3")
    binding, permit = s.ready()
    s.transport.script(submissions=(HTTPReply(200, body),))
    fixture.interrupt(monkeypatch, "BROKER", True)
    with pytest.raises(fixture.Crash):
        s.core.dispatch(binding, permit)
    for _ in range(3):
        s.reopen()
        assert s.core.inspect().evidence_quarantined and s.core.inspect().kill_switch
        held(s.core.inspect())
    assert len(s.transport.http_requests) == 1
    s.core.close()


@pytest.mark.parametrize(
    "backend", [FakeExecutionTransport(), PaperOrderHTTPTransport(), SyntheticOrderHTTP(())]
)
def test_other_backends_cannot_enter_http_profile(tmp_path, backend):
    with pytest.raises(ValueError):
        HTTPPaperCoordinator.open(tmp_path / "missing.sqlite3", transport=backend)
    assert not (tmp_path / "missing.sqlite3").exists()


def test_profiles_are_not_silently_migrated(tmp_path):
    s = Setup(tmp_path / "http.sqlite3")
    s.core.close()
    with pytest.raises(StorageError):
        PaperCoordinator.open(s.path, binding=s.registration, clock=lambda: s.at)
    s.reopen().close()


def test_duplicate_dispatch_concurrency_keeps_one_http_post(tmp_path):
    s = Setup(tmp_path / "http.sqlite3")
    binding, permit = s.ready()
    s.transport.script(submissions=(s.reply(binding),))
    with ThreadPoolExecutor(max_workers=5) as pool:
        results = list(pool.map(lambda _: s.core.dispatch(binding, permit), range(12)))
    assert len(s.transport.http_requests) == 1
    assert all(r.transmission is Transmission.BROKER_CONFIRMED for r in results)
    s.core.close()


def test_expiration_while_transport_lock_is_held(tmp_path):
    s = Setup(tmp_path / "http.sqlite3")
    binding, permit = s.ready()
    entered = Event()
    with s.transport._lock, ThreadPoolExecutor(max_workers=1) as pool:

        def run():
            entered.set()
            return s.core.dispatch(binding, permit)

        future = pool.submit(run)
        assert entered.wait(2)
        s.at += timedelta(seconds=11)
        # Release explicitly before executor shutdown waits for dispatch.
        s.transport._lock.release()
        try:
            result = future.result(timeout=5)
        finally:
            s.transport._lock.acquire()
    assert result.transmission is Transmission.NOT_SENT
    assert not s.transport.http_requests
    s.reopen().close()


def test_sqlite_failure_fences_volatile_confirmation(tmp_path, monkeypatch):
    s = Setup(tmp_path / "http.sqlite3")
    binding, permit = s.ready()
    s.transport.script(submissions=(s.reply(binding),))
    original = StateStore.append

    def fail(self, kind, payload, state):
        if kind == "DONE":
            raise StorageError()
        return original(self, kind, payload, state)

    with monkeypatch.context() as m:
        m.setattr(StateStore, "append", fail)
        result = s.core.dispatch(binding, permit)
    assert result.outcome is O.ERROR and result.kill_switch
    assert result.transmission is not Transmission.BROKER_CONFIRMED
    held(result)
    s.reopen()
    held(s.core.inspect())
    s.core.close()


@pytest.mark.parametrize(
    "sql",
    [
        "UPDATE checkpoint SET payload='{}'",
        "DELETE FROM journal WHERE sequence=(SELECT MAX(sequence) FROM journal)",
        "PRAGMA user_version=999",
    ],
)
def test_corrupt_and_incompatible_storage_fails_closed(tmp_path, sql):
    s = Setup(tmp_path / "http.sqlite3")
    s.ready()
    s.core.close()
    with sqlite3.connect(s.path) as db:
        db.execute(sql)
    with pytest.raises(StorageError):
        s.reopen()


@pytest.mark.parametrize("at_broker", [False, True])
def test_declared_without_handoff_allows_query_but_cannot_manufacture_handoff(
    tmp_path, monkeypatch, at_broker
):
    s = Setup(tmp_path / "http.sqlite3")
    binding, permit = s.ready()
    fixture.interrupt(monkeypatch, "PREPARED", True)
    with pytest.raises(fixture.Crash):
        s.core.dispatch(binding, permit)
    # A fresh process has no retained fake sent-list. Query is still permitted.
    s.reopen(FakePaperHTTP(lookups=(s.reply(binding),)))
    assert not s.transport.requests
    with monkeypatch.context() as m:
        if at_broker:
            fixture.interrupt(m, "BROKER", True)
            with pytest.raises(fixture.Crash):
                s.core.refresh(binding)
            s.reopen()
        else:
            s.core.refresh(binding)
    assert len(s.transport.http_requests) == 1
    report = s.core.inspect()
    assert report.transmission is Transmission.POTENTIALLY_SENT
    assert report.kill_switch and report.recovery_required
    assert report.transport_reached is None
    held(report)
    s.reopen()
    assert s.core.dispatch(binding, permit).outcome is O.BLOCKED
    assert len(s.core.http_evidence) == 1
    s.core.close()


@pytest.mark.parametrize(
    "changes",
    [
        {"updated_at": "2026-11-12T15:59:59Z"},
        {"submitted_at": "2026-11-12T15:59:59Z"},
        {"status": "pending_replace"},
        {"status": "unknown_vendor_state"},
        {"limit_price": "101"},
        {"symbol": "QQQ"},
        {"filled_avg_price": "NaN"},
    ],
)
def test_invalid_or_contradictory_followup_stays_isolated(tmp_path, changes):
    s = Setup(tmp_path / "http.sqlite3")
    binding, permit = s.ready()
    s.transport.script(submissions=(s.reply(binding),), lookups=(s.reply(binding, **changes),))
    s.core.dispatch(binding, permit)
    report = s.core.refresh(binding)
    assert report.kill_switch and report.recovery_required
    assert report.transmission is not Transmission.BROKER_CONFIRMED
    held(report)
    s.reopen().close()


def test_zero_average_variants_and_duplicate_consistent_queries_are_valid(tmp_path):
    s = Setup(tmp_path / "http.sqlite3")
    binding, permit = s.ready()
    s.transport.script(
        submissions=(s.reply(binding),), lookups=(s.reply(binding, filled_avg_price="0"),) * 2
    )
    s.core.dispatch(binding, permit)
    for _ in range(2):
        report = s.core.refresh(binding)
        assert report.transmission is Transmission.BROKER_CONFIRMED
        held(report)
    assert len(s.core.http_evidence) == 3
    s.reopen().close()


@pytest.mark.parametrize("action", ["kill", "revoke", "policy", "owner"])
def test_concurrent_stop_actions_before_handoff_prevent_http(tmp_path, action):
    pause = FakePause()
    s = Setup(tmp_path / "http.sqlite3", FakePaperHTTP(before_handoff=pause))
    binding, permit = s.ready()
    with ThreadPoolExecutor(max_workers=2) as pool:
        dispatch = pool.submit(s.core.dispatch, binding, permit)
        assert pause.entered.wait(2)
        if action == "kill":
            stopped = pool.submit(s.core.set_kill_switch, True)
        elif action == "revoke":
            stopped = pool.submit(s.core.revoke, permit)
        elif action == "policy":
            stopped = pool.submit(s.core.change_context, policy_version="v2", session=s.session)
        else:
            stopped = pool.submit(s.core.fence_owner)
        assert s.core._core._stop.wait(2)
        pause.resume.set()
        report = dispatch.result(timeout=5)
        stopped.result(timeout=5)
    assert report.transmission is Transmission.NOT_SENT
    assert not s.transport.http_requests
    s.reopen().close()


@pytest.mark.parametrize("status", ["partially_filled", "canceled"])
@pytest.mark.parametrize("after", [False, True])
def test_refresh_crash_retains_financial_uncertainty(tmp_path, monkeypatch, status, after):
    s = Setup(tmp_path / "http.sqlite3")
    binding, permit = s.ready()
    s.transport.script(
        submissions=(s.reply(binding),),
        lookups=(s.reply(binding, status=status, filled_qty="1", filled_avg_price="99.1256789"),),
    )
    s.core.dispatch(binding, permit)
    fixture.interrupt(monkeypatch, "BROKER", after)
    with pytest.raises(fixture.Crash):
        s.core.refresh(binding)
    for _ in range(2):
        s.reopen()
        report = s.core.inspect()
        held(report)
        assert report.kill_switch and report.recovery_required
        assert report.transmission is not Transmission.BROKER_CONFIRMED
    if after:
        assert len(s.core.http_evidence) == 2
    s.core.close()


def test_two_orders_and_changed_idempotency_payload_cannot_bypass_single_intent(tmp_path):
    s = Setup(tmp_path / "http.sqlite3")
    binding = s.prepare()
    with ThreadPoolExecutor(max_workers=3) as pool:
        futures = [
            pool.submit(s.core.prepare, s.request, s.evidence, s.policy, key)
            for key in ("key", "another", "key")
        ]
        results = [f.result() for f in futures]
    assert results[0].binding == binding and results[2].binding == binding
    assert results[1].report.outcome is O.BLOCKED
    changed = replace(s.request, intent=replace(s.request.intent, limit_price=D(101)))
    assert s.core.prepare(changed, s.evidence, s.policy, "key").report.outcome is O.BLOCKED
    held(s.core.inspect())
    assert len(s.core._core.orders) == 1
    s.core.close()


def test_copied_database_and_second_owner_are_blocked(tmp_path):
    import shutil

    s = Setup(tmp_path / "http.sqlite3")
    s.prepare()
    with pytest.raises(StorageError):
        HTTPPaperCoordinator.open(
            s.path, binding=s.registration, clock=lambda: s.at, transport=FakePaperHTTP()
        )
    s.core.close()
    clone = tmp_path / "clone.sqlite3"
    shutil.copyfile(s.path, clone)
    for registration in (s.registration, ExecutionBinding.new(clone, fixture.ACCOUNT)):
        with pytest.raises((StorageError, ValueError)):
            HTTPPaperCoordinator.open(
                clone, binding=registration, clock=lambda: s.at, transport=FakePaperHTTP()
            )
    s.reopen().close()


@pytest.mark.parametrize("kind,after", [("PREPARED", True), ("BROKER", False), ("BROKER", True)])
def test_real_process_exit_never_resends_or_restores_permit(tmp_path, kind, after):
    path = (tmp_path / "process.sqlite3").resolve()
    script = """
import json, os, socket, sys
from dataclasses import asdict
from test_http_coordination import Setup
from alphaforge.paper.storage import StateStore
def forbidden(*a,**k): raise RuntimeError("network forbidden")
socket.create_connection=forbidden
s=Setup(__import__("pathlib").Path(sys.argv[1]))
b,p=s.ready()
s.transport.script(submissions=(s.reply(b),))
print(json.dumps(asdict(s.registration)),flush=True)
original=StateStore.append
def append(self,kind,payload,state):
    if kind==sys.argv[2]:
        if sys.argv[3]=="True": original(self,kind,payload,state)
        os._exit(29)
    return original(self,kind,payload,state)
StateStore.append=append
s.core.dispatch(b,p)
raise RuntimeError("crash boundary not reached")
"""
    env = dict(os.environ, PYTHONPATH="src:tests", PYTHONDONTWRITEBYTECODE="1")
    process = subprocess.run(
        [sys.executable, "-c", script, str(path), kind, str(after)],
        capture_output=True,
        text=True,
        env=env,
        timeout=15,
    )
    assert process.returncode == 29, process.stderr
    binding = ExecutionBinding(**json.loads(process.stdout))
    transport = FakePaperHTTP()
    for _ in range(2):
        core = HTTPPaperCoordinator.open(
            path, binding=binding, clock=lambda: fixture.T, transport=transport
        )
        assert core.inspect().kill_switch and core.inspect().recovery_required
        held(core.inspect())
        assert not core.inspect().permit_issued_in_process
        assert not transport.requests and not transport.http_requests
        core.close()


@pytest.mark.parametrize("status", ["accepted", "filled"])
def test_acknowledgement_before_handoff_is_not_confirmed(tmp_path, status):
    s = Setup(tmp_path / "http.sqlite3")
    binding, permit = s.ready()
    earlier = (s.at - timedelta(seconds=1)).isoformat()
    s.transport.script(
        submissions=(
            s.reply(
                binding,
                status=status,
                filled_qty="2" if status == "filled" else "0",
                filled_avg_price="99" if status == "filled" else None,
                created_at=earlier,
                submitted_at=earlier,
            ),
        )
    )
    report = s.core.dispatch(binding, permit)
    assert report.evidence_quarantined and report.kill_switch
    assert report.transmission is Transmission.POTENTIALLY_SENT
    held(report)
    s.reopen().close()


def test_distinct_increasing_fills_retain_exact_average_without_inventing_amounts(tmp_path):
    s = Setup(tmp_path / "http.sqlite3")
    binding, permit = s.ready()
    s.transport.script(
        submissions=(
            s.reply(
                binding,
                status="partially_filled",
                filled_qty="1",
                filled_avg_price="99.123456789123456789",
            ),
        ),
        lookups=(
            s.reply(
                binding, status="filled", filled_qty="2", filled_avg_price="99.623456789123456789"
            ),
        ),
    )
    s.core.dispatch(binding, permit)
    report = s.core.refresh(binding)
    entry = next(iter(s.core._core._adapter._entries.values()))
    assert entry.quarantine is None  # Financial uncertainty, not a protocol fault.
    assert report.kill_switch and report.recovery_required
    held(report)
    assert s.core.http_evidence[-1].result.evidence.order.filled_average_price == D(
        "99.623456789123456789"
    )
    assert all(e.filled_notional is None and e.fees is None for e in entry.evidence)
    s.reopen().close()


def test_failure_diagnostics_and_sqlite_never_store_response_secret_payload(tmp_path):
    s = Setup(tmp_path / "http.sqlite3")
    binding, permit = s.ready()
    secret = "OFFLINE-D5-DUMMY-SECRET"
    escaped = "".join(f"\\u{ord(c):04x}" if i % 2 else c for i, c in enumerate(secret))
    assert json.loads('"' + escaped + '"') == secret  # Independent oracle.
    body = ('{"nested":{"x":"' + escaped + '","x":"safe"}}').encode()
    s.transport.script(submissions=(HTTPReply(200, body),))
    report = s.core.dispatch(binding, permit)
    assert report.evidence_quarantined
    assert s.core.http_evidence[0].response_sha256 is not None
    s.reopen().close()
    # Decode the SQLite payloads independently; do not use production redaction.
    with sqlite3.connect(s.path) as db:
        texts = [r[0] for r in db.execute("SELECT payload FROM journal")]
    output = s.path.read_bytes() + report.to_json().encode()
    for item in texts:
        output += json.dumps(json.loads(item), ensure_ascii=False).encode()
    assert secret.encode() not in output
    assert escaped.encode() not in output
    assert body not in output


@pytest.mark.parametrize("status", [301, 401, 403, 422, 429, 500, 503])
def test_http_errors_never_authorize_or_release(tmp_path, status):
    s = Setup(tmp_path / "http.sqlite3")
    binding, permit = s.ready()
    s.transport.script(submissions=(HTTPReply(status, b"private-provider-diagnostic"),))
    report = s.core.dispatch(binding, permit)
    assert report.transmission is Transmission.POTENTIALLY_SENT
    assert report.kill_switch and report.recovery_required
    held(report)
    s.reopen()
    assert len(s.transport.http_requests) == 1
    assert b"private-provider-diagnostic" not in s.path.read_bytes()
    s.core.close()


def test_operator_approval_is_bound_and_cannot_be_reissued_while_active(tmp_path):
    s = Setup(tmp_path / "http.sqlite3")
    binding = s.prepare()
    wrong = replace(s.approval(binding), binding_fingerprint="f" * 64)
    assert s.core.authorize(binding, wrong).permit is None
    approval = s.core.authorize(binding, s.approval(binding))
    assert approval.permit is not None
    assert s.core.authorize(binding, s.approval(binding, "another")).permit is None
    assert not s.transport.http_requests
    s.reopen()
    assert s.core.dispatch(binding, approval.permit).outcome is O.BLOCKED
    s.core.close()


def test_missing_handoff_does_not_hide_contradictory_query_evidence(tmp_path, monkeypatch):
    s = Setup(tmp_path / "http.sqlite3")
    binding, permit = s.ready()
    fixture.interrupt(monkeypatch, "PREPARED", True)
    with pytest.raises(fixture.Crash):
        s.core.dispatch(binding, permit)
    transport = FakePaperHTTP(
        lookups=(
            s.reply(binding, status="partially_filled", filled_qty="1", filled_avg_price="99"),
            s.reply(binding),
        )
    )
    s.reopen(transport)
    s.core.refresh(binding)
    report = s.core.refresh(binding)
    entry = next(iter(s.core._core._adapter._entries.values()))
    assert entry.quarantine is FakeCode.MALFORMED
    assert report.kill_switch and report.transmission is Transmission.POTENTIALLY_SENT
    assert len(s.core.http_evidence) == 2
    held(report)
    s.reopen().close()


def test_accepted_response_lost_before_broker_commit_recovers_by_explicit_query(
    tmp_path, monkeypatch
):
    s = Setup(tmp_path / "http.sqlite3")
    binding, permit = s.ready()
    s.transport.script(submissions=(s.reply(binding),), lookups=(s.reply(binding),))
    fixture.interrupt(monkeypatch, "BROKER", False)
    with pytest.raises(fixture.Crash):
        s.core.dispatch(binding, permit)
    assert len(s.transport.http_requests) == 1
    s.reopen()  # Retained concrete fake receipt is genuine simulation evidence.
    report = s.core.refresh(binding)
    assert report.transmission is Transmission.BROKER_CONFIRMED
    assert report.kill_switch  # Query never rearms, even with valid zero-fill evidence.
    held(report)
    assert [r.method for r in s.transport.http_requests] == ["POST", "GET"]
    s.reopen()
    assert s.core.dispatch(binding, permit).outcome is O.BLOCKED
    s.core.close()
