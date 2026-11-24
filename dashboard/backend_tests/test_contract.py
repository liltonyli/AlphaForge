"""Synthetic contract and offline publication tests; never acquire Broker data."""

import json
import os
from datetime import timedelta

import pytest

from dashboard.backend import export, safeio, server
from dashboard.backend.safeio import Rejected, decode, directory, encode, read_file
from dashboard.backend.schema import (
    TRUST,
    decimal,
    project_account,
    project_quote,
    validate_snapshot,
    view,
)

from .conftest import NOW


def test_empty_configuration_does_not_open_files(monkeypatch):
    monkeypatch.setattr(server, "directory", lambda *a, **k: pytest.fail("unexpected file access"))
    result = server.dashboard(server.Config())
    assert result["account"]["data"] is None
    assert result["account"]["reason_codes"] == ["NO_SOURCE_CONFIGURED"]
    assert server.research(server.Config())["runs"] == []
    assert server.health(server.Config())["broker_connection"] == "UNKNOWN"


def test_account_precision_empty_and_unknown(account):
    result = project_account(account)
    assert result["data"]["values"]["NetLiquidation"] == "2000.1234567890123456789"
    assert result["data"]["values"]["BuyingPower"] is None
    assert result["data"]["positions"] == []
    assert result["data"]["pnl"] is None
    assert view(result, NOW.isoformat(), NOW)["freshness"] == "UNKNOWN"
    assert view(None, None, NOW)["data"] is None
    account["positions"] = [
        {"symbol": "SPY", "currency": "USD", "quantity": "0", "average_cost": "0"}
    ]
    assert project_account(account)["data"]["positions"][0]["quantity"] == "0"


@pytest.mark.parametrize(
    "field,value",
    [
        ("status", "PENDING"),
        ("finished", False),
        ("finished", 1),
        ("acquisition_complete", False),
        ("transport_closed", False),
        ("lease_released", False),
        ("reader_stopped", False),
        ("native_close_seen", False),
        ("authenticated", True),
        ("execution_authorized", True),
        ("summary", []),
        ("positions", None),
        ("account", "DU_SYNTHETIC_PRIVATE"),
        ("problems", ["synthetic_fault"]),
    ],
)
def test_account_inconsistent_rejected(account, field, value):
    account[field] = value
    with pytest.raises(Rejected):
        project_account(account)


def test_duplicate_and_missing_fields(account):
    account["summary"] *= 2
    with pytest.raises(Rejected):
        project_account(account)
    del account["finished"]
    with pytest.raises(Rejected):
        project_account(account)


@pytest.mark.parametrize(
    "value", [None, 0, True, "NaN", "Infinity", "1e100", " 1", "01", "1e999", "1" * 129]
)
def test_invalid_decimals(value):
    with pytest.raises(Rejected):
        decimal(value)


def test_quote_freshness_and_no_implied_evidence(quote):
    result = project_quote(quote, NOW)
    assert result["data"]["market_data_type"] is None
    assert result["data"]["exchange_timestamp"] is None
    assert result["source_status"] == "LIVE_QUOTE_OBSERVED"
    assert view(result, NOW.isoformat(), NOW)["freshness"] == "RECENT"
    old = view(result, NOW.isoformat(), NOW + timedelta(seconds=21))
    assert old["freshness"] == "STALE"
    assert old["source_status"] == "LIVE_QUOTE_OBSERVED"
    assert old["availability"] == "LIMITED"


@pytest.mark.parametrize(
    "field,value",
    [
        ("status", "NOT_OBSERVED"),
        ("market_data_type", 3),
        ("contract", {"symbol": "QQQ"}),
        ("cleanup_complete", False),
        ("cancel_write_completed", False),
        ("exchange_timestamp", "2026-11-19T11:59:50Z"),
        ("execution_authorized", True),
        ("order_freshness_established", True),
        ("request_id", 1),
        ("generation", 1),
        ("finished_at_utc", "2026-11-19T12:00:01Z"),
        ("problems", ["delayed"]),
    ],
)
def test_quote_conflicts(quote, field, value):
    quote[field] = value
    with pytest.raises(Rejected):
        project_quote(quote, NOW)


@pytest.mark.parametrize(
    "field,value",
    [
        ("value", "0"),
        ("value", "600"),
        ("callback_received_at_utc", "2026-11-19T12:00:01Z"),
        ("request_id", 4),
        ("packet_id", False),
    ],
)
def test_invalid_bid(quote, field, value):
    quote["prices"]["1"][field] = value
    with pytest.raises(Rejected):
        project_quote(quote, NOW)


def test_export_end_to_end_no_reference_following(
    tmp_path, account, quote, approved_source, monkeypatch
):
    monkeypatch.setattr(export, "utc_now", lambda: NOW)
    account["positions"] = [
        {"symbol": "SPY", "currency": "USD", "quantity": "2", "average_cost": "410.25"}
    ]
    a = approved_source(account, "account")
    q = approved_source(quote, "quote")
    # A deliberately prohibited target exists, but the reference is never opened.
    a[0].with_name("raw.json").symlink_to("/not-accessible/raw-callbacks")
    destination = tmp_path / "dashboard-display-v1"
    export.export_snapshot(destination, {"account": a, "quote": q})
    payload = (destination / "snapshot.json").read_bytes()
    assert decode(payload)["source_sha256"] == {"account": a[1], "quote": q[1]}
    assert b"attempt_id" not in payload and b"raw_sha256" not in payload
    assert b"account_positions_v1" not in payload
    assert validate_snapshot(decode(payload), NOW)["trust"] == TRUST
    assert (destination.stat().st_mode & 0o777) == 0o700
    assert ((destination / "snapshot.json").stat().st_mode & 0o777) == 0o600
    monkeypatch.setattr(server, "utc_now", lambda: NOW + timedelta(seconds=60))
    result = server.dashboard(server.Config(destination))
    assert "source_sha256" not in json.dumps(result)
    assert result["quote"]["freshness"] == "STALE"
    assert result["account"]["data"]["positions"] == account["positions"]
    assert result["account"]["data"]["values"]["NetLiquidation"] == "2000.1234567890123456789"
    assert result["quote"]["data"]["bid"] == quote["prices"]["1"]["value"]
    assert a[0].read_bytes() == encode(account)
    assert q[0].read_bytes() == encode(quote)


def test_export_requires_exact_approval(tmp_path, account, approved_source):
    path, _ = approved_source(account)
    with pytest.raises(Rejected):
        export.export_snapshot(tmp_path / "dashboard-display-v1", {"account": (path, "0" * 64)})
    assert not (tmp_path / "dashboard-display-v1").exists()


@pytest.mark.parametrize("mutation", ["schema", "extra", "future", "missing", "decimal"])
def test_snapshot_fail_closed(tmp_path, account, approved_source, monkeypatch, mutation):
    monkeypatch.setattr(export, "utc_now", lambda: NOW)
    monkeypatch.setattr(server, "utc_now", lambda: NOW)
    target = tmp_path / "dashboard-display-v1"
    export.export_snapshot(target, {"account": approved_source(account)})
    path = target / "snapshot.json"
    data = decode(path.read_bytes())
    if mutation == "schema":
        data["schema_version"] = 2
    elif mutation == "extra":
        data["private_path"] = "/synthetic/private"
    elif mutation == "future":
        data["exported_at"] = "2026-11-20T00:00:00Z"
    elif mutation == "missing":
        del data["account"]["data"]["values"]["NetLiquidation"]
    else:
        data["account"]["data"]["values"]["BuyingPower"] = 0
    path.write_bytes(encode(data))
    result = server.dashboard(server.Config(target))
    assert result["account"]["availability"] == "ERROR"
    assert result["account"]["data"] is None
    assert "/synthetic" not in json.dumps(result)


def test_no_data(tmp_path):
    result = server.dashboard(server.Config(tmp_path / "dashboard-display-v1"))
    assert result["account"]["reason_codes"] == ["NO_DATA"]


def test_duplicate_json_and_nan():
    for data in (b'{"x":1,"x":2}', b'{"x":NaN}', b"[]", b"\xff"):
        with pytest.raises(Rejected):
            decode(data)


def test_file_boundaries(tmp_path):
    with directory(tmp_path) as fd:
        for name in ("../secret", "/secret", "nested/file", ".env"):
            with pytest.raises(Rejected):
                read_file(fd, name)
        (tmp_path / "link.json").symlink_to(tmp_path / "ordinary.json")
        (tmp_path / "ordinary.json").write_text("{}")
        with pytest.raises(OSError):
            read_file(fd, "link.json")
        os.mkfifo(tmp_path / "pipe.json")
        with pytest.raises(Rejected):
            read_file(fd, "pipe.json")
        (tmp_path / "large.json").write_bytes(b"x" * (safeio.MAX_FILE + 1))
        with pytest.raises(Rejected):
            read_file(fd, "large.json")
        os.link(tmp_path / "ordinary.json", tmp_path / "hard.json")
        with pytest.raises(Rejected):
            read_file(fd, "hard.json")
    (tmp_path / "linked").symlink_to(tmp_path, target_is_directory=True)
    with pytest.raises(OSError), directory(tmp_path / "linked"):
        pass


def test_mutation_during_read_is_rejected(tmp_path, monkeypatch):
    path = tmp_path / "record.json"
    path.write_text('{"x":1}')
    real = os.read

    def changed(fd, size):
        data = real(fd, size)
        path.write_text('{"x":2}')
        return data

    monkeypatch.setattr(safeio.os, "read", changed)
    with directory(tmp_path) as fd, pytest.raises(Rejected):
        read_file(fd, path.name)


def test_export_rechecks_all_sources(tmp_path, account, approved_source, monkeypatch):
    source = approved_source(account)
    original = export.read_file
    count = 0

    def changing(fd, name, **kw):
        nonlocal count
        count += 1
        data = original(fd, name, **kw)
        return data if count == 1 else data + b" "

    monkeypatch.setattr(export, "read_file", changing)
    with pytest.raises(Rejected):
        export.export_snapshot(tmp_path / "dashboard-display-v1", {"account": source})
    assert not (tmp_path / "dashboard-display-v1").exists()


@pytest.mark.parametrize("mode", ["change", "disappear"])
def test_api_clears_first_read_when_reread_fails(
    tmp_path, account, approved_source, monkeypatch, mode
):
    monkeypatch.setattr(export, "utc_now", lambda: NOW)
    monkeypatch.setattr(server, "utc_now", lambda: NOW)
    target = tmp_path / "dashboard-display-v1"
    export.export_snapshot(target, {"account": approved_source(account)})
    original = server.read_file
    calls = 0

    def changed(fd, name, **kwargs):
        nonlocal calls
        calls += 1
        if calls == 2:
            if mode == "disappear":
                raise FileNotFoundError
            return b"{}"
        return original(fd, name, **kwargs)

    monkeypatch.setattr(server, "read_file", changed)
    result = server.dashboard(server.Config(target))
    assert result["account"]["data"] is None
    assert result["account"]["source_status"] is None
    assert result["account"]["availability"] == ("ERROR" if mode == "change" else "UNAVAILABLE")
    assert "2000.123456789" not in json.dumps(result)


@pytest.mark.parametrize("replacement", ["directory", "symlink", "missing"])
def test_api_rejects_display_directory_replacement(
    tmp_path, account, approved_source, monkeypatch, replacement
):
    monkeypatch.setattr(export, "utc_now", lambda: NOW)
    monkeypatch.setattr(server, "utc_now", lambda: NOW)
    target = tmp_path / "dashboard-display-v1"
    export.export_snapshot(target, {"account": approved_source(account)})
    original = server.read_file
    swapped = False

    def changing(fd, name, **kwargs):
        nonlocal swapped
        data = original(fd, name, **kwargs)
        if not swapped:
            swapped = True
            moved = target.with_name("old-display")
            target.rename(moved)
            if replacement == "symlink":
                target.symlink_to(moved, target_is_directory=True)
            elif replacement == "directory":
                target.mkdir(mode=0o700)
                (target / "snapshot.json").write_bytes(b"{invalid")
                (target / "snapshot.json").chmod(0o600)
        return data

    monkeypatch.setattr(server, "read_file", changing)
    result = server.dashboard(server.Config(target))
    assert result["account"]["availability"] in {"ERROR", "UNAVAILABLE"}
    assert result["account"]["data"] is None and result["quote"]["data"] is None
    assert "2000.123456789" not in json.dumps(result)
