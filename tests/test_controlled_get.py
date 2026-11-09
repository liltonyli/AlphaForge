"""Bounded synthetic acquisitions only; no runtime credentials, sockets or SQLite."""

import copy
import hashlib
import http.client
import json
import socket
import sqlite3
from dataclasses import replace
from datetime import timedelta
from decimal import Decimal as D
from pathlib import Path
from types import SimpleNamespace

import pytest
import test_alpaca_readonly as raw
import test_financial_evidence as financial
import test_market_evidence as market_fixture

from alphaforge.paper import controlled_get as cg
from alphaforge.paper.alpaca_readonly import PaperHTTPTransport
from alphaforge.paper.controlled_get_models import (
    COLLECTOR,
    CONTRACTS,
    DATA,
    PAPER,
    SCOPES,
    AcquisitionContext,
    ScriptedGET,
)
from alphaforge.paper.controlled_get_models import (
    CollectionOutcome as O,
)
from alphaforge.paper.durable import DurablePaperCore
from alphaforge.paper.durable_execution import DurableExecutionCore
from alphaforge.paper.evidence_bridge import FinancialValidationStatus
from alphaforge.paper.fake_execution import FakeExecutionAdapter
from alphaforge.paper.market_evidence import (
    MarketDataHTTP,
    MarketEndpoint,
    MarketRequest,
    PaperEvidenceHTTP,
    QuoteFeed,
)
from alphaforge.paper.order_http import PaperOrderHTTPTransport
from alphaforge.paper.readiness import assess_readiness
from alphaforge.paper.readiness_models import EvidenceKind, ReadinessOutcome, SessionClockBasis
from alphaforge.paper.readonly_models import (
    Endpoint,
    OrderSelection,
    OrdersQuery,
    ReadRequest,
)
from alphaforge.paper.readonly_models import (
    ReadErrorCode as C,
)
from alphaforge.paper.reconciliation import _hash
from alphaforge.verification import alpaca

NOW = financial.NOW


@pytest.fixture(autouse=True)
def isolation(monkeypatch):
    def forbidden(*args, **kwargs):
        pytest.fail("network, credential, database or execution path reached")

    for obj, name in (
        (socket, "create_connection"),
        (socket, "getaddrinfo"),
        (socket.socket, "connect"),
        (socket.socket, "connect_ex"),
        (http.client, "HTTPSConnection"),
        (http.client, "HTTPConnection"),
        (PaperHTTPTransport, "get"),
        (MarketDataHTTP, "get"),
        (PaperEvidenceHTTP, "get"),
        (alpaca, "load_credentials"),
        (sqlite3, "connect"),
        (DurablePaperCore, "open"),
        (DurableExecutionCore, "open"),
        (FakeExecutionAdapter, "authorize"),
        (FakeExecutionAdapter, "dispatch"),
        (FakeExecutionAdapter, "set_kill_switch"),
        (PaperOrderHTTPTransport, "exchange"),
    ):
        monkeypatch.setattr(obj, name, forbidden)
    original = Path.open

    def guarded(path, *args, **kwargs):
        if path.name.startswith(".env") or path.suffix == ".sqlite3":
            forbidden()
        return original(path, *args, **kwargs)

    monkeypatch.setattr(Path, "open", guarded)


def context(**changes):
    f = financial.case.__wrapped__()
    result = AcquisitionContext(
        1,
        COLLECTOR,
        "synthetic-session-1",
        "alpaca-paper",
        PAPER,
        DATA,
        raw.ACCOUNT,
        "synthetic-credential-context",
        1,
        NOW - timedelta(seconds=1),
        NOW + timedelta(seconds=15),
        NOW + timedelta(seconds=15),
        f.request,
        f.policy,
        CONTRACTS,
        SCOPES,
        QuoteFeed.SIP,
        SessionClockBasis.UNVERIFIED,
        2,
        3,
    )
    return replace(result, **changes)


def step(c, request, data, n, **changes):
    return ScriptedGET(
        cg.context_fingerprint(c),
        c.session_id,
        c.credential_context_id,
        c.credential_epoch,
        f"response-{n}",
        cg.request_fact(request),
        200,
        raw.encoded(data),
        **changes,
    )


def script(c):
    a = ReadRequest(Endpoint.ACCOUNT)
    requests = [
        (a, raw.account()),
        (a, raw.account()),
        (
            ReadRequest(
                Endpoint.ORDERS, OrdersQuery(status=OrderSelection.OPEN), limit=c.page_size
            ),
            [],
        ),
        (a, raw.account()),
        (a, raw.account()),
        (ReadRequest(Endpoint.POSITIONS), []),
        (a, raw.account()),
        (MarketRequest(MarketEndpoint.ASSET, "SPY"), market_fixture.asset()),
        (MarketRequest(MarketEndpoint.QUOTATION, "SPY", c.quote_feed), market_fixture.quote()),
        (MarketRequest(MarketEndpoint.SESSION, "SPY"), market_fixture.session()),
    ]
    return tuple(step(c, req, data, i) for i, (req, data) in enumerate(requests))


@pytest.fixture
def case():
    c = context()
    return SimpleNamespace(context=c, script=script(c))


def collect(case, *, clock=lambda: NOW):
    owner = cg.ControlledPaperGET(case.context, case.script, clock=clock)
    return owner, owner.collect()


def edit(case, index, **changes):
    steps = list(case.script)
    steps[index] = replace(steps[index], **changes)
    case.script = tuple(steps)


def test_default_offline_never_uses_clock_or_credentials():
    def trap():
        pytest.fail("default offline sampled a clock")

    owner = cg.ControlledPaperGET(clock=trap)
    r = owner.collect()
    assert r.outcome is O.OFFLINE and not r.receipts
    assert not owner.is_current(r, evaluated_at=NOW)
    assert json.loads(r.to_json())["mode"] == "OFFLINE_SYNTHETIC"


def test_complete_capture_binds_all_facts_without_authority(case):
    owner, r = collect(case)
    assert r.outcome is O.COLLECTED_UNVERIFIED, r.to_json()
    assert owner.is_current(r, evaluated_at=NOW)
    assert r.scope_complete and len(r.receipts) == 10
    assert all(f.request.method == "GET" for f in r.receipts)
    assert r.bridge.evidence.fees is r.bridge.evidence.funds is r.bridge.evidence.local is None
    assert r.bridge.financial_validation_status is FinancialValidationStatus.NOT_ASSESSED
    assert r.bridge.outcome is ReadinessOutcome.INDETERMINATE
    assert all(
        v.stamp.kind is EvidenceKind.IMPORTED_UNVERIFIED
        for v in (
            r.bridge.evidence.account,
            r.bridge.evidence.orders,
            r.bridge.evidence.positions,
            r.bridge.evidence.asset,
            r.bridge.evidence.quotation,
            r.bridge.evidence.session,
        )
    )
    assert r.market[1].timestamp_ns("t") == 1794326399123456789
    assert r.market[1].original_timestamps == (("t", market_fixture.QUOTE_TIME),)
    assert not (r.authenticated or r.trading_authorized or r.reconciled)
    with pytest.raises(TypeError):
        bool(r)


def test_exact_scope_and_original_metadata(case):
    _, r = collect(case)
    orders = r.receipts[2].request
    assert orders.origin == PAPER and orders.path == "/v2/orders"
    assert dict(orders.parameters) == {
        "status": "open",
        "limit": "2",
        "direction": "asc",
        "nested": "false",
    }
    assert r.receipts[8].request.origin == DATA
    assert dict(r.receipts[8].request.parameters) == {"feed": "sip", "currency": "USD"}
    assert r.bridge.evidence.orders.observation.page_hashes == (hashlib.sha256(b"[]").hexdigest(),)
    assert r.receipts[2].body_sha256 == hashlib.sha256(case.script[2].body).hexdigest()


@pytest.mark.parametrize(
    "field,value",
    [
        ("session_id", "other-session"),
        ("credential_context_id", "old-credentials"),
        ("credential_epoch", 2),
        ("context_sha256", "a" * 64),
    ],
)
def test_mixed_context_responses_are_not_bound(case, field, value):
    edit(case, 2, **{field: value})
    _, r = collect(case)
    assert r.outcome is O.INVALID and r.failure is C.IDENTITY
    assert not r.scope_complete and r.bridge is None


@pytest.mark.parametrize(
    "status,code",
    [
        (301, C.REDIRECT),
        (401, C.AUTHENTICATION),
        (403, C.AUTHORIZATION),
        (429, C.RATE_LIMIT),
        (500, C.SERVER),
    ],
)
def test_api_failures_stop_collection_without_partial_bundle(case, status, code):
    edit(case, 2, status=status, body=b"synthetic-private-server-error")
    _, r = collect(case)
    assert r.failure is code and r.bridge is None
    assert r.outcome is O.INCOMPLETE and len(r.receipts) == 3
    assert "synthetic-private" not in r.to_json()


def test_omitted_response_is_not_an_empty_inventory(case):
    case.script = case.script[:2]
    _, r = collect(case)
    assert r.outcome is O.INCOMPLETE and r.failure is C.PAGINATION
    assert r.bridge is None and not r.scope_complete


@pytest.mark.parametrize(
    "field,value",
    [
        ("environment", "live"),
        ("paper_origin", "https://api.alpaca.markets"),
        ("paper_origin", "http://paper-api.alpaca.markets"),
        ("data_origin", "https://paper-api.alpaca.markets@evil.invalid"),
        ("collector_id", "unknown-collector"),
        ("schema_version", 2),
        ("contracts", ("paper_simulated_spending_cap_v2",)),
        ("scopes", ("account",)),
        ("credential_epoch", 0),
        ("credential_epoch", True),
        ("page_size", True),
        ("max_pages", 100),
    ],
)
def test_invalid_context_cannot_start_collection(case, field, value):
    c = copy.deepcopy(case.context)
    object.__setattr__(c, field, value)
    owner = cg.ControlledPaperGET(c, case.script, clock=lambda: NOW)
    r = owner.collect()
    assert r.outcome is O.INVALID and not r.receipts and r.bridge is None


@pytest.mark.parametrize("field", ["origin", "path", "parameters", "method"])
def test_request_confusion_cannot_escape_fixed_get_allowlist(case, field):
    values = {
        "origin": "https://evil.invalid",
        "path": "/v2/orders:by_client_order_id",
        "parameters": (("status", "all"),),
        "method": "POST",
    }
    edit(case, 2, request=replace(case.script[2].request, **{field: values[field]}))
    _, r = collect(case)
    assert r.outcome is O.INVALID and r.failure is C.FORBIDDEN
    assert r.bridge is None and len(r.receipts) == 2


def test_wrong_account_and_contradictory_account_brackets(case):
    for body in (raw.encoded(raw.account(id=raw.ASSET)), raw.encoded(raw.account(cash="2001"))):
        s = list(case.script)
        s[3] = replace(s[3], body=body)
        r = cg.ControlledPaperGET(case.context, tuple(s), clock=lambda: NOW).collect()
        assert r.outcome is O.INVALID and r.bridge is None


def paginated(case, *, pages, error=None):
    c = context(page_size=1, max_pages=3)
    account = ReadRequest(Endpoint.ACCOUNT)
    steps = [step(c, account, raw.account(), 0), step(c, account, raw.account(), 1)]
    cursor = None
    for i, page in enumerate(pages):
        req = ReadRequest(Endpoint.ORDERS, OrdersQuery(status=OrderSelection.OPEN), cursor, 1)
        item = step(c, req, page, f"page-{i}")
        if error is not None and i == len(pages) - 1:
            item = replace(item, status=error, body=b"synthetic-error")
        steps.append(item)
        if page:
            cursor = page[-1]["id"]
    remaining = script(c)[3:]
    case.context, case.script = c, (*steps, *remaining)


def test_exhaustive_cursor_traversal_retains_every_page_and_known_exposure(case):
    paginated(case, pages=([raw.order(10)], [raw.order(11)], []))
    _, r = collect(case)
    assert r.outcome is O.COLLECTED_UNVERIFIED
    assert r.bridge.outcome is ReadinessOutcome.BLOCKED
    orders = r.bridge.evidence.orders.observation
    assert len(orders.records) == 2 and len(orders.page_hashes) == 3
    assert dict(r.receipts[3].request.parameters)["after_order_id"] == raw.order(10)["id"]
    assert [v.status.value for v in orders.records] == ["new", "new"]


@pytest.mark.parametrize(
    "kind",
    [
        "duplicate_id",
        "duplicate_page",
        "unknown_status",
        "later_failure",
        "no_terminal_page",
        "wrong_cursor",
    ],
)
def test_broken_pages_are_not_complete_inventory(case, kind):
    first, second = raw.order(10), raw.order(11)
    if kind == "duplicate_id":
        second["id"] = first["id"]
    elif kind == "duplicate_page":
        second = first.copy()
    elif kind == "unknown_status":
        second["status"] = "brand_new_status"
    paginated(case, pages=([first], [second], []), error=503 if kind == "later_failure" else None)
    if kind == "later_failure":
        # Fail actual second page, rather than pretending the error is empty.
        edit(case, 3, status=503, body=b"private-second-page-failure")
    elif kind == "no_terminal_page":
        case.script = case.script[:4]
    elif kind == "wrong_cursor":
        edit(
            case,
            3,
            request=replace(case.script[3].request, parameters=case.script[2].request.parameters),
        )
    _, r = collect(case)
    assert r.outcome in (O.INCOMPLETE, O.INVALID)
    assert r.bridge is None and not r.scope_complete


def test_empty_first_page_never_proves_activity_coverage_or_authorizes(case):
    _, r = collect(case)
    assert r.bridge.evidence.orders.observation.records == ()
    assert "activity_liability_coverage" in json.loads(r.to_json())["missing_evidence"]
    assert (
        not r.trading_authorized
        and r.bridge.outcome is not ReadinessOutcome.READY_FOR_FUTURE_AUTHORIZATION
    )


def test_nonempty_positions_are_observed_but_block_readiness(case):
    edit(case, 5, body=raw.encoded([raw.position()]))
    _, r = collect(case)
    assert r.outcome is O.COLLECTED_UNVERIFIED
    assert r.bridge.outcome is ReadinessOutcome.BLOCKED


@pytest.mark.parametrize(
    "index,data",
    [
        (5, {}),
        (5, [raw.position(side="short")]),
        (2, [raw.order(status="unknown")]),
        (7, market_fixture.asset(**{"class": "crypto"})),
    ],
)
def test_unsupported_or_partial_response_is_not_a_successful_bundle(case, index, data):
    edit(case, index, body=raw.encoded(data))
    _, r = collect(case)
    assert r.bridge is None and not r.scope_complete


@pytest.mark.parametrize("fault", [C.TIMEOUT, C.TLS, C.CONNECTION])
def test_ambiguous_transport_failure_is_retained_safely(case, fault):
    edit(case, 8, fault=fault)
    _, r = collect(case)
    assert r.failure is fault and r.bridge is None
    assert r.receipts[-1].fault is fault and len(r.receipts) == 9


def test_replayed_response_identifier_is_rejected_but_identical_account_bytes_are_valid(case):
    assert collect(case)[1].outcome is O.COLLECTED_UNVERIFIED
    edit(case, 3, response_id=case.script[1].response_id)
    _, r = collect(case)
    assert r.failure is C.PAGINATION and r.bridge is None


def test_extra_or_reordered_responses_do_not_hide_scope_mismatch(case):
    for steps in (
        (*case.script, replace(case.script[0], response_id="extra")),
        (*case.script[:2], case.script[5], *case.script[3:]),
    ):
        r = cg.ControlledPaperGET(case.context, steps, clock=lambda: NOW).collect()
        assert not r.scope_complete and r.bridge is None


@pytest.mark.parametrize("field", ["expires_at", "credential_expires_at"])
def test_expired_context_and_credential_registration_fail_before_response(case, field):
    c = context(**{field: NOW})
    r = cg.ControlledPaperGET(c, script(c), clock=lambda: NOW).collect()
    assert r.outcome is O.EXPIRED and not r.receipts


def test_global_rollback_and_future_clock_samples_fail_closed(case):
    for second in (NOW - timedelta(microseconds=1), NOW + timedelta(seconds=6)):
        times = iter((NOW, second))
        _, r = collect(case, clock=lambda times=times: next(times))
        assert r.outcome is O.EXPIRED and r.failure is C.CLOCK
        assert not r.scope_complete


@pytest.mark.parametrize("delta,expected", [(5, O.COLLECTED_UNVERIFIED), (5.000001, O.EXPIRED)])
def test_collection_duration_boundary_includes_mapping_hashing_and_construction(
    case, delta, expected
):
    c = context(policy=replace(case.context.policy, readiness_ttl=timedelta(seconds=10)))
    case.context, case.script = c, script(c)
    calls = []

    def clock():
        calls.append(1)
        return NOW if len(calls) == 1 else NOW + timedelta(seconds=delta)

    _, r = collect(case, clock=clock)
    assert r.outcome is expected, r.to_json()


def test_revoke_replay_and_different_collector_instance(case):
    owner, r = collect(case)
    other, other_report = collect(case)
    assert other.is_current(other_report, evaluated_at=NOW)
    assert not other.is_current(r, evaluated_at=NOW)
    assert owner.collect().outcome is O.INVALID
    assert owner.is_current(r, evaluated_at=NOW)
    owner.revoke()
    assert not owner.is_current(r, evaluated_at=NOW)


def test_exact_report_expiry_and_clock_rollback_in_currentness(case):
    owner, r = collect(case)
    assert owner.is_current(r, evaluated_at=r.expires_at - timedelta(microseconds=1))
    assert not owner.is_current(r, evaluated_at=r.expires_at)
    assert not owner.is_current(r, evaluated_at=r.expires_at + timedelta(microseconds=1))
    assert not owner.is_current(r, evaluated_at=NOW - timedelta(microseconds=1))


@pytest.mark.parametrize(
    "field,value",
    [
        ("schema_version", 2),
        ("outcome", O.OFFLINE),
        ("failure", C.IDENTITY),
        ("receipts", ()),
        ("market", ()),
        ("bridge", None),
        ("collector_instance_id", "forged"),
    ],
)
def test_report_content_mutations_do_not_inherit_issuance(case, field, value):
    owner, r = collect(case)
    assert not owner.is_current(replace(r, **{field: value}), evaluated_at=NOW)


def test_coordinated_nested_mutation_and_recomputed_hash_cannot_replace_issued_facts(case):
    owner, r = collect(case)
    obs = r.bridge.evidence.account.observation
    view = replace(obs.records[0], cash=D("9999"))
    observation = replace(obs, records=(view,))
    account = replace(r.bridge.evidence.account, observation=observation)
    account = replace(account, stamp=replace(account.stamp, artifact_sha256=_hash(observation)))
    evidence = replace(r.bridge.evidence, account=account)
    candidate = replace(
        r, bridge=replace(r.bridge, evidence=evidence, input_fingerprint=_hash(evidence))
    )
    assert not owner.is_current(candidate, evaluated_at=NOW)
    assert not owner.is_current(json.loads(r.to_json()), evaluated_at=NOW)
    malformed = copy.deepcopy(r)
    object.__setattr__(malformed.receipts[0], "completed_at", ("datetime", NOW.isoformat()))
    assert not owner.is_current(malformed, evaluated_at=NOW)


@pytest.mark.parametrize("feed", [QuoteFeed.IEX, QuoteFeed.DELAYED_SIP])
def test_market_feed_cannot_be_promoted_to_sip_readiness(case, feed):
    case.context = context(quote_feed=feed)
    case.script = script(case.context)
    _, r = collect(case)
    assert r.outcome is O.COLLECTED_UNVERIFIED
    assert r.bridge.evidence.quotation.feed == feed.value
    assert r.bridge.outcome is ReadinessOutcome.BLOCKED


@pytest.mark.parametrize("change", ["feed", "symbol", "endpoint"])
def test_market_request_substitution_cannot_match_context(case, change):
    req = (
        MarketRequest(MarketEndpoint.QUOTATION, "SPY", QuoteFeed.IEX)
        if change == "feed"
        else MarketRequest(MarketEndpoint.QUOTATION, "QQQ", QuoteFeed.SIP)
        if change == "symbol"
        else MarketRequest(MarketEndpoint.ASSET, "SPY")
    )
    edit(case, 8, request=cg.request_fact(req))
    _, r = collect(case)
    assert r.failure is C.FORBIDDEN and r.bridge is None


@pytest.mark.parametrize("field", ["currency", "price_increment"])
def test_missing_asset_fields_are_not_invented(case, field):
    data = market_fixture.asset()
    del data[field]
    edit(case, 7, body=raw.encoded(data))
    _, r = collect(case)
    assert r.outcome is O.COLLECTED_UNVERIFIED
    assert getattr(r.bridge.evidence.asset, field) is None
    assert r.bridge.outcome is ReadinessOutcome.INDETERMINATE


@pytest.mark.parametrize(
    "body",
    [
        b"not-json",
        b'{"status": "first", "status": "second"}',
        b'{"unexpected":"SYNTHETIC-CONTROLLED-SECRET"}',
    ],
)
def test_malformed_and_sensitive_body_never_leaks(case, body):
    edit(case, 8, body=body)
    _, r = collect(case)
    assert r.bridge is None and not r.scope_complete
    public = r.to_json() + repr(r)
    for private in ("SYNTHETIC-CONTROLLED-SECRET", raw.ACCOUNT, "synthetic-credential-context"):
        assert private not in public


def test_caller_forged_context_and_hashes_remain_simulation_only(case):
    c = context(credential_context_id="forged-protected-authority", session_id="forged-session")
    owner = cg.ControlledPaperGET(c, script(c), clock=lambda: NOW)
    r = owner.collect()
    assert owner.is_current(r, evaluated_at=NOW)
    assert not r.authenticated and not r.trading_authorized
    result = assess_readiness(c.request, r, c.policy, evaluated_at=NOW)
    assert result.outcome is ReadinessOutcome.ERROR


def test_no_arbitrary_transport_or_production_activation_argument(case):
    with pytest.raises(TypeError):
        cg.ControlledPaperGET(case.context, case.script, transport=PaperHTTPTransport())
    with pytest.raises(TypeError):
        cg.ControlledPaperGET(case.context, case.script, allow_network=True)

    class Replacement(cg.ControlledPaperGET):
        pass

    assert Replacement(case.context, case.script, clock=lambda: NOW).collect().outcome is O.INVALID


@pytest.mark.parametrize(
    "index,data",
    [
        (7, market_fixture.asset(symbol="QQQ")),
        (8, {**market_fixture.quote(), "symbol": "QQQ"}),
        (8, {**market_fixture.quote(), "feed": "iex"}),
        (9, {**market_fixture.session(), "is_open": False}),
    ],
)
def test_market_response_scope_and_session_contradictions_fail_closed(case, index, data):
    edit(case, index, body=raw.encoded(data))
    _, r = collect(case)
    assert r.outcome is O.INVALID and r.bridge is None


def test_sip_quote_age_is_checked_without_replacing_broker_time(case):
    case.context = context(clock_basis=SessionClockBasis.ACQUISITION_UTC)
    case.script = script(case.context)
    data = market_fixture.quote()
    data["quote"]["t"] = "2026-11-10T15:59:29.123456789Z"
    edit(case, 8, body=raw.encoded(data))
    _, r = collect(case)
    assert r.outcome is O.EXPIRED and r.bridge is None
    assert r.receipts[-2].body_sha256 == hashlib.sha256(raw.encoded(data)).hexdigest()


def test_real_clock_synchronization_is_not_invented(case):
    data = market_fixture.quote()
    data["quote"]["t"] = "2026-11-10T16:00:00.000000001Z"
    edit(case, 8, body=raw.encoded(data))
    owner, r = collect(case)
    assert r.outcome is O.COLLECTED_UNVERIFIED
    assert r.market[1].timestamp_ns("t") == 1794326400000000001
    assert r.bridge.evidence.quotation.quoted_at is None
    assert r.bridge.evidence.session.clock_basis is SessionClockBasis.UNVERIFIED
    assert r.bridge.outcome is ReadinessOutcome.INDETERMINATE
    assert owner.is_current(r, evaluated_at=NOW)  # Capture consistency, not eligible quotes.
    assert not r.authenticated and not r.trading_authorized


def test_distinct_acquisition_intervals_and_event_times_survive(case):
    ticks = []

    def clock():
        at = NOW + timedelta(microseconds=len(ticks) * 1000)
        ticks.append(at)
        return at

    owner, r = collect(case, clock=clock)
    assert r.outcome is O.COLLECTED_UNVERIFIED
    e = r.bridge.evidence
    assert e.account.stamp.completed_at < e.orders.stamp.started_at
    assert e.orders.stamp.completed_at < e.positions.stamp.started_at
    assert e.positions.stamp.completed_at < e.asset.stamp.started_at
    assert all(
        a.completed_at <= b.started_at for a, b in zip(r.receipts, r.receipts[1:], strict=False)
    )
    assert r.market[1].original_timestamps[0][1] == market_fixture.QUOTE_TIME
    assert owner.is_current(r, evaluated_at=ticks[-1])


@pytest.mark.parametrize("stage", ["mapping", "validation", "hashing"])
def test_late_postprocessing_is_inside_terminal_duration_gate(case, monkeypatch, stage):
    at = [NOW]
    if stage == "mapping":
        original = cg.bridge_paper_observations

        def delayed(*args, **kwargs):
            result = original(*args, **kwargs)
            at[0] = NOW + timedelta(seconds=6)
            return result

        monkeypatch.setattr(cg, "bridge_paper_observations", delayed)
    elif stage == "validation":
        original = cg.validate_contract

        def delayed(value, cls):
            result = original(value, cls)
            if cls is cg.ControlledGETReport:
                at[0] = NOW + timedelta(seconds=6)
            return result

        monkeypatch.setattr(cg, "validate_contract", delayed)
    else:
        original = cg._hash

        def delayed(value):
            result = original(value)
            if type(value) is cg.ControlledGETReport:
                at[0] = NOW + timedelta(seconds=6)
            return result

        monkeypatch.setattr(cg, "_hash", delayed)
    _, r = collect(case, clock=lambda: at[0])
    assert r.outcome is O.EXPIRED and r.bridge is None


def test_expiry_during_collection_and_precollection_revocation(case):
    count = [0]

    def clock():
        count[0] += 1
        return NOW if count[0] < 8 else NOW + timedelta(seconds=15)

    _, r = collect(case, clock=clock)
    assert r.outcome is O.EXPIRED and not r.scope_complete
    owner = cg.ControlledPaperGET(case.context, case.script, clock=lambda: NOW)
    owner.revoke()
    assert owner.collect().outcome is O.REVOKED


@pytest.mark.parametrize(
    "bad", [NOW.replace(tzinfo=None), "2026-11-10T16:00:00Z", ("datetime", NOW.isoformat())]
)
def test_malformed_clocks_do_not_escape_safe_boundary(case, bad):
    _, r = collect(case, clock=lambda: bad)
    assert r.outcome is O.EXPIRED and r.failure is C.CLOCK
    assert r.bridge is None


def test_nested_enum_and_timestamp_impostors_are_not_current(case):
    owner, r = collect(case)
    wrong = copy.deepcopy(r)
    object.__setattr__(wrong.context, "quote_feed", "sip")
    assert not owner.is_current(wrong, evaluated_at=NOW)
    assert json.loads(wrong.to_json())["outcome"] == "INVALID"
    receipt = replace(r.receipts[0], status=True)
    assert not owner.is_current(replace(r, receipts=(receipt, *r.receipts[1:])), evaluated_at=NOW)
    evidence = copy.deepcopy(r.bridge.evidence)
    object.__setattr__(evidence.account.stamp, "completed_at", ("datetime", NOW.isoformat()))
    assert not owner.is_current(
        replace(r, bridge=replace(r.bridge, evidence=evidence)), evaluated_at=NOW
    )


def test_missing_field_cannot_be_masked_by_caller_context_defaults(case):
    c = copy.deepcopy(case.context)
    del c.__dict__["credential_context_id"]
    owner = cg.ControlledPaperGET(c, case.script, clock=lambda: NOW)
    assert owner.collect().outcome is O.INVALID


def test_bounded_synthetic_input_has_no_custom_get_or_exception_objects(case):
    assert (
        cg.ControlledPaperGET(case.context, list(case.script), clock=lambda: NOW).collect().outcome
        is O.INVALID
    )
    edit(case, 2, body=b"x" * (2 * 1024 * 1024 + 1))
    _, r = collect(case)
    assert r.outcome is O.INVALID and not r.receipts


def test_concurrent_collection_uses_one_session_once(case):
    from concurrent.futures import ThreadPoolExecutor

    owner = cg.ControlledPaperGET(case.context, case.script, clock=lambda: NOW)
    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(lambda _: owner.collect(), range(2)))
    assert sorted(x.outcome.value for x in results) == ["COLLECTED_UNVERIFIED", "INVALID"]
    good = next(x for x in results if x.scope_complete)
    assert len(good.receipts) == 10 and owner.is_current(good, evaluated_at=NOW)


def test_report_cannot_be_reused_by_rolling_back_after_expiry_check(case):
    owner, r = collect(case)
    assert not owner.is_current(r, evaluated_at=r.expires_at)
    assert not owner.is_current(r, evaluated_at=NOW)


def test_currentness_policy_context_mutation_is_not_issuer_replacement(case):
    owner, r = collect(case)
    owner._context = replace(case.context, credential_epoch=2)
    assert not owner.is_current(r, evaluated_at=NOW)


@pytest.mark.parametrize("field,value", [("status", "inactive"), ("tradable", False)])
def test_asset_restrictions_remain_explicit(case, field, value):
    edit(case, 7, body=raw.encoded(market_fixture.asset(**{field: value})))
    _, r = collect(case)
    assert r.outcome is O.COLLECTED_UNVERIFIED
    assert r.bridge.outcome is ReadinessOutcome.BLOCKED
    assert not r.trading_authorized
