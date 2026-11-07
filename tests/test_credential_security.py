"""P4 security regressions with independent, pair-preserving recovery checks."""

import json
from datetime import UTC, datetime
from pathlib import Path
from types import SimpleNamespace

import pytest

from alphaforge.backtesting import publication
from alphaforge.verification.alpaca import (
    Credentials,
    HistoricalClient,
    Query,
    Reply,
    VerificationError,
)
from alphaforge.verification.alpaca import verify as verify_bars
from alphaforge.verification.corporate_actions import QUERIES, CorporateActionClient, verify

CREDS = Credentials("SecurityDummyKey0123456789", "SecurityDummySecret0123456789")


def encode(value):
    return "".join(f"\\u{ord(c):04x}" for c in value)


def response(extra):
    row = {
        "id": "55555555-5555-4555-8555-555555555555",
        "symbol": "MSFT",
        "cusip": "594918104",
        "currency": "USD",
        "process_date": "2024-06-13",
        "ex_date": "2024-05-15",
        "record_date": "2024-05-16",
        "payable_date": "2024-06-13",
        "rate": 0.75,
        "special": False,
        "foreign": False,
        "extra": extra,
    }
    return json.dumps(
        {"corporate_actions": {"cash_dividends": [row]}, "next_page_token": None}
    ).encode()


def inspect(body, output):
    api = CorporateActionClient(
        CREDS,
        transport=lambda *args: Reply(200, body),
        clock=lambda: datetime(2026, 11, 7, tzinfo=UTC),
    )
    return verify(QUERIES[1], api, output)


def recovered(value):
    """Independent test oracle: retain every pair and decode serialized strings."""
    pending = [value]
    for _ in range(1000):
        if not pending:
            return False
        item = pending.pop()
        if isinstance(item, bytes):
            item = item.decode("utf-8")
        if isinstance(item, (list, tuple)):
            pending.extend(item)
        elif isinstance(item, str):
            if CREDS.key in item or CREDS.secret in item:
                return True
            for text in (item, '"' + item + '"'):
                try:
                    decoded = json.loads(text, object_pairs_hook=list)
                except (ValueError, RecursionError):
                    continue
                if decoded != item:
                    pending.append(decoded)
    raise AssertionError("test recovery bounds exceeded")


def test_nested_duplicate_key_cannot_hide_encoded_secret(tmp_path):
    nested = '{"x":"' + encode(CREDS.secret) + '","x":"public"}'
    body = response(nested)
    assert recovered(body)  # Prove the fixture contains recoverable sensitive material.
    path = inspect(body, tmp_path)
    assert json.loads(path.read_bytes())["status"] == "FAILED"
    for artifact in tmp_path.rglob("*"):
        if artifact.is_file():
            assert not recovered(artifact.read_bytes())
    assert not (path.parent / "raw").exists()
    assert not (path.parent / "normalized.json").exists()


def assert_safe_output(output):
    for path in output.rglob("*"):
        if path.is_file():
            assert not recovered(path.read_bytes())
    assert not list(output.glob(".incomplete-*"))


@pytest.mark.parametrize(
    "kind", ["root", "nested", "array", "serialized", "double", "key", "value"]
)
@pytest.mark.parametrize("provider", ["actions", "bars"])
def test_duplicate_and_sensitive_forms_never_reach_artifacts(tmp_path, kind, provider):
    duplicate = '{"x":"' + encode(CREDS.secret) + '","\\u0078":"public"}'
    fragments = {
        "nested": duplicate,
        "array": "[" + duplicate + "]",
        "serialized": json.dumps(duplicate),
        "double": json.dumps(json.dumps(duplicate)),
        "key": '{"' + encode(CREDS.key) + '":"public"}',
        "value": '{"x":"' + encode(CREDS.secret) + '"}',
    }
    body = (
        response("INSERT")
        if provider == "actions"
        else b'{"symbol":"SPY","bars":[],"extra":"INSERT"}'
    )
    if kind == "root":
        body = (duplicate[:-1] + ",").encode() + body[1:]
    else:
        body = body.replace(b'"INSERT"', fragments[kind].encode())
    assert recovered(body)
    if provider == "actions":
        path = inspect(body, tmp_path)
    else:
        api = HistoricalClient(
            CREDS,
            transport=lambda *args: Reply(200, body),
            clock=lambda: datetime(2026, 11, 7, tzinfo=UTC),
        )
        path = verify_bars(Query("2026-06-01", "2026-06-06"), api, tmp_path)
    report = json.loads(path.read_bytes())
    assert report["error_code"] == "sensitive_response_rejected"
    assert report["execution_admission"] is False
    assert not (path.parent / "raw").exists()
    assert not list(path.parent.glob("normalized.*"))
    assert (path.parent / "FAILED.json").exists()
    assert not (path.parent / "COMPLETE.json").exists()
    assert_safe_output(tmp_path)


@pytest.mark.parametrize("fragment", ['{"x":1,"x":2}', '[{"x":1,"\\u0078":2}]', '"{broken"'])
def test_ambiguous_or_unsafe_nested_representation_is_rejected(tmp_path, fragment):
    body = response("INSERT").replace(b'"INSERT"', fragment.encode())
    path = inspect(body, tmp_path)
    assert json.loads(path.read_bytes())["error_code"] == "sensitive_response_rejected"
    assert not (path.parent / "raw").exists()
    assert_safe_output(tmp_path)


@pytest.mark.parametrize("body", [b"{", b"not json", b'{"corporate_actions": [', b"\xff"])
def test_malformed_top_level_json_never_produces_raw_artifacts(tmp_path, body):
    path = inspect(body, tmp_path)
    assert json.loads(path.read_bytes())["status"] == "FAILED"
    assert not (path.parent / "raw").exists()
    assert_safe_output(tmp_path)


def test_valid_ordinary_json_and_manifest_remain_supported(tmp_path):
    data = json.loads(response("public"))
    del data["corporate_actions"]["cash_dividends"][0]["extra"]
    body = json.dumps(data).encode()
    path = inspect(body, tmp_path)
    report = json.loads(path.read_bytes())
    assert report["status"] == "PARTIAL"
    assert report["historical_availability"] == "UNVERIFIED"
    assert (path.parent / "raw/page-001.json").read_bytes() == body
    assert (path.parent / "COMPLETE.json").exists()
    assert_safe_output(tmp_path)


@pytest.mark.parametrize("status", ["complete", "failed"])
def test_manifests_are_checked_before_persistence(tmp_path, monkeypatch, status):
    monkeypatch.setattr(publication.uuid, "uuid4", lambda: SimpleNamespace(hex=CREDS.secret))

    def writer(staging, identifier, generated):
        (staging / "public.json").write_bytes(b'{"public":true}')

    with pytest.raises(VerificationError, match="^sensitive_artifact_publication_rejected$"):
        publication.publish_report(
            tmp_path, {"public.json"}, writer, status=status, artifact_guard=CREDS.guard_artifact
        )
    assert list(tmp_path.iterdir()) == []


@pytest.mark.parametrize("failure", ["report", "manifest", "rename"])
@pytest.mark.parametrize("provider", ["actions", "bars"])
def test_publication_failures_remove_staging_and_preserve_prior_runs(
    tmp_path, monkeypatch, failure, provider
):
    prior = inspect(response("public"), tmp_path)
    saved = {p: p.read_bytes() for p in prior.parent.rglob("*") if p.is_file()}
    original = Path.write_bytes

    def bad_write(path, data):
        if (failure == "report" and path.name == "verification.json") or (
            failure == "manifest" and path.name == "FAILED.json"
        ):
            raise OSError(CREDS.secret)
        return original(path, data)

    def bad_rename(*args):
        raise OSError(CREDS.secret)

    if failure == "rename":
        monkeypatch.setattr(Path, "rename", bad_rename)
    else:
        monkeypatch.setattr(Path, "write_bytes", bad_write)
    with pytest.raises(VerificationError, match="^report_publication_failed$") as caught:
        if provider == "actions":
            inspect(response("public"), tmp_path)
        else:
            api = HistoricalClient(
                CREDS,
                transport=lambda *args: Reply(
                    200, b'{"symbol":"SPY","bars":[],"next_page_token":null}'
                ),
                clock=lambda: datetime(2026, 11, 7, tzinfo=UTC),
            )
            verify_bars(Query("2026-06-01", "2026-06-06"), api, tmp_path)
    assert CREDS.secret not in str(caught.value)
    assert {p: p.read_bytes() for p in saved} == saved
    assert list(tmp_path.iterdir()) == [prior.parent]
    assert_safe_output(tmp_path)


def test_guarded_publication_interrupt_removes_partial_directory(tmp_path):
    def writer(staging, identifier, generated):
        (staging / "public.json").write_bytes(b'{"public":true}')
        raise KeyboardInterrupt

    with pytest.raises(KeyboardInterrupt):
        publication.publish_report(
            tmp_path, {"public.json"}, writer, artifact_guard=CREDS.guard_artifact
        )
    assert list(tmp_path.iterdir()) == []
