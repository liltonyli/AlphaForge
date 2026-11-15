"""Fictional refresh evidence with deterministic writer/close scheduling."""

from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from threading import Event

import pytest
import test_coordination as fixture
import test_http_coordination as http
from test_transport_attachment_lifecycle import shared_pair

from alphaforge.paper.coordination_models import CoordinationOutcome as O
from alphaforge.paper.fake_models import DispatchOutcome, Lifecycle, Transmission
from alphaforge.paper.http_coordination import FakePaperHTTP
from alphaforge.paper.order_http_models import HTTPCode, HTTPFault, HTTPReply, Operation
from alphaforge.paper.storage import StateStore, StorageError


@pytest.fixture(autouse=True)
def offline(monkeypatch: pytest.MonkeyPatch) -> None:
    http.offline.__wrapped__(monkeypatch)


@pytest.mark.parametrize("kind", ["fake", "http"])
def test_refresh_snapshot_precedes_contending_close(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, kind: str
) -> None:
    """A: probe W at the old action/report gap; no sleep or fairness assumption."""
    s = (http.Setup if kind == "http" else fixture.Setup)(tmp_path / "snapshot.sqlite3")
    binding, permit = s.ready()
    if kind == "http":
        s.script(submissions=(s.reply(binding),), lookups=(s.reply(binding),))
    assert s.core.dispatch(binding, permit).outcome is O.COMPLETED
    at_snapshot, resume, close_checked = Event(), Event(), Event()
    inspect = s.core.inspect
    trace: list[str] = []

    def snapshot(*args, **kwargs):
        # _operation has returned from the durable action, but not yet inspected.
        at_snapshot.set()
        assert resume.wait(5)
        report = inspect(*args, **kwargs)
        trace.append("snapshot")
        return report

    def close() -> None:
        acquired = s.core._core._lock.acquire(blocking=False)
        if acquired:
            try:
                s.core.close()
                trace.append("close")
            finally:
                s.core._core._lock.release()
                close_checked.set()
        else:
            close_checked.set()
            s.core.close()
            trace.append("close")

    try:
        with monkeypatch.context() as m:
            m.setattr(s.core, "inspect", snapshot)
            with ThreadPoolExecutor(2) as pool:
                querying = pool.submit(s.core.refresh, binding)
                try:
                    assert at_snapshot.wait(5)
                    closing = pool.submit(close)
                    assert close_checked.wait(5)
                finally:
                    resume.set()
                report = querying.result(5)
                closing.result(5)
        assert report.outcome is O.COMPLETED, report.to_json()
        assert trace == ["snapshot", "close"]
        assert report.result.outcome is DispatchOutcome.ACCEPTED
        assert report.result.lifecycle is Lifecycle.OPEN
        assert report.transmission is Transmission.BROKER_CONFIRMED
        assert not report.recovery_required and not report.permit_issued_in_process
        assert report.binding_fingerprint == binding.fingerprint
        http.held(report)
        # Returned reports are historical snapshots, not current execution authority.
        assert inspect().recovery_required and inspect().kill_switch
        assert not report.trading_authorized
        if kind == "http":
            saved = s.core.http_evidence
            assert len(saved) == 2 and not s.transport._attachments
            s.reopen()
            assert s.core.http_evidence == saved
        else:
            s.reopen()
        reopened = s.core.inspect()
        assert reopened.result == report.result
        assert reopened.kill_switch and reopened.recovery_required
        http.held(reopened)
        before = s.transport.requests
        assert s.core.dispatch(binding, permit).outcome is not O.COMPLETED
        assert s.transport.requests == before
    finally:
        resume.set()
        s.core.close()


@pytest.mark.parametrize("evidence", ["accepted", "unknown", "missing", "unpersisted"])
def test_pending_close_preserves_query_evidence_and_other_attachment(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, evidence: str
) -> None:
    """B/C/E: own close waits for W; unrelated close does not wait for query T."""
    x, y = shared_pair(tmp_path, monkeypatch)
    binding, permit = x.ready()
    initial = (
        HTTPFault(HTTPCode.TIMEOUT, True)
        if evidence in ("unknown", "missing")
        else x.reply(binding)
    )
    x.script(submissions=(initial,))
    first = x.core.dispatch(binding, permit)
    assert first.outcome is (O.INDETERMINATE if evidence in ("unknown", "missing") else O.COMPLETED)
    reply = {
        "accepted": x.reply(binding),
        "unknown": HTTPFault(HTTPCode.TIMEOUT, True),
        "missing": HTTPReply(404, b""),
        "unpersisted": x.reply(binding),
    }[evidence]
    x.script(lookups=(reply,))
    entered, resume, closing_started = Event(), Event(), Event()
    query, begin_close, append = FakePaperHTTP._query, FakePaperHTTP._begin_close, StateStore.append
    token = x.core._core._adapter._http_attachment

    def pause(self, client):
        entered.set()
        assert resume.wait(5)
        return query(self, client)

    def closing(self, closing_token, adapter):
        begin_close(self, closing_token, adapter)
        if closing_token is token:
            closing_started.set()

    def persist(self, marker, payload, state):
        if evidence == "unpersisted" and self is x.core._core._store and marker == "DONE":
            raise StorageError()
        return append(self, marker, payload, state)

    try:
        with monkeypatch.context() as m:
            m.setattr(FakePaperHTTP, "_query", pause)
            m.setattr(FakePaperHTTP, "_begin_close", closing)
            m.setattr(StateStore, "append", persist)
            with ThreadPoolExecutor(3) as pool:
                querying = pool.submit(x.core.refresh, binding)
                try:
                    assert entered.wait(5)
                    closing_x = pool.submit(x.core.close)
                    assert closing_started.wait(5)
                    pool.submit(y.core.close).result(5)
                    assert len(x.transport._attachments) == 1
                    assert not closing_x.done()
                finally:
                    resume.set()
                report = querying.result(5)
                closing_x.result(5)
        assert not x.transport._attachments
        assert not report.permit_issued_in_process
        http.held(report)
        if evidence == "accepted":
            assert report.outcome is O.COMPLETED, report.to_json()
            assert report.transmission is Transmission.BROKER_CONFIRMED
            assert report.result.lifecycle is Lifecycle.OPEN
        elif evidence == "unpersisted":
            assert report.outcome is O.ERROR
            assert report.result is None and report.prepared is None
            assert report.transmission is Transmission.POTENTIALLY_SENT
            assert report.kill_switch and report.recovery_required
        else:
            assert report.outcome is O.INDETERMINATE
            assert report.result.outcome is DispatchOutcome.UNCERTAIN
            assert report.result.lifecycle is None
            assert report.evidence_quarantined and report.kill_switch and report.recovery_required
        assert len(x.core.http_evidence) == 2
        saved = x.core.http_evidence
        x.reopen()
        # A complete retained observation may be recovered after failed DONE,
        # but the failed live call above never certifies volatile success.
        assert x.core.http_evidence == saved
        reopened = x.core.inspect()
        assert reopened.kill_switch and reopened.recovery_required
        http.held(reopened)
        if evidence in ("unknown", "missing"):
            assert reopened.result.lifecycle is None
        else:
            assert reopened.transmission is Transmission.BROKER_CONFIRMED
        before = x.transport.http_requests
        assert x.core.dispatch(binding, permit).outcome is not O.COMPLETED
        assert x.transport.http_requests == before
        assert sum(r.operation is Operation.SUBMIT for r in before) == 1
    finally:
        resume.set()
        x.core.close()
        y.core.close()


def test_close_wins_writer_lock_before_refresh(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """D: actual writer close owns W before the query attempts its bound check."""
    s = http.Setup(tmp_path / "close-first.sqlite3")
    binding, permit = s.ready()
    s.script(submissions=(s.reply(binding),), lookups=(s.reply(binding),))
    s.core.dispatch(binding, permit)
    entered, resume, attempting = Event(), Event(), Event()
    close, refresh = StateStore.close, s.core.refresh
    before = s.transport.http_requests

    def pause(self):
        if self is s.core._core._store:
            entered.set()
            assert resume.wait(5)
        return close(self)

    def query():
        attempting.set()
        return refresh(binding)

    try:
        with monkeypatch.context() as m:
            m.setattr(StateStore, "close", pause)
            with ThreadPoolExecutor(2) as pool:
                closing = pool.submit(s.core.close)
                try:
                    assert entered.wait(5)
                    querying = pool.submit(query)
                    assert attempting.wait(5)
                    assert not querying.done()
                finally:
                    resume.set()
                closing.result(5)
                report = querying.result(5)
        assert report.outcome is not O.COMPLETED
        assert report.kill_switch and report.recovery_required
        assert not report.permit_issued_in_process and not report.trading_authorized
        assert s.transport.http_requests == before
        assert not s.transport._attachments
    finally:
        resume.set()
        s.core.close()


@pytest.mark.parametrize("control", ["kill", "revoke", "owner", "context"])
def test_stop_signal_preempts_refresh_waiting_for_writer(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, control: str
) -> None:
    """Stop signals must latch before W is available, including during refresh."""
    s = http.Setup(tmp_path / "stop.sqlite3")
    binding, permit = s.ready()
    s.script(submissions=(s.reply(binding),), lookups=(s.reply(binding),))
    s.core.dispatch(binding, permit)
    entered, resume = Event(), Event()
    query = FakePaperHTTP._query

    def pause(self, client):
        entered.set()
        assert resume.wait(5)
        return query(self, client)

    action = {
        "kill": lambda: s.core.set_kill_switch(True),
        "revoke": lambda: s.core.revoke(permit),
        "owner": s.core.fence_owner,
        "context": lambda: s.core.change_context(policy_version="v2", session=s.session),
    }[control]
    try:
        with monkeypatch.context() as m:
            m.setattr(FakePaperHTTP, "_query", pause)
            with ThreadPoolExecutor(2) as pool:
                querying = pool.submit(s.core.refresh, binding)
                try:
                    assert entered.wait(5)
                    stopping = pool.submit(action)
                    assert s.core._core._stop.wait(5)
                    assert not stopping.done()
                finally:
                    resume.set()
                report = querying.result(5)
                stopping.result(5)
        assert report.kill_switch
        assert report.transmission is Transmission.BROKER_CONFIRMED
        assert not report.permit_issued_in_process and not report.trading_authorized
        http.held(report)
        before = s.transport.http_requests
        duplicate = s.core.dispatch(binding, permit)
        # Idempotent replay may return the prior result; it cannot send again.
        assert not duplicate.permit_issued_in_process and not duplicate.trading_authorized
        assert s.transport.http_requests == before
        assert s.core.inspect().kill_switch
    finally:
        resume.set()
        s.core.close()


def test_refresh_report_cannot_take_the_next_querys_state(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A same-core query also cannot replace evidence before the first snapshot."""
    s = http.Setup(tmp_path / "two-queries.sqlite3")
    binding, permit = s.ready()
    s.script(
        submissions=(s.reply(binding),),
        lookups=(s.reply(binding), HTTPFault(HTTPCode.TIMEOUT, True)),
    )
    s.core.dispatch(binding, permit)
    at_snapshot, resume, checked = Event(), Event(), Event()
    inspect = s.core.inspect

    def snapshot(*args, **kwargs):
        if not at_snapshot.is_set():
            at_snapshot.set()
            assert resume.wait(5)
        return inspect(*args, **kwargs)

    def next_query():
        acquired = s.core._core._lock.acquire(blocking=False)
        if acquired:
            try:
                return s.core.refresh(binding)
            finally:
                s.core._core._lock.release()
                checked.set()
        checked.set()
        return s.core.refresh(binding)

    try:
        with monkeypatch.context() as m:
            m.setattr(s.core, "inspect", snapshot)
            with ThreadPoolExecutor(2) as pool:
                first = pool.submit(s.core.refresh, binding)
                try:
                    assert at_snapshot.wait(5)
                    second = pool.submit(next_query)
                    assert checked.wait(5)
                finally:
                    resume.set()
                first_report, second_report = first.result(5), second.result(5)
        assert first_report.outcome is O.COMPLETED
        assert first_report.result.outcome is DispatchOutcome.ACCEPTED
        assert first_report.transmission is Transmission.BROKER_CONFIRMED
        assert not first_report.recovery_required
        assert second_report.outcome is O.INDETERMINATE
        assert second_report.result.outcome is DispatchOutcome.UNCERTAIN
        assert second_report.recovery_required and second_report.kill_switch
        for report in (first_report, second_report):
            assert report.binding_fingerprint == binding.fingerprint
            assert not report.permit_issued_in_process
            http.held(report)
        assert len(s.core.http_evidence) == 3
        assert [r.operation for r in s.transport.http_requests] == [
            Operation.SUBMIT,
            Operation.LOOKUP,
            Operation.LOOKUP,
        ]
    finally:
        resume.set()
        s.core.close()
