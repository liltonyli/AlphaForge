"""Synthetic response allocation must never follow a global consuming order."""

import hashlib
import pickle
from concurrent.futures import ThreadPoolExecutor
from copy import copy, deepcopy
from dataclasses import replace
from threading import Event

import pytest
import test_coordination as fixture
import test_http_coordination as http
from test_owner_session import OwnerSetup, successful
from test_owner_session_safety import detached, opening
from test_transport_attachment_lifecycle import shared_pair

from alphaforge.paper.codec import loads
from alphaforge.paper.durable_execution import ExecutionBinding
from alphaforge.paper.fake_models import FakeError, Transmission
from alphaforge.paper.http_coordination import FakePaperHTTP, _HTTPAdapter
from alphaforge.paper.http_response_slots import ResponseSlot, ResponseState
from alphaforge.paper.order_http import SyntheticOrderHTTP
from alphaforge.paper.order_http_models import HTTPReply, Operation
from alphaforge.paper.storage import StateStore


@pytest.fixture(autouse=True)
def offline(monkeypatch):
    http.offline.__wrapped__(monkeypatch)


def queue(s, operation, reply):
    kw = "submissions" if operation is Operation.SUBMIT else "lookups"
    return s.script(**{kw: (reply,)})[0]


def same_prefix(cls, original, count):
    def new(cls, path, account):
        return replace(original(path, account), database_id="b" * 16 + f"{next(count):016x}")

    return classmethod(new)


def closed_pair(tmp_path, monkeypatch):
    original = ExecutionBinding.new
    with monkeypatch.context() as m:
        m.setattr(
            ExecutionBinding, "new", same_prefix(ExecutionBinding, original, iter(range(1, 3)))
        )
        x = http.Setup(tmp_path / "x.sqlite3")
        m.setattr(fixture, "ACCOUNT", "44444444-4444-4444-8444-444444444444")
        a = OwnerSetup(tmp_path / "a.sqlite3")
    return x, a, detached(a)


@pytest.mark.parametrize("operation", [Operation.SUBMIT, Operation.LOOKUP])
def test_closed_attachment_reply_never_reaches_new_session(tmp_path, monkeypatch, operation):
    x, a, expected = closed_pair(tmp_path, monkeypatch)
    xb, _ = x.ready()
    old_attachment = x.core._core._adapter._http_attachment
    old_reply = x.reply(xb, diagnostic_owner="X")
    old_slot = queue(x, operation, old_reply)
    shared = x.transport
    x.core.close()
    assert slot_view(shared, old_slot).state is ResponseState.RETIRED
    assert not slot_view(shared, old_slot).has_reply
    a.transport, a.session = shared, opening(a, expected, shared)
    try:
        _, permit = a.ready_owner()
        with monkeypatch.context() as m:
            successful(m, a)
            a.session.run_once(permit)
        ab = a.session._coordinator.binding
        assert ab.order.client_order_id == xb.order.client_order_id
        assert a.session._coordinator._core._adapter._http_attachment is not old_attachment
        if operation is Operation.LOOKUP:
            own_reply = a.reply(ab, diagnostic_owner="A")
            queue(a, operation, own_reply)
            a.session._coordinator.refresh(ab)
            expected_hash = hashlib.sha256(own_reply.body).hexdigest()
        else:
            expected_hash = hashlib.sha256(a.reply(ab).body).hexdigest()
        attempt = a.session._coordinator.http_attempts[-1]
        print(
            "allocation",
            x.registration,
            "consumer",
            a.registration,
            "response",
            attempt.exchange.response_sha256,
        )
        assert attempt.exchange.response_sha256 == expected_hash
        assert attempt.exchange.response_sha256 != hashlib.sha256(old_reply.body).hexdigest()
        actual = next(v.slot for v in shared.response_slots if v.record is attempt)
        assert_chain(
            a, actual, operation, own_reply if operation is Operation.LOOKUP else a.reply(ab)
        )
        assert all(r.order.account_id == a.registration.account_id for r in shared.http_requests)
        http.held(a.session.inspect())
    finally:
        a.session.close()


@pytest.mark.parametrize("different_account", [True, False])
def test_reverse_execution_order_does_not_select_other_post(
    tmp_path, monkeypatch, different_account
):
    x, y = shared_pair(tmp_path, monkeypatch, different_account)
    try:
        xb, xp = x.ready()
        yb, yp = y.ready()
        assert xb.order.client_order_id == yb.order.client_order_id
        xr, yr = x.reply(xb, diagnostic_owner="X"), y.reply(yb, diagnostic_owner="Y")
        xs = queue(x, Operation.SUBMIT, xr)
        ys = queue(y, Operation.SUBMIT, yr)
        y.core.dispatch(yb, yp)
        x.core.dispatch(xb, xp)
        for s, reply, slot in ((x, xr, xs), (y, yr, ys)):
            attempt = s.core.http_attempts[-1]
            print("consumer", s.registration, "raw", attempt.exchange.response_sha256)
            assert attempt.exchange.response_sha256 == hashlib.sha256(reply.body).hexdigest()
            assert attempt.exchange.order.account_id == s.registration.account_id
            http.held(s.core.inspect())
            assert_chain(s, slot, Operation.SUBMIT, reply)
        assert not any(v.has_reply for v in x.transport.response_slots)
    finally:
        x.core.close()
        y.core.close()


def test_missing_response_account_id_does_not_establish_allocation_owner(tmp_path, monkeypatch):
    x, y = shared_pair(tmp_path, monkeypatch)
    try:
        xb, xp = x.ready()
        yb, yp = y.ready()
        # Alpaca's order schema need not echo account_id. Identical request IDs
        # therefore cannot authenticate the attachment that allocated this body.
        xr = x.reply(xb, diagnostic_owner="X")
        assert b'"account_id"' not in xr.body
        xs = queue(x, Operation.SUBMIT, xr)
        y.core.dispatch(yb, yp)
        assert (
            y.core.http_attempts[-1].exchange.response_sha256 != hashlib.sha256(xr.body).hexdigest()
        )
        assert not y.core.http_evidence[-1].result.evidence
        assert slot_view(x.transport, xs).state is ResponseState.QUEUED
        no_reply = y.core.http_attempts[-1]
        assert loads(y.core._core._store._expected[1])["http_history"][-1] == no_reply
        assert no_reply.exchange.order.account_id == y.registration.account_id
        http.held(y.core.inspect())
        x.core.dispatch(xb, xp)
        assert (
            x.core.http_attempts[-1].exchange.response_sha256 == hashlib.sha256(xr.body).hexdigest()
        )
        assert_chain(x, xs, Operation.SUBMIT, xr)
    finally:
        x.core.close()
        y.core.close()


def test_enqueue_then_close_before_next_claim_does_not_transfer_response(tmp_path, monkeypatch):
    x, a, expected = closed_pair(tmp_path, monkeypatch)
    xb, _ = x.ready()
    queued, resume = Event(), Event()
    stale = x.reply(xb, diagnostic_owner="CLOSED-X")

    def enqueue():
        queue(x, Operation.SUBMIT, stale)
        queued.set()
        assert resume.wait(5)
        x.core.close()

    with ThreadPoolExecutor(1) as pool:
        retiring = pool.submit(enqueue)
        assert queued.wait(5)
        resume.set()
        retiring.result(5)
    a.transport, a.session = x.transport, opening(a, expected, x.transport)
    try:
        _, permit = a.ready_owner()
        with monkeypatch.context() as m:
            successful(m, a)
            a.session.run_once(permit)
        attempt = a.session._coordinator.http_attempts[-1]
        assert attempt.exchange.response_sha256 != hashlib.sha256(stale.body).hexdigest()
        actual = next(v.slot for v in x.transport.response_slots if v.record is attempt)
        b = a.session._coordinator.binding
        assert_chain(a, actual, Operation.SUBMIT, a.reply(b))
        http.held(a.session.inspect())
    finally:
        a.session.close()


def slot_view(transport, slot):
    return next(v for v in transport.response_slots if v.slot is slot)


def canonical_core(s):
    return s.session._coordinator if isinstance(s, OwnerSetup) else s.core


def assert_chain(s, slot, operation, reply):
    """Check actual requester -> allocation -> parsed facts -> persisted result."""
    coordinator = canonical_core(s)
    core = coordinator._core
    view = slot_view(s.transport, slot)
    b = view.binding
    assert b.transport is s.transport
    assert b.attachment is core._adapter._http_attachment
    assert b.adapter is core._adapter and b.host is core
    assert b.database == s.registration
    assert b.owner is core._adapter._owner and b.epoch == core._epoch
    assert b.request.operation is operation
    assert b.request.order.account_id == s.registration.account_id
    assert b.request.order.client_order_id == coordinator.binding.order.client_order_id
    assert (b.method, b.target, b.body) == (b.request.method, b.request.target, b.request.body)
    assert view.state is ResponseState.DELIVERED and view.delivered and not view.has_reply
    attempt = coordinator.http_attempts[-1]
    assert view.record is attempt
    assert attempt.exchange.response_sha256 == hashlib.sha256(reply.body).hexdigest()
    assert (
        attempt.exchange.request_sha256
        == hashlib.sha256(b.body or b.target.encode("ascii")).hexdigest()
    )
    assert attempt.exchange.order == b.request.order
    evidence = attempt.exchange.result.evidence
    assert evidence is not None and evidence.expected_account_id == b.database.account_id
    assert evidence.order.client_order_id == b.request.order.client_order_id
    rows = core._store._expected
    brokers = [loads(payload) for _, kind, payload, _ in rows[2] if kind == "BROKER"]
    assert brokers[-1]["state"]["http_history"][-1] == attempt
    assert loads(rows[1])["http_history"][-1] == attempt
    http.held(coordinator.inspect())
    assert not coordinator.inspect().trading_authorized


@pytest.mark.parametrize("different_account", [True, False])
def test_reverse_gets_retain_allocated_owner_and_journal(tmp_path, monkeypatch, different_account):
    x, y = shared_pair(tmp_path, monkeypatch, different_account)
    try:
        xb, xp = x.ready()
        yb, yp = y.ready()
        queue(x, Operation.SUBMIT, x.reply(xb))
        queue(y, Operation.SUBMIT, y.reply(yb))
        x.core.dispatch(xb, xp)
        y.core.dispatch(yb, yp)
        xr, yr = x.reply(xb, diagnostic_owner="X-GET"), y.reply(yb, diagnostic_owner="Y-GET")
        xs, ys = queue(x, Operation.LOOKUP, xr), queue(y, Operation.LOOKUP, yr)
        y.core.refresh(yb)
        x.core.refresh(xb)
        assert_chain(x, xs, Operation.LOOKUP, xr)
        assert_chain(y, ys, Operation.LOOKUP, yr)
        assert not any(v.has_reply for v in x.transport.response_slots)
    finally:
        x.core.close()
        y.core.close()


@pytest.mark.parametrize("forgery", ["new", "copy", "deepcopy", "pickle", "other_transport"])
def test_reconstructed_slot_is_not_a_response_capability(tmp_path, forgery):
    s = http.Setup(tmp_path / "slots.sqlite3")
    try:
        binding, permit = s.ready()
        slot = s.core.reserve_response(Operation.SUBMIT)
        fakes = {
            "new": lambda: ResponseSlot(),
            "copy": lambda: copy(slot),
            "deepcopy": lambda: deepcopy(slot),
            "pickle": lambda: pickle.loads(pickle.dumps(slot)),
        }
        if forgery == "other_transport":
            foreign = FakePaperHTTP()
            with pytest.raises(FakeError):
                foreign.script_for(slot, s.reply(binding))
            assert not foreign.response_slots
        else:
            forged = fakes[forgery]()
            assert forged is not slot
            with pytest.raises(FakeError):
                s.transport.script_for(forged, s.reply(binding))
        assert slot_view(s.transport, slot).state is ResponseState.RESERVED
        reply = s.reply(binding)
        s.transport.script_for(slot, reply)
        with pytest.raises(FakeError):
            s.transport.script_for(slot, reply)
        s.core.dispatch(binding, permit)
        assert_chain(s, slot, Operation.SUBMIT, reply)
    finally:
        s.core.close()


def test_empty_earlier_slot_does_not_borrow_later_reply_or_other_operation(tmp_path):
    s = http.Setup(tmp_path / "missing.sqlite3")
    try:
        b, p = s.ready()
        empty = s.core.reserve_response(Operation.SUBMIT)
        later = queue(s, Operation.SUBMIT, s.reply(b))
        report = s.core.dispatch(b, p)
        assert report.transmission is Transmission.POTENTIALLY_SENT and report.kill_switch
        assert slot_view(s.transport, empty).state is ResponseState.NO_REPLY
        assert slot_view(s.transport, later).state is ResponseState.QUEUED
        assert s.core.http_attempts[-1].exchange.response_sha256 is None
        report = s.core.refresh(b)  # GET cannot borrow the still-queued POST.
        assert report.transmission is Transmission.POTENTIALLY_SENT
        assert s.core.http_attempts[-1].exchange.result.evidence is None
        assert slot_view(s.transport, later).state is ResponseState.QUEUED
        count = len(s.transport.http_requests)
        s.core.dispatch(b, p)  # Stable uncertainty, never another POST or response claim.
        assert len(s.transport.http_requests) == count
        assert sum(r.operation is Operation.SUBMIT for r in s.transport.http_requests) == 1
        assert slot_view(s.transport, later).state is ResponseState.RETIRED
        http.held(s.core.inspect())
    finally:
        s.core.close()


def test_post_get_and_identical_sequential_gets_have_distinct_allocations(tmp_path):
    s = http.Setup(tmp_path / "sequential.sqlite3")
    try:
        b, p = s.ready()
        post_reply, get_reply = (
            s.reply(b, diagnostic_owner="POST"),
            s.reply(b, diagnostic_owner="GET"),
        )
        get1 = queue(s, Operation.LOOKUP, get_reply)  # Allocation order is not operation order.
        post = queue(s, Operation.SUBMIT, post_reply)
        get2 = queue(s, Operation.LOOKUP, get_reply)
        s.core.dispatch(b, p)
        assert_chain(s, post, Operation.SUBMIT, post_reply)
        s.core.refresh(b)
        assert_chain(s, get1, Operation.LOOKUP, get_reply)
        s.core.refresh(b)
        assert_chain(s, get2, Operation.LOOKUP, get_reply)
        assert get1 is not get2
        assert (
            len({slot_view(s.transport, slot).binding.attempt for slot in (post, get1, get2)}) == 3
        )
        assert not any(v.has_reply for v in s.transport.response_slots)
    finally:
        s.core.close()


@pytest.mark.parametrize("queued", [False, True])
def test_restart_never_reuses_old_generation_slot(tmp_path, queued):
    s = http.Setup(tmp_path / "restart.sqlite3")
    b, p = s.ready()
    queue(s, Operation.SUBMIT, s.reply(b))
    s.core.dispatch(b, p)
    old = s.core.reserve_response(Operation.LOOKUP)
    old_binding = slot_view(s.transport, old).binding
    if queued:
        s.transport.script_for(old, s.reply(b))
    try:
        for _ in range(3):
            s.reopen()
            assert slot_view(s.transport, old).state is ResponseState.RETIRED
            assert not slot_view(s.transport, old).has_reply
            with pytest.raises(FakeError):
                s.transport.script_for(old, s.reply(b))
            new = queue(s, Operation.LOOKUP, s.reply(b))
            assert slot_view(s.transport, new).binding.attachment is not old_binding.attachment
            assert slot_view(s.transport, new).binding.owner is not old_binding.owner
            s.core.refresh(b)
            assert_chain(s, new, Operation.LOOKUP, s.reply(b))
            assert s.core.inspect().kill_switch
            s.core.dispatch(b, p)
        assert sum(r.operation is Operation.SUBMIT for r in s.transport.http_requests) == 1
    finally:
        s.core.close()


@pytest.mark.parametrize("operation", [Operation.SUBMIT, Operation.LOOKUP])
def test_enqueue_after_closing_is_rejected_and_cannot_reach_surviving_owner(
    tmp_path, monkeypatch, operation
):
    x, y = shared_pair(tmp_path, monkeypatch)
    xb, _ = x.ready()
    yb, yp = y.ready()
    xs = x.core.reserve_response(operation)
    yr = y.reply(yb)
    ys = queue(y, Operation.SUBMIT, yr)
    entered, resume = Event(), Event()
    original = StateStore.close

    def closing(self):
        if self is x.core._core._store:
            entered.set()
            assert resume.wait(5)
        return original(self)

    try:
        with monkeypatch.context() as m:
            m.setattr(StateStore, "close", closing)
            with ThreadPoolExecutor(1) as pool:
                retired = pool.submit(x.core.close)
                assert entered.wait(5)
                try:
                    assert slot_view(x.transport, xs).state is ResponseState.RETIRED
                    with pytest.raises(FakeError):
                        x.transport.script_for(xs, x.reply(xb))
                    assert y.core.dispatch(yb, yp).transmission is Transmission.BROKER_CONFIRMED
                    assert_chain(y, ys, Operation.SUBMIT, yr)
                finally:
                    resume.set()
                retired.result(5)
        assert all(
            r.order.account_id == y.registration.account_id for r in x.transport.http_requests
        )
        assert slot_view(x.transport, xs).state is ResponseState.RETIRED
    finally:
        x.core.close()
        y.core.close()


def test_claim_before_close_may_finish_only_its_original_slot(tmp_path, monkeypatch):
    x, y = shared_pair(tmp_path, monkeypatch)
    xb, xp = x.ready()
    yb, _ = y.ready()
    xr = x.reply(xb)
    xs, ys = queue(x, Operation.SUBMIT, xr), queue(y, Operation.SUBMIT, y.reply(yb))
    entered, closing, resume = Event(), Event(), Event()
    finish, begin = FakePaperHTTP._finish_result, FakePaperHTTP._begin_close

    def pause(self, allocation, record):
        if allocation.binding.host is x.core._core:
            entered.set()
            assert resume.wait(5)
        return finish(self, allocation, record)

    def close_started(self, token, adapter):
        result = begin(self, token, adapter)
        if adapter is x.core._core._adapter:
            closing.set()
        return result

    try:
        with monkeypatch.context() as m:
            m.setattr(FakePaperHTTP, "_finish_result", pause)
            m.setattr(FakePaperHTTP, "_begin_close", close_started)
            with ThreadPoolExecutor(2) as pool:
                sending = pool.submit(x.core.dispatch, xb, xp)
                assert entered.wait(5)
                retired = pool.submit(x.core.close)
                assert closing.wait(5)
                try:
                    assert slot_view(x.transport, xs).state is ResponseState.CLAIMED
                    with pytest.raises(FakeError):
                        x.transport.script_for(xs, xr)
                    with pytest.raises(FakeError):
                        x.core.reserve_response(Operation.LOOKUP)
                    assert slot_view(x.transport, ys).state is ResponseState.QUEUED
                finally:
                    resume.set()
                assert sending.result(5).transmission is Transmission.BROKER_CONFIRMED
                retired.result(5)
        assert slot_view(x.transport, xs).state is ResponseState.RETIRED
        assert slot_view(x.transport, xs).delivered
        assert slot_view(x.transport, ys).state is ResponseState.QUEUED
        # Explicitly closed X cannot create any more slots; Y's reply remains owned.
        with pytest.raises(FakeError):
            x.core.reserve_response(Operation.LOOKUP)
        assert len(x.transport.http_requests) == 1
        assert x.transport.http_requests[0].order.account_id == x.registration.account_id
        assert (
            loads(x.core._core._store._expected[1])["http_history"][-1]
            == slot_view(x.transport, xs).record
        )
    finally:
        x.core.close()
        y.core.close()


@pytest.mark.parametrize("different_account", [False, True])
def test_equal_looking_foreign_result_cannot_be_delivered(tmp_path, monkeypatch, different_account):
    x, y = shared_pair(tmp_path, monkeypatch, different_account)
    xb, xp = x.ready()
    yb, yp = y.ready()
    queue(y, Operation.SUBMIT, y.reply(yb))
    y.core.dispatch(yb, yp)
    xs = queue(x, Operation.SUBMIT, x.reply(xb))
    foreign = y.core.http_attempts[-1].exchange.result
    before_y = y.path.read_bytes()
    original = _HTTPAdapter._observe

    def wrong(self, entry, response):
        if self is x.core._core._adapter:
            # Even a matching request digest and identical response fields do
            # not convey the identity of this slot's issued result object.
            response = foreign
        return original(self, entry, response)

    try:
        with monkeypatch.context() as m:
            m.setattr(_HTTPAdapter, "_observe", wrong)
            report = x.core.dispatch(xb, xp)
        assert report.transmission is not Transmission.BROKER_CONFIRMED
        assert report.kill_switch and x.core._core._failed
        assert y.path.read_bytes() == before_y
        assert slot_view(x.transport, xs).state is ResponseState.INTERRUPTED
        assert not x.core._core._http_history
        http.held(report)
        for _ in range(3):
            x.reopen()
            assert x.core.inspect().transmission is Transmission.POTENTIALLY_SENT
            assert x.core.inspect().kill_switch
            http.held(x.core.inspect())
        assert len(x.transport.http_requests) == 2  # One Y POST and one X POST, no retry.
    finally:
        x.core.close()
        y.core.close()


def test_reentrant_request_cannot_take_another_owners_queued_reply(tmp_path, monkeypatch):
    x, y = shared_pair(tmp_path, monkeypatch)
    xb, xp = x.ready()
    yb, yp = y.ready()
    xr, yr = x.reply(xb), y.reply(yb)
    xs, ys = queue(x, Operation.SUBMIT, xr), queue(y, Operation.SUBMIT, yr)
    before_y = y.path.read_bytes()
    original = SyntheticOrderHTTP.exchange
    used = []

    def reenter(self, request, config):
        if not used:
            used.append(True)
            report = y.core.dispatch(yb, yp)
            assert report.transmission is Transmission.NOT_SENT
            assert y.path.read_bytes() == before_y
            assert slot_view(x.transport, ys).state is ResponseState.QUEUED
        return original(self, request, config)

    try:
        with monkeypatch.context() as m:
            m.setattr(SyntheticOrderHTTP, "exchange", reenter)
            x.core.dispatch(xb, xp)
        assert_chain(x, xs, Operation.SUBMIT, xr)
        y.core.dispatch(yb, yp)
        assert_chain(y, ys, Operation.SUBMIT, yr)
        assert len(x.transport.http_requests) == 2
    finally:
        x.core.close()
        y.core.close()


@pytest.mark.parametrize(
    "field,value",
    [
        ("account_id", "55555555-5555-4555-8555-555555555555"),
        ("client_order_id", "wrong-client"),
        ("qty", "3"),
        ("status", "unknown-lifecycle"),
    ],
)
def test_wrong_response_fields_stay_attached_but_unconfirmed(tmp_path, field, value):
    s = http.Setup(tmp_path / "wrong.sqlite3")
    try:
        b, p = s.ready()
        raw = s.reply(b, **{field: value})
        slot = queue(s, Operation.SUBMIT, raw)
        report = s.core.dispatch(b, p)
        assert report.transmission is Transmission.POTENTIALLY_SENT
        assert report.kill_switch
        view = slot_view(s.transport, slot)
        assert view.state is ResponseState.DELIVERED
        assert view.record is s.core.http_attempts[-1]
        assert view.record.exchange.result.evidence is None
        assert view.record.exchange.order.account_id == s.registration.account_id
        assert view.record.exchange.response_sha256 == hashlib.sha256(raw.body).hexdigest()
        http.held(report)
    finally:
        s.core.close()


@pytest.mark.parametrize(
    "entry", ["constructor_post", "constructor_get", "script_post", "script_get"]
)
def test_unscoped_nonempty_legacy_scripting_is_rejected(entry):
    raw = HTTPReply(200, b"{}")
    with pytest.raises(FakeError):
        if entry.startswith("constructor"):
            FakePaperHTTP(**{"submissions" if entry.endswith("post") else "lookups": (raw,)})
        else:
            fake = FakePaperHTTP()
            fake.script(**{"submissions" if entry.endswith("post") else "lookups": (raw,)})
    fake = FakePaperHTTP()
    fake.script()  # Empty construction and empty compatibility calls remain harmless.
    assert not fake.response_slots and not fake.http_requests


def test_concurrent_get_post_and_enqueue_do_not_hold_metadata_over_parser(tmp_path, monkeypatch):
    x, y = shared_pair(tmp_path, monkeypatch)
    xb, xp = x.ready()
    yb, yp = y.ready()
    queue(x, Operation.SUBMIT, x.reply(xb))
    x.core.dispatch(xb, xp)
    xr, yr = x.reply(xb, diagnostic_owner="GET-X"), y.reply(yb, diagnostic_owner="POST-Y")
    xs = queue(x, Operation.LOOKUP, xr)
    ys = y.core.reserve_response(Operation.SUBMIT)
    entered, resume, attempted = Event(), Event(), Event()
    original = SyntheticOrderHTTP.exchange

    def pause(self, request, config):
        if request.operation is Operation.LOOKUP:
            entered.set()
            assert resume.wait(5)
        return original(self, request, config)

    def submit():
        attempted.set()
        return y.core.dispatch(yb, yp)

    try:
        with monkeypatch.context() as m:
            m.setattr(SyntheticOrderHTTP, "exchange", pause)
            with ThreadPoolExecutor(2) as pool:
                querying = pool.submit(x.core.refresh, xb)
                assert entered.wait(5)
                assert slot_view(x.transport, xs).state is ResponseState.CLAIMED
                # X holds W/T while parsing, but never M. Y's enqueue can finish
                # independently; its request still waits for T before final checks.
                x.transport.script_for(ys, yr)
                posting = pool.submit(submit)
                assert attempted.wait(5)
                try:
                    assert not posting.done()
                    assert slot_view(x.transport, ys).state is ResponseState.QUEUED
                finally:
                    resume.set()
                assert querying.result(5).transmission is Transmission.BROKER_CONFIRMED
                assert posting.result(5).transmission is Transmission.BROKER_CONFIRMED
        assert_chain(x, xs, Operation.LOOKUP, xr)
        assert_chain(y, ys, Operation.SUBMIT, yr)
        assert not any(v.has_reply for v in x.transport.response_slots)
    finally:
        resume.set()
        x.core.close()
        y.core.close()


@pytest.mark.parametrize("operation", [Operation.SUBMIT, Operation.LOOKUP])
def test_claim_cannot_select_a_foreign_slot_even_with_identical_request_digest(
    tmp_path, monkeypatch, operation
):
    x, y = shared_pair(tmp_path, monkeypatch, different_account=False)
    xb, xp = x.ready()
    yb, yp = y.ready()
    xr, yr = x.reply(xb), y.reply(yb)
    if operation is Operation.LOOKUP:
        queue(x, Operation.SUBMIT, xr)
        queue(y, Operation.SUBMIT, yr)
        x.core.dispatch(xb, xp)
        y.core.dispatch(yb, yp)
    xs, ys = queue(x, operation, xr), queue(y, operation, yr)
    # Same wire payload and client ID; full database IDs/paths still differ.
    assert slot_view(x.transport, xs).binding.body == slot_view(x.transport, ys).binding.body
    assert slot_view(x.transport, xs).binding.request == slot_view(x.transport, ys).binding.request
    assert (
        slot_view(x.transport, xs).binding.database != slot_view(x.transport, ys).binding.database
    )
    original = FakePaperHTTP._claim_reply

    def steal(self, op):
        if self._caller.current[1] is x.core._core._adapter:
            saved = self._caller.slot
            self._caller.slot = ys
            try:
                return original(self, op)
            finally:
                self._caller.slot = saved
        return original(self, op)

    try:
        before_y = y.path.read_bytes()
        with monkeypatch.context() as m:
            m.setattr(FakePaperHTTP, "_claim_reply", steal)
            report = (
                x.core.dispatch(xb, xp) if operation is Operation.SUBMIT else x.core.refresh(xb)
            )
        assert report.transmission is not Transmission.BROKER_CONFIRMED
        assert report.kill_switch and x.core._core._failed
        assert y.path.read_bytes() == before_y
        assert slot_view(x.transport, ys).state is ResponseState.QUEUED
        assert slot_view(x.transport, ys).has_reply
        assert not slot_view(x.transport, xs).has_reply
        # X's own selected allocation may retire, but Y's reply was not claimed.
        assert slot_view(x.transport, ys).record is None
        http.held(report)
        count = len(x.transport.http_requests)
        for _ in range(3):
            x.reopen()
            assert x.core.inspect().kill_switch
            http.held(x.core.inspect())
        assert len(x.transport.http_requests) == count
        assert slot_view(x.transport, ys).state is ResponseState.QUEUED
    finally:
        x.core.close()
        y.core.close()


def test_stop_before_admission_retires_reply_without_http_submission(tmp_path):
    from test_pinned_execution import Setup

    s = Setup(tmp_path / "stop.sqlite3")
    try:
        b, p = s.ready()
        slot = queue(s, Operation.SUBMIT, s.reply(b))
        s.core.set_kill_switch(True)
        report = s.core.dispatch(b, p)
        assert report.transmission is Transmission.NOT_SENT
        assert not s.transport.http_requests
        view = slot_view(s.transport, slot)
        assert view.state is ResponseState.RETIRED and not view.has_reply
        assert view.record is None
        # This is the existing pre-admission definite-NOT_SENT cancellation,
        # not an uncertain handoff. Its canonical risk cancellation may release.
        assert report.reservation.cash == report.reservation.fees == 0
        assert not report.trading_authorized
        s.reopen()
        assert s.core.inspect().kill_switch
        assert not s.transport.http_requests
    finally:
        s.core.close()


def test_delayed_reply_cannot_fill_completed_no_reply_slot_but_new_get_can_recover(tmp_path):
    s = http.Setup(tmp_path / "late.sqlite3")
    try:
        b, p = s.ready()
        queue(s, Operation.SUBMIT, s.reply(b))
        s.core.dispatch(b, p)
        missing = s.core.reserve_response(Operation.LOOKUP)
        report = s.core.refresh(b)
        assert report.transmission is Transmission.POTENTIALLY_SENT and report.kill_switch
        assert slot_view(s.transport, missing).state is ResponseState.NO_REPLY
        with pytest.raises(FakeError):
            s.transport.script_for(missing, s.reply(b))
        new = queue(s, Operation.LOOKUP, s.reply(b))
        report = s.core.refresh(b)
        assert report.transmission is Transmission.BROKER_CONFIRMED and report.kill_switch
        assert_chain(s, new, Operation.LOOKUP, s.reply(b))
        assert slot_view(s.transport, missing).state is ResponseState.NO_REPLY
        assert sum(r.operation is Operation.SUBMIT for r in s.transport.http_requests) == 1
        assert all(not v.has_reply for v in s.transport.response_slots)
    finally:
        s.core.close()
