"""Deterministic synthetic HTTP fixtures; these tests never contact Alpaca."""

import io
import json
from dataclasses import replace
from datetime import UTC, datetime
from pathlib import Path
from urllib.error import HTTPError
from urllib.parse import parse_qs, urlsplit

import pandas as pd
import pytest

from alphaforge.backtesting.engine import BacktestEngine
from alphaforge.backtesting.models import BacktestError, DataSource, PriceBasis
from alphaforge.data.storage import sha256
from alphaforge.verification import alpaca
from alphaforge.verification.alpaca import (
    Credentials,
    HistoricalClient,
    Query,
    Reply,
    VerificationError,
    normalize,
    verify,
)

CREDS = Credentials("synthetic-key-only", "synthetic-secret-only")
QUERY = Query("2026-06-01", "2026-06-06")
NOW = datetime(2026, 11, 7, tzinfo=UTC)


def bars():
    return [
        {
            "t": f"2026-06-0{day}T04:00:00Z",
            "o": 100 + day,
            "h": 102 + day,
            "l": 99 + day,
            "c": 101 + day,
            "v": 1000 + day,
        }
        for day in range(1, 6)
    ]


def reply(rows=None, token=None, **extra):
    return Reply(
        200,
        json.dumps(
            {
                "symbol": "SPY",
                "bars": bars() if rows is None else rows,
                "next_page_token": token,
                **extra,
            }
        ).encode(),
    )


class FakeHTTP:
    def __init__(self, *replies):
        self.replies, self.calls = list(replies), []

    def __call__(self, url, credentials, timeout):
        self.calls.append((url, timeout))  # Never save authentication objects or headers.
        response = self.replies.pop(0)
        if isinstance(response, Exception):
            raise response
        return response


def client(*replies, **kwargs):
    http = FakeHTTP(*replies)
    return HistoricalClient(
        CREDS, transport=http, clock=lambda: NOW, sleep=lambda _: None, **kwargs
    ), http


def test_five_bars_session_labels_and_safe_request_bounds():
    api, http = client(reply())
    download = api.fetch(QUERY)
    frame, validation = normalize(download, QUERY)
    assert validation == {
        "rows": 5,
        "first_session": "2026-06-01",
        "last_session": "2026-06-05",
        "expected_sessions": 5,
        "missing_sessions": 0,
        "duplicate_sessions": 0,
        "calendar": "XNYS",
        "structural_validation": "passed",
        "timestamp_semantics": "New York midnight daily bucket labels, not execution instants",
    }
    assert list(frame.date) == list(pd.date_range("2026-06-01", "2026-06-05"))
    url, timeout = http.calls[0]
    parts, params = urlsplit(url), parse_qs(urlsplit(url).query)
    assert parts.scheme == "https" and parts.netloc == "data.alpaca.markets"
    assert parts.path == "/v2/stocks/SPY/bars" and timeout == 10
    assert params["feed"] == ["sip"] and params["adjustment"] == ["raw"]
    assert params["start"] == ["2026-06-01T00:00:00-04:00"]
    assert params["end"] == ["2026-06-05T23:59:59.999999-04:00"]
    assert params["asof"] == ["-"]
    assert CREDS.key not in url and CREDS.secret not in url
    assert "adj_close" not in frame and "stock_splits" not in frame
    assert len(download.pages) == download.attempts == 1


def test_winter_midnight_uses_five_hour_offset_and_holiday_calendar():
    query = Query("2026-01-02", "2026-01-03")
    api, _ = client(reply([{**bars()[0], "t": "2026-01-02T05:00:00Z"}]))
    frame, _ = normalize(api.fetch(query), query)
    assert frame.date.iloc[0] == pd.Timestamp("2026-01-02")
    assert query.parameters()["start"].endswith("-05:00")


@pytest.mark.parametrize(
    "kwargs",
    [
        {"symbol": "QQQ"},
        {"feed": "iex"},
        {"adjustment": "all"},
        {"timeframe": "1Min"},
    ],
)
def test_query_rejects_wrong_scope(kwargs):
    with pytest.raises(VerificationError, match="only_SPY"):
        replace(QUERY, **kwargs)


@pytest.mark.parametrize(
    "start,end",
    [
        ("2026-06-01", "2026-06-01"),
        ("2026-06-06", "2026-06-01"),
        ("2026-06-01", "2026-07-03"),
        ("2026-6-1", "2026-06-06"),
        ("bad", "2026-06-06"),
        ("2026-06-06", "2026-06-07"),
    ],
)
def test_invalid_intervals_fail_before_http(start, end):
    with pytest.raises(VerificationError, match="invalid_interval"):
        Query(start, end)


@pytest.mark.parametrize(
    "timestamp",
    [
        "2026-06-01T00:00:00Z",
        "2026-06-01T13:30:00Z",
        "2026-06-01",
        "NaT",
        "bad",
    ],
)
def test_intraday_or_ambiguous_daily_timestamps_rejected(timestamp):
    rows = bars()
    rows[0]["t"] = timestamp
    api, _ = client(reply(rows))
    with pytest.raises(VerificationError):
        normalize(api.fetch(QUERY), QUERY)


@pytest.mark.parametrize(
    "transform",
    [
        lambda r: r[:2] + r[3:],
        lambda r: r + r[-1:],
        lambda r: r[::-1],
        lambda r: r + [{**r[-1], "t": "2026-06-08T04:00:00Z"}],
    ],
)
def test_missing_duplicate_unsorted_extra_sessions_not_repaired(transform):
    api, _ = client(reply(transform(bars())))
    with pytest.raises(VerificationError, match="session_coverage"):
        normalize(api.fetch(QUERY), QUERY)


@pytest.mark.parametrize(
    "field,value",
    [
        ("o", 0),
        ("c", -1),
        ("h", 99),
        ("l", 110),
        ("v", -1),
        ("o", True),
        ("v", "1000"),
        ("c", None),
    ],
)
def test_invalid_ohlcv_rejected(field, value):
    rows = bars()
    rows[0][field] = value
    api, _ = client(reply(rows))
    with pytest.raises(VerificationError, match="invalid_market_data"):
        normalize(api.fetch(QUERY), QUERY)


@pytest.mark.parametrize(
    "body",
    [
        b"",
        b"not json",
        b"[]",
        b'{"symbol":"SPY","bars":null}',
        b'{"symbol":"QQQ","bars":[]}',
        b'{"symbol":"SPY","bars":[],"symbol":"QQQ"}',
        b'{"symbol":"SPY","bars":[NaN]}',
        b'{"symbol":"SPY","bars":[Infinity]}',
    ],
)
def test_safe_json_parsing_rejects_malformed_payloads(body):
    api, _ = client(Reply(200, body))
    expected = "sensitive_response_rejected" if body.count(b'"symbol"') > 1 else "invalid_json"
    with pytest.raises(VerificationError, match=expected):
        api.fetch(QUERY)


@pytest.mark.parametrize(
    "extra",
    [
        {"feed": "iex"},
        {"adjustment": "split"},
        {"currency": "EUR"},
        {"adjusted": True},
    ],
)
def test_response_convention_contradictions_rejected(extra):
    api, _ = client(reply(**extra))
    with pytest.raises(VerificationError, match="convention_mismatch"):
        api.fetch(QUERY)


def test_empty_data_is_distinct_from_request_failure(tmp_path):
    api, _ = client(reply([]))
    empty = json.loads(verify(QUERY, api, tmp_path / "empty").read_text())
    api, _ = client(Reply(403, b"denied"))
    denied = json.loads(verify(QUERY, api, tmp_path / "denied").read_text())
    assert empty["status"] == "empty_data" and empty["api_error_status"] is None
    assert empty["pagination_count"] == 1
    assert denied["status"] == "verification_failed" and denied["api_error_status"] == 403
    assert denied["error_code"] == "access_denied"


def test_pagination_preserves_wire_bytes_and_does_not_truncate():
    first, second = reply(bars()[:2], "synthetic-next-page"), reply(bars()[2:])
    api, http = client(first, second)
    download = api.fetch(QUERY)
    frame, validation = normalize(download, QUERY)
    assert len(frame) == validation["rows"] == 5
    assert [p.body for p in download.pages] == [first.body, second.body]
    assert len(http.calls) == download.attempts == 2
    assert parse_qs(urlsplit(http.calls[1][0]).query)["page_token"] == ["synthetic-next-page"]


@pytest.mark.parametrize(
    "replies,kwargs,code",
    [
        ([reply(bars()[:1], "same"), reply(bars()[1:2], "same")], {}, "pagination_token_repeated"),
        ([reply(bars()[:1], "next")], {"max_pages": 1}, "pagination_limit_incomplete"),
        ([reply(bars()[:1], "next"), Reply(403, b"no")], {}, "access_denied"),
    ],
)
def test_incomplete_pagination_is_not_success(replies, kwargs, code):
    api, _ = client(*replies, **kwargs)
    with pytest.raises(VerificationError, match=code):
        api.fetch(QUERY)


@pytest.mark.parametrize(
    "status,code",
    [
        (401, "invalid_credentials"),
        (403, "access_denied"),
        (302, "http_failure"),
        (400, "http_failure"),
    ],
)
def test_auth_and_permanent_failures_not_retried(status, code):
    api, http = client(Reply(status, (CREDS.key + CREDS.secret).encode()))
    with pytest.raises(VerificationError, match=code) as caught:
        api.fetch(QUERY)
    assert caught.value.status == status and caught.value.attempts == len(http.calls) == 1
    assert CREDS.key not in repr(caught.value) and CREDS.secret not in repr(caught.value)


def test_rate_limit_is_bounded_and_honors_retry_after():
    waits = []
    http = FakeHTTP(Reply(429, b"", "1"), reply())
    api = HistoricalClient(CREDS, transport=http, clock=lambda: NOW, sleep=waits.append)
    assert api.fetch(QUERY).attempts == len(http.calls) == 2
    assert waits == [1]
    api, http = client(Reply(429, b"", "0"), Reply(429, b"", "0"))
    with pytest.raises(VerificationError, match="rate_limited"):
        api.fetch(QUERY)
    assert len(http.calls) == 2


@pytest.mark.parametrize("delay", ["60", "nan", "-1", "Wed, 07 Nov 2026 12:00:00 GMT"])
def test_long_or_ambiguous_retry_after_defers_without_early_retry(delay):
    api, http = client(Reply(429, b"", delay))
    with pytest.raises(VerificationError, match="retry_later"):
        api.fetch(QUERY)
    assert len(http.calls) == 1


def test_network_exceptions_and_server_error_bodies_do_not_leak(tmp_path, capsys):
    secret_text = CREDS.key + CREDS.secret
    api, http = client(RuntimeError(secret_text), RuntimeError(secret_text))
    path = verify(QUERY, api, tmp_path)
    report = json.loads(path.read_text())
    assert report["error_code"] == "network_failure" and len(http.calls) == 2
    for p in path.parent.rglob("*"):
        if p.is_file():
            assert CREDS.key.encode() not in p.read_bytes()
            assert CREDS.secret.encode() not in p.read_bytes()
    assert secret_text not in capsys.readouterr().out
    assert CREDS.key not in repr(CREDS) and CREDS.secret not in repr(CREDS)


@pytest.mark.parametrize("escaped", [False, True])
def test_echoed_secrets_in_success_body_are_not_persisted(tmp_path, escaped):
    body = reply(note=CREDS.secret).body
    if escaped:
        body = body.replace(
            CREDS.secret.encode(), "".join(f"\\u{ord(c):04x}" for c in CREDS.secret).encode()
        )
    api, _ = client(Reply(200, body))
    path = verify(QUERY, api, tmp_path)
    report = json.loads(path.read_text())
    assert report["error_code"] == "sensitive_response_rejected"
    assert not list(path.parent.glob("raw/*"))
    assert all(CREDS.secret.encode() not in p.read_bytes() for p in path.parent.iterdir())


def test_oversized_response_is_rejected():
    api, _ = client(Reply(200, b" " * (alpaca.MAX_BYTES + 1)))
    with pytest.raises(VerificationError, match="response_too_large"):
        api.fetch(QUERY)


def test_no_redirect_following_and_error_body_discarded(monkeypatch):
    assert (
        alpaca._NoRedirect().redirect_request(None, None, 302, "", {}, "https://example.invalid/")
        is None
    )

    class Opener:
        def open(self, request, timeout):
            assert request.get_method() == "GET" and request.full_url.startswith(alpaca.ENDPOINT)
            raise HTTPError(
                alpaca.ENDPOINT,
                302,
                CREDS.secret,
                {"Location": "https://example.invalid/"},
                io.BytesIO(CREDS.secret.encode()),
            )

    monkeypatch.setattr(alpaca, "build_opener", lambda *args: Opener())
    result = alpaca._http_get(alpaca.ENDPOINT, CREDS, 10)
    assert result.status == 302 and result.body == b""


def test_incomplete_current_session_is_rejected_before_http():
    http = FakeHTTP()
    api = HistoricalClient(
        CREDS, transport=http, clock=lambda: datetime(2026, 6, 5, 19, tzinfo=UTC)
    )
    with pytest.raises(VerificationError, match="incomplete_session"):
        api.fetch(QUERY)
    assert not http.calls


def test_evidence_hashes_inventory_and_prior_runs_preserved(tmp_path):
    api, _ = client(reply())
    path = verify(QUERY, api, tmp_path)
    original = path.read_bytes()
    report = json.loads(original)
    assert report["status"] == "structurally_valid_unverified_prices"
    assert report["execution_admission"] is False
    assert report["corporate_actions"] == "not requested; unknown, never inferred from bars"
    assert report["normalized_dataset_sha256"] == sha256(path.parent / "normalized.parquet")
    assert report["pages"][0]["raw_response_sha256"] == sha256(path.parent / "raw/page-001.json")
    assert report["pages"][0]["acquired_at_utc"] == NOW.isoformat()
    assert report["returned_timestamps"] == [b["t"] for b in bars()]
    manifest = json.loads((path.parent / "COMPLETE.json").read_text())
    assert set(manifest["expected_artifacts"]) == {
        "verification.json",
        "normalized.parquet",
        "raw/page-001.json",
    }
    for name, digest in manifest["artifacts_sha256"].items():
        assert sha256(path.parent / name) == digest
    api, _ = client(reply())
    assert verify(QUERY, api, tmp_path).parent != path.parent
    assert path.read_bytes() == original
    assert not list(tmp_path.glob(".incomplete-*"))


def test_normalized_output_is_not_an_execution_adapter():
    api, _ = client(reply())
    frame, _ = normalize(api.fetch(QUERY), QUERY)
    source = DataSource("Alpaca verification prototype", "mock-fixture", PriceBasis.RAW, False)
    for entry in (BacktestEngine().run, BacktestEngine().run_synthetic):
        with pytest.raises(BacktestError):
            entry(
                {"SPY": frame},
                source,
                QUERY.start,
                QUERY.end,
                lambda c: pytest.fail("execution admission must remain closed"),
            )


def test_credentials_loader_only_reads_named_ignored_project_env(tmp_path, monkeypatch):
    import subprocess

    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(
        alpaca.subprocess, "run", lambda *a, **kw: subprocess.CompletedProcess([], 0)
    )
    p = Path(".env")
    p.write_text(
        f'UNRELATED=ignored\nALPACA_API_KEY="{CREDS.key}"\nALPACA_SECRET_KEY={CREDS.secret}\n'
    )
    assert alpaca.load_credentials() == CREDS
    p.write_text("ALPACA_API_KEY=short\nALPACA_SECRET_KEY=short\n")
    with pytest.raises(VerificationError, match="invalid_local_credentials"):
        alpaca.load_credentials()
    monkeypatch.setattr(
        alpaca.subprocess, "run", lambda *a, **kw: subprocess.CompletedProcess([], 1)
    )
    with pytest.raises(VerificationError, match="not_ignored"):
        alpaca.load_credentials()
