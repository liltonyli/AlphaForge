"""Synthetic crash/recovery inspection, without a socket or broker state."""

from dataclasses import asdict
from datetime import UTC, datetime, timedelta

import pytest
from test_ibkr_paper_sell import LINK, P

from alphaforge.ibkr.paper_buy import RuntimeBinding, digest
from alphaforge.ibkr.paper_sell import PREMISES, PROFILE, SellSlot, inspect_sell
from alphaforge.ibkr.paper_sell_history import HISTORY


@pytest.fixture
def slot(tmp_path):
    binding = RuntimeBinding(
        P.account, P.client_id, P.session, "a" * 32, "b" * 64, "c" * 64, "PAPER"
    )
    store = SellSlot(tmp_path, P, LINK, binding)
    return store, binding


def test_inspection_refuses_active_attempt_between_transactions(tmp_path, slot):
    store, _ = slot
    try:
        with pytest.raises(ValueError, match="active_slot"):
            inspect_sell(tmp_path)
    finally:
        store.close()
    assert inspect_sell(tmp_path)["transmission"] == "NOT_SENT"


@pytest.mark.parametrize(
    "fault",
    [
        "duplicate_tail",
        "wrong_frame",
        "count",
        "incomplete_full_flag",
        "unknown_status",
        "pre_send_write",
        "prefix_change",
    ],
)
def test_reject_hash_consistent_incompatible_journal(tmp_path, slot, fault):
    store, binding = slot
    now = datetime.now(UTC)
    begin = {
        "operation": "placeOrder",
        "direction": "write_begin",
        "sequence": 3,
        "data": "",
        "written_bytes": None,
    }
    frame = bytes.fromhex("00000005000000cb61")
    outbound = {
        "operation": "placeOrder",
        "direction": "outbound",
        "sequence": 4,
        "data": frame.hex(),
        "written_bytes": len(frame),
        "complete": True,
    }
    source = {"wire": (begin,) if fault == "pre_send_write" else (), "callbacks": ("fictional",)}
    store.commit("START", {"premises": PREMISES, "at": now, "reserved": 0})
    store.commit("BROKER", {"event": "admission_sources", **source})
    review = {
        "profile": PROFILE,
        "order_payload_hex": "61",
        "binding": asdict(binding),
        "proposal": asdict(P),
        "buy_link": asdict(LINK),
        "history": HISTORY,
        "admission_sources_sha256": digest(source),
        "order_terms": {
            "action": "SELL",
            "orderType": "LMT",
            "tif": "DAY",
            "outsideRth": False,
            "transmit": True,
        },
    }
    approval = {
        "content_sha256": digest(review),
        "approved_at": now,
        "expires_at": now + timedelta(seconds=10),
    }
    store.commit("PREPARED", {"review": review, "approval": approval}, phase="APPROVED")
    store.commit(
        "BROKER",
        {"event": "send_declaration", "approved_review": digest(review)},
        phase="DECLARED",
        status="UNKNOWN",
        transmission="POTENTIALLY_SENT",
        approval_consumed=True,
    )
    if fault == "wrong_frame":
        outbound["data"] = frame[:-1].hex() + "62"
    elif fault == "count":
        outbound["written_bytes"] += 1
    elif fault == "incomplete_full_flag":
        outbound["written_bytes"] = 1
    tail = {
        "wire": (begin, outbound),
        "callbacks": () if fault == "prefix_change" else ("fictional",),
        "stage": "dispatch",
    }
    store.commit("BROKER", tail)
    if fault == "duplicate_tail":
        store.commit("BROKER", tail)
    if fault == "unknown_status":
        store.record_evidence({"native": "NO_CONFIRMED_PERMID"}, status="MATCHED")
    store.close()
    with pytest.raises(ValueError):
        inspect_sell(tmp_path)
