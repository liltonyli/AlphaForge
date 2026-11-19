"""Synthetic one-slot execution; send functions record bytes in memory only."""

from dataclasses import replace
from datetime import timedelta
from decimal import Decimal as D

import pytest
from test_ibkr_paper_buy_financial import T, sample

from alphaforge.ibkr.paper_buy import (
    OwnerApproval,
    PaperBuySlot,
    QuoteObservation,
    RuntimeBinding,
    digest,
    recover_slot,
)


@pytest.fixture
def rig(tmp_path):
    p, o, c = sample()
    binding = RuntimeBinding(
        p.account, p.client_id, p.session, "e" * 32, "a" * 64, "b" * 64, "PAPER"
    )
    times = [T, 100]
    slot = PaperBuySlot.create(
        tmp_path / "slot.sqlite3", p, binding, clock=lambda: times[0], monotonic=lambda: times[1]
    )
    quote = QuoteObservation(p.contract.con_id, D(99), D(100), T, "f" * 64)

    def review():
        return slot.review(o, c, quote, 5, ())

    sends = []
    yield slot, review, sends, times
    slot.close()


def approve(slot, review):
    value = review()
    slot.approve(value, OwnerApproval(digest(value), T, T + timedelta(seconds=10)))


def test_exact_approval_single_handoff_and_recovery(rig):
    slot, review, sends, _ = rig
    approve(slot, review)
    slot.dispatch(review, sends.append)
    assert sends == [5]
    assert slot.state["transmission"] == "POTENTIALLY_SENT"
    assert slot.state["status"] == "UNKNOWN"
    assert slot.state["reserved_cash"] == D(100) and slot.state["reserved_fees"] == D(5)
    with pytest.raises(ValueError):
        slot.dispatch(review, sends.append)
    path = slot._store.path
    slot.close()
    result = recover_slot(path)
    assert result["transmission"] == "POTENTIALLY_SENT"
    assert result["recovery_only"] and not result["execution_authorized"]
    assert not result["reservation_released"]


@pytest.mark.parametrize("failure", ["unapproved", "expired", "changed", "kill", "wrong_id"])
def test_no_send_on_invalid_admission(rig, failure):
    slot, review, sends, times = rig
    if failure != "unapproved":
        approve(slot, review)
    if failure == "expired":
        times[:] = [T + timedelta(seconds=10), 10_000_000_100]
    if failure == "kill":
        slot.stop()
    if failure == "changed":
        old = review

        def review():
            return old() | {"order_id": 6}

    if failure == "wrong_id":
        p, o, c = sample()

        def review():
            return slot.review(
                o, c, QuoteObservation(p.contract.con_id, D(99), D(100), T, "f" * 64), 5, (5,)
            )

    with pytest.raises(ValueError):
        slot.dispatch(review, sends.append)
    assert not sends


@pytest.mark.parametrize("after_declaration", [False, True])
def test_crash_never_resumes_or_releases(rig, monkeypatch, after_declaration):
    slot, review, sends, _ = rig
    approve(slot, review)
    original = slot._store.append

    class Crash(BaseException):
        pass

    def fail(kind, payload, state):
        if payload.get("event") == "send_declaration":
            if after_declaration:
                original(kind, payload, state)
            raise Crash()
        return original(kind, payload, state)

    monkeypatch.setattr(slot._store, "append", fail)
    with pytest.raises(Crash):
        slot.dispatch(review, sends.append)
    assert not sends
    path = slot._store.path
    slot.close()
    result = recover_slot(path)
    assert result["transmission"] == ("POTENTIALLY_SENT" if after_declaration else "NOT_SENT")
    assert result["recovery_only"] and result["reserved_cash"] == D(100)


@pytest.mark.parametrize("phase", ["partial_write", "response_lost"])
def test_ambiguous_transport_is_permanently_consumed(rig, phase):
    slot, review, sends, _ = rig
    approve(slot, review)

    def broken(order_id):
        sends.append((order_id, phase))
        raise TimeoutError()

    with pytest.raises(TimeoutError):
        slot.dispatch(review, broken)
    with pytest.raises(ValueError):
        slot.dispatch(review, sends.append)
    assert len(sends) == 1
    assert slot.state["transmission"] == "POTENTIALLY_SENT"
    assert slot.state["reserved_cash"] == D(100)


@pytest.mark.parametrize(
    "status",
    [
        "OPEN/PENDING",
        "PARTIAL",
        "FILLED_FEES_PENDING",
        "FILLED_OBSERVED",
        "REJECTED_OR_CANCELLED",
        "CONFLICT",
        "UNKNOWN",
    ],
)
def test_evidence_never_releases_reservations(rig, status):
    slot, review, sends, _ = rig
    approve(slot, review)
    slot.dispatch(review, sends.append)
    slot.record_evidence({"synthetic": status}, status=status)
    assert slot.state["reserved_cash"] == D(100) and slot.state["reserved_fees"] == D(5)


def test_kill_wins_after_declaration_before_handoff(rig, monkeypatch):
    slot, review, sends, _ = rig
    approve(slot, review)
    original = slot._store.append

    def append(kind, payload, state):
        result = original(kind, payload, state)
        if payload.get("event") == "send_declaration":
            slot.stop()
        return result

    monkeypatch.setattr(slot._store, "append", append)
    with pytest.raises(ValueError):
        slot.dispatch(review, sends.append)
    assert not sends and slot.state["transmission"] == "POTENTIALLY_SENT"


def test_live_or_wrong_account_binding_denied(tmp_path):
    p, _, _ = sample()
    b = RuntimeBinding(p.account, p.client_id, p.session, "e" * 32, "a" * 64, "b" * 64, "LIVE")
    for value in (b, replace(b, environment="PAPER", account="DU999999")):
        with pytest.raises(ValueError):
            PaperBuySlot.create(
                tmp_path / "slot.sqlite3", p, value, clock=lambda: T, monotonic=lambda: 1
            )
    assert not (tmp_path / "slot.sqlite3").exists()


def test_approval_cannot_outlive_frozen_quote_or_financial_evidence(rig):
    slot, review, _, _ = rig
    value = review()
    value["quote"]["observed_at"] = T - timedelta(seconds=25)
    with pytest.raises(ValueError, match="outlives"):
        slot.approve(value, OwnerApproval(digest(value), T, T + timedelta(seconds=10)))


def test_decimal_context_cannot_shrink_reservation_or_relax_quote(tmp_path):
    from decimal import Inexact, localcontext

    p, _, _ = sample()
    p = replace(p, limit=D("100.005"), maximum_risk=D("105.01"))
    b = RuntimeBinding(p.account, p.client_id, p.session, "e" * 32, "a" * 64, "b" * 64, "PAPER")
    with localcontext() as context:
        context.prec = 2
        context.traps[Inexact] = True
        slot = PaperBuySlot.create(
            tmp_path / "slot.sqlite3", p, b, clock=lambda: T, monotonic=lambda: 1
        )
        try:
            assert slot.state["reserved_cash"] == D("100.005")
            QuoteObservation(p.contract.con_id, D(99), D(100), T, "f" * 64).validate(p, T)
        finally:
            slot.close()


def test_recovery_rejects_checkpoint_status_not_in_journal(rig):
    import sqlite3

    from alphaforge.paper.codec import dumps, loads

    slot, review, sends, _ = rig
    approve(slot, review)
    slot.dispatch(review, sends.append)
    path = slot._store.path
    slot.close()
    with sqlite3.connect(path) as db:
        state = loads(db.execute("select payload from checkpoint").fetchone()[0])
        state["status"] = "FILLED_OBSERVED"
        db.execute("update checkpoint set payload = ?", (dumps(state),))
    with pytest.raises(ValueError, match="checkpoint"):
        recover_slot(path)
