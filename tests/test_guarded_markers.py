"""Strict HTTP-v2 journal grammar, using only synthetic temporary databases."""

import hashlib
import sqlite3
from dataclasses import replace
from itertools import combinations

import pytest
import test_coordination as fixture
import test_http_coordination as http
import test_local_inventory as inventory
from test_pinned_execution import Setup, anchor, open_pinned

from alphaforge.paper.codec import dumps, loads
from alphaforge.paper.storage import StateStore, StorageError, _digest


@pytest.fixture(autouse=True)
def offline(monkeypatch):
    http.offline.__wrapped__(monkeypatch)


def interrupted_dispatch(tmp_path, monkeypatch, count=2):
    s = Setup(tmp_path / "markers.sqlite3")
    binding, permit = s.ready()
    original, seen = StateStore.append, []

    def crash(self, kind, payload, state):
        value = original(self, kind, payload, state)
        if kind == "PREPARED":
            seen.append(True)
            if len(seen) == count:
                raise fixture.Crash()
        return value

    with monkeypatch.context() as m:
        m.setattr(StateStore, "append", crash)
        with pytest.raises(fixture.Crash):
            s.core.dispatch(binding, permit)
    expected = anchor(s)
    s.core.close()
    return s, expected


def rewrite(s, expected, mutate):
    """Forge coherent chain and external tip, forcing semantic validation."""
    with sqlite3.connect(s.path) as db:
        rows = [
            (k, loads(p))
            for k, p in db.execute("SELECT kind,payload FROM journal ORDER BY sequence")
        ]
        mutate(rows)
        header = db.execute("SELECT payload FROM header").fetchone()[0]
        previous = hashlib.sha256(header.encode("ascii")).hexdigest()
        db.execute("DELETE FROM journal")
        for sequence, (kind, payload) in enumerate(rows, 1):
            encoded = dumps(payload)
            previous = _digest(previous, sequence, kind, encoded)
            db.execute("INSERT INTO journal VALUES (?,?,?,?)", (sequence, kind, encoded, previous))
    return replace(expected, journal_sequence=len(rows), journal_sha256=previous)


def reject_without_writes(s, expected, monkeypatch):
    before = inventory.manifest(s.path.parent)
    requests = s.transport.http_requests
    appended, promotions, opened = [], [], None
    original = StateStore.append
    accept = StateStore._accept_candidate

    def append(self, *args):
        appended.append(args[0])
        return original(self, *args)

    def promote(self, candidate):
        promotions.append(True)
        return accept(self, candidate)

    try:
        with monkeypatch.context() as m:
            m.setattr(StateStore, "append", append)
            m.setattr(StateStore, "_accept_candidate", promote)
            with pytest.raises(StorageError):
                opened = open_pinned(s, expected)
    finally:
        if opened is not None:
            opened.close()
    assert not appended
    assert not promotions
    assert inventory.manifest(s.path.parent) == before
    assert s.transport.http_requests == requests


@pytest.mark.parametrize("mutation", ["broker_instead_of_declaration", "extra_decision"])
def test_original_audit_malformed_declaration_rejected(tmp_path, monkeypatch, mutation):
    s, expected = interrupted_dispatch(tmp_path, monkeypatch)

    def mutate(rows):
        kind, payload = rows[-2]
        assert kind == "PREPARED" and "decision" not in payload
        if mutation == "broker_instead_of_declaration":
            rows[-2] = "BROKER", payload
        else:
            rows[-2] = kind, {**payload, "decision": rows[-1][1]["decision"]}

    expected = rewrite(s, expected, mutate)
    reject_without_writes(s, expected, monkeypatch)


def completed_dispatch(tmp_path):
    s = Setup(tmp_path / "markers.sqlite3")
    binding, permit = s.ready()
    s.transport.script(submissions=(s.reply(binding),))
    s.core.dispatch(binding, permit)
    expected = anchor(s)
    s.core.close()
    return s, expected


KINDS = ("START", "PREPARED", "BROKER", "INTERRUPTED", "RECOVERY", "DONE")
DISPATCH = ("START", "PREPARED", "PREPARED", "BROKER", "DONE")


@pytest.mark.parametrize(
    "index,kind",
    [
        (index, kind)
        for index, original in enumerate(DISPATCH)
        for kind in KINDS
        if kind != original
    ],
)
def test_dispatch_kind_substitution_matrix(tmp_path, monkeypatch, index, kind):
    s, expected = completed_dispatch(tmp_path)

    def mutate(rows):
        rows[-5 + index] = kind, rows[-5 + index][1]

    reject_without_writes(s, rewrite(s, expected, mutate), monkeypatch)


@pytest.mark.parametrize("index", range(5))
@pytest.mark.parametrize("change", ["missing", "duplicate"])
def test_dispatch_missing_duplicate_matrix(tmp_path, monkeypatch, index, change):
    s, expected = completed_dispatch(tmp_path)

    def mutate(rows):
        position = len(rows) - 5 + index
        if change == "missing":
            del rows[position]
        else:
            rows.insert(position, rows[position])

    reject_without_writes(s, rewrite(s, expected, mutate), monkeypatch)


@pytest.mark.parametrize("left,right", list(combinations(range(5), 2)))
def test_dispatch_reordered_matrix(tmp_path, monkeypatch, left, right):
    s, expected = completed_dispatch(tmp_path)

    def mutate(rows):
        a, b = len(rows) - 5 + left, len(rows) - 5 + right
        rows[a], rows[b] = rows[b], rows[a]

    reject_without_writes(s, rewrite(s, expected, mutate), monkeypatch)


@pytest.mark.parametrize(
    "index,field",
    [
        (0, "command"),
        (0, "args"),
        (1, "state"),
        (1, "clocks"),
        (1, "stops"),
        (2, "state"),
        (2, "clocks"),
        (2, "stops"),
        (2, "decision"),
        (3, "state"),
        (3, "clocks"),
        (3, "stops"),
        (3, "response"),
        (3, "at"),
        (4, "state"),
        (4, "clocks"),
        (4, "stops"),
        (4, "outcome"),
        (4, "rearms"),
    ],
)
@pytest.mark.parametrize("change", ["missing", "type"])
def test_exact_fields_and_concrete_types(tmp_path, monkeypatch, index, field, change):
    s, expected = completed_dispatch(tmp_path)

    def mutate(rows):
        payload = rows[-5 + index][1]
        if change == "missing":
            del payload[field]
        else:
            payload[field] = False  # Codec-valid concrete type substitution.

    reject_without_writes(s, rewrite(s, expected, mutate), monkeypatch)


@pytest.mark.parametrize("index", range(5))
def test_extra_fields_never_normalized_away(tmp_path, monkeypatch, index):
    s, expected = completed_dispatch(tmp_path)

    def mutate(rows):
        rows[-5 + index][1]["unsupported"] = True

    reject_without_writes(s, rewrite(s, expected, mutate), monkeypatch)


@pytest.mark.parametrize("scope", ["order", "handle", "bool_handle", "command", "extra_arg"])
def test_pending_attempt_requires_original_command_and_authorization_binding(
    tmp_path, monkeypatch, scope
):
    s, expected = interrupted_dispatch(tmp_path, monkeypatch)

    def mutate(rows):
        start = rows[-3][1]
        order, handle = start["args"]
        if scope == "command":
            start["command"] = "refresh"
        else:
            start["args"] = {
                "order": ("different-order", handle),
                "handle": (order, 99999),
                "bool_handle": (order, True),
                "extra_arg": (order, handle, True),
            }[scope]

    reject_without_writes(s, rewrite(s, expected, mutate), monkeypatch)


@pytest.mark.parametrize(
    "field,value",
    [
        (0, 2),
        (0, True),
        (1, "different-order"),
        (2, -1),
        (2, True),
        (3, 1),
    ],
)
def test_pending_decision_version_identity_and_types(tmp_path, monkeypatch, field, value):
    s, expected = interrupted_dispatch(tmp_path, monkeypatch)

    def mutate(rows):
        payload = rows[-1][1]
        values = list(payload["decision"])
        values[field] = value
        payload["decision"] = tuple(values)

    reject_without_writes(s, rewrite(s, expected, mutate), monkeypatch)


def test_recovered_interrupted_extra_fields_rejected_before_writes(tmp_path, monkeypatch):
    s, _ = interrupted_dispatch(tmp_path, monkeypatch)
    s.reopen()
    expected = anchor(s)
    s.core.close()

    def mutate(rows):
        interrupted = next(payload for kind, payload in rows if kind == "INTERRUPTED")
        interrupted["decision"] = (1, "fabricated", 0, True)

    reject_without_writes(s, rewrite(s, expected, mutate), monkeypatch)


@pytest.mark.parametrize("operation", ["prepare", "refresh", "kill", "authorize", "restart"])
def test_valid_command_specific_interrupted_prefixes_recover(tmp_path, monkeypatch, operation):
    from alphaforge.paper.fake_models import Transmission

    s = Setup(tmp_path / "valid.sqlite3")
    if operation == "prepare":
        callback, marker = s.prepare, "PREPARED"
    else:
        binding, permit = s.ready()
        if operation == "refresh":
            s.transport.script(submissions=(s.reply(binding),), lookups=(s.reply(binding),))
            s.core.dispatch(binding, permit)
            callback, marker = lambda: s.core.refresh(binding), "BROKER"
        elif operation == "kill":
            callback, marker = lambda: s.core.set_kill_switch(True), "START"
        elif operation == "authorize":
            s.core.revoke(permit)

            def callback():
                return s.core.authorize(binding, s.approval(binding, "new-consent"))

            marker = "START"
        else:
            callback, marker = lambda: s.core._core._operate("restart", ()), "START"
    with monkeypatch.context() as m:
        fixture.interrupt(m, marker, after=True)
        with pytest.raises(fixture.Crash):
            callback()
    requests = s.transport.http_requests
    for _ in range(3):
        s.reopen()
        assert s.core.inspect().kill_switch
        http.held(s.core.inspect())
        assert not s.core.inspect().permit_issued_in_process
    if operation == "refresh":
        assert s.core.inspect().transmission is Transmission.BROKER_CONFIRMED
    assert s.transport.http_requests == requests
    s.core.close()


@pytest.mark.parametrize(
    "case",
    [
        "denied_with_broker",
        "wrong_operation",
        "unknown_response_version",
        "extra_response_field",
        "clock_prefix",
        "stop_prefix",
        "bool_clock",
        "string_stop",
        "outcome_extra",
        "state_extra",
        "handoff_regression",
        "unclaimed_declaration",
        "bool_handle_completed",
    ],
)
def test_coherent_hashes_cannot_replace_marker_semantics(tmp_path, monkeypatch, case):
    s, expected = completed_dispatch(tmp_path)

    def mutate(rows):
        start, declaration, decision, broker, done = [p for _, p in rows[-5:]]
        if case == "denied_with_broker":
            decision["decision"] = (*decision["decision"][:3], False)
        elif case == "wrong_operation":
            history = broker["state"]["http_history"]
            record = history[-1]
            from alphaforge.paper.order_http_models import Operation

            # A valid, previously recorded GET cannot stand in for a POST.
            exchange = record.exchange
            record = replace(
                record,
                exchange=replace(
                    exchange,
                    operation=Operation.LOOKUP,
                    result=replace(exchange.result, operation=Operation.LOOKUP),
                ),
            )
            broker["state"]["http_history"] = (*history[:-1], record)
        elif case == "unknown_response_version":
            broker["response"] = {"kind": "malformed-response", "version": 99}
        elif case == "extra_response_field":
            broker["response"] = {"kind": "malformed-response", "version": 1, "extra": True}
        elif case == "clock_prefix":
            decision["clocks"] = decision["clocks"][1:]
        elif case == "stop_prefix":
            decision["stops"] = (True, *decision["stops"])
        elif case == "bool_clock":
            decision["clocks"] = (True, *decision["clocks"][1:])
        elif case == "string_stop":
            decision["stops"] = ("False", *decision["stops"][1:])
        elif case == "outcome_extra":
            done["outcome"]["unexpected"] = True
        elif case == "state_extra":
            declaration["state"]["unexpected"] = True
        elif case == "handoff_regression":
            entry = decision["state"]["entries"][0]
            entry["handoff_at"] = None
        elif case == "unclaimed_declaration":
            declaration["state"]["entries"][0]["claimed"] = False
        else:
            start["args"] = (start["args"][0], True)

    reject_without_writes(s, rewrite(s, expected, mutate), monkeypatch)


@pytest.mark.parametrize("command", ["prepare", "refresh", "kill"])
def test_other_commands_reject_dispatch_specific_markers(tmp_path, monkeypatch, command):
    s = Setup(tmp_path / "other.sqlite3")
    if command == "prepare":
        callback, boundary = s.prepare, "PREPARED"
    else:
        binding, permit = s.ready()
        s.transport.script(submissions=(s.reply(binding),), lookups=(s.reply(binding),))
        if command == "refresh":
            s.core.dispatch(binding, permit)
            callback, boundary = lambda: s.core.refresh(binding), "BROKER"
        else:
            callback, boundary = lambda: s.core.set_kill_switch(True), "START"
    with monkeypatch.context() as m:
        fixture.interrupt(m, boundary, after=True)
        with pytest.raises(fixture.Crash):
            callback()
    expected = anchor(s)
    s.core.close()

    def mutate(rows):
        if command == "kill":
            rows.append(("PREPARED", {"decision": (1, "wrong", 0, True)}))
        else:
            rows[-1][1]["decision"] = (1, "wrong", 0, True)

    reject_without_writes(s, rewrite(s, expected, mutate), monkeypatch)


def test_single_declaration_cannot_impersonate_a_handoff_decision(tmp_path, monkeypatch):
    s, expected = interrupted_dispatch(tmp_path, monkeypatch, 1)

    def mutate(rows):
        rows[-1][1]["decision"] = (1, rows[-2][1]["args"][0], 0, True)

    reject_without_writes(s, rewrite(s, expected, mutate), monkeypatch)


@pytest.mark.parametrize("field", ["command", "state", "decision"])
def test_duplicate_serialized_keys_rejected_even_with_valid_chain(tmp_path, monkeypatch, field):
    s, expected = interrupted_dispatch(tmp_path, monkeypatch)
    with sqlite3.connect(s.path) as db:
        header = db.execute("SELECT payload FROM header").fetchone()[0]
        previous = hashlib.sha256(header.encode("ascii")).hexdigest()
        changed = False
        rows = db.execute("SELECT sequence,kind,payload FROM journal ORDER BY sequence").fetchall()
        for sequence, kind, encoded in rows:
            target = '"' + field + '":'
            if target in encoded and not changed:
                encoded = encoded.replace(target, target + "null," + target, 1)
                changed = True
            previous = _digest(previous, sequence, kind, encoded)
            db.execute(
                "UPDATE journal SET payload=?,digest=? WHERE sequence=?",
                (encoded, previous, sequence),
            )
        assert changed
    expected = replace(expected, journal_sha256=previous)
    reject_without_writes(s, expected, monkeypatch)


@pytest.mark.parametrize("duplicate", [False, True])
def test_start_only_dispatch_tail_keeps_original_handle_binding(tmp_path, monkeypatch, duplicate):
    s = Setup(tmp_path / "start.sqlite3")
    binding, permit = s.ready()
    if duplicate:
        s.transport.script(submissions=(s.reply(binding),))
        s.core.dispatch(binding, permit)
    with monkeypatch.context() as m:
        fixture.interrupt(m, "START", after=True)
        with pytest.raises(fixture.Crash):
            s.core.dispatch(binding, permit)
    expected = anchor(s)
    s.core.close()
    if duplicate:
        for _ in range(3):
            s.core = open_pinned(s, expected)
            assert s.core.inspect().kill_switch
            http.held(s.core.inspect())
            expected = anchor(s)
            s.core.close()
        assert len(s.transport.http_requests) == 1
    else:

        def mutate(rows):
            start = rows[-1][1]
            start["args"] = (start["args"][0], 99999)

        reject_without_writes(s, rewrite(s, expected, mutate), monkeypatch)
