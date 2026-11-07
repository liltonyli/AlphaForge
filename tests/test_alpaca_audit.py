"""Offline regression cases for the independent Phase 2D-B audit."""

import io
import json
from datetime import UTC, datetime

import pandas as pd
import pytest

from alphaforge.data.storage import sha256
from alphaforge.verification.alpaca import (
    Credentials,
    HistoricalClient,
    Query,
    Reply,
    VerificationError,
    normalize,
    verify,
)

CREDS = Credentials("offline-audit-key", "offline-audit-secret")
QUERY = Query("2026-06-05", "2026-06-06")
NOW = datetime(2026, 11, 7, tzinfo=UTC)


def payload(volume: str = "1000", timestamp: str = "2026-06-05T04:00:00Z") -> bytes:
    # Volume is deliberately inserted as an original JSON numeric token.
    return (
        '{"symbol":"SPY","bars":[{"t":"'
        + timestamp
        + '","o":100,"h":101,"l":99,"c":100,"v":'
        + volume
        + '}],"next_page_token":null}'
    ).encode()


def client(body: bytes, now: datetime = NOW):
    calls = []

    def transport(*args):
        calls.append(args[0])
        return Reply(200, body)

    return HistoricalClient(
        CREDS, transport=transport, clock=lambda: now, sleep=lambda _: None
    ), calls


def test_original_premature_daily_completion():
    api, calls = client(payload(), datetime(2026, 6, 5, 20, 1, tzinfo=UTC))
    with pytest.raises(VerificationError, match="daily_bucket_incomplete"):
        api.fetch(QUERY)
    assert not calls


def test_original_negative_volume_underflow():
    api, _ = client(payload("-1e-1000"))
    with pytest.raises(VerificationError):
        normalize(api.fetch(QUERY), QUERY)


def test_original_extreme_decimal_is_structured_failure(tmp_path):
    api, _ = client(payload("1e9999999999999999999"))
    path = verify(QUERY, api, tmp_path)
    report = json.loads(path.read_bytes())
    assert report["status"] == "verification_failed"
    assert report["error_code"] == "invalid_json_or_response_schema"
    assert not (path.parent / "COMPLETE.json").exists()
    assert (path.parent / "FAILED.json").exists()


@pytest.mark.parametrize(
    "token", ["0", "1000", "1000.0", "1e3", "9007199254740993", "9223372036854775807"]
)
def test_valid_integer_volume_is_exact(token):
    from decimal import Decimal

    api, _ = client(payload(token))
    frame, _ = normalize(api.fetch(QUERY), QUERY)
    expected = int(Decimal(token))
    assert frame.volume.dtype == "int64"
    assert int(frame.volume.iloc[0]) == expected
    stream = io.BytesIO()
    frame.to_parquet(stream, index=False)
    assert int(pd.read_parquet(io.BytesIO(stream.getvalue())).volume.iloc[0]) == expected


@pytest.mark.parametrize(
    "token",
    [
        "-1",
        "-0.00000000000000000001",
        "0.5",
        "1000.00000000000001",
        "9223372036854775808",
        "1e100",
        "NaN",
        "Infinity",
        "-Infinity",
        "true",
        '"1000"',
    ],
)
def test_invalid_volume_is_never_normalized(token):
    api, _ = client(payload(token))
    with pytest.raises(VerificationError):
        normalize(api.fetch(QUERY), QUERY)


@pytest.mark.parametrize(
    "token",
    [
        "1e9999999999999999999",
        "1e-9999999999999999999",
        "1e1001",
        "0e1001",
        "1e-1001",
        "1" * 65,
        "0." + "1" * 65,
        "1" * 5000,
        "1e",
        "1e+",
        "--1",
    ],
)
def test_extreme_numeric_failure_has_no_success_manifest(token, tmp_path, capsys):
    api, _ = client(payload(token))
    path = verify(QUERY, api, tmp_path)
    report = json.loads(path.read_bytes())
    assert report["status"] == "verification_failed"
    assert report["error_code"] == "invalid_json_or_response_schema"
    assert report["execution_admission"] is False
    assert not (path.parent / "COMPLETE.json").exists()
    manifest = json.loads((path.parent / "FAILED.json").read_bytes())
    assert manifest["status"] == "failed"
    assert manifest["expected_artifacts"] == ["verification.json"]
    for name, digest in manifest["artifacts_sha256"].items():
        assert sha256(path.parent / name) == digest
    assert not list(path.parent.glob("raw/*"))
    assert not (path.parent / "normalized.parquet").exists()
    assert not capsys.readouterr().out
    for artifact in path.parent.iterdir():
        assert CREDS.key.encode() not in artifact.read_bytes()
        assert CREDS.secret.encode() not in artifact.read_bytes()


@pytest.mark.parametrize(
    "start,end,timestamp,close,bucket_end",
    [
        (
            "2026-06-05",
            "2026-06-06",
            "2026-06-05T04:00:00Z",
            "2026-06-05T20:00:00+00:00",
            "2026-06-06T04:00:00+00:00",
        ),
        (
            "2026-11-27",
            "2026-11-28",
            "2026-11-27T05:00:00Z",
            "2026-11-27T18:00:00+00:00",
            "2026-11-28T05:00:00+00:00",
        ),
        (
            "2026-03-06",
            "2026-03-10",
            "2026-03-06T05:00:00Z",
            "2026-03-09T20:00:00+00:00",
            "2026-03-10T04:00:00+00:00",
        ),
        (
            "2026-10-30",
            "2026-11-03",
            "2026-10-30T04:00:00Z",
            "2026-11-02T21:00:00+00:00",
            "2026-11-03T05:00:00+00:00",
        ),
    ],
)
def test_scheduled_close_is_distinct_from_bucket_end(start, end, timestamp, close, bucket_end):
    from datetime import timedelta

    query = Query(start, end)
    scheduled, elapsed = datetime.fromisoformat(close), datetime.fromisoformat(bucket_end)
    for now, code in [
        (scheduled - timedelta(microseconds=1), "incomplete_session"),
        (scheduled, "daily_bucket_incomplete"),
        (elapsed - timedelta(microseconds=1), "daily_bucket_incomplete"),
    ]:
        api, calls = client(payload(timestamp=timestamp), now)
        with pytest.raises(VerificationError, match=code):
            api.fetch(query)
        assert not calls
    api, calls = client(payload(timestamp=timestamp), elapsed)
    download = api.fetch(query)
    assert len(calls) == 1
    assert download.completion["scheduled_close_utc"] == close
    assert download.completion["daily_bucket_end_utc"] == bucket_end
    assert download.completion["vendor_finalization"] == "unverified"
    assert download.completion["final_completeness"] is False


def test_weekend_exclusive_bound_does_not_delay_completed_friday():
    api, _ = client(payload(), datetime(2026, 6, 6, 4, tzinfo=UTC))
    assert api.fetch(Query("2026-06-05", "2026-06-08")).completion["last_session"] == "2026-06-05"


def test_naive_clock_is_not_interpreted_using_host_timezone():
    api, calls = client(payload(), datetime(2026, 11, 7))
    with pytest.raises(VerificationError, match="aware_clock_required"):
        api.fetch(QUERY)
    assert not calls


def test_repeated_publications_are_exact_and_never_claim_vendor_finality(tmp_path):
    paths = []
    for _ in range(2):
        api, _ = client(payload("9007199254740993"))
        paths.append(verify(QUERY, api, tmp_path))
    assert paths[0].parent != paths[1].parent
    assert (paths[0].parent / "normalized.parquet").read_bytes() == (
        paths[1].parent / "normalized.parquet"
    ).read_bytes()
    for path in paths:
        report = json.loads(path.read_bytes())
        assert report["status"] == "structurally_valid_unverified_prices"
        assert report["vendor_finalization"] == "unverified"
        assert report["final_completeness"] is False
        assert report["execution_admission"] is False
        manifest = json.loads((path.parent / "COMPLETE.json").read_bytes())
        for name, digest in manifest["artifacts_sha256"].items():
            assert sha256(path.parent / name) == digest
        assert report["normalized_dataset_sha256"] == sha256(path.parent / "normalized.parquet")


def test_failed_inspection_preserves_completed_experiment(tmp_path):
    api, _ = client(payload())
    prior = verify(QUERY, api, tmp_path)
    original = {
        str(path.relative_to(prior.parent)): path.read_bytes()
        for path in prior.parent.rglob("*")
        if path.is_file()
    }
    api, _ = client(payload("1e9999999999999999999"))
    failed = verify(QUERY, api, tmp_path)
    assert failed.parent != prior.parent
    assert (failed.parent / "FAILED.json").exists()
    assert not (failed.parent / "COMPLETE.json").exists()
    assert original == {
        str(path.relative_to(prior.parent)): path.read_bytes()
        for path in prior.parent.rglob("*")
        if path.is_file()
    }


@pytest.mark.parametrize("token", ["1e9999999999999999999", "1e-9999999999999999999"])
def test_decimal_context_cannot_turn_invalid_numeric_tokens_into_observations(token):
    from decimal import InvalidOperation, localcontext

    with localcontext() as context:
        context.prec = 1
        context.traps[InvalidOperation] = False
        api, _ = client(payload(token))
        with pytest.raises(VerificationError, match="invalid_json_or_response_schema"):
            api.fetch(QUERY)
