"""Synthetic Paper financial GET facts and same-session Contract B consumption."""

from dataclasses import replace
from datetime import timedelta
from decimal import Decimal, localcontext

import pytest
import test_alpaca_readonly as raw
import test_live_get_session as owned
import test_market_evidence as market_fixtures
import test_paper_spending_cap as spending_case

from alphaforge.paper import live_get_session as module
from alphaforge.paper.alpaca_readonly import PaperHTTPTransport, _get_https
from alphaforge.paper.financial_admission import AdmissionOutcome
from alphaforge.paper.live_get_session import SingleMacPaperGETSession
from alphaforge.paper.market_evidence import MarketDataHTTP, PaperEvidenceHTTP, QuoteFeed
from alphaforge.paper.readonly_models import (
    Endpoint,
    PaperReadConfig,
    ReadErrorCode,
    ReadOnlyError,
    ReadRequest,
    signed_decimal_value,
)


@pytest.fixture(autouse=True)
def isolation(monkeypatch):
    owned.isolation.__wrapped__(monkeypatch)


def account(**changes):
    fields = dict(
        pending_transfer_in="0",
        pending_transfer_out="0",
        accrued_fees="0",
        pending_reg_taf_fees="0",
        intraday_adjustments="0",
        non_marginable_buying_power="1999.99",
        multiplier="1",
    )
    return raw.account(**(fields | changes))


def activity(n=1, **changes):
    return {
        "id": f"20261110000000000::{n}",
        "activity_type": "FEE",
        "date": "2026-11-10",
        "net_amount": "-0.25",
        **changes,
    }


def session_case(
    monkeypatch,
    *,
    activities=(),
    account_changes=None,
    responses=None,
    market_feed=None,
    **settings,
):
    c = spending_case.case.__wrapped__()
    clock = owned.Clock()
    monkeypatch.setattr(module, "_utc_now", clock.utc)
    monkeypatch.setattr(module, "monotonic_ns", clock.mono)
    a = account(**(account_changes or {}))
    values = (a, a, [], a, a, [], a, a, list(activities), a) if responses is None else responses
    fake = raw.FakeTransport(*values)
    monkeypatch.setattr(PaperHTTPTransport, "get", lambda self, req, cfg: fake.get(req, cfg))
    config = PaperReadConfig(
        enabled=True, credentials=raw.CREDS, account_id=raw.ACCOUNT, **settings
    )
    session = SingleMacPaperGETSession(
        config,
        c.request,
        c.policy.risk_policy,
        allow_paper_get=True,
        market_feed=market_feed,
        activity_after=raw.AT - timedelta(minutes=1),
    )
    return session, fake, clock, c


def test_account_financial_fields_preserve_exact_decimal_and_missing():
    client, _ = raw.client(
        account(),
    )
    observed = client.read_account().records[0]
    assert observed.pending_transfer_out == Decimal("0")
    assert observed.non_marginable_buying_power == Decimal("1999.99")
    assert observed.multiplier == Decimal("1")
    client, _ = raw.client(raw.account())
    missing = client.read_account().records[0]
    assert missing.pending_transfer_out is None and missing.accrued_fees is None


@pytest.mark.parametrize(
    "field",
    [
        "pending_transfer_in",
        "pending_transfer_out",
        "accrued_fees",
        "pending_reg_taf_fees",
        "intraday_adjustments",
        "non_marginable_buying_power",
    ],
)
def test_invalid_financial_field_fails_closed(field):
    item = account()
    item[field] = "NaN"
    client, _ = raw.client(item)
    with pytest.raises(ReadOnlyError):
        client.read_account()


def test_activity_request_exact_scope_and_no_other_methods():
    after = raw.AT - timedelta(minutes=1)
    request = ReadRequest(
        Endpoint.ACTIVITIES, activity_after=after, activity_until=raw.AT, limit=100
    )
    assert request.parameters() == {
        "after": "2026-11-10T15:59:00Z",
        "until": "2026-11-10T16:00:00Z",
        "direction": "desc",
        "page_size": "100",
    }
    for change in (
        {"limit": 101},
        {"method": "POST"},
        {"activity_after": None},
        {"activity_until": None},
        {"activity_until": after},
    ):
        with pytest.raises(ReadOnlyError):
            replace(request, **change)


def test_activity_read_pagination_identity_and_signed_values():
    a = account()
    client, fake = raw.client(a, [activity(1)], a, page_size=2)
    result = client.read_activities(raw.AT - timedelta(minutes=1))
    assert result.endpoint is Endpoint.ACTIVITIES
    assert result.records[0].net_amount == Decimal("-0.25")
    assert result.identity_hashes[0] == result.identity_hashes[1]
    assert [c.endpoint for c in fake.calls] == [
        Endpoint.ACCOUNT,
        Endpoint.ACTIVITIES,
        Endpoint.ACCOUNT,
    ]


def test_activity_timestamp_and_missing_amount_remain_distinct():
    a = account()
    event = activity(date="2026-11-10T15:58:00Z", net_amount=None)
    client, _ = raw.client(a, [event], a)
    observed = client.read_activities(raw.AT - timedelta(minutes=1)).records[0]
    assert observed.activity_date == event["date"]
    assert observed.net_amount is None


def test_activity_pagination_exhaustion_and_duplicate_rejected():
    a = account()
    client, _ = raw.client(a, [activity(1)], [activity(1)], page_size=1, max_pages=2)
    with pytest.raises(ReadOnlyError) as error:
        client.read_activities(raw.AT - timedelta(minutes=1))
    assert error.value.code is ReadErrorCode.PAGINATION


def test_activity_pagination_exhausts_with_account_brackets():
    a = account()
    client, fake = raw.client(a, [activity(1), activity(2)], [activity(3)], a, page_size=2)
    result = client.read_activities(raw.AT - timedelta(minutes=1))
    assert len(result.records) == 3 and len(result.page_hashes) == 2
    pages = [r for r in fake.calls if r.endpoint is Endpoint.ACTIVITIES]
    assert pages[0].cursor is None and pages[1].cursor == activity(2)["id"]
    assert result.identity_hashes[0] == result.identity_hashes[1]


def test_activity_valid_bounded_creation_order_across_pages():
    a = account()
    events = (
        activity(1, created_at="2026-11-10T15:59:50Z"),
        activity(2, created_at="2026-11-10T15:59:40Z"),
        activity(3, created_at="2026-11-10T15:59:30Z"),
    )
    client, fake = raw.client(a, list(events[:2]), [events[2]], a, page_size=2)
    observed = client.read_activities(raw.AT - timedelta(minutes=1), raw.AT)
    assert len(observed.records) == 3 and len(observed.page_hashes) == 2
    pages = [request for request in fake.calls if request.endpoint is Endpoint.ACTIVITIES]
    assert pages[0].parameters()["until"] == "2026-11-10T16:00:00Z"
    assert pages[1].cursor == events[1]["id"]


@pytest.mark.parametrize("cross_page", [False, True])
def test_activity_missing_creation_time_does_not_erase_known_order(cross_page):
    a = account()
    events = [
        activity(1, created_at="2026-11-10T15:59:40Z"),
        activity(2),
        activity(3, created_at="2026-11-10T15:59:41Z"),
    ]
    if cross_page:
        client, _ = raw.client(a, events[:2], events[2:], a, page_size=2)
    else:
        client, _ = raw.client(a, events, a)
    with pytest.raises(ReadOnlyError) as error:
        client.read_activities(raw.AT - timedelta(minutes=1), raw.AT)
    assert error.value.code is ReadErrorCode.PAGINATION


@pytest.mark.parametrize("cross_page", [False, True])
def test_activity_nanosecond_ordering_survives_missing_creation_time(cross_page):
    a = account()
    events = [
        activity(1, created_at="2026-11-10T15:59:40.123456789Z"),
        activity(2),
        activity(3, created_at="2026-11-10T15:59:40.123456790Z"),
    ]
    if cross_page:
        client, _ = raw.client(a, events[:2], events[2:], a, page_size=2)
    else:
        client, _ = raw.client(a, events, a)
    with pytest.raises(ReadOnlyError) as error:
        client.read_activities(raw.AT - timedelta(minutes=1), raw.AT)
    assert error.value.code is ReadErrorCode.PAGINATION


def test_activity_one_nanosecond_after_window_start_is_valid():
    a = account()
    event = activity(1, created_at="2026-11-10T15:59:00.000000001Z")
    client, _ = raw.client(a, [event], a)
    result = client.read_activities(raw.AT - timedelta(minutes=1), raw.AT)
    assert result.records[0].activity_id == event["id"]


def test_activity_one_nanosecond_before_window_end_with_offset_is_valid():
    a = account()
    event = activity(1, created_at="2026-11-10T10:59:59.999999999-05:00")
    client, _ = raw.client(a, [event], a)
    result = client.read_activities(raw.AT - timedelta(minutes=1), raw.AT)
    assert result.records[0].activity_id == event["id"]


def test_activity_valid_known_missing_known_descending_across_pages():
    a = account()
    events = [
        activity(1, created_at="2026-11-10T15:59:40.123456790Z"),
        activity(2),
        activity(3, created_at="2026-11-10T10:59:40.123456789-05:00"),
    ]
    client, _ = raw.client(a, events[:2], events[2:], a, page_size=2)
    result = client.read_activities(raw.AT - timedelta(minutes=1), raw.AT)
    assert len(result.records) == 3 and result.records[1].created_at is None


def test_activity_nanosecond_regression_across_pages_without_missing_time():
    a = account()
    first = activity(1, created_at="2026-11-10T15:59:40.123456789Z")
    second = activity(2, created_at="2026-11-10T10:59:40.123456790-05:00")
    client, _ = raw.client(a, [first], [second], a, page_size=1)
    with pytest.raises(ReadOnlyError) as error:
        client.read_activities(raw.AT - timedelta(minutes=1), raw.AT)
    assert error.value.code is ReadErrorCode.PAGINATION


@pytest.mark.parametrize(
    "created_at",
    [
        "2026-11-10T15:59:00Z",
        "2026-11-10T16:00:00Z",
        "2026-11-10T15:59:00.000000000Z",
        "2026-11-10T10:59:00-05:00",
    ],
)
def test_activity_exact_window_boundaries_are_excluded(created_at):
    a = account()
    client, _ = raw.client(a, [activity(created_at=created_at)], a)
    with pytest.raises(ReadOnlyError) as error:
        client.read_activities(raw.AT - timedelta(minutes=1), raw.AT)
    assert error.value.code is ReadErrorCode.PAGINATION


@pytest.mark.parametrize("created_at", ["invalid", "2026-11-10T15:59:00.1234567890Z"])
def test_activity_invalid_creation_time_fails_closed(created_at):
    a = account()
    client, _ = raw.client(a, [activity(created_at=created_at)], a)
    with pytest.raises(ReadOnlyError) as error:
        client.read_activities(raw.AT - timedelta(minutes=1), raw.AT)
    assert error.value.code is ReadErrorCode.DATA


@pytest.mark.parametrize(
    "events",
    [
        [activity(1, created_at="2026-11-10T15:00:00Z")],
        [activity(1, created_at="2026-11-10T16:00:00Z")],
        [
            activity(1, created_at="2026-11-10T15:59:10Z"),
            activity(2, created_at="2026-11-10T15:59:20Z"),
        ],
    ],
)
def test_activity_window_or_descending_creation_order_violation(events):
    a = account()
    client, _ = raw.client(a, events, a)
    with pytest.raises(ReadOnlyError) as error:
        client.read_activities(raw.AT - timedelta(minutes=1))
    assert error.value.code is ReadErrorCode.PAGINATION


def test_missing_creation_time_stays_unverified_not_complete(monkeypatch):
    session, _, _, c = session_case(monkeypatch, activities=(activity(date="2026-11-09"),))
    _, cap, records = session.consume_financial(session.collect(), c.policy)
    assert records.records[0].created_at is None
    assert cap.outcome is AdmissionOutcome.INDETERMINATE and cap.headroom is None


@pytest.mark.parametrize(
    "path",
    [
        "/v2/account/activities?after=2026-11-10T15%3A59%3A00Z&until=2026-11-10T16%3A00%3A00Z&direction=asc&page_size=100",
        "/v2/account/activities?after=2026-11-10T15%3A59%3A00Z&until=2026-11-10T16%3A00%3A00Z&direction=desc&page_size=100&activity_types=FEE",
        "/v2/account/activities?after=2026-11-10T15%3A59%3A00Z&until=2026-11-10T16%3A00%3A00Z&direction=desc&page_size=100&page_size=100",
        "/v2/account/activities?after=2026-11-10T15%3A59%3A00Z&direction=desc&page_size=100",
        "https://api.alpaca.markets/v2/account/activities",
    ],
)
def test_activity_https_primitive_rejects_unapproved_scope(path):
    config = PaperReadConfig(enabled=True, credentials=raw.CREDS, account_id=raw.ACCOUNT)
    with pytest.raises(ReadOnlyError):
        _get_https("paper-api.alpaca.markets", path, config)


def test_financial_same_session_contract_b_remains_indeterminate(monkeypatch):
    session, fake, _, c = session_case(monkeypatch)
    observed_inputs = []
    original = module.assess_paper_spending_cap

    def assess(*args, **kwargs):
        observed_inputs.append(args[1])
        return original(*args, **kwargs)

    monkeypatch.setattr(module, "assess_paper_spending_cap", assess)
    handle = session.collect()
    assert len(fake.calls) == 10
    bridge, cap, activities = session.consume_financial(handle, c.policy)
    assert len(fake.calls) == 10 and activities.records == ()
    assert bridge.trading_authorized is False
    assert cap.outcome is AdmissionOutcome.INDETERMINATE
    assert cap.headroom is None and cap.trading_authorized is False
    assert any(f.subject == "coverage" for f in cap.findings)
    assert any(f.subject == "local" for f in cap.findings)
    assert any(f.subject == "fees" for f in cap.findings)
    coverage = observed_inputs[0].coverage
    assert coverage.complete is None and coverage.unresolved_activity is None
    assert coverage.fee_liabilities is None and coverage.pending_adjustments is None
    assert coverage.other_liabilities is None and coverage.order_obligations is None
    with pytest.raises(ReadOnlyError):
        session.consume_financial(handle, c.policy)


def test_market_and_financial_capture_share_one_handle(monkeypatch):
    session, paper, _, c = session_case(monkeypatch, market_feed=QuoteFeed.IEX)
    market = market_fixtures.FakeGET(
        market_fixtures.asset(), market_fixtures.quote(), market_fixtures.session()
    )
    monkeypatch.setattr(PaperEvidenceHTTP, "get", lambda self, req, cfg: market.get(req, cfg))
    monkeypatch.setattr(MarketDataHTTP, "get", lambda self, req, cfg: market.get(req, cfg))
    bridge, cap, activities = session.consume_financial(session.collect(), c.policy)
    assert len(paper.calls) == 10 and len(market.calls) == 3
    assert activities.endpoint is Endpoint.ACTIVITIES
    assert bridge.evidence.quotation.feed == "iex"
    assert cap.outcome is AdmissionOutcome.BLOCKED  # SIP Contract B remains separate.
    assert not cap.trading_authorized


def test_known_transfer_blocks_without_inventing_other_liabilities(monkeypatch):
    session, _, _, c = session_case(monkeypatch, account_changes={"pending_transfer_out": "12.50"})
    _, cap, _ = session.consume_financial(session.collect(), c.policy)
    assert cap.outcome is AdmissionOutcome.BLOCKED
    assert any(
        f.subject == "coverage" and f.outcome is AdmissionOutcome.BLOCKED for f in cap.findings
    )
    assert cap.headroom is None


def test_known_pending_regulatory_fee_blocks(monkeypatch):
    session, _, _, c = session_case(monkeypatch, account_changes={"pending_reg_taf_fees": "0.10"})
    _, cap, _ = session.consume_financial(session.collect(), c.policy)
    assert cap.outcome is AdmissionOutcome.BLOCKED
    assert any(
        f.subject == "coverage" and f.outcome is AdmissionOutcome.BLOCKED for f in cap.findings
    )


@pytest.mark.parametrize(
    "field,value", [("accrued_fees", "1.25"), ("intraday_adjustments", "-3.00")]
)
def test_historical_or_net_field_is_not_invented_as_pending_liability(monkeypatch, field, value):
    session, _, _, c = session_case(monkeypatch, account_changes={field: value})
    _, cap, _ = session.consume_financial(session.collect(), c.policy)
    assert cap.outcome is AdmissionOutcome.INDETERMINATE


def test_mutated_activity_response_cannot_be_consumed(monkeypatch):
    session, _, _, c = session_case(monkeypatch, activities=(activity(),))
    handle = session.collect()
    index = next(
        i for i, r in enumerate(session._receipts) if r.request.endpoint is Endpoint.ACTIVITIES
    )
    session._receipts[index] = replace(session._receipts[index], body=raw.encoded([activity(2)]))
    with pytest.raises(ReadOnlyError):
        session.consume_financial(handle, c.policy)
    assert session._revoked


def test_coordinated_activity_request_rewrite_cannot_replace_original(monkeypatch):
    session, _, _, c = session_case(monkeypatch)
    handle = session.collect()
    index = next(
        i
        for i, receipt in enumerate(session._receipts)
        if receipt.request.endpoint is Endpoint.ACTIVITIES
    )
    original_facts = session._read_originals[index].request_facts
    changed = session._activity_after - timedelta(seconds=10)
    vars(session._receipts[index].request)["activity_after"] = changed
    vars(session._acquisitions[index][0])["activity_after"] = changed
    session._activity_after = changed
    assert session._read_originals[index].request_facts == original_facts
    with pytest.raises(ReadOnlyError):
        session.consume_financial(handle, c.policy)
    assert session._revoked and session._handle is None


def test_coordinated_parser_ticks_and_observations_cannot_shift_capture(monkeypatch):
    session, _, _, c = session_case(monkeypatch)
    handle = session.collect()
    original_ticks = session._tick_facts
    delta = timedelta(seconds=1)

    def shifted(observation):
        return replace(
            observation,
            started_at=observation.started_at - delta,
            completed_at=observation.completed_at - delta,
            records=tuple(
                replace(record, retrieved_at=record.retrieved_at - delta)
                for record in observation.records
            ),
        )

    session._remote = replace(
        session._remote,
        account=shifted(session._remote.account),
        orders=shifted(session._remote.orders),
        positions=shifted(session._remote.positions),
    )
    session._activities = shifted(session._activities)
    session._ticks = [value - delta for value in session._ticks]
    assert session._tick_facts == original_ticks
    with pytest.raises(ReadOnlyError):
        session.consume_financial(handle, c.policy)
    assert session._revoked and session._handle is None


def test_exact_signed_decimal_is_context_independent_and_rejects_invalid_scale():
    with localcontext() as context:
        context.prec = 3
        assert signed_decimal_value("-123.456789") == Decimal("-123.456789")
        assert signed_decimal_value("-0.000000000000000001") == Decimal("-0.000000000000000001")
        for value in ("-1e-19", "-1e19"):
            with pytest.raises(ReadOnlyError):
                signed_decimal_value(value)


@pytest.mark.parametrize("encoded", ["-0", "-0.00", "-0E-18"])
def test_signed_decimal_preserves_valid_negative_zero(encoded):
    actual = signed_decimal_value(encoded)
    assert actual.as_tuple() == Decimal(encoded).as_tuple()
    assert actual.is_zero() and actual.is_signed()


def test_signed_decimal_preserves_nonzero_sign_and_source_scale():
    for encoded in ("123.4500", "-123.4500", "-0.000000000000000001"):
        assert signed_decimal_value(encoded).as_tuple() == Decimal(encoded).as_tuple()


def test_activity_and_account_preserve_signed_zero():
    client, _ = raw.client(account(intraday_adjustments="-0.00"))
    assert (
        client.read_account().records[0].intraday_adjustments.as_tuple()
        == Decimal("-0.00").as_tuple()
    )
    a = account()
    client, _ = raw.client(a, [activity(net_amount="-0E-18")], a)
    assert (
        client.read_activities(raw.AT - timedelta(minutes=1)).records[0].net_amount.as_tuple()
        == Decimal("-0E-18").as_tuple()
    )


@pytest.mark.parametrize("invalid", [True, 0.1, "NaN", "Infinity", "-1e-19"])
def test_signed_decimal_still_rejects_invalid_values(invalid):
    with pytest.raises(ReadOnlyError):
        signed_decimal_value(invalid)


def test_contradictory_account_bracket_and_failed_activity_reject_publication(monkeypatch):
    values = (
        account(),
        account(),
        [],
        account(),
        account(),
        [],
        account(),
        account(),
        [],
        account(pending_transfer_out="3"),
    )
    session, _, _, _ = session_case(monkeypatch, responses=values)
    with pytest.raises(ReadOnlyError):
        session.collect()
    assert session._handle is None and session._revoked


@pytest.mark.parametrize(
    "replacement", [TimeoutError(), (403, b"forbidden"), [activity(1), activity(1)]]
)
def test_activity_failure_never_publishes_handle(monkeypatch, replacement):
    a = account()
    values = (a, a, [], a, a, [], a, a, replacement)
    session, _, _, _ = session_case(monkeypatch, responses=values)
    with pytest.raises(ReadOnlyError):
        session.collect()
    assert session._handle is None and session._revoked


def test_financial_session_expiry_and_revocation(monkeypatch):
    session, _, clock, c = session_case(monkeypatch)
    handle = session.collect()
    clock.advance(timedelta(minutes=3))
    with pytest.raises(ReadOnlyError):
        session.consume_financial(handle, c.policy)
    session, _, _, c = session_case(monkeypatch)
    handle = session.collect()
    session.revoke()
    with pytest.raises(ReadOnlyError):
        session.consume_financial(handle, c.policy)


def test_no_new_financial_get_without_opt_in(monkeypatch):
    def forbidden(*a, **k):
        pytest.fail("offline network")

    monkeypatch.setattr(PaperHTTPTransport, "get", forbidden)
    s = SingleMacPaperGETSession(activity_after=raw.AT - timedelta(minutes=1))
    with pytest.raises(ReadOnlyError) as error:
        s.collect()
    assert error.value.code is ReadErrorCode.OFFLINE
