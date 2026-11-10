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
from alphaforge.paper.fake_models import FakeClockDomain, FakeCode, Transmission
from alphaforge.paper.fake_transport import FakeExecutionTransport, FakePause
from alphaforge.paper.http_coordination import FakePaperHTTP, HTTPPaperCoordinator
from alphaforge.paper.http_coordination_models import (
    HTTPAttempt,
    HTTPAttemptV2,
    HTTPExchange,
    HTTPFailureStage,
)
from alphaforge.paper.order_http import PaperOrderHTTPTransport, SyntheticOrderHTTP
from alphaforge.paper.order_http_models import HTTPCode, HTTPFault, HTTPReply, Operation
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


def script(coordinator, *, submissions=(), lookups=()):
    """Authored replies allocated to an explicit canonical caller before consumption."""
    slots = []
    for operation, replies in ((Operation.SUBMIT, submissions), (Operation.LOOKUP, lookups)):
        for reply in replies:
            slot = coordinator.reserve_response(operation)
            coordinator._core._adapter._transport.script_for(slot, reply)
            slots.append(slot)
    return tuple(slots)


class Setup(fixture.Setup):
    def __init__(self, path, transport=None):
        with patch.object(fixture, "PaperCoordinator", HTTPPaperCoordinator):
            super().__init__(path, transport or FakePaperHTTP())

    def script(self, *, submissions=(), lookups=()):
        return script(self.core, submissions=submissions, lookups=lookups)

    def reopen(self, transport=None, *, lookups=()):
        self.core.close()
        self.transport = transport or self.transport
        self.core = HTTPPaperCoordinator.open(
            self.path,
            binding=self.registration,
            clock=lambda: self.at,
            transport=self.transport,
        )
        self.script(lookups=lookups)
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


@pytest.mark.parametrize("operation", ["dispatch", "refresh"])
def test_handling_timeout_after_response_is_replayable(tmp_path, operation):
    transport = (
        FakePaperHTTP(during_emission=FakePause(timeout=0.01)) if operation == "dispatch" else None
    )
    s = Setup(tmp_path / "handling.sqlite3", transport)
    binding, permit = s.ready()
    if operation == "dispatch":
        s.script(submissions=(s.reply(binding),))
        report = s.core.dispatch(binding, permit)
    else:
        s.script(submissions=(s.reply(binding),))
        s.core.dispatch(binding, permit)
        s.reopen(
            FakePaperHTTP(during_emission=FakePause(timeout=0.01)), lookups=(s.reply(binding),)
        )
        report = s.core.refresh(binding)
    assert report.transmission is Transmission.POTENTIALLY_SENT
    assert report.kill_switch and report.recovery_required
    held(report)
    attempt = s.core.http_attempts[-1]
    assert type(attempt) is HTTPAttemptV2 and attempt.failure is HTTPFailureStage.HANDLING
    assert attempt.exchange.result.evidence is not None  # Received facts are not erased.
    assert loads(dumps(attempt)) == attempt
    for _ in range(3):
        s.reopen()
        report = s.core.inspect()
        assert report.kill_switch and report.recovery_required
        held(report)
        assert s.core.dispatch(binding, permit).outcome is O.BLOCKED
    assert len(s.transport.http_requests) == 1
    s.core.close()


def test_first_recovery_get_before_handoff_never_confirms(tmp_path):
    s = Setup(tmp_path / "chronology.sqlite3")
    binding, permit = s.ready()
    earlier = (s.at - timedelta(seconds=1)).isoformat()
    s.script(
        submissions=(HTTPFault(HTTPCode.TIMEOUT, True),),
        lookups=(s.reply(binding, created_at=earlier, submitted_at=earlier),),
    )
    s.core.dispatch(binding, permit)
    report = s.core.refresh(binding)
    assert report.transmission is Transmission.POTENTIALLY_SENT
    assert report.kill_switch and report.recovery_required
    assert s.core.set_kill_switch(False).outcome is O.BLOCKED
    held(report)
    for _ in range(3):
        s.reopen()
        assert s.core.inspect().recovery_required
        held(s.core.inspect())
    assert [r.method for r in s.transport.http_requests] == ["POST", "GET"]
    s.core.close()


@pytest.mark.parametrize("operation", ["dispatch", "refresh"])
@pytest.mark.parametrize("boundary,after", [("BROKER", False), ("BROKER", True), ("DONE", False)])
def test_processing_failure_interruption_retains_safe_reservations(
    tmp_path, monkeypatch, operation, boundary, after
):
    s = Setup(tmp_path / "interrupted.sqlite3")
    binding, permit = s.ready()
    if operation == "refresh":
        s.script(submissions=(s.reply(binding),))
        s.core.dispatch(binding, permit)
        s.reopen(
            FakePaperHTTP(during_emission=FakePause(timeout=0.01)), lookups=(s.reply(binding),)
        )
    else:
        s.transport._during = FakePause(timeout=0.01)
        s.script(submissions=(s.reply(binding),))
    with monkeypatch.context() as m:
        fixture.interrupt(m, boundary, after)
        with pytest.raises(fixture.Crash):
            s.core.dispatch(binding, permit) if operation == "dispatch" else s.core.refresh(binding)
    for _ in range(3):
        s.reopen()
        report = s.core.inspect()
        assert report.kill_switch and report.recovery_required
        assert report.transmission is Transmission.POTENTIALLY_SENT
        assert not report.permit_issued_in_process
        held(report)
    assert len(s.transport.http_requests) == 1
    s.core.close()


@pytest.mark.parametrize("operation", ["dispatch", "refresh"])
@pytest.mark.parametrize("site", ["client", "processing", "invalid_result"])
def test_exception_before_result_is_explicit_and_can_recover(
    tmp_path, monkeypatch, operation, site
):
    from alphaforge.paper.order_http import PaperOrderHTTPClient

    s = Setup(tmp_path / "processing.sqlite3")
    binding, permit = s.ready()
    s.script(submissions=(s.reply(binding),), lookups=(s.reply(binding),))
    if operation == "refresh":
        s.core.dispatch(binding, permit)

    def fail(*args, **kwargs):
        raise ValueError("UNSAFE-DIAGNOSTIC-MUST-NOT-BE-STORED")

    with monkeypatch.context() as m:
        method = "submit" if operation == "dispatch" else "lookup"
        if site == "client":
            m.setattr(PaperOrderHTTPClient, "__init__", fail)
        else:
            m.setattr(
                PaperOrderHTTPClient,
                method,
                (lambda *args: object()) if site == "invalid_result" else fail,
            )
        report = (
            s.core.dispatch(binding, permit) if operation == "dispatch" else s.core.refresh(binding)
        )
    assert report.kill_switch and report.recovery_required
    assert s.core.http_attempts[-1].failure is HTTPFailureStage.RESPONSE
    for _ in range(3):
        s.reopen()
        held(s.core.inspect())
    # New trustworthy evidence resolves ordinary processing uncertainty, no retry.
    s.script(lookups=(s.reply(binding),))  # New attachment generation, new response allocation.
    recovered = s.core.refresh(binding)
    assert recovered.transmission is Transmission.BROKER_CONFIRMED
    assert recovered.kill_switch and not recovered.permit_issued_in_process
    held(recovered)
    s.core.close()
    assert b"UNSAFE-DIAGNOSTIC" not in s.path.read_bytes()


@pytest.mark.parametrize("point", ["acquisition", "broker_clock", "broker_commit"])
@pytest.mark.parametrize("operation", ["dispatch", "refresh"])
def test_clock_or_evidence_persistence_failure_never_commits_unreplayable_done(
    tmp_path, monkeypatch, point, operation
):
    from alphaforge.paper.http_coordination import _HTTPCore

    s = Setup(tmp_path / "storage.sqlite3")
    binding, permit = s.ready()
    s.script(submissions=(s.reply(binding),), lookups=(s.reply(binding),))
    if operation == "refresh":
        s.core.dispatch(binding, permit)
    read_clock, append = _HTTPCore._read_clock, StateStore.append

    def clock(core):
        if s.transport.http_requests:
            # Query's new request is distinguishable from the prior accepted POST.
            started = len(s.transport.http_requests) >= (2 if operation == "refresh" else 1)
            captured = s.transport._last_exchange is not None and (
                operation == "dispatch"
                or s.transport._last_exchange.exchange.operation.value == "lookup_client_order_id"
            )
            if started and (point == "acquisition" or (point == "broker_clock" and captured)):
                raise StorageError()
        return read_clock(core)

    def store(db, kind, payload, state):
        if kind == "BROKER":
            raise StorageError()
        return append(db, kind, payload, state)

    with monkeypatch.context() as m:
        if point == "broker_commit":
            m.setattr(StateStore, "append", store)
        else:
            m.setattr(_HTTPCore, "_read_clock", clock)
        report = (
            s.core.dispatch(binding, permit) if operation == "dispatch" else s.core.refresh(binding)
        )
    assert report.outcome is O.ERROR and report.kill_switch
    for _ in range(3):
        s.reopen()
        report = s.core.inspect()
        assert report.kill_switch and report.recovery_required
        assert report.transmission is Transmission.POTENTIALLY_SENT
        held(report)
    assert len(s.transport.http_requests) == (2 if operation == "refresh" else 1)
    s.core.close()


@pytest.mark.parametrize("offset", [0, 1])
def test_first_get_equal_or_later_uses_broker_event_time(tmp_path, offset):
    s = Setup(tmp_path / "valid-time.sqlite3")
    binding, permit = s.ready()
    handoff = s.at
    s.script(submissions=(HTTPFault(HTTPCode.TIMEOUT, True),))
    s.core.dispatch(binding, permit)
    event = handoff + timedelta(seconds=offset)
    s.at += timedelta(seconds=2)
    s.script(
        lookups=(
            s.reply(
                binding,
                created_at=handoff.isoformat(),
                submitted_at=event.isoformat(),
                updated_at=event.isoformat(),
            ),
        )
    )
    result = s.core.refresh(binding)
    assert result.transmission is Transmission.BROKER_CONFIRMED
    assert result.kill_switch
    entry = next(iter(s.core._core._adapter._entries.values()))
    assert entry.handoff_at == handoff
    assert entry.observation.occurred_at == event  # Not GET receipt at +2s.
    s.reopen().close()


def test_unverified_clock_is_retained_until_new_coherent_observation(tmp_path):
    s = Setup(
        tmp_path / "clock-domain.sqlite3", FakePaperHTTP(clock_domain=FakeClockDomain.UNVERIFIED)
    )
    binding, permit = s.ready()
    s.script(submissions=(s.reply(binding),))
    result = s.core.dispatch(binding, permit)
    assert result.transmission is Transmission.POTENTIALLY_SENT and result.recovery_required
    assert s.core.http_attempts[-1].clock_domain is FakeClockDomain.UNVERIFIED
    assert s.core.set_kill_switch(False).outcome is O.BLOCKED
    s.reopen(FakePaperHTTP(), lookups=(s.reply(binding),))
    result = s.core.refresh(binding)
    assert result.transmission is Transmission.BROKER_CONFIRMED and result.kill_switch
    assert s.core.http_attempts[0].clock_domain is FakeClockDomain.UNVERIFIED
    assert s.core.http_attempts[-1].clock_domain is FakeClockDomain.SHARED
    held(result)
    s.reopen().close()


@pytest.mark.parametrize(
    "ns,confirmed", [("999999999", False), ("000000000", True), ("000000001", True)]
)
def test_first_get_chronology_preserves_nanosecond_boundaries(tmp_path, ns, confirmed):
    s = Setup(tmp_path / "nano.sqlite3")
    binding, permit = s.ready()
    s.script(submissions=(HTTPFault(HTTPCode.TIMEOUT, True),))
    s.core.dispatch(binding, permit)
    stamp = "2026-11-12T15:59:59.999999999Z" if not confirmed else "2026-11-12T16:00:00." + ns + "Z"
    s.at += timedelta(seconds=1)
    s.script(lookups=(s.reply(binding, created_at=stamp, submitted_at=stamp),))
    result = s.core.refresh(binding)
    assert (result.transmission is Transmission.BROKER_CONFIRMED) == confirmed
    assert result.kill_switch
    held(result)
    s.reopen().close()


def test_original_exchange_codec_and_journal_prefix_remain_compatible(tmp_path, monkeypatch):
    # Emulate the original writer's unwrapped records and receipt-time projection.
    original = FakePaperHTTP._exchange

    def legacy(transport, operation):
        result = original(transport, operation)
        transport._last_exchange = transport._last_exchange.exchange
        return result

    s = Setup(tmp_path / "legacy.sqlite3")
    binding, permit = s.ready()
    s.script(submissions=(s.reply(binding),))
    with monkeypatch.context() as m:
        m.setattr(FakePaperHTTP, "_exchange", legacy)
        s.core.dispatch(binding, permit)
    record = s.core.http_attempts[0]
    assert type(record) is HTTPExchange and loads(dumps(record)) == record
    s.core.close()
    with sqlite3.connect(s.path) as db:
        before = db.execute(
            "SELECT sequence,kind,payload,digest FROM journal ORDER BY sequence"
        ).fetchall()
    for _ in range(3):
        s.reopen()
        assert s.core.http_attempts[0] == record
        held(s.core.inspect())
    s.script(lookups=(s.reply(binding),))
    assert s.core.refresh(binding).transmission is Transmission.BROKER_CONFIRMED
    assert type(s.core.http_attempts[-1]) is HTTPAttemptV2
    s.core.close()
    with sqlite3.connect(s.path) as db:
        after = db.execute(
            "SELECT sequence,kind,payload,digest FROM journal ORDER BY sequence"
        ).fetchall()
    assert before == after[: len(before)]


def test_legacy_receipt_time_does_not_regress_unchanged_broker_event(tmp_path, monkeypatch):
    s = Setup(tmp_path / "legacy-event.sqlite3")
    binding, permit = s.ready()
    event_at = s.at
    reply = s.reply(binding)
    original = FakePaperHTTP._exchange

    def legacy(transport, operation):
        result = original(transport, operation)
        transport._last_exchange = transport._last_exchange.exchange
        return result

    with monkeypatch.context() as m:
        m.setattr(FakePaperHTTP, "_exchange", legacy)
        s.script(submissions=(reply,), lookups=(reply,))
        s.core.dispatch(binding, permit)
        s.at = event_at + timedelta(seconds=2)
        assert s.core.refresh(binding).transmission is Transmission.BROKER_CONFIRMED
    legacy_records = s.core.http_attempts
    assert all(type(r) is HTTPExchange for r in legacy_records)
    entry = next(iter(s.core._core._adapter._entries.values()))
    assert entry.evidence[-1].occurred_at == event_at + timedelta(seconds=2)
    s.reopen()
    s.at = event_at + timedelta(seconds=3)
    s.script(lookups=(reply,))
    report = s.core.refresh(binding)
    assert report.transmission is Transmission.BROKER_CONFIRMED
    assert not s.core._core._adapter._protocol_fault
    assert s.core.http_attempts[:2] == legacy_records
    assert report.kill_switch and not report.permit_issued_in_process
    held(report)
    for _ in range(3):
        s.reopen()
        assert not s.core._core._adapter._protocol_fault
        held(s.core.inspect())
    assert [r.method for r in s.transport.http_requests] == ["POST", "GET", "GET"]
    s.core.close()


def _legacy_receipt_journal(s, monkeypatch, *, updated_at=None, **changes):
    """Original unwrapped encoding with a broker event before GET receipt."""
    binding, permit = s.ready()
    event_at = s.at
    initial = s.reply(binding, **changes)
    reply = s.reply(binding, updated_at=updated_at or event_at.isoformat(), **changes)
    original = FakePaperHTTP._exchange

    def legacy(transport, operation):
        result = original(transport, operation)
        transport._last_exchange = transport._last_exchange.exchange
        return result

    with monkeypatch.context() as m:
        m.setattr(FakePaperHTTP, "_exchange", legacy)
        s.script(submissions=(initial,), lookups=(reply,))
        s.core.dispatch(binding, permit)
        s.at = event_at + timedelta(seconds=2)
        s.core.refresh(binding)
    assert not s.core._core._adapter._protocol_fault
    return binding, permit, event_at


@pytest.mark.parametrize("offset", [0, 1, 2, 3])
def test_mixed_journal_unchanged_and_later_events_preserve_original_prefix(
    tmp_path, monkeypatch, offset
):
    s = Setup(tmp_path / "mixed.sqlite3")
    binding, permit, event_at = _legacy_receipt_journal(s, monkeypatch)
    original_records = s.core.http_attempts
    original_binding = s.core.binding
    s.core.close()
    query = "SELECT sequence,kind,payload,digest FROM journal ORDER BY sequence"
    with sqlite3.connect(s.path) as db:
        prefix = db.execute(query).fetchall()
    s.reopen()
    s.at = event_at + timedelta(seconds=3)
    reply = s.reply(
        binding,
        created_at=event_at.isoformat(),
        submitted_at=event_at.isoformat(),
        updated_at=(event_at + timedelta(seconds=offset)).isoformat(),
    )
    # Exact duplicates at the same receipt time create duplicate retained HTTP
    # records; a subsequent receipt must still resolve their shared event ID.
    s.script(lookups=(reply,) * 3)
    for receipt in (3, 3, 4):
        s.at = event_at + timedelta(seconds=receipt)
        result = s.core.refresh(binding)
        assert result.transmission is Transmission.BROKER_CONFIRMED
        assert not s.core._core._adapter._protocol_fault
        assert result.kill_switch and not result.permit_issued_in_process
        held(result)
    assert s.core.http_attempts[:2] == original_records
    assert s.core.binding == original_binding
    for _ in range(3):
        s.reopen()
        assert not s.core._core._adapter._protocol_fault
        assert s.core.binding == original_binding
        assert s.core.dispatch(binding, permit).outcome is O.BLOCKED
        held(s.core.inspect())
    s.core.close()
    with sqlite3.connect(s.path) as db:
        assert db.execute(query).fetchall()[: len(prefix)] == prefix
        assert db.execute(
            "SELECT client_key,reserved_cash,reserved_fees FROM orders"
        ).fetchall() == [("key", "200", "1")]
    assert [r.method for r in s.transport.http_requests] == ["POST", "GET", "GET", "GET", "GET"]


@pytest.mark.parametrize(
    "case",
    [
        "event_regression",
        "quantity_regression",
        "terminal_regression",
        "average_conflict",
        "broker_identity",
        "client_identity",
        "payload",
        "submission_changed",
        "missing_updated",
        "missing_submitted",
    ],
)
def test_mixed_timestamp_domains_do_not_hide_real_contradictions(tmp_path, monkeypatch, case):
    s = Setup(tmp_path / "contradiction.sqlite3")
    t = fixture.T
    old = {}
    if case in ("quantity_regression", "average_conflict"):
        old = dict(status="partially_filled", filled_qty="1", filled_avg_price="99.125678901")
    elif case == "terminal_regression":
        old = dict(status="canceled")
    binding, permit, _ = _legacy_receipt_journal(
        s, monkeypatch, updated_at=(t + timedelta(seconds=1)).isoformat(), **old
    )
    s.reopen()
    s.at = t + timedelta(seconds=3)
    changes = {
        "event_regression": {"updated_at": t.isoformat()},
        "quantity_regression": {},
        "terminal_regression": {},
        "average_conflict": dict(
            status="partially_filled", filled_qty="1", filled_avg_price="99.125678900"
        ),
        "broker_identity": {"id": "44444444-4444-4444-8444-444444444444"},
        "client_identity": {"client_order_id": "different-client"},
        "payload": {"limit_price": "101"},
        "submission_changed": {"submitted_at": (t + timedelta(seconds=1)).isoformat()},
        "missing_updated": {"updated_at": None},
        "missing_submitted": {"submitted_at": None},
    }[case]
    fields = dict(created_at=t.isoformat(), submitted_at=t.isoformat()) | changes
    s.script(lookups=(s.reply(binding, **fields),))
    report = s.core.refresh(binding)
    assert report.transmission is Transmission.POTENTIALLY_SENT
    assert s.core._core._adapter._protocol_fault
    assert report.kill_switch and report.recovery_required
    assert s.core.set_kill_switch(False).outcome is O.BLOCKED
    held(report)
    for _ in range(3):
        s.reopen()
        assert s.core._core._adapter._protocol_fault
        held(s.core.inspect())
    assert [r.method for r in s.transport.http_requests] == ["POST", "GET", "GET"]
    s.core.close()


@pytest.mark.parametrize("next_ns,confirmed", [(0, False), (1, True), (2, True)])
def test_legacy_event_order_uses_retained_nanoseconds(tmp_path, monkeypatch, next_ns, confirmed):
    s = Setup(tmp_path / "mixed-nanos.sqlite3")
    stamp = "2026-11-12T16:00:00.000000001Z"
    binding, _, t = _legacy_receipt_journal(s, monkeypatch, updated_at=stamp)
    s.reopen()
    s.at = t + timedelta(seconds=3)
    s.script(
        lookups=(
            s.reply(
                binding,
                created_at=t.isoformat(),
                submitted_at=t.isoformat(),
                updated_at=f"2026-11-12T16:00:00.{next_ns:09d}Z",
            ),
        )
    )
    result = s.core.refresh(binding)
    assert (result.transmission is Transmission.BROKER_CONFIRMED) == confirmed
    assert s.core._core._adapter._protocol_fault is not confirmed
    held(result)
    s.reopen().close()


def test_unknown_clock_after_legacy_remains_uncertain_without_false_protocol_fault(
    tmp_path, monkeypatch
):
    s = Setup(tmp_path / "legacy-unverified.sqlite3")
    binding, _, t = _legacy_receipt_journal(s, monkeypatch)
    reply = s.reply(
        binding, created_at=t.isoformat(), submitted_at=t.isoformat(), updated_at=t.isoformat()
    )
    s.reopen(FakePaperHTTP(clock_domain=FakeClockDomain.UNVERIFIED), lookups=(reply,))
    s.at = t + timedelta(seconds=3)
    result = s.core.refresh(binding)
    assert result.transmission is Transmission.POTENTIALLY_SENT
    assert not s.core._core._adapter._protocol_fault
    assert result.kill_switch and result.recovery_required
    assert s.core.http_attempts[-1].clock_domain is FakeClockDomain.UNVERIFIED
    held(result)
    s.reopen(FakePaperHTTP(), lookups=(reply,))
    result = s.core.refresh(binding)
    assert result.transmission is Transmission.BROKER_CONFIRMED and result.kill_switch
    assert not s.core._core._adapter._protocol_fault
    assert s.core.http_attempts[2].clock_domain is FakeClockDomain.UNVERIFIED
    held(result)
    s.reopen().close()


@pytest.mark.parametrize("status", ["partially_filled", "canceled", "filled"])
def test_valid_mixed_partial_and_terminal_progressions_keep_full_reservations(
    tmp_path, monkeypatch, status
):
    s = Setup(tmp_path / "progression.sqlite3")
    binding, _, t = _legacy_receipt_journal(
        s, monkeypatch, status="partially_filled", filled_qty="1", filled_avg_price="99.123456789"
    )
    s.reopen()
    s.at = t + timedelta(seconds=3)
    s.script(
        lookups=(
            s.reply(
                binding,
                created_at=t.isoformat(),
                submitted_at=t.isoformat(),
                updated_at=(t + timedelta(seconds=1)).isoformat(),
                status=status,
                filled_qty="2" if status == "filled" else "1",
                filled_avg_price="99.223456789" if status == "filled" else "99.123456789",
            ),
        )
    )
    result = s.core.refresh(binding)
    assert result.transmission is Transmission.POTENTIALLY_SENT
    assert not s.core._core._adapter._protocol_fault
    assert result.kill_switch and result.recovery_required
    held(result)
    s.reopen().close()


@pytest.mark.parametrize("after", [False, True])
def test_interrupted_mixed_observation_replays_without_time_domain_conversion(
    tmp_path, monkeypatch, after
):
    s = Setup(tmp_path / "mixed-interruption.sqlite3")
    binding, _, t = _legacy_receipt_journal(s, monkeypatch)
    original = s.core.http_attempts
    s.reopen()
    s.at = t + timedelta(seconds=3)
    s.script(
        lookups=(
            s.reply(
                binding,
                created_at=t.isoformat(),
                submitted_at=t.isoformat(),
                updated_at=t.isoformat(),
            ),
        )
    )
    with monkeypatch.context() as m:
        fixture.interrupt(m, "BROKER", after)
        with pytest.raises(fixture.Crash):
            s.core.refresh(binding)
    for _ in range(3):
        s.reopen()
        assert not s.core._core._adapter._protocol_fault
        assert s.core.http_attempts[:2] == original
        assert s.core.inspect().kill_switch
        held(s.core.inspect())
    assert len(s.transport.http_requests) == 3
    s.core.close()


@pytest.mark.parametrize("old_fault", [False, True])
def test_v1_validation_results_are_preserved_instead_of_silently_migrated(
    tmp_path, monkeypatch, old_fault
):
    s = Setup(tmp_path / "v1.sqlite3")
    if old_fault:
        binding, _, t = _legacy_receipt_journal(s, monkeypatch)
    else:
        binding, permit = s.ready()
        t = s.at
    original = FakePaperHTTP._exchange

    def v1(transport, operation):
        result = original(transport, operation)
        attempt = transport._last_exchange
        transport._last_exchange = HTTPAttempt(
            attempt.exchange, attempt.clock_domain, attempt.failure
        )
        return result

    reply = s.reply(
        binding, created_at=t.isoformat(), submitted_at=t.isoformat(), updated_at=t.isoformat()
    )
    with monkeypatch.context() as m:
        m.setattr(FakePaperHTTP, "_exchange", v1)
        if not old_fault:
            s.script(submissions=(reply,))
            s.core.dispatch(binding, permit)
        s.at = t + timedelta(seconds=3)
        s.script(lookups=(reply,))
        s.core.refresh(binding)
    assert s.core._core._adapter._protocol_fault is old_fault
    records = s.core.http_attempts
    assert type(records[-1]) is HTTPAttempt
    query = "SELECT sequence,kind,payload,digest FROM journal ORDER BY sequence"
    s.core.close()
    with sqlite3.connect(s.path) as db:
        prefix = db.execute(query).fetchall()
    for _ in range(3):
        s.reopen()
        assert s.core.http_attempts == records
        assert s.core._core._adapter._protocol_fault is old_fault
        assert s.core.inspect().kill_switch
        held(s.core.inspect())
    # Appending V2 cannot erase a pre-existing recorded protocol fault. Valid
    # V1 evidence, however, can receive an unchanged V2 observation safely.
    s.script(lookups=(reply,))
    report = s.core.refresh(binding)
    assert (report.transmission is Transmission.BROKER_CONFIRMED) is not old_fault
    assert s.core._core._adapter._protocol_fault is old_fault
    assert type(s.core.http_attempts[-1]) is HTTPAttemptV2
    s.core.close()
    with sqlite3.connect(s.path) as db:
        assert db.execute(query).fetchall()[: len(prefix)] == prefix


@pytest.mark.parametrize("operation", ["dispatch", "refresh"])
@pytest.mark.parametrize("interrupted", [False, True])
def test_v1_failed_handling_records_keep_their_recovery_contract(
    tmp_path, monkeypatch, operation, interrupted
):
    s = Setup(tmp_path / "v1-failure.sqlite3")
    binding, permit = s.ready()
    if operation == "refresh":
        s.script(submissions=(s.reply(binding),))
        s.core.dispatch(binding, permit)
    s.transport._during = FakePause(timeout=0.01)
    s.script(submissions=(s.reply(binding),), lookups=(s.reply(binding),))
    original = FakePaperHTTP._exchange

    def v1(transport, op):
        result = original(transport, op)
        a = transport._last_exchange
        transport._last_exchange = HTTPAttempt(a.exchange, a.clock_domain, a.failure)
        return result

    with monkeypatch.context() as m:
        m.setattr(FakePaperHTTP, "_exchange", v1)
        if interrupted:
            fixture.interrupt(m, "BROKER", True)
            with pytest.raises(fixture.Crash):
                s.core.dispatch(binding, permit) if operation == "dispatch" else s.core.refresh(
                    binding
                )
        else:
            report = (
                s.core.dispatch(binding, permit)
                if operation == "dispatch"
                else s.core.refresh(binding)
            )
            assert report.transmission is Transmission.POTENTIALLY_SENT
    for _ in range(3):
        s.reopen()
        assert type(s.core.http_attempts[-1]) is HTTPAttempt
        assert s.core.http_attempts[-1].failure is HTTPFailureStage.HANDLING
        assert s.core.inspect().kill_switch and s.core.inspect().recovery_required
        held(s.core.inspect())
    assert len(s.transport.requests) == 1
    s.core.close()


def test_unknown_timestamp_contract_version_is_not_accepted(tmp_path):
    s = Setup(tmp_path / "unknown-version.sqlite3")
    binding, permit = s.ready()
    s.script(submissions=(s.reply(binding),))
    s.core.dispatch(binding, permit)
    attempt = s.core.http_attempts[-1]
    assert type(attempt) is HTTPAttemptV2
    value = json.loads(dumps(attempt))
    value["record"] = "HTTPAttemptV3"
    with pytest.raises(KeyError):
        loads(json.dumps(value, sort_keys=True, separators=(",", ":")))
    s.core.close()


@pytest.mark.parametrize("boundary", ["BROKER", "DONE"])
def test_process_exit_with_mixed_receipt_and_event_records(tmp_path, boundary):
    path = (tmp_path / "mixed-process.sqlite3").resolve()
    script = """
import json, os, socket, sys, sqlite3
from pathlib import Path
from dataclasses import asdict
from datetime import timedelta
from pytest import MonkeyPatch
from test_http_coordination import Setup, _legacy_receipt_journal
from alphaforge.paper.storage import StateStore
def forbidden(*a,**k): raise AssertionError("network forbidden")
socket.create_connection=forbidden
socket.socket.connect=forbidden
s=Setup(Path(sys.argv[1]))
with MonkeyPatch.context() as m:
    b,p,t=_legacy_receipt_journal(s,m)
with sqlite3.connect(s.path) as db:
    query="SELECT sequence,kind,payload,digest FROM journal ORDER BY sequence"
    prefix=db.execute(query).fetchall()
print(json.dumps({'registration':asdict(s.registration),'prefix':prefix}),flush=True)
s.reopen()
s.at=t+timedelta(seconds=3)
s.script(lookups=(s.reply(b,created_at=t.isoformat(),submitted_at=t.isoformat(),updated_at=t.isoformat()),))
append=StateStore.append
def interrupted(self,kind,payload,state):
    if kind==sys.argv[2]:
        if kind=="BROKER": append(self,kind,payload,state)
        os._exit(47)
    return append(self,kind,payload,state)
StateStore.append=interrupted
s.core.refresh(b)
raise RuntimeError("interruption not reached")
"""
    child = subprocess.run(
        [sys.executable, "-c", script, str(path), boundary],
        capture_output=True,
        text=True,
        timeout=15,
        env=dict(os.environ, PYTHONPATH="src:tests", PYTHONDONTWRITEBYTECODE="1"),
    )
    assert child.returncode == 47, child.stderr
    meta = json.loads(child.stdout)
    registration = ExecutionBinding(**meta["registration"])
    backend = FakePaperHTTP()
    for _ in range(3):
        core = HTTPPaperCoordinator.open(
            path,
            binding=registration,
            clock=lambda: fixture.T + timedelta(seconds=3),
            transport=backend,
        )
        report = core.inspect()
        assert report.transmission is Transmission.BROKER_CONFIRMED
        assert not core._core._adapter._protocol_fault
        assert report.kill_switch and not report.permit_issued_in_process
        held(report)
        core.close()
    with sqlite3.connect(path) as db:
        rows = db.execute(
            "SELECT sequence,kind,payload,digest FROM journal ORDER BY sequence"
        ).fetchall()
    assert [list(r) for r in rows[: len(meta["prefix"])]] == meta["prefix"]
    assert not backend.http_requests and not backend.requests


@pytest.mark.parametrize("operation", ["dispatch", "refresh"])
def test_process_exit_after_failed_handling_broker_commit(tmp_path, operation):
    path = (tmp_path / "process-failure.sqlite3").resolve()
    script = """
import json, os, socket, sys
from dataclasses import asdict
from pathlib import Path
from test_http_coordination import Setup
from alphaforge.paper.fake_transport import FakePause
from alphaforge.paper.http_coordination import FakePaperHTTP
from alphaforge.paper.storage import StateStore
def forbidden(*a,**k): raise RuntimeError("network forbidden")
socket.create_connection=forbidden
socket.socket.connect=forbidden
s=Setup(Path(sys.argv[1]))
b,p=s.ready()
if sys.argv[2]=="refresh":
    s.script(submissions=(s.reply(b),))
    s.core.dispatch(b,p)
    s.reopen(FakePaperHTTP(during_emission=FakePause(timeout=.01)), lookups=(s.reply(b),))
else:
    s.transport._during=FakePause(timeout=.01)
    s.script(submissions=(s.reply(b),))
print(json.dumps(asdict(s.registration)),flush=True)
original=StateStore.append
def append(self,kind,payload,state):
    original(self,kind,payload,state)
    if kind=="BROKER":
        assert state["http_history"][-1].failure.value=="post_response_handling_failed"
        os._exit(39)
StateStore.append=append
s.core.dispatch(b,p) if sys.argv[2]=="dispatch" else s.core.refresh(b)
raise RuntimeError("interruption not reached")
"""
    child = subprocess.run(
        [sys.executable, "-c", script, str(path), operation],
        capture_output=True,
        text=True,
        env=dict(os.environ, PYTHONPATH="src:tests", PYTHONDONTWRITEBYTECODE="1"),
        timeout=15,
    )
    assert child.returncode == 39, child.stderr
    registration = ExecutionBinding(**json.loads(child.stdout))
    backend = FakePaperHTTP()
    for _ in range(3):
        core = HTTPPaperCoordinator.open(
            path, binding=registration, clock=lambda: fixture.T, transport=backend
        )
        report = core.inspect()
        assert report.transmission is Transmission.POTENTIALLY_SENT
        assert report.kill_switch and report.recovery_required
        assert core.http_attempts[-1].failure is HTTPFailureStage.HANDLING
        assert not report.permit_issued_in_process
        held(report)
        with sqlite3.connect(path) as db:
            rows = db.execute(
                "SELECT client_key,reserved_cash,reserved_fees FROM orders"
            ).fetchall()
        assert rows == [("key", "200", "1")]
        assert not backend.requests and not backend.http_requests
        core.close()


@pytest.mark.parametrize("tamper", ["unknown_stage", "extra_field", "wrong_type", "truncated"])
def test_failure_envelope_codec_rejects_ambiguous_records(tmp_path, tamper):
    s = Setup(tmp_path / "envelope.sqlite3", FakePaperHTTP(during_emission=FakePause(timeout=0.01)))
    binding, permit = s.ready()
    s.script(submissions=(s.reply(binding),))
    s.core.dispatch(binding, permit)
    packed = dumps(s.core.http_attempts[-1])
    raw = json.loads(packed)
    if tamper == "unknown_stage":
        raw["fields"]["failure"]["value"] = "invented_failure_version"
    elif tamper == "extra_field":
        raw["fields"]["version"] = 999
    elif tamper == "wrong_type":
        raw["fields"]["failure"] = True
    else:
        packed = packed[:-1]
    if tamper != "truncated":
        packed = json.dumps(raw, sort_keys=True, separators=(",", ":"))
    with pytest.raises((ValueError, TypeError, KeyError)):
        loads(packed)
    s.core.close()


@pytest.mark.parametrize(
    "status,quantity,price",
    [("filled", "2", "99"), ("partially_filled", "1", "99"), ("canceled", "0", None)],
)
def test_failed_handling_preserves_fill_facts_against_later_regression(
    tmp_path, status, quantity, price
):
    s = Setup(tmp_path / "facts.sqlite3", FakePaperHTTP(during_emission=FakePause(timeout=0.01)))
    binding, permit = s.ready()
    s.script(
        submissions=(s.reply(binding, status=status, filled_qty=quantity, filled_avg_price=price),)
    )
    s.core.dispatch(binding, permit)
    s.reopen(FakePaperHTTP(), lookups=(s.reply(binding),))
    report = s.core.refresh(binding)
    assert report.evidence_quarantined and report.recovery_required and report.kill_switch
    assert report.transmission is Transmission.POTENTIALLY_SENT
    assert s.core.http_evidence[0].result.evidence.order.filled_quantity == D(quantity)
    assert s.core.http_evidence[1].result.evidence.order.filled_quantity == 0
    held(report)
    s.reopen().close()


def test_valid_followup_after_handling_timeout_does_not_retry_or_rearm(tmp_path):
    s = Setup(
        tmp_path / "recover-handling.sqlite3",
        FakePaperHTTP(during_emission=FakePause(timeout=0.01)),
    )
    binding, permit = s.ready()
    s.script(submissions=(s.reply(binding),))
    s.core.dispatch(binding, permit)
    s.reopen(FakePaperHTTP(), lookups=(s.reply(binding),))
    result = s.core.refresh(binding)
    assert result.transmission is Transmission.BROKER_CONFIRMED and result.kill_switch
    assert not result.permit_issued_in_process
    assert len(s.core.http_attempts) == 2
    assert s.core.http_attempts[0].failure is HTTPFailureStage.HANDLING
    assert [r.method for r in s.transport.http_requests] == ["GET"]
    held(result)
    s.reopen().close()


@pytest.mark.parametrize("kind", ["malformed", "replacement", "unknown", "conflicting_identity"])
def test_handling_failure_cannot_hide_invalid_or_unsupported_response(tmp_path, kind):
    s = Setup(
        tmp_path / "invalid-handling.sqlite3",
        FakePaperHTTP(during_emission=FakePause(timeout=0.01)),
    )
    binding, permit = s.ready()
    reply = {
        "malformed": HTTPReply(200, b"not-json"),
        "replacement": s.reply(binding, status="pending_replace"),
        "unknown": s.reply(binding, status="unknown_state"),
        "conflicting_identity": s.reply(binding, client_order_id="another-order"),
    }[kind]
    s.script(submissions=(reply,))
    report = s.core.dispatch(binding, permit)
    assert report.evidence_quarantined and report.kill_switch and report.recovery_required
    assert report.transmission is Transmission.POTENTIALLY_SENT
    held(report)
    s.reopen(FakePaperHTTP(), lookups=(s.reply(binding),))
    assert s.core.refresh(binding).evidence_quarantined
    assert s.core.set_kill_switch(False).outcome is O.BLOCKED
    held(s.core.inspect())
    s.reopen().close()


def test_complete_workflow_is_durable_but_never_authorizes_network(tmp_path):
    s = Setup(tmp_path / "http.sqlite3")
    binding, permit = s.ready()
    s.script(submissions=(s.reply(binding),))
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
    s.script(submissions=(HTTPFault(code, possibly_sent),), lookups=(HTTPReply(404, b""),))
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
    s.script(submissions=(HTTPFault(HTTPCode.TIMEOUT, True),), lookups=(s.reply(binding),))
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
    s.script(submissions=(s.reply(binding, status=status, filled_qty=qty, filled_avg_price="99"),))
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
    s.script(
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
    s.script(submissions=(s.reply(binding),))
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
    s.script(submissions=(HTTPReply(200, body),))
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
    s.script(submissions=(s.reply(binding),))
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
    s.script(submissions=(s.reply(binding),))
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
    s.reopen(FakePaperHTTP(), lookups=(s.reply(binding),))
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
    s.script(submissions=(s.reply(binding),), lookups=(s.reply(binding, **changes),))
    s.core.dispatch(binding, permit)
    report = s.core.refresh(binding)
    assert report.kill_switch and report.recovery_required
    assert report.transmission is not Transmission.BROKER_CONFIRMED
    held(report)
    s.reopen().close()


def test_zero_average_variants_and_duplicate_consistent_queries_are_valid(tmp_path):
    s = Setup(tmp_path / "http.sqlite3")
    binding, permit = s.ready()
    s.script(submissions=(s.reply(binding),), lookups=(s.reply(binding, filled_avg_price="0"),) * 2)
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
    s.script(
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
s.script(submissions=(s.reply(b),))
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
    s.script(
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
    s.script(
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
    s.script(submissions=(HTTPReply(200, body),))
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
    s.script(submissions=(HTTPReply(status, b"private-provider-diagnostic"),))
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
    transport = FakePaperHTTP()
    s.reopen(
        transport,
        lookups=(
            s.reply(binding, status="partially_filled", filled_qty="1", filled_avg_price="99"),
            s.reply(binding),
        ),
    )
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
    s.script(submissions=(s.reply(binding),), lookups=(s.reply(binding),))
    fixture.interrupt(monkeypatch, "BROKER", False)
    with pytest.raises(fixture.Crash):
        s.core.dispatch(binding, permit)
    assert len(s.transport.http_requests) == 1
    s.reopen()  # Retained concrete fake receipt is genuine simulation evidence.
    s.script(lookups=(s.reply(binding),))  # Closed-generation replies are not reusable.
    report = s.core.refresh(binding)
    assert report.transmission is Transmission.BROKER_CONFIRMED
    assert report.kill_switch  # Query never rearms, even with valid zero-fill evidence.
    held(report)
    assert [r.method for r in s.transport.http_requests] == ["POST", "GET"]
    s.reopen()
    assert s.core.dispatch(binding, permit).outcome is O.BLOCKED
    s.core.close()
