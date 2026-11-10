"""Response allocation freezes caller data, without copying owner capabilities."""

import hashlib
from concurrent.futures import ThreadPoolExecutor
from threading import Event

import pytest
import test_http_coordination as http
from test_http_response_slots import assert_chain, queue, slot_view
from test_transport_attachment_lifecycle import shared_pair

from alphaforge.paper import http_coordination as coordination
from alphaforge.paper.codec import loads
from alphaforge.paper.fake_models import FakeError, Transmission
from alphaforge.paper.http_response_slots import ResponseState
from alphaforge.paper.order_http_models import (
    HTTPCode,
    HTTPDisposition,
    HTTPFault,
    HTTPOutcome,
    HTTPReply,
    Operation,
    OrderHTTPError,
)


@pytest.fixture(autouse=True)
def offline(monkeypatch):
    http.offline.__wrapped__(monkeypatch)


@pytest.mark.parametrize("operation", [Operation.SUBMIT, Operation.LOOKUP])
def test_body_replacement_after_allocation_cannot_change_consumed_broker_evidence(
    tmp_path, monkeypatch, operation
):
    x, y = shared_pair(tmp_path, monkeypatch)
    try:
        xb, xp = x.ready()
        yb, _ = y.ready()
        other_reply = y.reply(yb)
        other_slot = queue(y, Operation.SUBMIT, other_reply)
        before_y = y.path.read_bytes()
        if operation is Operation.LOOKUP:
            queue(x, Operation.SUBMIT, x.reply(xb))
            x.core.dispatch(xb, xp)
        original = x.reply(xb, diagnostic_owner="allocated-original")
        expected = HTTPReply(original.status, original.body)
        changed = x.reply(
            xb,
            id="77777777-7777-4777-8777-777777777777",
            diagnostic_owner="caller-replaced-after-allocation",
        )
        slot = queue(x, operation, original)
        object.__setattr__(original, "body", changed.body)
        if operation is Operation.SUBMIT:
            x.core.dispatch(xb, xp)
        else:
            x.core.refresh(xb)
        attempt = x.core.http_attempts[-1]
        snapshot = loads(x.core._core._store._expected[1])
        brokers = [
            loads(payload)
            for _, kind, payload, _ in x.core._core._store._expected[2]
            if kind == "BROKER"
        ]
        broker_id = attempt.exchange.result.evidence.order.order_id
        print(
            operation.value,
            "consumed broker",
            broker_id,
            "raw",
            attempt.exchange.response_sha256,
            "checkpoint broker",
            snapshot["http_history"][-1].exchange.result.evidence.order.order_id,
        )
        # Check the real persisted facts, not just the aggregate outcome label.
        assert snapshot["http_history"][-1] == attempt
        assert brokers[-1]["state"]["http_history"][-1] == attempt
        assert original.body is changed.body  # The system never rewrites caller inputs.
        assert y.path.read_bytes() == before_y
        assert slot_view(x.transport, other_slot).state is ResponseState.QUEUED
        assert slot_view(x.transport, other_slot).has_reply
        http.held(y.core.inspect())
        http.held(x.core.inspect())
        assert attempt.exchange.response_sha256 == hashlib.sha256(expected.body).hexdigest()
        assert broker_id == "33333333-3333-4333-8333-333333333333"
        assert_chain(x, slot, operation, expected)
    finally:
        x.core.close()
        y.core.close()


@pytest.mark.parametrize("status", [200, True, 99, 500])
def test_status_is_snapshotted_without_coercion_or_caller_rewrite(tmp_path, status):
    s = http.Setup(tmp_path / "status.sqlite3")
    try:
        b, p = s.ready()
        original = HTTPReply(status, s.reply(b).body)
        expected = HTTPReply(status, original.body)
        slot = queue(s, Operation.SUBMIT, original)
        allocated = s.transport._slots[slot].reply
        assert allocated is not original
        assert type(allocated.status) is type(status) and allocated.status == status
        assert allocated.body is original.body  # Exact bytes are immutable, safe to reuse.
        object.__setattr__(original, "status", 403 if status == 200 else 200)
        result = s.core.dispatch(b, p)
        attempt = s.core.http_attempts[-1]
        assert original.status == (403 if status == 200 else 200)
        assert attempt.exchange.response_sha256 == hashlib.sha256(expected.body).hexdigest()
        if type(status) is int and status == 200:
            assert_chain(s, slot, Operation.SUBMIT, expected)
            assert attempt.exchange.result.status == 200
        else:
            assert attempt.exchange.result.evidence is None
            assert attempt.exchange.result.status == (500 if status == 500 else None)
            assert result.transmission is Transmission.POTENTIALLY_SENT
            http.held(result)
    finally:
        s.core.close()


@pytest.mark.parametrize("code", [HTTPCode.TIMEOUT, HTTPCode.CONNECTION, HTTPCode.TLS])
@pytest.mark.parametrize("sent", [True, False])
def test_fault_fields_are_snapshotted_and_preserve_original_disposition(tmp_path, code, sent):
    s = http.Setup(tmp_path / "fault.sqlite3")
    try:
        b, p = s.ready()
        original = HTTPFault(code, sent)
        slot = queue(s, Operation.SUBMIT, original)
        allocated = s.transport._slots[slot].reply
        binding = slot_view(s.transport, slot).binding
        assert allocated is not original and type(allocated) is HTTPFault
        assert allocated.code is code and allocated.potentially_sent is sent
        object.__setattr__(original, "code", "caller-modified-invalid-code")
        object.__setattr__(original, "potentially_sent", not sent)
        report = s.core.dispatch(b, p)
        attempt = s.core.http_attempts[-1]
        result = attempt.exchange.result
        assert result.code is code
        assert result.outcome is (
            HTTPOutcome.TIMEOUT if code is HTTPCode.TIMEOUT else HTTPOutcome.CONNECTION_LOST
        )
        assert result.disposition is (
            HTTPDisposition.POTENTIALLY_SENT if sent else HTTPDisposition.NOT_SENT
        )
        assert attempt.exchange.response_sha256 is None and result.evidence is None
        assert slot_view(s.transport, slot).binding is binding
        assert binding.adapter is s.core._core._adapter
        assert binding.attachment is s.core._core._adapter._http_attachment
        assert original.code == "caller-modified-invalid-code"
        assert original.potentially_sent is not sent
        assert report.transmission is Transmission.POTENTIALLY_SENT and report.kill_switch
        checkpoint = loads(s.core._core._store._expected[1])
        assert checkpoint["http_history"][-1] == attempt
        http.held(report)
        for _ in range(3):
            s.reopen()
            assert s.core.inspect().kill_switch
            http.held(s.core.inspect())
        assert len(s.transport.http_requests) == 1
    finally:
        s.core.close()


@pytest.mark.parametrize(
    "body",
    [b"broken", b'{"id":1,"id":2}', b"\xff", "not bytes", None, b"x" * (2 * 1024 * 1024 + 1)],
)
def test_malformed_payload_is_snapshotted_exactly_and_left_to_existing_parser(tmp_path, body):
    s = http.Setup(tmp_path / "malformed.sqlite3")
    try:
        b, p = s.ready()
        original = HTTPReply(200, body)
        slot = queue(s, Operation.SUBMIT, original)
        allocated = s.transport._slots[slot].reply
        assert allocated is not original and allocated.body is body
        fixed = s.reply(b)
        object.__setattr__(original, "body", fixed.body)
        report = s.core.dispatch(b, p)
        attempt = s.core.http_attempts[-1]
        result = attempt.exchange.result
        assert result.evidence is None and result.code is HTTPCode.MALFORMED
        assert result.outcome is HTTPOutcome.MALFORMED
        assert attempt.exchange.response_sha256 == (
            hashlib.sha256(body).hexdigest() if type(body) is bytes else None
        )
        assert original.body is fixed.body
        assert loads(s.core._core._store._expected[1])["http_history"][-1] == attempt
        assert slot_view(s.transport, slot).state is ResponseState.DELIVERED
        assert report.kill_switch and report.transmission is Transmission.POTENTIALLY_SENT
        http.held(report)
    finally:
        s.core.close()


def test_same_caller_reply_allocates_independent_values_to_distinct_owned_slots(
    tmp_path, monkeypatch
):
    x, y = shared_pair(tmp_path, monkeypatch)
    try:
        xb, xp = x.ready()
        yb, yp = y.ready()
        assert xb.order.client_order_id == yb.order.client_order_id
        original = x.reply(xb, diagnostic_owner="first-allocation")
        expected_x = HTTPReply(original.status, original.body)
        xs = queue(x, Operation.SUBMIT, original)
        next_body = y.reply(yb, diagnostic_owner="second-allocation").body
        object.__setattr__(original, "body", next_body)
        expected_y = HTTPReply(original.status, original.body)
        ys = queue(y, Operation.SUBMIT, original)
        object.__setattr__(original, "body", b"caller-changed-after-both")
        xr, yr = x.transport._slots[xs].reply, x.transport._slots[ys].reply
        assert xr is not yr and xr is not original and yr is not original
        assert xr.body == expected_x.body and yr.body == expected_y.body
        y.core.dispatch(yb, yp)
        x.core.dispatch(xb, xp)
        assert_chain(x, xs, Operation.SUBMIT, expected_x)
        assert_chain(y, ys, Operation.SUBMIT, expected_y)
        assert original.body == b"caller-changed-after-both"
        assert not any(v.has_reply for v in x.transport.response_slots)
    finally:
        x.core.close()
        y.core.close()


class NoCallerHooks:
    def __deepcopy__(self, *args):
        pytest.fail("caller deepcopy hook executed")

    def __reduce__(self):
        pytest.fail("caller serialization hook executed")

    def __bytes__(self):
        pytest.fail("caller bytes conversion executed")

    def __str__(self):
        pytest.fail("caller string conversion executed")

    def __iter__(self):
        pytest.fail("caller iteration executed")


@pytest.mark.parametrize("field", ["status", "body"])
@pytest.mark.parametrize("kind", ["bytearray", "memoryview", "list", "dict", "nested", "hooks"])
def test_unsupported_mutable_or_arbitrary_fields_reject_without_partial_publication(
    tmp_path, field, kind
):
    s = http.Setup(tmp_path / "unsupported.sqlite3")
    try:
        b, p = s.ready()
        values = {
            "bytearray": bytearray(b"mutable"),
            "memoryview": memoryview(bytearray(b"mutable")),
            "list": [b"mutable"],
            "dict": {"body": b"mutable"},
            "nested": ({"body": bytearray(b"mutable")},),
            "hooks": NoCallerHooks(),
        }
        reply = HTTPReply(200, s.reply(b).body)
        object.__setattr__(reply, field, values[kind])
        slot = s.core.reserve_response(Operation.SUBMIT)
        before = s.path.read_bytes()
        with pytest.raises(FakeError):
            s.transport.script_for(slot, reply)
        assert s.path.read_bytes() == before and not s.transport.http_requests
        assert slot_view(s.transport, slot).state is ResponseState.RESERVED
        assert not slot_view(s.transport, slot).has_reply
        assert getattr(reply, field) is values[kind]
        # Failed construction left no QUEUED half-state and did not poison the slot.
        valid = s.reply(b)
        s.transport.script_for(slot, valid)
        s.core.dispatch(b, p)
        assert_chain(s, slot, Operation.SUBMIT, valid)
    finally:
        s.core.close()


@pytest.mark.parametrize("kind", ["wrong_model", "missing_body", "invalid_fault", "invalid_sent"])
def test_invalid_models_fail_before_publication(tmp_path, kind):
    s = http.Setup(tmp_path / "invalid.sqlite3")
    try:
        b, _ = s.ready()
        slot = s.core.reserve_response(Operation.SUBMIT)
        if kind == "wrong_model":
            value = NoCallerHooks()
        elif kind == "missing_body":
            value = s.reply(b)
            object.__delattr__(value, "body")
        else:
            value = HTTPFault(HTTPCode.TIMEOUT, True)
            object.__setattr__(
                value,
                "code" if kind == "invalid_fault" else "potentially_sent",
                HTTPCode.SERVER if kind == "invalid_fault" else "yes",
            )
        with pytest.raises((FakeError, OrderHTTPError)):
            s.transport.script_for(slot, value)
        assert slot_view(s.transport, slot).state is ResponseState.RESERVED
        assert not slot_view(s.transport, slot).has_reply
        assert not s.transport.http_requests
    finally:
        s.core.close()


@pytest.mark.parametrize("race", ["close", "claim", "other_producer", "construction_error"])
def test_snapshot_construction_races_recheck_slot_and_never_half_publish(
    tmp_path, monkeypatch, race
):
    x, y = shared_pair(tmp_path, monkeypatch)
    xb, xp = x.ready()
    yb, _ = y.ready()
    other = queue(y, Operation.SUBMIT, y.reply(yb))
    before_y = y.path.read_bytes()
    source = x.reply(xb, diagnostic_owner="losing-producer")
    winner = x.reply(xb, diagnostic_owner="winner")
    slot = x.core.reserve_response(Operation.SUBMIT)
    entered, resume = Event(), Event()
    original = coordination._response_snapshot

    def paused(reply):
        snapshot = original(reply)
        if reply is source:
            entered.set()
            assert resume.wait(5)
            if race == "construction_error":
                raise RuntimeError("synthetic snapshot failure")
        return snapshot

    try:
        with monkeypatch.context() as m:
            m.setattr(coordination, "_response_snapshot", paused)
            with ThreadPoolExecutor(1) as pool:
                pending = pool.submit(x.transport.script_for, slot, source)
                assert entered.wait(5)
                try:
                    # Snapshot construction is not holding M; all competing
                    # transitions below must complete before the producer resumes.
                    if race == "close":
                        x.core.close()
                        assert slot_view(x.transport, slot).state is ResponseState.RETIRED
                    elif race == "claim":
                        report = x.core.dispatch(xb, xp)
                        assert report.transmission is Transmission.POTENTIALLY_SENT
                        assert slot_view(x.transport, slot).state is ResponseState.NO_REPLY
                        assert x.core.http_attempts[-1].exchange.response_sha256 is None
                        http.held(report)
                    elif race == "other_producer":
                        x.transport.script_for(slot, winner)
                        assert slot_view(x.transport, slot).state is ResponseState.QUEUED
                    else:
                        assert slot_view(x.transport, slot).state is ResponseState.RESERVED
                    assert y.path.read_bytes() == before_y
                    assert slot_view(x.transport, other).state is ResponseState.QUEUED
                finally:
                    resume.set()
                with pytest.raises(RuntimeError if race == "construction_error" else FakeError):
                    pending.result(5)
        assert y.path.read_bytes() == before_y
        http.held(y.core.inspect())
        if race in ("construction_error", "other_producer"):
            if race == "construction_error":
                assert slot_view(x.transport, slot).state is ResponseState.RESERVED
                assert not slot_view(x.transport, slot).has_reply
                x.transport.script_for(slot, winner)
            allocated = x.transport._slots[slot].reply
            assert allocated is not source and allocated.body == winner.body
            x.core.dispatch(xb, xp)
            assert_chain(x, slot, Operation.SUBMIT, winner)
        elif race == "claim":
            assert slot_view(x.transport, slot).state is ResponseState.NO_REPLY
            assert not slot_view(x.transport, slot).has_reply
            assert len(x.transport.http_requests) == 1
        else:
            assert slot_view(x.transport, slot).state is ResponseState.RETIRED
            assert not slot_view(x.transport, slot).has_reply
            assert not x.transport.http_requests
    finally:
        resume.set()
        x.core.close()
        y.core.close()


@pytest.mark.parametrize("kind", ["reply", "fault"])
def test_snapshot_construction_and_validation_are_outside_metadata_and_control_locks(
    tmp_path, monkeypatch, kind
):
    from test_pinned_execution import Setup

    s = Setup(tmp_path / "locks.sqlite3")
    try:
        b, _ = s.ready()
        slot = s.core.reserve_response(Operation.SUBMIT)
        locks = (s.transport._session_guard, s.core._core._dispatch_control._lock)
        value = s.reply(b) if kind == "reply" else HTTPFault(HTTPCode.TIMEOUT, True)
        original = coordination._response_snapshot
        validator = HTTPFault.__post_init__
        checked = []

        def probe():
            for lock in locks:
                assert lock.acquire(blocking=False), "M/G held during snapshot construction"
                lock.release()

        def outside(reply):
            with ThreadPoolExecutor(1) as pool:
                pool.submit(probe).result(5)
            checked.append("construction")
            return original(reply)

        def validation(self):
            with ThreadPoolExecutor(1) as pool:
                pool.submit(probe).result(5)
            checked.append("validation")
            return validator(self)

        with monkeypatch.context() as m:
            m.setattr(coordination, "_response_snapshot", outside)
            m.setattr(HTTPFault, "__post_init__", validation)
            s.transport.script_for(slot, value)
        assert checked == (["construction"] if kind == "reply" else ["construction", "validation"])
        assert slot_view(s.transport, slot).state is ResponseState.QUEUED
        assert s.transport._slots[slot].reply is not value
        assert not s.transport.http_requests
    finally:
        s.core.close()
