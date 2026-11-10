"""Real fork probes run only in fresh, single-threaded subprocesses."""

import json
import os
import signal
import subprocess
import sys
from pathlib import Path

import pytest

FORK = pytest.mark.skipif(not hasattr(os, "fork"), reason="os.fork unavailable on this platform")


@pytest.fixture(autouse=True)
def offline(monkeypatch):
    from test_recovery_get import offline as traps

    traps.__wrapped__(monkeypatch)


# No inherited caller environment/credentials. Limit native numerical worker pools
# before importing the existing synthetic fixtures in the fresh interpreter.
ENV = {
    "PYTHONDONTWRITEBYTECODE": "1",
    "PYTHONNOUSERSITE": "1",
    "MPLBACKEND": "Agg",
    "MPLCONFIGDIR": "/tmp/alphaforge-matplotlib",
    "TZ": "UTC",
    "OPENBLAS_NUM_THREADS": "1",
    "OMP_NUM_THREADS": "1",
    "MKL_NUM_THREADS": "1",
    "VECLIB_MAXIMUM_THREADS": "1",
    "NUMEXPR_NUM_THREADS": "1",
}

PRELUDE = r"""
import json, os, signal, sqlite3, sys, threading, time
sys.path.insert(0, sys.argv[1])
from test_recovery_get import context, response, Clock
from alphaforge.paper.recovery_get import ControlledRecoveryGET
from alphaforge.paper.order_http_models import HTTPReply
from dataclasses import replace

def forbidden(*args, **kwargs):
    raise AssertionError("network / credentials / SQLite / POST forbidden")
import socket, http.client
from pathlib import Path
from alphaforge.verification import alpaca
from alphaforge.paper import order_http
from alphaforge.paper.order_http import PaperOrderHTTPTransport, PaperOrderHTTPClient
from alphaforge.paper.durable_execution import DurableExecutionCore
socket.create_connection = socket.socket.connect = socket.socket.connect_ex = forbidden
http.client.HTTPSConnection = forbidden
sqlite3.connect = forbidden
alpaca.load_credentials = forbidden
order_http._wire_exchange = PaperOrderHTTPTransport.exchange = forbidden
PaperOrderHTTPClient.submit = forbidden
DurableExecutionCore.open = DurableExecutionCore.open_pinned = forbidden
read_text, open_path = Path.read_text, Path.open

def guarded_read(path, *args, **kwargs):
    if path.name.startswith(".env"):
        forbidden()
    return read_text(path, *args, **kwargs)

def guarded_open(path, *args, **kwargs):
    if path.name.startswith(".env"):
        forbidden()
    return open_path(path, *args, **kwargs)
Path.read_text, Path.open = guarded_read, guarded_open
assert threading.active_count() == 1
c, clock = context(), Clock()
step = response(c)
if sys.argv[2] == "not_found":
    step = replace(step, reply=HTTPReply(404, b""))
parent_pid = os.getpid()
parent_thread = threading.get_ident()

def make():
    return ControlledRecoveryGET(c, (step,), clock=clock.utc, monotonic=clock.mono)

def reap(pid):
    deadline = time.monotonic() + 6
    while time.monotonic() < deadline:
        actual, status = os.waitpid(pid, os.WNOHANG)
        if actual:
            return status
        time.sleep(.01)
    os.kill(pid, signal.SIGKILL)
    os.waitpid(pid, 0)
    raise AssertionError("bounded fork child timed out")

def fork_value(operation):
    reader, writer = os.pipe()
    pid = os.fork()
    if pid == 0:
        os.close(reader)
        code = 0
        try:
            value = operation()
            value.update(child_pid=os.getpid(), parent_pid=parent_pid,
                         same_thread=threading.get_ident() == parent_thread)
            data = json.dumps(value).encode()
            assert len(data) < 4096
            os.write(writer, data)
        except BaseException:
            code = 81
        finally:
            os.close(writer)
        os._exit(code)
    os.close(writer)
    try:
        status = reap(pid)
        data = os.read(reader, 4096)
        assert os.WIFEXITED(status) and os.WEXITSTATUS(status) == 0, (status, data)
        return json.loads(data)
    finally:
        os.close(reader)
"""


def run_probe(body, outcome="observed"):
    process = subprocess.Popen(
        [sys.executable, "-c", PRELUDE + body, str(Path(__file__).parent), outcome],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        env=ENV,
        start_new_session=True,
    )
    try:
        stdout, stderr = process.communicate(timeout=20)
    except subprocess.TimeoutExpired:
        os.killpg(process.pid, signal.SIGKILL)  # Only this test's isolated process group.
        stdout, stderr = process.communicate(timeout=5)
        pytest.fail("isolated fork probe timed out: " + stderr + stdout)
    assert process.returncode == 0, stderr + stdout
    return json.loads(stdout)


@FORK
@pytest.mark.parametrize("outcome", ["observed", "not_found"])
def test_inherited_report_is_not_current_in_fork_child(outcome):
    value = run_probe(
        r"""
collector = make()
report = collector.collect()
assert collector.is_current(report, c)
child = fork_value(lambda: {"current": collector.is_current(report, c),
                            "outcome": report.outcome.value})
print(json.dumps({"child": child, "parent_current": collector.is_current(report, c)}))
""",
        outcome,
    )
    print(value)
    assert value["child"]["child_pid"] != value["child"]["parent_pid"]
    assert value["child"]["same_thread"]
    assert value["parent_current"]
    assert value["child"]["current"] is False


@FORK
@pytest.mark.parametrize("outcome", ["observed", "not_found"])
def test_fork_before_collect_rejects_inherited_collector_without_protocol_or_clocks(outcome):
    value = run_probe(
        r"""
collector = make()
def child_use():
    collector._clock = collector._mono = collector._build = forbidden
    report = collector.collect()
    return {"outcome": report.outcome.value, "proof": collector._proof,
            "used": collector._used, "current": collector.is_current(report, c)}
child = fork_value(child_use)
parent_report = collector.collect()
print(json.dumps({"child": child, "parent_outcome": parent_report.outcome.value,
                  "parent_current": collector.is_current(parent_report, c)}))
""",
        outcome,
    )
    assert value["child"]["outcome"] == "INVALID"
    assert value["child"]["proof"] is None and value["child"]["used"] is False
    assert value["child"]["current"] is False and value["parent_current"] is True
    assert value["parent_outcome"] == (
        "NOT_FOUND" if outcome == "not_found" else "OBSERVED_UNVERIFIED"
    )


@FORK
@pytest.mark.parametrize("outcome", ["observed", "not_found"])
def test_explicit_new_child_collector_does_not_adopt_parent_report(outcome):
    value = run_probe(
        r"""
import pickle
collector = make()
report = collector.collect()
report_bytes = pickle.dumps(report)  # Reports remain transferable unverified data.
def child_use():
    inherited = pickle.loads(report_bytes)
    fresh = make()
    before = fresh.is_current(inherited, c)
    own = fresh.collect()
    after = fresh.is_current(inherited, c)
    own_current = fresh.is_current(own, c)
    fresh.revoke()
    return {"before": before, "after": after, "own": own_current,
            "own_revoked": fresh.is_current(own, c), "pid_bound": fresh._process_id == os.getpid(),
            "parent_instance": collector._instance_id, "child_instance": fresh._instance_id,
            "authorized": own.trading_authorized, "authenticated": own.authenticated}
child = fork_value(child_use)
print(json.dumps({"child": child, "parent_current": collector.is_current(report, c)}))
""",
        outcome,
    )
    child = value["child"]
    assert child["before"] is child["after"] is False
    assert child["own"] and child["pid_bound"]
    assert not child["own_revoked"] and not child["authorized"] and not child["authenticated"]
    assert child["parent_instance"] != child["child_instance"]
    assert value["parent_current"]


@FORK
@pytest.mark.parametrize("outcome", ["observed", "not_found"])
def test_repeated_child_exits_do_not_change_parent_proof_or_revocation(outcome):
    value = run_probe(
        r"""
collector = make()
report = collector.collect()
before = (collector._proof, collector._instance_id, collector._process_id, collector._used)
children = []
for _ in range(3):
    def child_use():
        collector._clock = collector._mono = collector._build = forbidden
        try:
            collector.revoke()
        except ValueError:
            revoked_rejected = True
        else:
            revoked_rejected = False
        return {"current": collector.is_current(report, c),
                "collect": collector.collect().outcome.value, "revoked_rejected": revoked_rejected}
    children.append(fork_value(child_use))
    assert collector.is_current(report, c)
assert before == (collector._proof, collector._instance_id, collector._process_id, collector._used)
print(json.dumps({"children": children, "parent_current": collector.is_current(report, c),
                  "parent_revoked": collector._revoked}))
""",
        outcome,
    )
    assert value["parent_current"] and not value["parent_revoked"]
    assert len({c["child_pid"] for c in value["children"]}) == 3
    for child in value["children"]:
        assert not child["current"] and child["collect"] == "INVALID"
        assert child["revoked_rejected"]


@FORK
@pytest.mark.parametrize("invalidator", ["expiry", "revoke", "context", "tamper"])
def test_parent_invalidation_and_child_rejection_are_independent(invalidator):
    value = run_probe(
        r"""
collector = make()
report = collector.collect()
mode = """
        + repr(invalidator)
        + r"""
current_context = c
if mode == "expiry":
    from datetime import timedelta
    clock.advance(timedelta(seconds=20))
elif mode == "revoke":
    collector.revoke()
elif mode == "context":
    current_context = replace(c, owner_epoch=c.owner_epoch + 1)
else:
    object.__setattr__(report, "raw_sha256", "0" * 64)
assert not collector.is_current(report, current_context)
child = fork_value(lambda: {"current": collector.is_current(report, current_context)})
print(json.dumps({"child": child, "parent_current": collector.is_current(report, current_context)}))
"""
    )
    assert not value["parent_current"] and not value["child"]["current"]


@FORK
@pytest.mark.parametrize("outcome", ["observed", "not_found"])
@pytest.mark.parametrize(
    "boundary", ["mono_collect", "utc_collect", "report_collect", "context_current", "utc_current"]
)
def test_real_fork_during_operation_cannot_publish_or_return_current(boundary, outcome):
    value = run_probe(
        r"""
from alphaforge.paper import recovery_get as module
collector = make()
counts = {"lookups": 0}
lookup = PaperOrderHTTPClient.lookup
def counting(self, *args, **kwargs):
    counts["lookups"] += 1
    return lookup(self, *args, **kwargs)
PaperOrderHTTPClient.lookup = counting
mode = """
        + repr(boundary)
        + r"""
report = collector.collect() if mode.endswith("current") else None
reader, writer = os.pipe()
role = {"child": False, "pid": None, "done": False, "lookups_at_fork": None}
def split():
    if role["done"]:
        return
    role["done"] = True
    role["lookups_at_fork"] = counts["lookups"]
    pid = os.fork()
    if pid == 0:
        role["child"] = True
        os.close(reader)
    else:
        role["pid"] = pid
if mode == "mono_collect":
    def clock_hook():
        split()
        return clock.ns
    collector._mono = clock_hook
elif mode in ("utc_collect", "utc_current"):
    def clock_hook():
        split()
        return clock.at
    collector._clock = clock_hook
elif mode == "report_collect":
    original = module.RecoveryLookupReport
    def constructor(*args, **kwargs):
        value = original(*args, **kwargs)
        split()
        return value
    module.RecoveryLookupReport = constructor
else:
    original = module._context_copy
    def copy_context(*args, **kwargs):
        value = original(*args, **kwargs)
        split()
        return value
    module._context_copy = copy_context
if mode.endswith("current"):
    answer = collector.is_current(report, c)
    observed_outcome = report.outcome.value
else:
    report = collector.collect()
    answer = collector.is_current(report, c)
    observed_outcome = report.outcome.value
if role["child"]:
    value = {"current": answer, "outcome": observed_outcome, "pid": os.getpid(),
             "proof": collector._proof is not None,
             "post_fork_lookups": counts["lookups"] - role["lookups_at_fork"],
             "authorized": report.trading_authorized}
    os.write(writer, json.dumps(value).encode())
    os.close(writer)
    os._exit(0)
os.close(writer)
try:
    status = reap(role["pid"])
    child = json.loads(os.read(reader, 4096))
    assert os.WIFEXITED(status) and os.WEXITSTATUS(status) == 0
finally:
    os.close(reader)
assert collector.is_current(report, c)
print(json.dumps({"child": child, "parent_current": answer,
                  "parent_outcome": observed_outcome, "parent_pid": os.getpid()}))
""",
        outcome,
    )
    child = value["child"]
    assert child["pid"] != value["parent_pid"]
    assert not child["current"] and not child["authorized"]
    assert child["post_fork_lookups"] == 0
    if boundary.endswith("collect"):
        assert child["outcome"] == "INVALID" and not child["proof"]
    assert value["parent_current"]
    assert value["parent_outcome"] == (
        "NOT_FOUND" if outcome == "not_found" else "OBSERVED_UNVERIFIED"
    )


@pytest.mark.parametrize("operation", ["copy", "deepcopy", "pickle0", "pickle_highest", "reduce"])
def test_volatile_collector_cannot_be_serialized_as_currentness_preservation(operation):
    import pickle
    from copy import copy, deepcopy

    from test_recovery_get import setup

    c, _, collector = setup()
    report = collector.collect()
    operations = {
        "copy": lambda: copy(collector),
        "deepcopy": lambda: deepcopy(collector),
        "pickle0": lambda: pickle.dumps(collector, protocol=0),
        "pickle_highest": lambda: pickle.dumps(collector, protocol=pickle.HIGHEST_PROTOCOL),
        "reduce": collector.__reduce__,
    }
    with pytest.raises(TypeError):
        operations[operation]()
    assert collector.is_current(report, c)
    assert collector.is_current(
        pickle.loads(pickle.dumps(report)), c
    )  # Reports are data, not leases.


def test_process_identity_is_not_a_caller_input():
    from alphaforge.paper.recovery_get import ControlledRecoveryGET

    with pytest.raises(TypeError):
        ControlledRecoveryGET(process_id=os.getpid())
