"""Synthetic real-client acquisition under owned-session and side-effect traps."""

import hashlib
import json
import pickle
from copy import copy, deepcopy
from dataclasses import replace
from datetime import timedelta
from unittest.mock import Mock

import pytest
import test_alpaca_readonly as raw
import test_readiness as plans
from test_get_compatibility import success_responses
from test_recovery_get_process import FORK, run_probe
from test_recovery_get_threads import run_thread

from alphaforge.paper import get_compatibility as cli
from alphaforge.paper import live_get_session as module
from alphaforge.paper.alpaca_readonly import PaperHTTPTransport
from alphaforge.paper.codec import dumps
from alphaforge.paper.evidence_bridge import PaperEvidenceInputs, bridge_paper_observations
from alphaforge.paper.live_get_session import SingleMacPaperGETSession
from alphaforge.paper.readiness_models import EvidenceKind
from alphaforge.paper.readonly_models import (
    OrderSelection,
    PaperReadConfig,
    ReadErrorCode,
    ReadOnlyError,
)


@pytest.fixture(autouse=True)
def isolation(monkeypatch):
    from test_get_provenance import offline as traps

    traps.__wrapped__(monkeypatch)
    forbidden = Mock(side_effect=AssertionError("actual identity or credentials forbidden"))
    monkeypatch.setattr(cli, "load_identity", forbidden)
    monkeypatch.setattr(cli, "load_credentials", forbidden)


class Clock:
    def __init__(self):
        self.at, self.ns = raw.AT, 1_000_000_000_000

    def utc(self):
        return self.at

    def mono(self):
        return self.ns

    def advance(self, delta):
        self.at += delta
        self.ns += delta // timedelta(microseconds=1) * 1000


def setup(monkeypatch, responses=None, **config_changes):
    request, _, policy = plans.inputs.__wrapped__()
    clock = Clock()
    monkeypatch.setattr(module, "_utc_now", clock.utc)
    monkeypatch.setattr(module, "monotonic_ns", clock.mono)
    fake = raw.FakeTransport(*(success_responses() if responses is None else responses))
    monkeypatch.setattr(PaperHTTPTransport, "get", lambda self, req, config: fake.get(req, config))
    config = PaperReadConfig(
        enabled=True, credentials=raw.CREDS, account_id=raw.ACCOUNT, **config_changes
    )
    session = SingleMacPaperGETSession(config, request, policy, allow_paper_get=True)
    return session, fake, clock, request, policy


def test_default_offline_never_inspects_inputs_clocks_or_backend(monkeypatch):
    forbidden = Mock(side_effect=AssertionError("no offline IO or clock"))
    monkeypatch.setattr(module, "_utc_now", forbidden)
    monkeypatch.setattr(module, "monotonic_ns", forbidden)
    monkeypatch.setattr(module, "PaperHTTPTransport", forbidden)
    session = SingleMacPaperGETSession(object(), object(), object())
    for action in (session.collect, lambda: session.consume(object())):
        with pytest.raises(ReadOnlyError) as error:
            action()
        assert error.value.code is ReadErrorCode.OFFLINE
    forbidden.assert_not_called()


def test_actual_owned_capture_and_direct_bridge_consumer(monkeypatch):
    session, fake, _, request, policy = setup(monkeypatch)
    seen = []

    def bridge(*args, **kwargs):
        seen.append(args)
        return bridge_paper_observations(*args, **kwargs)

    monkeypatch.setattr(module, "bridge_paper_observations", bridge)
    handle = session.collect()
    assert type(handle) is object and len(fake.calls) == 7 and not seen
    receipts = tuple(session._receipts)
    report = session.consume(handle)
    assert len(fake.calls) == 7 and len(seen) == 1  # Verification never recollects.
    assert report.outcome.value == "INDETERMINATE" and not report.trading_authorized
    assert seen[0][0] == request and seen[0][2] == policy
    assert seen[0][1].source.kind is EvidenceKind.IMPORTED_UNVERIFIED
    assert seen[0][1].remote.orders_complete
    assert all(getattr(seen[0][1], name) is None for name in cli.MISSING)
    assert receipts[0].body == raw.encoded(raw.account())
    assert hashlib.sha256(receipts[0].body).hexdigest() == session._remote.account.page_hashes[0]
    assert all(r.status == 200 and r.started_at <= r.completed_at for r in receipts)
    assert all(r.started_ns <= r.completed_ns for r in receipts)
    assert all(r.request.method == "GET" for r in receipts)
    orders = [r for r in receipts if r.request.endpoint.value == "/v2/orders"]
    assert len(orders) == 1 and orders[0].request.query.status is OrderSelection.OPEN
    assert orders[0].request.parameters() == {
        "status": "open",
        "limit": "500",
        "direction": "asc",
        "nested": "false",
    }
    with pytest.raises(ReadOnlyError):
        session.consume(handle)
    with pytest.raises(ReadOnlyError):
        session.collect()
    for secret in (raw.CREDS.key, raw.CREDS.secret, raw.ACCOUNT, "2000.01"):
        assert secret not in repr(session) + repr(handle) + report.to_json()
    session.close()
    session.close()
    assert not session._receipts and session._config is None


@pytest.mark.parametrize(
    "replacement", ["report", "copy", "deepcopy", "pickle", "hash", "dict", "none"]
)
def test_external_or_copied_data_cannot_recreate_source_ownership(monkeypatch, replacement):
    session, _, clock, request, policy = setup(monkeypatch)
    handle = session.collect()
    imported = bridge_paper_observations(
        request,
        PaperEvidenceInputs(session._remote, None, None, None, None, None, None, None),
        policy,
        evaluated_at=clock.at,
    )
    values = {
        "report": deepcopy(imported),
        "copy": copy(handle),
        "deepcopy": deepcopy(handle),
        "pickle": pickle.loads(pickle.dumps(handle)),
        "hash": "a" * 64,
        "dict": {"authenticated": True, "source": "alpaca-paper"},
        "none": None,
    }
    with pytest.raises(ReadOnlyError):
        session.consume(values[replacement])
    assert not session._consumed
    assert session.consume(handle).outcome.value == "INDETERMINATE"


def test_original_input_mutation_cannot_replace_owned_credential_or_assessment(monkeypatch):
    _, fake, _, request, policy = setup(monkeypatch)
    config = PaperReadConfig(enabled=True, credentials=deepcopy(raw.CREDS), account_id=raw.ACCOUNT)
    owner = SingleMacPaperGETSession(config, request, policy, allow_paper_get=True)
    vars(config.credentials)["key"] = "REPLACED-SYNTHETIC-KEY"
    vars(request.intent.request)["quantity"] = 99
    vars(policy)["version"] = "changed-by-caller"
    observed = []

    def get(self, req, cfg):
        observed.append(cfg.credentials.key)
        return fake.get(req, cfg)

    monkeypatch.setattr(PaperHTTPTransport, "get", get)
    result = owner.consume(owner.collect())
    assert result.outcome.value == "INDETERMINATE"
    assert observed == [raw.CREDS.key] * 7
    assert owner._request.intent.request.quantity != 99 and owner._policy.version != policy.version


def test_candidate_handle_is_not_published_after_delayed_collection_verification(monkeypatch):
    session, _, clock, _, _ = setup(monkeypatch)
    original = session._verify

    def delayed():
        original()
        clock.advance(timedelta(seconds=5))

    session._verify = delayed
    with pytest.raises(ReadOnlyError):
        session.collect()
    assert session._handle is None and session._revoked


def test_total_acquisition_span_includes_network_wait(monkeypatch):
    session, fake, clock, _, _ = setup(monkeypatch)

    def delayed(self, request, config):
        value = fake.get(request, config)
        clock.advance(timedelta(seconds=1))
        return value

    monkeypatch.setattr(PaperHTTPTransport, "get", delayed)
    with pytest.raises(ReadOnlyError):
        session.collect()
    assert session._revoked and session._handle is None and len(fake.calls) <= 5


def test_opening_clock_sampling_delay_counts_toward_lifetime(monkeypatch):
    _, fake, clock, request, policy = setup(monkeypatch)
    reads = iter((clock.ns, clock.ns + 5_000_000_000))
    monkeypatch.setattr(module, "monotonic_ns", lambda: next(reads))
    config = PaperReadConfig(enabled=True, credentials=raw.CREDS, account_id=raw.ACCOUNT)
    with pytest.raises(ReadOnlyError) as error:
        SingleMacPaperGETSession(config, request, policy, allow_paper_get=True)
    assert error.value.code is ReadErrorCode.CLOCK and not fake.calls


def test_total_retained_response_bytes_are_bounded(monkeypatch):
    from alphaforge.paper.alpaca_readonly import MAX_RESPONSE_BYTES

    large = raw.encoded(raw.account()).ljust(MAX_RESPONSE_BYTES, b" ")
    values = [(200, large), (200, large), [], (200, large), (200, large), [], (200, large)]
    session, _, _, _, _ = setup(monkeypatch, values)
    with pytest.raises(ReadOnlyError):
        session.collect()
    assert session._revoked and not session._receipts


@pytest.mark.parametrize(
    "argument", ["client", "transport", "report", "source", "context_sha256", "session_id"]
)
def test_no_public_substitution_inputs(argument):
    with pytest.raises(TypeError):
        SingleMacPaperGETSession(**{argument: object()})


@pytest.mark.parametrize("kind", ["copy", "deepcopy", "pickle", "reduce"])
def test_session_cannot_transfer_through_copy_or_serialization(monkeypatch, kind):
    session, _, _, _, _ = setup(monkeypatch)
    with pytest.raises(TypeError):
        {
            "copy": copy,
            "deepcopy": deepcopy,
            "pickle": pickle.dumps,
            "reduce": lambda value: value.__reduce__(),
        }[kind](session)
    assert session.consume(session.collect()).outcome.value == "INDETERMINATE"


@pytest.mark.parametrize(
    "response",
    [
        raw.account(id=raw.ASSET),
        (401, b"PRIVATE"),
        (403, b"PRIVATE"),
        (302, b"PRIVATE"),
        (503, b"PRIVATE"),
        (200, b"{"),
        (200, raw.encoded({"key": raw.CREDS.key})),
    ],
)
def test_failed_account_or_response_never_publishes_handle(monkeypatch, response):
    session, fake, _, _, _ = setup(monkeypatch, [response])
    with pytest.raises(ReadOnlyError) as error:
        session.collect()
    assert len(fake.calls) == 1 and session._handle is None and session._revoked
    assert not session._receipts and "PRIVATE" not in str(error.value)
    with pytest.raises(ReadOnlyError):
        session.collect()


def test_complete_pages_are_observed_and_missing_page_is_not_empty_success(monkeypatch):
    responses = [
        raw.account(),
        raw.account(),
        [raw.order(10)],
        [raw.order(11)],
        [],
        raw.account(),
        raw.account(),
        [],
        raw.account(),
    ]
    session, fake, _, _, _ = setup(monkeypatch, responses, page_size=1)
    report = session.consume(session.collect())
    assert report.outcome.value == "BLOCKED"
    queries = [r.parameters() for r in fake.calls if r.endpoint.value == "/v2/orders"]
    assert [q.get("after_order_id") for q in queries] == [
        None,
        raw.order(10)["id"],
        raw.order(11)["id"],
    ]
    session, _, _, _, _ = setup(monkeypatch, responses[:3], page_size=1, max_pages=1)
    with pytest.raises(ReadOnlyError) as error:
        session.collect()
    assert error.value.code is ReadErrorCode.PAGINATION and session._handle is None


@pytest.mark.parametrize("kind", ["duplicate", "closed", "positions", "changed_account"])
def test_conflicting_scope_or_observation_fails_closed(monkeypatch, kind):
    responses = list(success_responses())
    if kind == "duplicate":
        responses[2] = [raw.order(), raw.order()]
    elif kind == "closed":
        responses[2] = [raw.order(status="canceled")]
    elif kind == "positions":
        responses[5] = [raw.position(symbol="UNKNOWN")]
    else:
        responses[3] = raw.account(cash="1999.00")
    session, _, _, _, _ = setup(monkeypatch, responses)
    with pytest.raises(ReadOnlyError):
        session.collect()
    assert session._handle is None and not session._receipts


@pytest.mark.parametrize("delta,valid", [(-1, True), (0, False), (1, False)])
def test_exclusive_session_expiration(monkeypatch, delta, valid):
    session, _, clock, _, _ = setup(monkeypatch)
    handle = session.collect()
    clock.advance(timedelta(seconds=5, microseconds=delta))
    if valid:
        assert session.consume(handle).outcome.value == "INDETERMINATE"
    else:
        with pytest.raises(ReadOnlyError):
            session.consume(handle)
        assert session._revoked


@pytest.mark.parametrize("kind", ["utc", "mono", "frozen_utc", "bad_datetime"])
def test_clock_rollback_and_ambiguity_invalidate_session(monkeypatch, kind):
    session, _, clock, _, _ = setup(monkeypatch)
    handle = session.collect()
    if kind == "utc":
        clock.at -= timedelta(microseconds=1)
    elif kind == "mono":
        clock.ns -= 1
    elif kind == "frozen_utc":
        clock.ns += 5_000_000_000
    else:
        session._clock = lambda: clock.at.replace(tzinfo=None)
    with pytest.raises(ReadOnlyError):
        session.consume(handle)
    assert session._revoked and session._handle is None


def test_revocation_and_context_replacement_are_not_restored_by_a_new_session(monkeypatch):
    old, _, _, _, _ = setup(monkeypatch)
    handle = old.collect()
    new, _, _, _, _ = setup(monkeypatch)
    with pytest.raises(ReadOnlyError):
        new.consume(handle)
    old.revoke()
    with pytest.raises(ReadOnlyError):
        old.consume(handle)
    assert new.consume(new.collect()).outcome.value == "INDETERMINATE"


@pytest.mark.parametrize("mutation", ["credential", "account", "policy", "body", "ticks", "remote"])
def test_retained_context_or_source_changes_are_not_certified_by_hashes(monkeypatch, mutation):
    session, _, _, _, _ = setup(monkeypatch)
    handle = session.collect()
    if mutation == "credential":
        session._config = replace(session._config, credentials=deepcopy(raw.CREDS))
    elif mutation == "account":
        session._config = replace(session._config, account_id=raw.ASSET)
    elif mutation == "policy":
        session._policy = replace(session._policy, version="changed")
    elif mutation == "body":
        session._receipts[0] = replace(
            session._receipts[0], body=raw.encoded(raw.account(cash="0"))
        )
    elif mutation == "ticks":
        session._ticks.append(raw.AT)
    else:
        session._remote = replace(session._remote, orders_complete=False)
    with pytest.raises(ReadOnlyError):
        session.consume(handle)
    assert session._revoked


@pytest.mark.parametrize("event", ["revoke", "expiry", "interrupt"])
def test_final_gate_covers_bridge_work_and_no_partial_result_escapes(monkeypatch, event):
    session, _, clock, _, _ = setup(monkeypatch)
    handle = session.collect()

    def bridge(*args, **kwargs):
        result = bridge_paper_observations(*args, **kwargs)
        if event == "revoke":
            session.revoke()
        elif event == "expiry":
            clock.advance(timedelta(seconds=5))
        else:
            raise KeyboardInterrupt
        return result

    monkeypatch.setattr(module, "bridge_paper_observations", bridge)
    with pytest.raises(ReadOnlyError):
        session.consume(handle)
    assert session._handle is None and session._consumed


def test_final_gate_covers_context_hash_work_before_sampling(monkeypatch):
    session, _, clock, _, _ = setup(monkeypatch)
    handle = session.collect()
    original = session._context_live
    calls = []

    def delayed():
        original()
        calls.append(1)
        if len(calls) == 2:
            clock.advance(timedelta(seconds=5))

    # First check is verification entry, second is terminal consumption validation.
    session._context_live = delayed
    with pytest.raises(ReadOnlyError):
        session.consume(handle)


@pytest.mark.parametrize("error", [TimeoutError("PRIVATE"), KeyboardInterrupt()])
def test_interrupted_acquisition_consumes_attempt_without_handle(monkeypatch, error):
    session, _, _, _, _ = setup(monkeypatch)

    def fail(*args):
        raise error

    monkeypatch.setattr(PaperHTTPTransport, "get", fail)
    with pytest.raises(ReadOnlyError) as caught:
        session.collect()
    assert "PRIVATE" not in str(caught.value) and session._used and session._handle is None


def test_thread_exit_and_equal_numeric_id_do_not_transfer_handle(monkeypatch):
    session, _, _, _, _ = setup(monkeypatch)
    handle = session.collect()

    def foreign():
        with pytest.raises(ReadOnlyError):
            session.consume(handle)
        with pytest.raises(ReadOnlyError):
            session.revoke()

    run_thread(foreign)
    assert session.consume(handle).outcome.value == "INDETERMINATE"

    def creator():
        owner, _, _, _, _ = setup(monkeypatch)
        return owner, owner.collect()

    first, (owner, token) = run_thread(creator)
    later, _ = run_thread(lambda: pytest.raises(ReadOnlyError, owner.consume, token))
    assert first is not later and not first.is_alive()


@FORK
def test_fork_inherited_handle_rejects_and_explicit_new_child_is_independent():
    value = run_probe(r"""
import test_alpaca_readonly as raw
import test_readiness as plans
from test_get_compatibility import success_responses
from alphaforge.paper import live_get_session as module
from alphaforge.paper.alpaca_readonly import PaperHTTPTransport
from alphaforge.paper.readonly_models import PaperReadConfig, ReadOnlyError
module._utc_now = lambda: raw.AT
module.monotonic_ns = lambda: 1000000000000
request, _, policy = plans.inputs.__wrapped__()
config = PaperReadConfig(enabled=True, credentials=raw.CREDS, account_id=raw.ACCOUNT)
def create():
    fake = raw.FakeTransport(*success_responses())
    PaperHTTPTransport.get = lambda self,r,c: fake.get(r,c)
    return module.SingleMacPaperGETSession(config,request,policy,allow_paper_get=True)
session = create()
handle = session.collect()
def child_use():
    try:session.consume(handle)
    except ReadOnlyError:denied = True
    else:denied = False
    new = create()
    own = new.collect()
    try:new.consume(handle)
    except ReadOnlyError:replacement_denied = True
    else:replacement_denied = False
    result = new.consume(own)
    return {"denied":denied,"replacement_denied":replacement_denied,
            "own":result.outcome.value,"authorized":result.trading_authorized}
child = fork_value(child_use)
print(json.dumps({"child":child,"parent":session.consume(handle).outcome.value}))
""")
    assert value["child"]["denied"] and value["child"]["replacement_denied"]
    assert value["child"]["own"] == value["parent"] == "INDETERMINATE"
    assert not value["child"]["authorized"]


def test_cli_owned_session_is_a_concrete_consumer_and_default_is_offline(
    monkeypatch, tmp_path, capsys
):
    assert cli.main(["--owned-session"]) == 0
    assert json.loads(capsys.readouterr().out)["mode"] == "OFFLINE"
    _, fake, _, request, policy = setup(monkeypatch)
    path = tmp_path / "assessment.json"

    class FixedUTC:
        @staticmethod
        def now(tz):
            return raw.AT

    monkeypatch.setattr(cli, "datetime", FixedUTC)
    path.write_text(dumps((request.intent, raw.AT + timedelta(minutes=1), policy)))
    monkeypatch.setattr(cli, "load_identity", lambda: raw.ACCOUNT)
    monkeypatch.setattr(cli, "load_credentials", lambda: raw.CREDS)
    seen = []
    consume = SingleMacPaperGETSession.consume

    def spy(self, handle):
        seen.append(handle)
        return consume(self, handle)

    monkeypatch.setattr(SingleMacPaperGETSession, "consume", spy)
    assert (
        cli.main(
            [
                "--allow-paper-get",
                "--owned-session",
                "--paper-host",
                "paper-api.alpaca.markets",
                "--assessment-file",
                str(path),
            ]
        )
        == 0
    )
    output = capsys.readouterr().out
    public = json.loads(output)
    assert public["status"] == "COMPATIBILITY_CHECKED" and len(fake.calls) == 7 and len(seen) == 1
    assert public["readiness"] == "INDETERMINATE" and not public["trading_authorized"]
    assert not public["reconciled"] and not public["atomic"]
    assert raw.CREDS.secret not in output and raw.ACCOUNT not in output


def test_owned_market_combination_fails_before_credentials(capsys):
    assert (
        cli.main(
            [
                "--allow-paper-get",
                "--owned-session",
                "--include-market-evidence",
                "--paper-host",
                "paper-api.alpaca.markets",
                "--assessment-file",
                "absent.json",
                "--quote-feed",
                "iex",
            ]
        )
        == 2
    )
    assert json.loads(capsys.readouterr().out)["status"] == "FAILED"
