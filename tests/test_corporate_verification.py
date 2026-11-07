"""Authored event/price fixtures and independent arithmetic; no live API calls."""

import json
from datetime import UTC, date, datetime
from decimal import Decimal, localcontext
from urllib.parse import parse_qs, urlsplit

import pytest

from alphaforge.backtesting.actions import CashDividend, Evidence
from alphaforge.backtesting.engine import BacktestEngine
from alphaforge.backtesting.models import (
    BacktestError,
    DataSource,
    Fill,
    Order,
    OrderRequest,
    PriceBasis,
    Side,
)
from alphaforge.backtesting.portfolio import Portfolio
from alphaforge.data.storage import sha256
from alphaforge.verification.alpaca import Credentials, Reply, VerificationError
from alphaforge.verification.corporate_actions import (
    QUERIES,
    ActionQuery,
    CorporateActionClient,
    compare,
    normalize,
    verify,
)
from alphaforge.verification.corporate_examples import accounting_examples, neutral_split_check

D = Decimal
NOW = datetime(2026, 11, 7, tzinfo=UTC)
CREDS = Credentials("synthetic-ca-key", "synthetic-ca-secret")
SPLIT, DIVIDEND = QUERIES


def event(symbol="NVDA", **changes):
    result = {
        "id": "11111111-1111-4111-8111-111111111111",
        "symbol": symbol,
        "cusip": "67066G104" if symbol == "NVDA" else "594918104",
        "isin": "",
        "currency": "USD",
        "process_date": "2024-06-10" if symbol == "NVDA" else "2024-05-15",
        "ex_date": "2024-06-10" if symbol == "NVDA" else "2024-05-15",
        "record_date": "2024-06-06" if symbol == "NVDA" else "2024-05-16",
        "payable_date": "2024-06-07" if symbol == "NVDA" else "2024-06-13",
    }
    result.update(
        {"old_rate": 1, "new_rate": 10}
        if symbol == "NVDA"
        else {"rate": 0.75, "special": False, "foreign": False}
    )
    result.update(changes)
    return result


def reply(rows=None, query=SPLIT, token=None, **groups):
    return Reply(
        200,
        json.dumps(
            {
                "corporate_actions": {
                    query.kind + "s": [event(query.symbol)] if rows is None else rows,
                    **groups,
                },
                "next_page_token": token,
            }
        ).encode(),
    )


def client(*replies, **options):
    responses, calls = list(replies), []

    def transport(url, credentials, timeout):
        calls.append((url, timeout))
        result = responses.pop(0)
        if isinstance(result, Exception):
            raise result
        return result

    return CorporateActionClient(
        CREDS, transport=transport, clock=lambda: NOW, sleep=lambda _: None, **options
    ), calls


@pytest.mark.parametrize("query", QUERIES)
def test_valid_fields_are_partial_not_historical_admission(query):
    api, calls = client(reply(query=query))
    download = api.fetch(query)
    records, issues = normalize(download, query)
    assert not issues
    comparison = compare(records, query)
    assert comparison["status"] == "PARTIAL"
    assert not any(v["status"] == "MISMATCH" for v in comparison["fields"])
    fields = {v["field"]: v for v in comparison["fields"]}
    assert fields["ex_date"]["status"] == "MATCH"
    if query.symbol == "MSFT":
        assert fields["declaration_date"]["status"] == "MISSING"
        assert fields["declaration_date"]["provider"] is None
        assert fields["rate"]["provider"] == "0.75"
    else:
        assert fields["new_rate/old_rate"]["provider"] == "10"
        assert fields["payable_date_vs_distribution_date"]["status"] == "MATCH_DATE_ONLY"
    parts = urlsplit(calls[0][0])
    params = parse_qs(parts.query)
    assert parts.scheme == "https" and parts.netloc == "data.alpaca.markets"
    assert parts.path == "/v1/corporate-actions" and calls[0][1] == 10
    assert params["data_quality"] == ["all"] and params["region"] == ["us"]
    assert params["end"] == [query.end] and params["symbols"] == [query.symbol]
    assert CREDS.key not in calls[0][0] and CREDS.secret not in calls[0][0]


@pytest.mark.parametrize(
    "changes",
    [
        {"new_rate": 0},
        {"old_rate": -1},
        {"new_rate": 1, "old_rate": 10},
        {"new_rate": True},
        {"new_rate": "10"},
        {"new_rate": None},
    ],
)
def test_invalid_or_reversed_split_rates(changes):
    api, _ = client(reply([event(**changes)]))
    records, issues = normalize(api.fetch(SPLIT), SPLIT)
    assert issues and compare(records, SPLIT)["status"] == "FAILED"


@pytest.mark.parametrize("rate", [0, -1, True, "0.75", "sNaN", None, 1e-13, 1e10])
def test_invalid_dividend_amounts(rate):
    api, _ = client(reply([event("MSFT", rate=rate)], query=DIVIDEND))
    records, issues = normalize(api.fetch(DIVIDEND), DIVIDEND)
    assert issues and compare(records, DIVIDEND)["status"] == "FAILED"


@pytest.mark.parametrize(
    "field",
    [
        "id",
        "cusip",
        "process_date",
        "ex_date",
        "record_date",
        "payable_date",
        "rate",
        "currency",
        "special",
        "foreign",
    ],
)
def test_incomplete_processed_record_is_not_trusted(field, tmp_path):
    row = event("MSFT")
    del row[field]
    api, _ = client(reply([row], query=DIVIDEND))
    path = verify(DIVIDEND, api, tmp_path)
    report = json.loads(path.read_bytes())
    assert report["status"] == "FAILED" and report["validation_issues"]
    assert (path.parent / "FAILED.json").exists()
    assert not (path.parent / "COMPLETE.json").exists()


@pytest.mark.parametrize(
    "changes",
    [
        {"record_date": "2024-05-14"},
        {"payable_date": "2024-05-14"},
        {"ex_date": "2024-5-15"},
        {"currency": ""},
        {"currency": "EUR"},
        {"currency": 1},
        {"symbol": "NVDA"},
        {"cusip": ""},
        {"isin": "US0000000000"},
        {"special": True},
        {"foreign": True},
        {"sub_type": "return_of_capital"},
        {"due_bill_on_date": "2024-05-01"},
        {"declaration_date": "2024-03-12"},
    ],
)
def test_conflicting_unsupported_or_unexpected_fields(changes):
    api, _ = client(
        reply(
            [event("MSFT", **changes)]
            if "symbol" not in changes
            else [{**event("MSFT"), **changes}],
            query=DIVIDEND,
        )
    )
    records, issues = normalize(api.fetch(DIVIDEND), DIVIDEND)
    assert issues and compare(records, DIVIDEND)["status"] == "FAILED"


@pytest.mark.parametrize(
    "query,changes",
    [
        (SPLIT, {"new_rate": 5}),
        (DIVIDEND, {"rate": 0.76}),
        (DIVIDEND, {"payable_date": "2024-06-14"}),
    ],
)
def test_well_formed_provider_issuer_disagreements(query, changes):
    api, _ = client(reply([event(query.symbol, **changes)], query=query))
    records, issues = normalize(api.fetch(query), query)
    assert not issues
    result = compare(records, query)
    assert result["status"] == "FAILED"
    assert any(v["status"] == "MISMATCH" for v in result["fields"])


def test_different_split_date_semantics_are_not_silently_equal():
    api, _ = client(reply([event(payable_date="2024-06-10")]))
    records, issues = normalize(api.fetch(SPLIT), SPLIT)
    assert not issues
    result = compare(records, SPLIT)
    check = next(v for v in result["fields"] if v["field"] == "payable_date_vs_distribution_date")
    assert check["provider"] == "2024-06-10" and check["issuer"] == "2024-06-07"
    assert check["status"] == "UNVERIFIED"


def test_date_mismatch_is_visible_even_with_unsupported_due_bill_terms():
    # Authored regression fixture, not a copied provider record.
    api, _ = client(reply([event(record_date="2024-06-07", due_bill_redemption_date="2024-06-11")]))
    records, issues = normalize(api.fetch(SPLIT), SPLIT)
    assert issues
    result = compare(records, SPLIT)
    field = next(item for item in result["fields"] if item["field"] == "record_date")
    assert field["status"] == "MISMATCH" and result["status"] == "FAILED"


def test_null_currency_is_not_inferred_from_us_region():
    api, _ = client(reply([event("MSFT", currency=None)], query=DIVIDEND))
    records, issues = normalize(api.fetch(DIVIDEND), DIVIDEND)
    assert issues
    result = compare(records, DIVIDEND)
    field = next(item for item in result["fields"] if item["field"] == "currency")
    assert field["status"] == "MISSING" and field["provider"] is None


def test_cusip_checksum_failure_is_not_identity_evidence():
    api, _ = client(reply([event(cusip="67066G105")]))
    _, issues = normalize(api.fetch(SPLIT), SPLIT)
    assert any(i["code"] == "missing_or_ambiguous_cusip" for i in issues)


def test_pagination_retains_bytes_and_covers_every_page():
    first = reply([], token="synthetic-next")
    second = reply()
    api, calls = client(first, second)
    download = api.fetch(SPLIT)
    assert [p.body for p in download.pages] == [first.body, second.body]
    assert download.attempts == 2 and len(download.bars) == 1
    assert parse_qs(urlsplit(calls[1][0]).query)["page_token"] == ["synthetic-next"]


@pytest.mark.parametrize(
    "responses,options,code",
    [
        ([reply([], token="same"), reply([], token="same")], {}, "token_repeated"),
        ([reply([], token="more")], {"max_pages": 1}, "limit_incomplete"),
        ([reply([], token="more"), Reply(403, b"")], {}, "access_denied"),
    ],
)
def test_truncation_never_publishes_a_success(responses, options, code, tmp_path):
    api, calls = client(*responses, **options)
    path = verify(SPLIT, api, tmp_path)
    report = json.loads(path.read_bytes())
    assert code in report["error_code"]
    assert report["status"] == "FAILED" and report["request_attempts"] == len(calls)
    assert not list(path.parent.glob("raw/*"))
    assert not (path.parent / "COMPLETE.json").exists()


@pytest.mark.parametrize("same_id", [True, False])
def test_duplicate_records_are_not_deduplicated(same_id, tmp_path):
    other = event() if same_id else event(id="22222222-2222-4222-8222-222222222222")
    api, _ = client(reply([event(), other]))
    report = json.loads(verify(SPLIT, api, tmp_path).read_bytes())
    assert report["status"] == "FAILED"


@pytest.mark.parametrize(
    "body",
    [
        b"{}",
        b'{"corporate_actions":{}}',
        b'{"corporate_actions":null,"next_page_token":null}',
        b'{"corporate_actions":{"new_api_group":[]},"next_page_token":null}',
        b'{"corporate_actions":{},"next_page_token":null,"new":1}',
        b'{"corporate_actions":{},"next_page_token":""}',
        b'{"corporate_actions":{},"corporate_actions":{},"next_page_token":null}',
    ],
)
def test_schema_drift_or_missing_pagination_is_failure(body, tmp_path):
    api, _ = client(Reply(200, body))
    report = json.loads(verify(SPLIT, api, tmp_path).read_bytes())
    expected = (
        "sensitive_response_rejected"
        if body.count(b'"corporate_actions"') > 1
        else "invalid_corporate_action_schema_or_numeric_token"
    )
    assert report["error_code"] == expected


@pytest.mark.parametrize(
    "token", ["NaN", "Infinity", "1e9999999999999999999", "1e-9999999999999999999", "1" * 5000]
)
def test_extreme_numeric_tokens_are_safe(token, tmp_path):
    body = reply(query=DIVIDEND).body.replace(b'"rate": 0.75', b'"rate": ' + token.encode())
    api, _ = client(Reply(200, body))
    path = verify(DIVIDEND, api, tmp_path)
    assert json.loads(path.read_bytes())["status"] == "FAILED"
    assert not (path.parent / "COMPLETE.json").exists()


@pytest.mark.parametrize("status", [401, 403, 302, 400])
def test_permanent_http_failures_are_not_retried_or_leaked(status, tmp_path):
    api, calls = client(Reply(status, CREDS.secret.encode()))
    path = verify(SPLIT, api, tmp_path)
    report = json.loads(path.read_bytes())
    assert report["api_error_status"] == status and len(calls) == 1
    assert all(CREDS.secret.encode() not in p.read_bytes() for p in path.parent.iterdir())


def test_rate_limit_and_network_retries_are_bounded(tmp_path):
    api, calls = client(Reply(429, b"", "0"), reply())
    assert api.fetch(SPLIT).attempts == len(calls) == 2
    api, calls = client(Reply(429, b"", "60"))
    with pytest.raises(VerificationError, match="retry_later"):
        api.fetch(SPLIT)
    assert len(calls) == 1
    api, calls = client(RuntimeError(CREDS.secret), RuntimeError(CREDS.secret))
    path = verify(SPLIT, api, tmp_path)
    assert len(calls) == 2
    assert CREDS.secret.encode() not in path.read_bytes()


def test_unsupported_events_and_empty_results_do_not_attest_no_actions(tmp_path):
    api, _ = client(reply([], reverse_splits=[{}]))
    with pytest.raises(VerificationError, match="unsupported"):
        api.fetch(SPLIT)
    api, _ = client(reply([]))
    report = json.loads(verify(SPLIT, api, tmp_path).read_bytes())
    assert report["status"] == "FAILED"
    assert report["action_schedule_complete"] is False


def test_secret_echoes_even_unicode_escaped_are_not_saved(tmp_path):
    raw = reply([event(note=CREDS.secret)]).body
    raw = raw.replace(
        CREDS.secret.encode(), "".join(f"\\u{ord(c):04x}" for c in CREDS.secret).encode()
    )
    api, _ = client(Reply(200, raw))
    path = verify(SPLIT, api, tmp_path)
    assert json.loads(path.read_bytes())["error_code"] == "sensitive_response_rejected"
    assert not list(path.parent.glob("raw/*"))


def test_report_inventory_reproducibility_and_provenance(tmp_path):
    paths = []
    for _ in range(2):
        api, _ = client(reply(query=DIVIDEND))
        paths.append(verify(DIVIDEND, api, tmp_path))
    assert paths[0].parent != paths[1].parent
    assert (paths[0].parent / "normalized.json").read_bytes() == (
        paths[1].parent / "normalized.json"
    ).read_bytes()
    for path in paths:
        report = json.loads(path.read_bytes())
        assert report["acquired_at_utc"] == NOW.isoformat()
        assert report["historical_availability"] == "UNVERIFIED"
        assert (
            report["execution_admission"] is False and report["action_schedule_complete"] is False
        )
        assert report["normalized_sha256"] == sha256(path.parent / "normalized.json")
        manifest = json.loads((path.parent / "COMPLETE.json").read_bytes())
        assert set(manifest["expected_artifacts"]) == {
            "verification.json",
            "normalized.json",
            "report.md",
            "raw/page-001.json",
        }
        for name, digest in manifest["artifacts_sha256"].items():
            assert sha256(path.parent / name) == digest


def test_blocked_second_query_performs_no_http(tmp_path):
    api, calls = client()
    path = verify(DIVIDEND, api, tmp_path, blocked=True)
    assert not calls
    assert json.loads(path.read_bytes())["error_code"] == "not_attempted_after_access_failure"


def test_decimal_context_does_not_round_provider_rate():
    api, _ = client(reply(query=DIVIDEND))
    with localcontext() as context:
        context.prec = 1
        records, issues = normalize(api.fetch(DIVIDEND), DIVIDEND)
        assert not issues
        assert compare(records, DIVIDEND)["status"] == "PARTIAL"


def test_independent_synthetic_accounting_numbers():
    result = accounting_examples()
    before, after = result["split"]
    assert (before["shares"], after["shares"]) == (10, 100)
    assert D(before["basis"]) == D(after["basis"]) == D(1000)
    assert D(before["equity"]) == D(after["equity"]) == D(2000)
    expected = [
        (1000, 10, 1000, 0, 0, 0, 2000),
        (1000, 10, 1000, D("7.50"), D("7.50"), 0, 2000),
        (D("1992.50"), 0, 0, D("7.50"), D("7.50"), D("-7.50"), 2000),
        (2000, 0, 0, 0, D("7.50"), D("-7.50"), 2000),
    ]
    for row, values in zip(result["dividend"], expected, strict=True):
        assert (
            tuple(
                D(row[k])
                for k in (
                    "cash",
                    "shares",
                    "basis",
                    "receivable",
                    "dividend_income",
                    "realized",
                    "equity",
                )
            )
            == values
        )
        assert D(row["equity"]) == D(2000) + D(row["realized"]) + D(row["unrealized"]) + D(
            row["dividend_income"]
        )
    assert result["duplicate_payment_rejected"] is True


@pytest.mark.parametrize(
    "args",
    [
        (10, 10, 1, D(100), D(100)),
        (3, 1, 2, D(100), D(200)),
        (10, 0, 1, D(100), D(10)),
        (True, 10, 1, D(100), D(10)),
    ],
)
def test_price_share_unit_mismatch_fractional_and_invalid_quantities(args):
    with pytest.raises(VerificationError):
        neutral_split_check(*args)


def test_purchase_on_ex_date_has_no_entitlement_and_payment_is_not_early():
    evidence = Evidence("synthetic", "audit-fixture", NOW, "a" * 64, "synthetic only")
    dividend = CashDividend(
        "div",
        "MSFT",
        datetime(2024, 5, 15, 13, 30, tzinfo=UTC),
        datetime(2024, 3, 12, tzinfo=UTC),
        date(2024, 6, 13),
        D("0.75"),
        evidence,
        date(2024, 5, 16),
    )
    ledger = Portfolio()
    ledger.accrue_dividend(dividend)  # Before any opening purchase.
    order = Order("buy", OrderRequest("MSFT", Side.BUY, 10), date(2024, 5, 14), date(2024, 5, 15))
    ledger.apply_fill(Fill(order, date(2024, 5, 15), D("99.25"), D("99.25"), D(0)))
    with pytest.raises(BacktestError):
        ledger.pay_dividend("div", date(2024, 6, 12))
    ledger.pay_dividend("div", date(2024, 6, 13))
    snapshot = ledger.snapshot(date(2024, 6, 13), {"MSFT": D("99.25")})
    assert ledger.cash == D("1007.50") and snapshot.dividend_income == 0


def test_historical_admission_remains_disabled():
    seen = []
    with pytest.raises(BacktestError):
        BacktestEngine().run(
            {},
            DataSource("Alpaca Corporate Actions", "fixture", PriceBasis.RAW, False),
            "2024-06-01",
            "2024-07-01",
            lambda context: seen.append(context),
        )
    assert not seen


@pytest.mark.parametrize(
    "args",
    [
        ("SPY", "2024-06-01", "2024-06-30"),
        ("NVDA", "2024-6-1", "2024-06-30"),
        ("MSFT", "2024-01-01", "2024-12-31"),
        ("MSFT", "2024-06-30", "2024-03-01"),
    ],
)
def test_queries_are_narrow_and_canonical(args):
    with pytest.raises(VerificationError):
        ActionQuery(*args)
