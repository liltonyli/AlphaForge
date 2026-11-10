"""Thread-instance ownership probes with bounded real threads and synthetic inputs."""

from dataclasses import replace
from datetime import timedelta
from queue import Queue
from threading import Thread, current_thread
from unittest.mock import Mock

import pytest
import test_recovery_get as fixtures
from test_recovery_get_process import run_probe

from alphaforge.paper import recovery_get as module
from alphaforge.paper.order_http_models import HTTPReply
from alphaforge.paper.readonly_models import ReadOnlyError


@pytest.fixture(autouse=True)
def offline(monkeypatch):
    from test_get_provenance import offline as traps

    traps.__wrapped__(monkeypatch)


def run_thread(action, thread_type=Thread):
    values = Queue()

    def run():
        try:
            values.put((True, action()))
        except BaseException as error:
            values.put((False, error))

    thread = thread_type(target=run, daemon=True)
    thread.start()
    thread.join(5)
    assert not thread.is_alive(), "bounded synthetic worker did not exit"
    success, value = values.get(timeout=1)
    if not success:
        raise value
    return thread, value


@pytest.mark.parametrize("not_found", [False, True])
def test_later_thread_cannot_reuse_original_collector_numeric_identity(monkeypatch, not_found):
    # Control only the collector's old numeric-ID lookup, not threading internals.
    # Two actual Thread objects have equal numeric values at the old decision seam.
    monkeypatch.setattr(module, "get_ident", lambda: 73, raising=False)

    def original():
        context = fixtures.context()
        step = fixtures.response(context)
        if not_found:
            step = replace(step, reply=HTTPReply(404, b""))
        context, clock, collector = fixtures.setup(context, step)
        report = collector.collect()
        assert collector.is_current(report, context)
        return context, clock, collector, report

    first, (context, _, collector, report) = run_thread(original)
    second, current = run_thread(lambda: collector.is_current(report, context))
    print(
        {
            "first_ident": first.ident,
            "second_ident": second.ident,
            "same_thread_object": first is second,
            "current_after_owner_exit": current,
            "outcome": report.outcome.value,
        }
    )
    assert first is not second and not first.is_alive()
    assert current is False


def state(collector):
    return collector._used, collector._busy, collector._revoked, collector._proof, collector._last


def unauthorized(collector, report, context):
    assert collector.collect().outcome.value == "INVALID"
    assert not collector.is_current(report, context)
    with pytest.raises(ReadOnlyError):
        collector.revoke()


def test_main_thread_compatible_and_bound_to_actual_thread():
    context, _, collector = fixtures.setup()
    assert collector._thread is current_thread() and current_thread().is_alive()
    report = collector.collect()
    assert report.outcome.value == "OBSERVED_UNVERIFIED"
    assert collector.is_current(report, context)
    collector.revoke()
    assert not collector.is_current(report, context)
    assert not report.authenticated and not report.trading_authorized


def test_alive_cross_thread_with_same_numeric_id_cannot_collect_validate_or_revoke(monkeypatch):
    monkeypatch.setattr(module, "get_ident", lambda: 73, raising=False)
    context, _, collector = fixtures.setup()
    before = state(collector)
    run_thread(lambda: unauthorized(collector, None, context))
    assert state(collector) == before
    report = collector.collect()
    before = state(collector)
    run_thread(lambda: unauthorized(collector, report, context))
    assert state(collector) == before and collector.is_current(report, context)


@pytest.mark.parametrize("collected", [False, True])
def test_exited_owner_and_multiple_sequential_lifetimes_never_transfer_ownership(
    monkeypatch, collected
):
    monkeypatch.setattr(module, "get_ident", lambda: 73, raising=False)

    def make():
        context, _, collector = fixtures.setup()
        return context, collector, collector.collect() if collected else None

    original, (context, collector, report) = run_thread(make)
    assert not original.is_alive()
    before = state(collector)
    for _ in range(4):
        later, _ = run_thread(lambda: unauthorized(collector, report, context))
        assert later is not original
        assert state(collector) == before


def test_dead_thread_object_identity_alone_is_insufficient(monkeypatch):
    original, (context, _, collector) = run_thread(fixtures.setup)
    assert not original.is_alive()
    # Even an equal current-thread object cannot pass without supported liveness.
    monkeypatch.setattr(module, "current_thread", lambda: original)
    unauthorized(collector, None, context)
    assert collector._proof is None and not collector._used


def test_fresh_later_thread_only_validates_its_own_explicit_collection(monkeypatch):
    monkeypatch.setattr(module, "get_ident", lambda: 73, raising=False)

    def make():
        context, _, collector = fixtures.setup()
        return context, collector, collector.collect()

    original, (context, old, report) = run_thread(make)

    def later():
        _, _, own = fixtures.setup()
        assert not own.is_current(report, context)
        current_report = own.collect()
        assert not own.is_current(report, context)
        assert own.is_current(current_report, context)
        assert not old.is_current(report, context)
        assert not current_report.authenticated and not current_report.trading_authorized

    replacement, _ = run_thread(later)
    assert original is not replacement


def test_standard_worker_revocation_and_expiry_are_preserved():
    def use():
        context, clock, collector = fixtures.setup()
        report = collector.collect()
        assert collector.is_current(report, context)
        clock.advance(timedelta(seconds=20))
        assert not collector.is_current(report, context)
        collector.revoke()
        collector.revoke()
        assert collector.collect().outcome.value == "REVOKED"

    run_thread(use)


def test_custom_thread_subclass_is_explicitly_unsupported():
    class Unsupported(Thread):
        pass

    def use():
        context, _, collector = fixtures.setup()
        assert collector._invalid and collector._context is None
        unauthorized(collector, None, context)

    run_thread(use, Unsupported)


def test_actual_foreign_dummy_thread_rejects_construction_and_use_in_isolated_process():
    value = run_probe(r"""
import _thread
collector = make()
report = collector.collect()
finished = threading.Event()
values = []
def foreign():
    try:
        actual = threading.current_thread()
        own = make()
        try:
            own.revoke()
        except ValueError:
            denied = True
        else:
            denied = False
        values.append({"dummy": isinstance(actual, threading._DummyThread),
                       "invalid": own._invalid, "copied_inputs": own._context is not None,
                       "collect": own.collect().outcome.value,
                       "current": collector.is_current(report, c), "revoke_denied": denied})
    finally:
        finished.set()
_thread.start_new_thread(foreign, ())
assert finished.wait(5) and len(values) == 1
print(json.dumps({"foreign": values[0], "parent_current": collector.is_current(report, c)}))
""")
    assert value["foreign"] == {
        "dummy": True,
        "invalid": True,
        "copied_inputs": False,
        "collect": "INVALID",
        "current": False,
        "revoke_denied": True,
    }
    assert value["parent_current"]


def test_unsupported_context_does_not_copy_input_or_sample_clocks(monkeypatch):
    context = fixtures.context()
    forbidden = Mock(side_effect=AssertionError("unsupported thread must not inspect inputs"))
    monkeypatch.setattr(module, "current_thread", lambda: object())
    monkeypatch.setattr(module, "_context_copy", forbidden)
    collector = module.ControlledRecoveryGET(context, clock=forbidden, monotonic=forbidden)
    unauthorized(collector, None, context)
    forbidden.assert_not_called()


@pytest.mark.parametrize("argument", ["thread", "thread_id", "thread_token", "owner_thread"])
def test_caller_cannot_supply_thread_ownership(argument):
    with pytest.raises(TypeError):
        module.ControlledRecoveryGET(**{argument: current_thread()})


@pytest.mark.parametrize(
    "site",
    ["constructor", "utc_collect", "mono_collect", "publication", "context_current", "utc_current"],
)
def test_owner_check_covers_construction_sampling_publication_and_cleanup(monkeypatch, site):
    context, clock, collector = fixtures.setup()
    report = collector.collect() if site.endswith("current") else None
    foreign = Thread()  # Exact Thread object but never the current live owner.

    def change_owner():
        monkeypatch.setattr(module, "current_thread", lambda: foreign)

    if site == "constructor" or site == "context_current":
        original = module._context_copy

        def copy_context(value):
            result = original(value)
            change_owner()
            return result

        monkeypatch.setattr(module, "_context_copy", copy_context)
    elif site in ("utc_collect", "utc_current"):

        def utc():
            change_owner()
            return clock.at

        collector._clock = utc
    elif site == "mono_collect":

        def mono():
            change_owner()
            return clock.ns

        collector._mono = mono
    else:
        original = module.RecoveryLookupReport

        def construct(*args, **kwargs):
            result = original(*args, **kwargs)
            if result.context is not None:
                change_owner()
            return result

        monkeypatch.setattr(module, "RecoveryLookupReport", construct)
    if site == "constructor":
        candidate = module.ControlledRecoveryGET(context, clock=clock.utc, monotonic=clock.mono)
        assert candidate._invalid and candidate._context is None
        assert candidate.collect().outcome.value == "INVALID"
    elif site.endswith("current"):
        assert not collector.is_current(report, context)
        assert collector._busy  # Foreign contexts never clear the owner's in-flight state.
    else:
        assert collector.collect().outcome.value == "INVALID"
        assert collector._used and collector._proof is None and collector._busy


@pytest.mark.parametrize("interrupt", [False, True])
def test_same_thread_exception_cleanup_keeps_original_semantics(interrupt):
    context, _, collector = fixtures.setup()

    def broken():
        if interrupt:
            raise KeyboardInterrupt
        raise ValueError("synthetic clock failure")

    collector._clock = broken
    report = collector.collect()
    assert report.outcome.value == "INCOMPLETE"
    assert collector._used and not collector._busy and collector._proof is None
    assert not collector.is_current(report, context)


@pytest.mark.parametrize("interrupt", [False, True])
def test_publication_exception_never_retains_a_successful_proof(monkeypatch, interrupt):
    context, _, collector = fixtures.setup()
    original = module.RecoveryLookupReport

    def construct(*args, **kwargs):
        candidate = original(*args, **kwargs)
        if candidate.context is not None:
            if interrupt:
                raise KeyboardInterrupt
            raise ValueError("synthetic publication failure")
        return candidate

    monkeypatch.setattr(module, "RecoveryLookupReport", construct)
    report = collector.collect()
    assert report.outcome.value == ("INCOMPLETE" if interrupt else "INVALID")
    assert collector._used and not collector._busy and collector._proof is None
    assert not collector.is_current(report, context)


def test_active_owner_clock_callback_cannot_be_revoked_by_equal_id_other_thread(monkeypatch):
    monkeypatch.setattr(module, "get_ident", lambda: 73, raising=False)
    context, clock, collector = fixtures.setup()
    checked = []

    def utc():
        if not checked:
            run_thread(lambda: unauthorized(collector, None, context))
            checked.append(True)
        return clock.at

    collector._clock = utc
    report = collector.collect()
    assert checked and not collector._revoked and not collector._busy
    assert collector.is_current(report, context)
