"""Synthetic, non-authorizing order-recovery observations and adversarial currentness."""

import hashlib
import json
import sqlite3
from dataclasses import replace
from datetime import timedelta
from decimal import Decimal
from unittest.mock import Mock

import pytest
import test_order_http as wire

from alphaforge.paper import recovery_get as module
from alphaforge.paper.durable_execution import DurableExecutionCore, ExecutionBinding
from alphaforge.paper.order_http import PaperOrderHTTPClient
from alphaforge.paper.order_http_models import (
    PAPER_ORIGIN,
    HTTPCode,
    HTTPFault,
    HTTPReply,
    Operation,
    OrderHTTPRequest,
)
from alphaforge.paper.readonly_models import RemoteOrderStatus
from alphaforge.paper.recovery_get import ControlledRecoveryGET, context_fingerprint
from alphaforge.paper.recovery_get_models import (
    RecoveryGETResponse,
    RecoveryLookupContext,
    RecoveryLookupReport,
    validate_report,
)
from alphaforge.paper.recovery_get_models import RecoveryOutcome as O

ORIGINAL_SQLITE_CONNECT = sqlite3.connect


@pytest.fixture(autouse=True)
def offline(monkeypatch):
    wire.offline.__wrapped__(monkeypatch)

    def forbidden(*args, **kwargs):
        pytest.fail("database access / recovery forbidden")

    monkeypatch.setattr(sqlite3, "connect", forbidden)
    monkeypatch.setattr(DurableExecutionCore, "open", forbidden)
    monkeypatch.setattr(DurableExecutionCore, "open_pinned", forbidden)


class Clock:
    def __init__(self):
        self.at, self.ns = wire.T, 100_000_000_000

    def utc(self):
        return self.at

    def mono(self):
        return self.ns

    def advance(self, span):
        self.at += span
        self.ns += span // timedelta(microseconds=1) * 1000


def context(**changes):
    c = RecoveryLookupContext(
        1,
        "alpaca-paper",
        PAPER_ORIGIN,
        wire.ACCOUNT,
        "synthetic-key-context",
        1,
        "lookup-session-1",
        wire.T - timedelta(seconds=1),
        wire.T + timedelta(seconds=30),
        wire.T + timedelta(seconds=25),
        timedelta(seconds=20),
        timedelta(seconds=3),
        wire.order(),
        wire.BROKER,
        "local-order-1",
        ExecutionBinding(wire.ACCOUNT, "a" * 32, "/synthetic/canonical.sqlite3"),
        "owner-1",
        3,
        12,
        "1" * 64,
        12,
        "2" * 64,
        4,
    )
    return replace(c, **changes) if changes else c


def response(c, **changes):
    body = json.dumps(wire.response(**{"account_id": c.expected_account_id, **changes})).encode()
    return RecoveryGETResponse(
        1,
        context_fingerprint(c),
        "reply-1",
        OrderHTTPRequest(Operation.LOOKUP, c.order),
        HTTPReply(200, body),
    )


def setup(c=None, step=None):
    c, clock = c or context(), Clock()
    step = response(c) if step is None else step
    collector = ControlledRecoveryGET(c, (step,), clock=clock.utc, monotonic=clock.mono)
    return c, clock, collector


def test_default_does_not_touch_clocks_protocol_or_credentials(monkeypatch):
    forbidden = Mock(side_effect=AssertionError("must remain offline"))
    monkeypatch.setattr(PaperOrderHTTPClient, "__init__", forbidden)
    report = ControlledRecoveryGET(clock=forbidden, monotonic=forbidden).collect()
    assert report.outcome is O.OFFLINE and report.observation is None
    assert not report.authenticated and not report.trading_authorized
    assert not report.durably_confirmed and not report.retry_authorized
    forbidden.assert_not_called()


def test_exact_matching_lookup_and_non_authority():
    c, clock, collector = setup()
    report = collector.collect()
    assert report.outcome is O.OBSERVED_UNVERIFIED
    assert report.request == OrderHTTPRequest(Operation.LOOKUP, c.order)
    assert report.request.method == "GET" and report.request.body is None
    assert (
        report.request.target
        == "/v2/orders:by_client_order_id?client_order_id=af-offline-wire-test"
    )
    assert report.observation.order_id == wire.BROKER
    assert report.observation.quantity == Decimal(3)
    assert report.observation.timestamps == tuple(
        (name, wire.response()[name]) for name, _ in report.observation.timestamps
    )
    assert report.raw_sha256 == hashlib.sha256(response(c).reply.body).hexdigest()
    assert report.started_at == report.completed_at == wire.T
    assert report.monotonic_started_ns == report.monotonic_completed_ns == clock.ns
    assert collector.is_current(report, c)
    assert collector.collect().outcome is O.INVALID
    assert collector.is_current(report, c)  # A failed repeat does not create/retry an observation.
    with pytest.raises(TypeError):
        bool(report)
    public = json.loads(report.to_json())
    assert public["previous_post_disposition"] == "UNKNOWN"
    assert public["durable_recovery_complete"] is False
    assert all(
        public[k] is False
        for k in ("authenticated", "trading_authorized", "durably_confirmed", "retry_authorized")
    )
    assert all(
        secret not in report.to_json() + repr(report)
        for secret in (
            c.expected_account_id,
            c.order.client_order_id,
            wire.BROKER,
            c.database.path,
            "87.50",
        )
    )


@pytest.mark.parametrize(
    "field,value",
    [
        ("account_id", wire.ASSET),
        ("client_order_id", "other-order"),
        ("id", wire.ASSET),
        ("asset_id", wire.BROKER),
        ("symbol", "QQQ"),
        ("side", "sell"),
        ("qty", "4"),
        ("limit_price", "88.00"),
        ("type", "market"),
        ("time_in_force", "gtc"),
        ("extended_hours", True),
        ("order_class", "bracket"),
        ("order_class", ""),
        ("replaced_by", wire.ASSET),
        ("notional", "100"),
        ("status", "new-unknown-status"),
        ("filled_avg_price", "NaN"),
        ("qty", "Infinity"),
    ],
)
def test_mismatching_unsupported_fields_fail_closed(field, value):
    c = context()
    c, _, collector = setup(c, response(c, **{field: value}))
    report = collector.collect()
    assert report.outcome is O.INVALID
    assert report.observation is None and not collector.is_current(report, c)
    assert not report.authenticated and not report.trading_authorized
    assert report.response.body == response(c, **{field: value}).reply.body


def test_missing_account_is_not_inferred_from_order_or_credentials():
    c = context()
    step = replace(response(c), reply=wire.reply())  # Vendor shape without account_id.
    c, _, collector = setup(c, step)
    report = collector.collect()
    assert report.outcome is O.INCOMPLETE and report.observation is None
    assert report.raw_sha256 == hashlib.sha256(step.reply.body).hexdigest()
    assert not collector.is_current(report, c)


@pytest.mark.parametrize(
    "status,outcome",
    [
        (404, O.NOT_FOUND),
        (429, O.INCOMPLETE),
        (500, O.INCOMPLETE),
        (503, O.INCOMPLETE),
        (401, O.INCOMPLETE),
        (403, O.INCOMPLETE),
        (302, O.INVALID),
        (422, O.INCOMPLETE),
    ],
)
def test_http_failure_semantics_never_authorize_resend(status, outcome):
    c = context()
    step = replace(response(c), reply=HTTPReply(status, b"synthetic-error-diagnostic"))
    c, _, collector = setup(c, step)
    report = collector.collect()
    assert report.outcome is outcome and report.observation is None
    assert collector.is_current(report, c) is (status == 404)
    assert not report.retry_authorized and not report.durably_confirmed
    assert json.loads(report.to_json())["previous_post_disposition"] == "UNKNOWN"
    assert collector.collect().outcome is O.INVALID


@pytest.mark.parametrize("code", [HTTPCode.TIMEOUT, HTTPCode.CONNECTION, HTTPCode.TLS])
@pytest.mark.parametrize("sent", [True, False])
def test_fault_does_not_describe_previous_post(code, sent):
    c = context()
    c, _, collector = setup(c, replace(response(c), reply=HTTPFault(code, sent)))
    report = collector.collect()
    assert report.outcome is O.INCOMPLETE
    assert report.wire_code is code and report.response == HTTPFault(code, sent)
    assert report.observation is None and report.raw_sha256 is None
    assert not collector.is_current(report, c) and not report.retry_authorized


@pytest.mark.parametrize("body", [b"not json", b"{}", b"[]", b'{"id":1,"id":2}', b"NaN"])
def test_malformed_json_retained_but_not_published_as_observed(body):
    c = context()
    c, _, collector = setup(c, replace(response(c), reply=HTTPReply(200, body)))
    report = collector.collect()
    assert report.outcome is O.INVALID and report.observation is None
    assert report.response.body == body and report.raw_sha256 == hashlib.sha256(body).hexdigest()
    assert not collector.is_current(report, c)


@pytest.mark.parametrize(
    "status,quantity,average",
    [
        ("partially_filled", "1", "87.00"),
        ("filled", "3", "87.00"),
        ("pending_cancel", "1", "87.00"),
        ("canceled", "1", "87.00"),
        ("expired", "0", None),
        ("rejected", "0", None),
    ],
)
def test_terminal_and_partial_facts_remain_unverified_only(status, quantity, average):
    c = context()
    before = (c.order, c.database, c.journal_sequence, c.journal_sha256, c.checkpoint_sha256)
    c, _, collector = setup(
        c, response(c, status=status, filled_qty=quantity, filled_avg_price=average)
    )
    report = collector.collect()
    assert report.outcome is O.OBSERVED_UNVERIFIED
    assert report.observation.status is RemoteOrderStatus(status)
    assert report.observation.filled_quantity == Decimal(quantity)
    assert before == (
        c.order,
        c.database,
        c.journal_sequence,
        c.journal_sha256,
        c.checkpoint_sha256,
    )
    assert collector.is_current(report, c)
    assert not report.durably_confirmed and not report.trading_authorized


@pytest.mark.parametrize(
    "field,value",
    [
        ("credential_context_id", "changed-credential"),
        ("credential_epoch", 2),
        ("session_id", "other-session"),
        ("owner_id", "other-owner"),
        ("owner_epoch", 4),
        ("journal_sequence", 13),
        ("journal_sha256", "3" * 64),
        ("checkpoint_revision", 13),
        ("checkpoint_sha256", "3" * 64),
        ("account_revision", 5),
        ("local_order_id", "another-local-order"),
    ],
)
def test_independent_current_context_changes_invalidate_report(field, value):
    c, _, collector = setup()
    report = collector.collect()
    assert collector.is_current(report, c)
    assert not collector.is_current(report, replace(c, **{field: value}))
    assert collector.is_current(report, c)


def test_same_client_order_id_in_other_database_never_reuses_report():
    c, _, collector = setup()
    report = collector.collect()
    other = replace(
        c, database=replace(c.database, database_id="b" * 32, path="/synthetic/other.sqlite3")
    )
    assert other.order.client_order_id == c.order.client_order_id
    assert not collector.is_current(report, other)
    _, _, restarted = setup(c)
    assert not restarted.is_current(report, c)
    restarted.collect()
    assert not restarted.is_current(report, c)


@pytest.mark.parametrize(
    "span,valid",
    [
        (timedelta(seconds=20) - timedelta(microseconds=1), True),
        (timedelta(seconds=20), False),
        (timedelta(seconds=20, microseconds=1), False),
    ],
)
def test_exact_currentness_expiry(span, valid):
    c, clock, collector = setup()
    report = collector.collect()
    clock.advance(span)
    assert collector.is_current(report, c) is valid


def test_expiry_uses_monotonic_even_if_utc_clock_stops():
    c, clock, collector = setup()
    report = collector.collect()
    clock.ns += 20_000_000_000
    assert not collector.is_current(report, c)


def test_revocation_is_local_irreversible_and_non_authorizing():
    c, _, collector = setup()
    report = collector.collect()
    collector.revoke()
    collector.revoke()
    assert not collector.is_current(report, c)
    assert collector.collect().outcome is O.REVOKED
    assert not report.authenticated and not report.trading_authorized


def forge(value, **changes):
    candidate = object.__new__(type(value))
    vars(candidate).update(vars(value))
    vars(candidate).update(changes)
    return candidate


@pytest.mark.parametrize(
    "field,value",
    [
        ("schema_version", True),
        ("schema_version", 2),
        ("credential_epoch", True),
        ("owner_epoch", 0),
        ("account_revision", False),
        ("journal_sequence", -1),
        ("paper_origin", "https://api.alpaca.markets"),
        ("paper_origin", "http://paper-api.alpaca.markets"),
        ("paper_origin", "https://paper-api.alpaca.markets@evil.invalid"),
        ("environment", "live"),
        ("journal_sha256", "not-a-hash"),
        ("registered_at", ("datetime", wire.T.isoformat())),
        ("expires_at", wire.T.replace(tzinfo=None)),
        ("credential_expires_at", "2026-11-12T16:00:00Z"),
        ("max_collection_span", timedelta(0)),
    ],
)
def test_invalid_context_graph_never_reaches_lookup(monkeypatch, field, value):
    c = context()
    step = response(c)
    bad = forge(c, **{field: value})
    clock = Clock()
    lookup = Mock(side_effect=AssertionError("invalid context reached protocol"))
    monkeypatch.setattr(PaperOrderHTTPClient, "lookup", lookup)
    collector = ControlledRecoveryGET(bad, (step,), clock=clock.utc, monotonic=clock.mono)
    report = collector.collect()
    assert report.outcome is O.INVALID and report.context is None
    assert not collector.is_current(report, bad)
    lookup.assert_not_called()


@pytest.mark.parametrize(
    "mutation",
    ["origin", "method", "query", "client", "context", "version", "duplicate", "missing"],
)
def test_script_binding_scope_and_exact_single_response(monkeypatch, mutation):
    c, clock = context(), Clock()
    step = response(c)
    if mutation == "origin":
        step = forge(step, request=forge(step.request, origin="https://evil.invalid"))
    elif mutation == "method":
        step = forge(step, request=OrderHTTPRequest(Operation.SUBMIT, c.order))
    elif mutation == "query":
        step = forge(step, request=forge(step.request, parameters=(("side", "sell"),)))
    elif mutation == "client":
        step = replace(
            step,
            request=OrderHTTPRequest(
                Operation.LOOKUP, replace(c.order, client_order_id="different")
            ),
        )
    elif mutation == "context":
        step = replace(step, context_sha256="0" * 64)
    elif mutation == "version":
        step = forge(step, schema_version=True)
    steps = () if mutation == "missing" else (step, step) if mutation == "duplicate" else (step,)
    collector = ControlledRecoveryGET(c, steps, clock=clock.utc, monotonic=clock.mono)
    report = collector.collect()
    assert report.outcome is (O.INCOMPLETE if mutation == "missing" else O.INVALID)
    assert report.observation is None and not collector.is_current(report, c)


@pytest.mark.parametrize(
    "mutation",
    [
        "amount",
        "enum",
        "clock_tuple",
        "context",
        "findings",
        "outcome",
        "digest",
        "body_and_digest",
        "request",
        "extra",
        "missing",
        "wrong_type",
    ],
)
def test_mutated_reports_are_rejected_without_trusting_candidate_hashes(mutation):
    c, _, collector = setup()
    report = collector.collect()
    if mutation == "amount":
        bad = forge(report, observation=forge(report.observation, filled_quantity=True))
    elif mutation == "enum":
        bad = forge(report, outcome=report.outcome.value)
    elif mutation == "clock_tuple":
        bad = forge(report, expires_at=("datetime", report.expires_at.isoformat()))
    elif mutation == "context":
        bad = forge(report, context=replace(report.context, credential_epoch=2))
    elif mutation == "findings":
        bad = forge(report, findings=())
    elif mutation == "outcome":
        bad = forge(report, outcome=O.NOT_FOUND)
    elif mutation == "digest":
        bad = forge(report, raw_sha256="0" * 64)
    elif mutation == "body_and_digest":
        new = response(c, newly_forged_provider_field="claimed")
        bad = forge(
            report, response=new.reply, raw_sha256=hashlib.sha256(new.reply.body).hexdigest()
        )
        validate_report(bad)  # Structurally coherent forged digest is still not current.
    elif mutation == "request":
        bad = forge(report, request=OrderHTTPRequest(Operation.SUBMIT, c.order))
    elif mutation == "extra":
        bad = forge(report, caller_claimed_authenticated=True)
    elif mutation == "missing":
        bad = forge(report)
        del vars(bad)["wire_code"]
    else:
        bad = {"outcome": "OBSERVED_UNVERIFIED", "raw_sha256": report.raw_sha256}
    assert not collector.is_current(bad, c)
    assert collector.is_current(report, c)  # Bad candidate data cannot poison the private oracle.
    if type(bad) is RecoveryLookupReport:
        public = json.loads(bad.to_json())
        assert public["authenticated"] is public["trading_authorized"] is False
        assert public["currentness"] == "NOT_ASSESSED"


def test_nested_report_mutation_does_not_contaminate_independent_recomputation():
    c, _, collector = setup()
    report = collector.collect()
    object.__setattr__(report.context.order.intent, "limit_price", Decimal("1"))
    assert not collector.is_current(report, c)
    assert collector._context.order.intent.limit_price == Decimal("87.50")
    assert c.order.intent.limit_price == Decimal("87.50")


def test_constructor_snapshots_original_input_and_response_aliases():
    c, clock = context(), Clock()
    current = context()
    step = response(c)
    original_body = step.reply.body
    collector = ControlledRecoveryGET(c, (step,), clock=clock.utc, monotonic=clock.mono)
    object.__setattr__(step.reply, "body", b"modified after registration")
    object.__setattr__(c.order.intent, "limit_price", Decimal("1"))
    object.__setattr__(c, "credential_epoch", 2)
    report = collector.collect()
    assert report.outcome is O.OBSERVED_UNVERIFIED
    assert report.response is not step.reply
    assert report.response.body == original_body
    assert report.context.order.intent.limit_price == Decimal("87.50")
    assert collector.is_current(report, current)
    assert not collector.is_current(report, c)


@pytest.mark.parametrize(
    "site", ["utc_rollback", "mono_rollback", "naive", "tuple", "negative", "bool", "exception"]
)
def test_clock_anomalies_produce_no_complete_report(site):
    c, clock = context(), Clock()
    utc_calls, mono_calls = [], []

    def utc():
        utc_calls.append(1)
        if len(utc_calls) == 2:
            if site == "utc_rollback":
                return wire.T - timedelta(microseconds=1)
            if site == "naive":
                return wire.T.replace(tzinfo=None)
            if site == "tuple":
                return ("datetime", wire.T.isoformat())
            if site == "exception":
                raise OSError("sensitive callback message must not escape")
        return wire.T

    def mono():
        mono_calls.append(1)
        if len(mono_calls) == 3:
            if site == "mono_rollback":
                return clock.ns - 1
            if site == "negative":
                return -1
            if site == "bool":
                return True
        return clock.ns

    collector = ControlledRecoveryGET(c, (response(c),), clock=utc, monotonic=mono)
    report = collector.collect()
    assert report.outcome is O.INCOMPLETE and report.observation is None
    assert not collector.is_current(report, c)
    assert "sensitive callback" not in report.to_json() + repr(report)
    assert collector.collect().outcome is O.INVALID


@pytest.mark.parametrize("rollback", ["utc", "mono"])
def test_currentness_clock_rollback_is_sticky(rollback):
    c, clock, collector = setup()
    report = collector.collect()
    clock.advance(timedelta(seconds=1))
    assert collector.is_current(report, c)
    if rollback == "utc":
        clock.at -= timedelta(microseconds=1)
    else:
        clock.ns -= 1
    assert not collector.is_current(report, c)
    clock.advance(timedelta(seconds=1))
    assert not collector.is_current(report, c)


@pytest.mark.parametrize(
    "elapsed,outcome",
    [
        (timedelta(seconds=3), O.OBSERVED_UNVERIFIED),
        (timedelta(seconds=3, microseconds=1), O.INCOMPLETE),
        (timedelta(seconds=20), O.EXPIRED),
    ],
)
def test_delayed_report_construction_checked_at_publication(monkeypatch, elapsed, outcome):
    c, clock, collector = setup()
    original = module.RecoveryLookupReport

    def delayed(*args, **kwargs):
        report = original(*args, **kwargs)
        if report.outcome is O.OBSERVED_UNVERIFIED:
            clock.advance(elapsed)
        return report

    monkeypatch.setattr(module, "RecoveryLookupReport", delayed)
    report = collector.collect()
    assert report.outcome is outcome
    assert not report.trading_authorized
    assert collector.is_current(report, c) is (outcome is O.OBSERVED_UNVERIFIED)


def test_currentness_rechecks_time_after_recomputation(monkeypatch):
    c, clock, collector = setup()
    report = collector.collect()
    original = collector._build

    def delayed(proof):
        result = original(proof)
        clock.advance(timedelta(seconds=20))
        return result

    monkeypatch.setattr(collector, "_build", delayed)
    assert not collector.is_current(report, c)


@pytest.mark.parametrize(
    "field,value",
    [
        ("updated_at", "2026-11-12T16:00:00.000000001Z"),
        ("submitted_at", "2026-11-12T15:59:58Z"),
        ("created_at", "2026-11-12T16:00:00+00:60"),
    ],
)
def test_future_and_invalid_broker_timestamp_fields(field, value):
    c = context()
    c, _, collector = setup(c, response(c, **{field: value}))
    report = collector.collect()
    assert report.outcome is O.INVALID and report.observation is None
    assert not collector.is_current(report, c)


def test_stale_unchanged_broker_event_is_not_fresh_because_get_succeeded():
    c = context()
    old = (wire.T - timedelta(seconds=40)).isoformat()
    c, _, collector = setup(c, response(c, created_at=old, submitted_at=old, updated_at=old))
    report = collector.collect()
    assert report.outcome is O.EXPIRED and report.wire_code is HTTPCode.STALE
    assert not collector.is_current(report, c)


@pytest.mark.parametrize("flag", ["expired_context", "expired_credentials", "revoked_during_clock"])
def test_expired_or_revoked_inputs_do_not_publish(flag):
    c, clock = context(), Clock()
    collector = None

    def utc():
        if flag == "revoked_during_clock":
            collector.revoke()
        return clock.at

    collector = ControlledRecoveryGET(c, (response(c),), clock=utc, monotonic=clock.mono)
    if flag == "expired_context":
        clock.advance(timedelta(seconds=30))
    elif flag == "expired_credentials":
        clock.advance(timedelta(seconds=25))
    report = collector.collect()
    assert report.outcome is (O.REVOKED if flag == "revoked_during_clock" else O.EXPIRED)
    assert report.observation is None and not collector.is_current(report, c)


@pytest.mark.parametrize("fault", [KeyboardInterrupt, SystemExit])
def test_interruption_consumes_attempt_without_retry(fault):
    c, clock = context(), Clock()

    def interrupted():
        raise fault()

    collector = ControlledRecoveryGET(c, (response(c),), clock=interrupted, monotonic=clock.mono)
    report = collector.collect()
    assert report.outcome is O.INCOMPLETE and report.observation is None
    assert collector.collect().outcome is O.INVALID
    assert not collector.is_current(report, c)


def test_thread_confined_and_reentrant_collection_is_not_a_new_attempt():
    from concurrent.futures import ThreadPoolExecutor

    c, clock, collector = setup()
    with ThreadPoolExecutor(1) as pool:
        assert pool.submit(collector.collect).result(5).outcome is O.INVALID
    assert collector.collect().outcome is O.OBSERVED_UNVERIFIED
    report = collector._build(collector._proof)
    with ThreadPoolExecutor(1) as pool:
        assert not pool.submit(collector.is_current, report, c).result(5)
    assert collector.is_current(report, c)

    nested = []
    other = None

    def utc():
        if not nested:
            nested.append(other.collect())
        return clock.at

    other = ControlledRecoveryGET(c, (response(c),), clock=utc, monotonic=clock.mono)
    assert other.collect().outcome is O.OBSERVED_UNVERIFIED
    assert nested[0].outcome is O.INVALID


@pytest.mark.parametrize("argument", ["transport", "credentials", "url", "database_handle"])
def test_no_arbitrary_network_or_credential_injection(argument):
    with pytest.raises(TypeError):
        ControlledRecoveryGET(**{argument: Mock()})


def test_fixed_offset_timezone_equivalence_and_strict_nested_amounts():
    from datetime import timezone

    c, _, collector = setup()
    report = collector.collect()
    aware = wire.T.astimezone(timezone(timedelta(hours=-8)))
    equivalent = replace(report, started_at=aware, completed_at=aware)
    assert collector.is_current(equivalent, c)
    bad_order = forge(
        report.context.order, intent=forge(report.context.order.intent, limit_price="87.50")
    )
    bad = forge(report, context=forge(report.context, order=bad_order))
    assert not collector.is_current(bad, c)
    assert collector.is_current(report, c)


def test_terminal_construction_clock_checks_monotonic_span_even_with_frozen_utc(monkeypatch):
    c, clock, collector = setup()
    original = collector._build

    def delayed(proof):
        report = original(proof)
        clock.ns += 3_000_000_001
        return report

    monkeypatch.setattr(collector, "_build", delayed)
    report = collector.collect()
    assert report.outcome is O.INCOMPLETE and report.observation is None
    assert not collector.is_current(report, c)


def test_canonical_fixture_state_and_reservations_stay_byte_identical(tmp_path, monkeypatch):
    import test_http_coordination as http

    from alphaforge.paper.codec import dumps
    from alphaforge.paper.order_http_models import PaperOrder

    # Existing canonical implementation seeds a disposable fixture, then the
    # collector runs under SQLite/recovery/POST/network traps. No second ledger.
    with monkeypatch.context() as m:
        m.setattr(sqlite3, "connect", ORIGINAL_SQLITE_CONNECT)
        s = http.Setup(tmp_path / "canonical.sqlite3")
        b, _ = s.ready()
        s.core.set_kill_switch(True)
    core = s.core._core
    before_state = dumps(core._snapshot())
    before_bytes, before_rows = s.path.read_bytes(), core._store._expected
    c = context()
    c = replace(
        c,
        expected_account_id=s.registration.account_id,
        order=PaperOrder(
            s.registration.account_id, http.fixture.ASSET, b.order.client_order_id, b.order.intent
        ),
        database=s.registration,
        local_order_id=b.order.order_id,
        owner_id=core._adapter._owner.owner_id,
        owner_epoch=core._epoch,
        journal_sequence=len(before_rows[2]),
        journal_sha256=core._store._head,
        checkpoint_revision=len(before_rows[2]),
        checkpoint_sha256=hashlib.sha256(before_rows[1].encode()).hexdigest(),
        expected_broker_id=http.fixture.BROKER,
        account_revision=core._snapshot()["risk"]["account"].revision,
    )
    step = RecoveryGETResponse(
        1,
        context_fingerprint(c),
        "canonical-query",
        OrderHTTPRequest(Operation.LOOKUP, c.order),
        s.reply(b, account_id=c.expected_account_id),
    )
    clock = Clock()
    submit = Mock(side_effect=AssertionError("GET observation must never submit"))
    monkeypatch.setattr(PaperOrderHTTPClient, "submit", submit)
    try:
        collector = ControlledRecoveryGET(c, (step,), clock=clock.utc, monotonic=clock.mono)
        report = collector.collect()
        assert report.outcome is O.OBSERVED_UNVERIFIED and collector.is_current(report, c)
        assert core._store._expected == before_rows and s.path.read_bytes() == before_bytes
        assert dumps(core._snapshot()) == before_state
        assert s.core.inspect().kill_switch
        http.held(s.core.inspect())
        assert (
            not s.transport.http_requests
        )  # Standalone observer is not the coordinator transport.
        assert not report.retry_authorized and not report.trading_authorized
        denied = s.core.dispatch(b, report)
        assert denied.outcome.value == "BLOCKED" and not denied.trading_authorized
        assert core._store._expected == before_rows and s.path.read_bytes() == before_bytes
        assert dumps(core._snapshot()) == before_state and not s.transport.http_requests
        object.__setattr__(report.context.order.intent, "fee_budget", Decimal("0"))
        assert not collector.is_current(report, c)
        assert dumps(core._snapshot()) == before_state
        assert s.path.read_bytes() == before_bytes
        submit.assert_not_called()
    finally:
        s.core.close()


def test_process_interruption_requires_new_explicit_collection(tmp_path):
    import subprocess
    import sys
    from pathlib import Path

    script = r"""
import os, sqlite3, sys
sys.path.insert(0, sys.argv[1])
from test_recovery_get import context, response, Clock
from alphaforge.paper.recovery_get import ControlledRecoveryGET

def forbidden(*args, **kwargs):
    raise AssertionError("unexpected SQLite / network / credentials")
import socket
socket.create_connection = forbidden
socket.socket.connect = forbidden
sqlite3.connect = forbidden
c, clock = context(), Clock()
def interrupted():
    os._exit(47)
ControlledRecoveryGET(c, (response(c),), clock=interrupted, monotonic=clock.mono).collect()
raise AssertionError("process interruption was not reached")
"""
    before = tuple(tmp_path.iterdir())
    child = subprocess.run(
        [sys.executable, "-c", script, str(Path(__file__).parent)],
        capture_output=True,
        text=True,
        timeout=20,
    )
    assert child.returncode == 47 and child.stdout == ""
    assert tuple(tmp_path.iterdir()) == before
    c, _, collector = setup()
    report = collector.collect()  # Explicit fresh attempt only, no recovery side effects.
    assert report.outcome is O.OBSERVED_UNVERIFIED
    _, _, restarted = setup(c)
    assert not restarted.is_current(report, c)
    restarted.collect()
    assert not restarted.is_current(report, c)


def test_currentness_never_calls_a_real_backend_or_issues_post(monkeypatch):
    from alphaforge.paper.order_http import PaperOrderHTTPTransport, SyntheticOrderHTTP

    post = Mock(side_effect=AssertionError("POST forbidden"))
    backend = Mock(side_effect=AssertionError("real backend forbidden"))
    monkeypatch.setattr(PaperOrderHTTPClient, "submit", post)
    monkeypatch.setattr(PaperOrderHTTPTransport, "exchange", backend)
    original = SyntheticOrderHTTP.exchange
    requests = []

    def observe(self, request, config):
        requests.append(request)
        assert request.operation is Operation.LOOKUP and request.method == "GET"
        return original(self, request, config)

    monkeypatch.setattr(SyntheticOrderHTTP, "exchange", observe)
    c, _, collector = setup()
    report = collector.collect()
    for _ in range(3):
        assert collector.is_current(report, c)
    assert len(requests) == 4  # One collection + three pure in-memory parser revalidations.
    assert all(r == OrderHTTPRequest(Operation.LOOKUP, c.order) for r in requests)
    post.assert_not_called()
    backend.assert_not_called()


def test_unknown_previous_broker_id_can_only_yield_unverified_observation():
    c = context(expected_broker_id=None)
    c, _, collector = setup(c, response(c, id=wire.ASSET))
    report = collector.collect()
    assert report.outcome is O.OBSERVED_UNVERIFIED
    assert report.observation.order_id == wire.ASSET
    assert collector.is_current(report, c)
    assert not report.authenticated and not report.durably_confirmed
    assert not report.trading_authorized and not report.retry_authorized
