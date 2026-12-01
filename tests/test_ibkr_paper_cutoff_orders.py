"""Read retained native T0 wire from the isolated SDK/FakeSocket producer."""

import hashlib
import json

import pytest
from test_ibkr_active_order_observer import ACCOUNT, account, frame, order, status
from test_ibkr_active_order_observer import rig as rig

from alphaforge.ibkr import active_order_observer as ao
from alphaforge.ibkr.paper_cutoff_orders import read_scoped_orders

SOURCE = "a" * 64


def capture(rig):
    original = {}
    ao._observe(rig.scope, rig.sdk, rig.activation, private_original=original)
    original["source_sha256"] = SOURCE
    return original


def read(original, sdk):
    return read_scoped_orders(
        json.dumps(original).encode(), sdk=sdk, account=ACCOUNT, source_sha256=SOURCE
    )


def test_native_empty_response_with_fragmented_info_and_repeat_identity(rig):
    rig.peer.fragment = 6
    info = frame(204, "ErrorMessage", id=-1, errorTime=1, errorCode=2104, errorMsg="synthetic")
    rig.boot += info
    rig.body = account() + frame(209, "NextValidId", orderId=41) + info + rig.end
    original = capture(rig)
    result = read(original, rig.sdk)
    assert (result.working_count, result.grade) == (0, "UNVERIFIED")
    assert (result.account, result.client_id) == (ACCOUNT, 19)
    assert result.source_sha256 == SOURCE
    assert result.raw_sha256 == hashlib.sha256(json.dumps(original).encode()).hexdigest()
    assert result.started_ns <= result.query_started_ns <= result.completed_ns
    assert result.started_at <= result.query_started_at <= result.completed_at
    assert result.query_started_at.isoformat() == original["query_started_at"]
    assert result.completed_at.isoformat() == original["query_completed_at"]


@pytest.mark.parametrize(
    ("key", "replacement"),
    [
        ("account", "DU5678910"),
        ("client_id", 20),
        ("source_sha256", "b" * 64),
        ("sdk_source_sha256", "b" * 64),
        ("server_version", 223),
        ("query", "reqOpenOrders"),
        ("clock", "BROKER_UTC"),
        ("OBSERVED_ACTIVE_ORDERS", False),
        ("OBSERVED_ACTIVE_ORDERS", 1),
        ("ACCOUNT_WIDE_ORDER_COVERAGE", "VERIFIED"),
        ("query_completed_at", "2000-01-01T00:00:00+00:00"),
        ("query_write_record", 1),
        ("query_end_record", 2),
        ("wire", []),
    ],
)
def test_capture_headers_must_bind_native_trace(rig, key, replacement):
    original = capture(rig)
    original[key] = replacement
    with pytest.raises(ValueError):
        read(original, rig.sdk)


def test_nonempty_native_response_rejects_even_if_summary_claims_zero(rig):
    rig.body = order() + status() + rig.end
    original = capture(rig)
    assert original["OBSERVED_ACTIVE_ORDERS"] == 1
    original["OBSERVED_ACTIVE_ORDERS"] = 0
    with pytest.raises(ValueError, match="cutoff_orders_nonempty_or_unknown"):
        read(original, rig.sdk)


@pytest.mark.parametrize(
    "fault",
    [
        "foreign_account",
        "missing_prequery_identity",
        "conflicting_repeat_id",
        "broker_error",
        "truncated",
        "trailing",
        "partial_write",
        "different_request_bytes",
        "nonmonotonic_acquisition",
        "utc_clock_jump",
    ],
)
def test_native_identity_fences_errors_and_complete_trace(rig, fault):
    rig.peer.fragment = 4096
    original = capture(rig)
    rows = original["wire"]
    query = rows[original["query_write_record"] - 1]
    bootstrap = rows[original["query_write_record"] - 3]
    end = rows[-1]
    if fault == "foreign_account":
        bootstrap["data"] = (frame(209, "NextValidId", orderId=41) + account("DU5678910")).hex()
    elif fault == "missing_prequery_identity":
        bootstrap["data"] = frame(209, "NextValidId", orderId=41).hex()
        end["data"] = account().hex() + end["data"]
    elif fault == "conflicting_repeat_id":
        end["data"] = frame(209, "NextValidId", orderId=42).hex() + end["data"]
    elif fault == "broker_error":
        error = frame(204, "ErrorMessage", id=-1, errorTime=1, errorCode=1100, errorMsg="lost")
        end["data"] = error.hex() + end["data"]
    elif fault == "truncated":
        end["data"] = end["data"][:-2]
    elif fault == "trailing":
        end["data"] += end["data"]
    elif fault == "partial_write":
        query["written_bytes"] -= 1
    elif fault == "different_request_bytes":
        query["data"] = query["data"][:-2] + "00"
    elif fault == "nonmonotonic_acquisition":
        end["acquired_ns"] = rows[0]["acquired_ns"] - 1
    elif fault == "utc_clock_jump":
        original["query_completed_at"] = end["acquired_utc"] = "2090-01-01T00:00:00+00:00"
    with pytest.raises(ValueError):
        read(original, rig.sdk)


def test_duplicate_json_key_refused(rig):
    raw = json.dumps(capture(rig)).encode()
    with pytest.raises(ValueError):
        read_scoped_orders(
            b'{"client_id": 19,' + raw[1:], sdk=rig.sdk, account=ACCOUNT, source_sha256=SOURCE
        )
