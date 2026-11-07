"""Independent Phase 2D-C audit regressions; synthetic credentials and responses only."""

import json
from dataclasses import replace
from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path

import pytest

from alphaforge.verification.alpaca import Credentials, Download, Page, Reply, VerificationError
from alphaforge.verification.alpaca import _parse as parse_bars
from alphaforge.verification.corporate_actions import QUERIES, CorporateActionClient, verify
from alphaforge.verification.corporate_examples import neutral_split_check

QUERY = QUERIES[1]
NOW = datetime(2026, 11, 7, tzinfo=UTC)
CREDS = Credentials("audit-synthetic-key", 'audit-synthetic-"secret\\suffix')


def response(**changes):
    row = {
        "id": "11111111-1111-4111-8111-111111111111",
        "symbol": "MSFT",
        "cusip": "594918104",
        "currency": "USD",
        "process_date": "2024-06-13",
        "ex_date": "2024-05-15",
        "record_date": "2024-05-16",
        "payable_date": "2024-06-13",
        "rate": 0.75,
        "foreign": False,
        "special": False,
        **changes,
    }
    return json.dumps(
        {"corporate_actions": {"cash_dividends": [row]}, "next_page_token": None}
    ).encode()


def client(body):
    return CorporateActionClient(CREDS, transport=lambda *args: Reply(200, body), clock=lambda: NOW)


def assert_failed(path):
    report = json.loads(path.read_bytes())
    assert report["status"] == "FAILED"
    assert (path.parent / "FAILED.json").exists()
    assert not (path.parent / "COMPLETE.json").exists()
    assert report["historical_availability"] == "UNVERIFIED"
    assert report["execution_admission"] is False
    return report


def test_mutated_comparison_cannot_disagree_with_raw(tmp_path, monkeypatch):
    api = client(response(rate=0.76))
    download = api.fetch(QUERY)
    download.bars[0]["fields"]["rate"] = Decimal("0.75")
    monkeypatch.setattr(api, "fetch", lambda query: download)
    report = assert_failed(verify(QUERY, api, tmp_path))
    assert report["error_code"] == "raw_record_divergence"
    assert "comparison" not in report


def test_surrogate_retains_original_evidence_and_failed_report(tmp_path):
    body = response(record_date="\ud800")
    path = verify(QUERY, client(body), tmp_path)
    report = assert_failed(path)
    assert (path.parent / "raw/page-001.json").read_bytes() == body
    assert any(i["code"] == "missing_or_invalid_record_date" for i in report["validation_issues"])
    assert "\\ud800" in (path.parent / "report.md").read_text()


def test_extreme_split_prices_cannot_pass_conservation():
    with pytest.raises(VerificationError):
        neutral_split_check(10, 10, 1, Decimal("1e-1000200"), Decimal("2e-1000200"))


def test_escaped_credential_echo_is_never_published(tmp_path):
    body = response(unexpected_echo={"nested": [CREDS.secret]})
    path = verify(QUERY, client(body), tmp_path)
    report = assert_failed(path)
    assert report["error_code"] == "sensitive_response_rejected"
    assert not (path.parent / "raw").exists()
    assert not (path.parent / "normalized.json").exists()


@pytest.mark.parametrize("field,value", [("id", "changed"), ("rate", "0.75"), ("special", 0)])
def test_other_cached_record_mutations_are_detected(tmp_path, field, value):
    api = client(response())
    download = api.fetch(QUERY)
    download.bars[0]["fields"][field] = value
    report = assert_failed(verify(QUERY, api, tmp_path, imported=download))
    assert report["error_code"] == "raw_record_divergence"
    assert "comparison" not in report


def test_imported_evidence_is_reparsed_without_network_or_backdated_acquisition(tmp_path):
    body = response(rate=0.76)
    api = client(body)
    download = api.fetch(QUERY)
    api._transport = lambda *args: pytest.fail("offline import attempted HTTP")
    path = verify(QUERY, api, tmp_path, imported=download)
    report = assert_failed(path)
    assert report["acquisition_mode"] == "offline_imported_evidence"
    assert report["vendor_authenticity"] == "UNVERIFIED"
    assert report["http_status"] is None
    assert report["request_attempts"] == 0 and report["source_request_attempts"] == 1
    assert report["acquired_at_utc"] == NOW.isoformat()
    assert (path.parent / "raw/page-001.json").read_bytes() == body
    rate = next(v for v in report["comparison"]["fields"] if v["field"] == "rate")
    assert (rate["provider"], rate["issuer"], rate["status"]) == ("0.76", "0.75", "MISMATCH")


def test_injected_transport_does_not_claim_live_acquisition(tmp_path):
    report = json.loads(verify(QUERY, client(response()), tmp_path).read_bytes())
    assert report["acquisition_mode"] == "injected_client_or_transport"
    assert report["http_status"] is None
    assert report["comparison"]["event_id"] == "11111111-1111-4111-8111-111111111111"


@pytest.mark.parametrize(
    "damage",
    [
        "no_pages",
        "query",
        "symbol",
        "naive",
        "future",
        "extra_page",
        "truncated",
        "attempts",
        "mutable_body",
    ],
)
def test_imported_page_chain_must_be_complete_and_consistent(tmp_path, damage):
    api = client(response())
    download = api.fetch(QUERY)
    page = download.pages[0]
    if damage == "no_pages":
        download = replace(download, pages=())
    elif damage in ("query", "symbol"):
        params = {**page.parameters, "start" if damage == "query" else "symbols": "wrong"}
        download = replace(download, pages=(replace(page, parameters=params),))
    elif damage in ("naive", "future"):
        timestamp = "2026-11-07T00:00:00" if damage == "naive" else "2099-01-01T00:00:00+00:00"
        download = replace(download, pages=(replace(page, acquired_at_utc=timestamp),))
    elif damage == "extra_page":
        download = replace(download, pages=(page, page), attempts=2)
    elif damage == "truncated":
        body = json.loads(page.body)
        body["next_page_token"] = "missing-next-page"
        download = replace(download, pages=(replace(page, body=json.dumps(body).encode()),))
    elif damage == "mutable_body":
        download = replace(download, pages=(replace(page, body=bytearray(page.body)),))
    else:
        download = replace(download, attempts=0)
    report = assert_failed(verify(QUERY, api, tmp_path, imported=download))
    assert report["error_code"] == "invalid_raw_evidence_chain"
    assert "comparison" not in report


@pytest.mark.parametrize("wrong_token", [False, True])
def test_multi_page_import_is_bound_to_token_and_query(tmp_path, wrong_token):
    first = json.dumps({"corporate_actions": {}, "next_page_token": "next"}).encode()
    api = client(response())
    record = api.fetch(QUERY).bars
    pages = (
        Page(first, NOW.isoformat(), QUERY.parameters()),
        Page(
            response(),
            NOW.isoformat(),
            {**QUERY.parameters(), "page_token": "wrong" if wrong_token else "next"},
        ),
    )
    path = verify(QUERY, api, tmp_path, imported=Download(pages, record, 2))
    if wrong_token:
        assert assert_failed(path)["error_code"] == "invalid_raw_evidence_chain"
    else:
        report = json.loads(path.read_bytes())
        assert report["status"] == "PARTIAL" and report["pagination_count"] == 2
        assert report["pages"][1]["query"]["page_token"] == "next"


@pytest.mark.parametrize("field", ["currency", "id", "isin", "payable_date", "unexpected"])
def test_surrogates_in_other_fields_fail_safely(tmp_path, field):
    body = response(**{field: "\udfff"})
    path = verify(QUERY, client(body), tmp_path)
    assert_failed(path)
    assert (path.parent / "raw/page-001.json").read_bytes() == body


@pytest.mark.parametrize("failure", ["write", "rename"])
def test_interrupted_publication_preserves_prior_run(tmp_path, monkeypatch, failure):
    previous = verify(QUERY, client(response()), tmp_path)
    original = {p: p.read_bytes() for p in previous.parent.rglob("*") if p.is_file()}
    write = Path.write_bytes

    def bad_write(path, data):
        if path.name == "report.md":
            raise OSError(CREDS.secret)
        return write(path, data)

    def bad_rename(*args):
        raise OSError(CREDS.secret)

    if failure == "write":
        monkeypatch.setattr(Path, "write_bytes", bad_write)
    else:
        monkeypatch.setattr(Path, "rename", bad_rename)
    with pytest.raises(VerificationError, match="^report_publication_failed$"):
        verify(QUERY, client(response()), tmp_path)
    assert {p: p.read_bytes() for p in original} == original
    assert list(tmp_path.glob("run-*")) == [previous.parent]
    assert len(list(tmp_path.glob(".incomplete-*"))) == 1


@pytest.mark.parametrize(
    "price", ["1e1000000", "1e-13", "1." + "0" * 79 + "1", "NaN", "sNaN", "Infinity", "0", "-1"]
)
def test_unsupported_decimal_representations_are_rejected(price):
    with pytest.raises(VerificationError):
        neutral_split_check(10, 10, 1, Decimal(price), Decimal("0.1"))


def test_supported_small_prices_preserve_exact_units():
    assert neutral_split_check(13, 10, 1, Decimal("101.25"), Decimal("10.125")) == 130
    assert neutral_split_check(10, 10, 1, Decimal("1e-11"), Decimal("1e-12")) == 100
    with pytest.raises(VerificationError, match="mismatch"):
        neutral_split_check(10, 10, 1, Decimal("1e-11"), Decimal("2e-12"))


@pytest.mark.parametrize(
    "location", ["key", "value", "nested_json", "unicode", "escaped_content", "url", "base64"]
)
def test_secret_forms_are_rejected_in_both_parsers(tmp_path, location):
    import base64
    from urllib.parse import quote

    secret = CREDS.secret
    payload = {secret: "value"} if location == "key" else {"nested": [secret]}
    if location == "nested_json":
        payload = {"serialized": json.dumps(payload)}
    elif location == "escaped_content":
        payload = {"encoded": "".join(f"\\u{ord(c):04x}" for c in secret)}
    elif location == "url":
        payload = {"encoded": quote(secret, safe="")}
    elif location == "base64":
        payload = {"encoded": base64.b64encode(secret.encode()).decode()}
    body = response(unexpected=payload)
    if location == "unicode":
        body = body.replace(
            json.dumps(secret)[1:-1].encode(), "".join(f"\\u{ord(c):04x}" for c in secret).encode()
        )
    path = verify(QUERY, client(body), tmp_path)
    report = assert_failed(path)
    assert report["error_code"] == "sensitive_response_rejected"
    assert not (path.parent / "raw").exists()
    assert not (path.parent / "normalized.json").exists()
    for artifact in path.parent.iterdir():
        assert not CREDS.contains_secret(artifact.read_bytes())
    bars = json.dumps({"symbol": "SPY", "bars": [], "extra": payload}).encode()
    with pytest.raises(VerificationError, match="sensitive_response_rejected"):
        parse_bars(bars, CREDS)


def test_secret_in_imported_metadata_is_not_persisted(tmp_path):
    api = client(response())
    download = api.fetch(QUERY)
    page = replace(download.pages[0], parameters={**QUERY.parameters(), "extra": CREDS.secret})
    path = verify(QUERY, api, tmp_path, imported=replace(download, pages=(page,)))
    assert assert_failed(path)["error_code"] == "sensitive_response_rejected"
    assert not (path.parent / "raw").exists()


def test_unsafe_custom_error_never_reaches_disk(tmp_path, monkeypatch):
    api = client(response())

    def fail(query):
        raise VerificationError(CREDS.secret)

    monkeypatch.setattr(api, "fetch", fail)
    with pytest.raises(VerificationError, match="^sensitive_artifact_publication_rejected$"):
        verify(QUERY, api, tmp_path)
    assert not list(tmp_path.iterdir())
