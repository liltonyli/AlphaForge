"""Actual execution-prefix trace validation; synthetic temporary journals only."""

from datetime import timedelta
from functools import partial

import pytest
import test_coordination as fixture
import test_http_coordination as http
from test_guarded_markers import interrupted_dispatch, reject_without_writes, rewrite
from test_pinned_execution import Setup, anchor, open_pinned

from alphaforge.paper.storage import StateStore


@pytest.fixture(autouse=True)
def offline(monkeypatch):
    http.offline.__wrapped__(monkeypatch)


CASES = (
    "declaration_stop_true",
    "admission_stop_true",
    "admission_missing_stop",
    "admission_missing_clock",
    "declaration_extra_clock",
    "admission_extra_stop",
)


def corrupt_trace(rows, case):
    payload = rows[-1][1]
    if case in ("declaration_stop_true", "admission_stop_true"):
        payload["stops"] = (True,)
    elif case == "admission_missing_stop":
        payload["stops"] = ()
    elif case == "admission_missing_clock":
        payload["clocks"] = (payload["clocks"][0], *payload["clocks"][2:])
    elif case == "declaration_extra_clock":
        payload["clocks"] += (payload["clocks"][-1],)
    else:
        payload["stops"] += (False,)


@pytest.mark.parametrize("case", CASES)
def test_original_six_trace_failures_rejected_before_acceptance(tmp_path, monkeypatch, case):
    count = 1 if case.startswith("declaration") else 2
    s, expected = interrupted_dispatch(tmp_path, monkeypatch, count)
    expected = rewrite(s, expected, lambda rows: corrupt_trace(rows, case))
    reject_without_writes(s, expected, monkeypatch)


COMMANDS = (
    "prepare",
    "authorize",
    "dispatch",
    "refresh",
    "kill",
    "revoke",
    "context",
    "account",
    "restart",
    "fence_owner",
)
PREFIXES = (
    ("prepare", "PREPARED", 1),
    ("dispatch", "PREPARED", 1),
    ("dispatch", "PREPARED", 2),
    ("dispatch", "BROKER", 1),
    ("refresh", "BROKER", 1),
)


def journal(tmp_path, monkeypatch, command, boundary="DONE", nth=1):
    """Capture real command paths, never guessed trace lengths or fake states."""
    s = Setup(tmp_path / "trace.sqlite3")
    if command == "prepare":
        s.core.set_kill_switch(False)
        callback = partial(s.core.prepare, s.request, s.evidence, s.policy, "key")
    else:
        binding = s.prepare()
        if command == "authorize":
            callback = partial(s.core.authorize, binding, s.approval(binding))
        else:
            permit = s.core.authorize(binding, s.approval(binding)).permit
            s.transport.script(submissions=(s.reply(binding),), lookups=(s.reply(binding),))
            if command == "dispatch":
                callback = partial(s.core.dispatch, binding, permit)
            elif command == "refresh":
                s.core.dispatch(binding, permit)
                callback = partial(s.core.refresh, binding)
            elif command == "kill":
                callback = partial(s.core.set_kill_switch, True)
            elif command == "revoke":
                callback = partial(s.core.revoke, permit)
            elif command == "context":
                callback = partial(s.core.change_context, policy_version="v2", session=s.session)
            elif command == "account":
                sequence = s.core._core._adapter._risk._last_sequence
                callback = partial(s.core.refresh_account, s.account(revision=2, sequence=sequence))
            elif command == "restart":
                callback = partial(s.core._core._operate, "restart", ())
            else:
                callback = s.core.fence_owner
    if boundary == "DONE":
        callback()
        assert s.core._core._store._expected[2][-1][1] == "DONE"
    else:
        original, count = StateStore.append, []

        def crash(self, kind, payload, state):
            result = original(self, kind, payload, state)
            if kind == boundary:
                count.append(True)
                if len(count) == nth:
                    raise fixture.Crash()
            return result

        with monkeypatch.context() as m:
            m.setattr(StateStore, "append", crash)
            with pytest.raises(fixture.Crash):
                callback()
    expected = anchor(s)
    s.core.close()
    return s, expected


def command_frames(rows):
    began = max(i for i, (kind, _) in enumerate(rows) if kind == "START")
    return [p for _, p in rows[began + 1 :] if "clocks" in p]


@pytest.mark.parametrize("command,boundary,nth", PREFIXES)
@pytest.mark.parametrize(
    "mutation", ["extra_clock", "extra_stop", "stop_true", "missing_clock", "missing_stop"]
)
def test_incomplete_prefix_trace_matrix(tmp_path, monkeypatch, command, boundary, nth, mutation):
    s, expected = journal(tmp_path, monkeypatch, command, boundary, nth)

    def mutate(rows):
        frames = command_frames(rows)
        for frame in frames:
            clocks, stops = frame["clocks"], frame["stops"]
            if mutation == "extra_clock":
                frame["clocks"] = (clocks[0], *clocks)
            elif mutation == "extra_stop":
                frame["stops"] = (False, *stops)
            elif mutation == "stop_true":
                frame["stops"] = (True, *stops[1:]) if stops else (True,)
            elif mutation == "missing_clock":
                frame["clocks"] = clocks[1:]
            else:
                # No Stop sample is required at some barriers; adding one there
                # tests that absence is meaningful rather than universally false.
                frame["stops"] = stops[:-1] if stops else (False,)

    reject_without_writes(s, rewrite(s, expected, mutate), monkeypatch)


@pytest.mark.parametrize("command", COMMANDS)
@pytest.mark.parametrize("mutation", ["extra_clock", "missing_clock", "extra_stop"])
def test_done_trace_consumption_for_every_command(tmp_path, monkeypatch, command, mutation):
    s, expected = journal(tmp_path, monkeypatch, command)

    def mutate(rows):
        # Mutate each cumulative frame together, so hashes and prefix checks do
        # not by themselves detect the error. Actual execution must consume it.
        for frame in command_frames(rows):
            if mutation == "extra_clock":
                frame["clocks"] = (frame["clocks"][0], *frame["clocks"])
            elif mutation == "missing_clock":
                frame["clocks"] = frame["clocks"][1:]
            else:
                frame["stops"] = (False, *frame["stops"])

    reject_without_writes(s, rewrite(s, expected, mutate), monkeypatch)


@pytest.mark.parametrize("command", COMMANDS)
def test_start_only_prefix_and_closed_trace_contract(tmp_path, monkeypatch, command):
    s, expected = journal(tmp_path, monkeypatch, command, "START")
    # There are no persisted trace samples at START. Genuine interruption here
    # is allowed and conservatively restarted; invented samples are forbidden.
    core = open_pinned(s, expected)
    assert core.inspect().kill_switch and not core.inspect().permit_issued_in_process
    s.core = core
    expected = anchor(s)
    core.close()

    def mutate(rows):
        start = next(p for kind, p in reversed(rows[:-3]) if kind == "START")
        start["stops"] = ()

    reject_without_writes(s, rewrite(s, expected, mutate), monkeypatch)


@pytest.mark.parametrize("command,boundary,nth", PREFIXES)
def test_earlier_interrupted_group_revalidated_after_restart(
    tmp_path, monkeypatch, command, boundary, nth
):
    s, expected = journal(tmp_path, monkeypatch, command, boundary, nth)
    s.core = open_pinned(s, expected)
    expected = anchor(s)
    s.core.close()

    def mutate(rows):
        ended = next(i for i, (kind, _) in enumerate(rows) if kind == "INTERRUPTED")
        began = max(i for i, (kind, _) in enumerate(rows[:ended]) if kind == "START")
        for _, frame in rows[began + 1 : ended]:
            frame["stops"] = (False, *frame["stops"])

    reject_without_writes(s, rewrite(s, expected, mutate), monkeypatch)


@pytest.mark.parametrize("command,boundary,nth", PREFIXES)
def test_valid_prefix_recovery_is_repeatable_and_uses_no_caller_transport(
    tmp_path, monkeypatch, command, boundary, nth
):
    s, expected = journal(tmp_path, monkeypatch, command, boundary, nth)
    requests = s.transport.http_requests
    for _ in range(3):
        s.core = open_pinned(s, expected)
        report = s.core.inspect()
        assert report.kill_switch and not report.permit_issued_in_process
        http.held(report)
        expected = anchor(s)
        s.core.close()
    assert s.transport.http_requests == requests


@pytest.mark.parametrize("command,boundary,nth", PREFIXES)
@pytest.mark.parametrize("field", ["clocks", "stops"])
def test_extra_sample_only_at_last_barrier_is_not_ignored(
    tmp_path, monkeypatch, command, boundary, nth, field
):
    s, expected = journal(tmp_path, monkeypatch, command, boundary, nth)

    def mutate(rows):
        frame = rows[-1][1]
        sample = frame["clocks"][-1] if field == "clocks" else False
        frame[field] += (sample,)

    reject_without_writes(s, rewrite(s, expected, mutate), monkeypatch)


def test_denied_admission_and_different_startup_clock_are_valid(tmp_path, monkeypatch):
    from alphaforge.paper.dispatch_control import DispatchControl
    from alphaforge.paper.fake_models import Transmission

    s = Setup(tmp_path / "denied.sqlite3")
    binding, permit = s.ready()
    # Legal G-before-C window: Stop registered, legacy sampled flag still false.
    s.core._core._dispatch_control.register_stop()
    original, count = StateStore.append, []

    def crash(self, kind, payload, state):
        result = original(self, kind, payload, state)
        if kind == "PREPARED":
            count.append(True)
            if len(count) == 2:
                assert payload["decision"][3] is False
                raise fixture.Crash()
        return result

    with monkeypatch.context() as m:
        m.setattr(StateStore, "append", crash)
        with pytest.raises(fixture.Crash):
            s.core.dispatch(binding, permit)
    expected = anchor(s)
    prefix = s.core._core._store._expected[2]
    s.core.close()
    s.at += timedelta(seconds=1)

    def forbidden(*args, **kwargs):
        pytest.fail("historical prefix consulted live control decisions")

    monkeypatch.setattr(DispatchControl, "admit", forbidden)
    monkeypatch.setattr(DispatchControl, "rearm", forbidden)
    for _ in range(3):
        s.core = open_pinned(s, expected)
        report = s.core.inspect()
        assert report.kill_switch and report.transmission is Transmission.NOT_SENT
        http.held(report)
        assert s.core._core._store._expected[2][: len(prefix)] == prefix
        expected = anchor(s)
        s.core.close()
    assert not s.transport.http_requests


def test_multiple_interrupted_groups_are_checked_in_order(tmp_path, monkeypatch):
    s = Setup(tmp_path / "chain.sqlite3")
    binding, permit = s.ready()
    s.transport.script(submissions=(s.reply(binding),))
    s.core.dispatch(binding, permit)
    for _ in range(3):
        s.transport.script(lookups=(s.reply(binding),))
        with monkeypatch.context() as m:
            fixture.interrupt(m, "BROKER", after=True)
            with pytest.raises(fixture.Crash):
                s.core.refresh(binding)
        s.reopen()
        assert s.core.inspect().kill_switch
        http.held(s.core.inspect())
    expected = anchor(s)
    s.core.close()

    def mutate(rows):
        first = next(i for i, (kind, _) in enumerate(rows) if kind == "INTERRUPTED")
        rows[first - 1][1]["clocks"] += (s.at,)

    reject_without_writes(s, rewrite(s, expected, mutate), monkeypatch)


@pytest.mark.parametrize("reorder", [False, True])
def test_advancing_clocks_require_actual_program_order(tmp_path, monkeypatch, reorder):
    from alphaforge.paper.fake_models import Transmission

    s = Setup(tmp_path / "ordering.sqlite3")
    binding, permit = s.ready()

    def clock():
        s.at += timedelta(microseconds=1)
        return s.at

    s.core._core._clock = clock
    original, count = StateStore.append, []

    def crash(self, kind, payload, state):
        result = original(self, kind, payload, state)
        if kind == "PREPARED":
            count.append(True)
            if len(count) == 2:
                assert len(set(payload["clocks"])) == len(payload["clocks"])
                raise fixture.Crash()
        return result

    with monkeypatch.context() as m:
        m.setattr(StateStore, "append", crash)
        with pytest.raises(fixture.Crash):
            s.core.dispatch(binding, permit)
    expected = anchor(s)
    s.core.close()
    if reorder:

        def mutate(rows):
            frame = rows[-1][1]
            a, b, c, d = frame["clocks"]
            frame["clocks"] = (a, c, b, d)

        reject_without_writes(s, rewrite(s, expected, mutate), monkeypatch)
    else:
        s.core = open_pinned(s, expected)
        assert s.core.inspect().transmission is Transmission.POTENTIALLY_SENT
        assert s.core.inspect().kill_switch
        http.held(s.core.inspect())
        s.core.close()
        assert not s.transport.http_requests
