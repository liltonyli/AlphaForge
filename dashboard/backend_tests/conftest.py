"""Explicitly synthetic, offline fixtures matching published public result shapes."""

import sys
from datetime import UTC, datetime
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))

from dashboard.backend.safeio import encode, sha  # noqa: E402

NOW = datetime(2026, 11, 19, 12, 0, 0, tzinfo=UTC)


@pytest.fixture
def account() -> dict:
    return {
        "status": "OBSERVED",
        "finished": True,
        "acquisition_complete": True,
        "summary": [
            {"tag": "NetLiquidation", "currency": "USD", "value": "2000.1234567890123456789"}
        ],
        "positions": [],
        "problems": [],
        "transport_closed": True,
        "lease_released": True,
        "reader_stopped": True,
        "native_close_seen": True,
        "operation": "account_positions_v1",
        "account": "REDACTED",
        "paper_identity": "OPERATOR_ATTESTED_ONLY",
        "provenance": "UNAUTHENTICATED_WIRE",
        "full_snapshot_complete": False,
        "funding_admitted": False,
        "execution_authorized": False,
        "trading_authorized": False,
        "sell_authorized": False,
        "authenticated": False,
        "evidence": {
            "attempt_id": "synthetic-only",
            "raw_file": "raw.json",
            "raw_sha256": "a" * 64,
            "scope_sha256": "b" * 64,
        },
    }


@pytest.fixture
def quote() -> dict:
    return {
        "profile": "ibkr-spy-live-readonly-probe-v1",
        "status": "LIVE_QUOTE_OBSERVED",
        "generation": "a" * 32,
        "lease_epoch": "b" * 32,
        "request_id": 9102,
        "prices": {
            key: {
                "value": value,
                "callback_received_at_utc": "2026-11-19T11:59:50+00:00",
                "callback_received_ns": 100,
                "packet_id": i,
                "request_id": 9102,
                "generation": "a" * 32,
                "lease_epoch": "b" * 32,
            }
            for i, (key, value) in enumerate(
                (("1", "500.00000000000000001"), ("2", "500.00000000000000002")), 1
            )
        },
        "raw_sha256": "c" * 64,
        "wire_sha256": "d" * 64,
        "problems": [],
        "cancel_write_completed": True,
        "cleanup_complete": True,
        "paper_identity": "OPERATOR_ATTESTED_AND_CALLBACK_MATCHED",
        "exchange_timestamp": None,
        "order_freshness_established": False,
        "execution_authorized": False,
        "finished_at_utc": "2026-11-19T11:59:51+00:00",
    }


@pytest.fixture
def approved_source(tmp_path):
    def make(record, name="source"):
        folder = tmp_path / name
        folder.mkdir()
        path = folder / "result.json"
        data = encode(record)
        path.write_bytes(data)
        return path, sha(data)

    return make


@pytest.fixture(autouse=True)
def deny_outbound_network(request, monkeypatch):
    if request.module.__name__.endswith("test_http"):
        return  # Explicit loopback integration suite; ephemeral service ports only.
    import socket

    def denied(*args, **kwargs):
        pytest.fail("Network access is forbidden in synthetic unit tests")

    monkeypatch.setattr(socket.socket, "connect", denied)
    monkeypatch.setattr(socket.socket, "connect_ex", denied)
    monkeypatch.setattr(socket, "create_connection", denied)
