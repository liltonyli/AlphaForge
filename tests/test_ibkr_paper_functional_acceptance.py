"""Explicitly synthetic Paper-only profile; no actual broker, funds or authority."""

from dataclasses import replace
from datetime import UTC, datetime, timedelta
from decimal import Decimal as D

import pytest
import test_ibkr_paper_buy_presend as presend_tests
from test_ibkr_paper_buy_financial import T, sample
from test_ibkr_paper_buy_presend import read_slot
from test_ibkr_paper_buy_presend import sdk as sdk
from test_ibkr_paper_buy_wire import full_peer
from test_ibkr_paper_buy_workflow import close_with_tty, terminal_reader

from alphaforge.ibkr.activation_io import OperatorTerminal
from alphaforge.ibkr.paper_buy import recover_slot, replay_slot
from alphaforge.ibkr.paper_buy_financial import (
    FUNCTIONAL_PREMISES,
    FUNCTIONAL_PROFILE,
    FUNCTIONAL_TAGS,
    assess_paper_cash,
)
from alphaforge.ibkr.paper_buy_workflow import fresh_successor_proposal
from alphaforge.ibkr.paper_functional_acceptance import require_rth


def functional_sample():
    proposal, observation, premises = sample()
    return (
        replace(proposal, contract=replace(proposal.contract, con_id=756733)),
        replace(observation, summary=tuple((tag, "USD", D(1000)) for tag in FUNCTIONAL_TAGS)),
        replace(premises, accepted=FUNCTIONAL_PREMISES),
    )


def assess(proposal=None, observation=None, premises=None):
    p, o, c = functional_sample()
    return assess_paper_cash(
        proposal or p,
        observation or o,
        premises or c,
        retained_reservations=D(0),
        now=T,
        profile=FUNCTIONAL_PROFILE,
    )


def test_native_capacity_is_never_settled_cash_or_financial_authority():
    report = assess()
    assert report.outcome == "ELIGIBLE_UNDER_FUNCTIONAL_PAPER_PREMISES"
    assert report.planned_debit == D(105)
    assert report.observed_capacity == D(105)
    assert not report.execution_authorized and not report.funding_admitted
    assert report.d2_proof == report.d4_proof == "INDETERMINATE"
    with pytest.raises(ValueError):
        # The default strict path still requires all four native fields and premises.
        p, o, c = functional_sample()
        assess_paper_cash(p, o, c, retained_reservations=D(0), now=T)


@pytest.mark.parametrize("tag", FUNCTIONAL_TAGS)
@pytest.mark.parametrize("value", [D(0), D(-1), D("NaN"), D("Infinity"), D("104.99")])
def test_each_native_field_and_fee_reserve_are_required(tag, value):
    _, observation, _ = functional_sample()
    observation = replace(
        observation,
        summary=tuple(
            (t, currency, value if t == tag else amount)
            for t, currency, amount in observation.summary
        ),
    )
    with pytest.raises(ValueError):
        assess(observation=observation)


@pytest.mark.parametrize(
    "mutation",
    [
        "missing",
        "duplicate",
        "wrong_currency",
        "stale",
        "positions",
        "orders",
        "incomplete",
        "account",
        "premises",
        "risk",
        "symbol",
        "contract",
        "fee",
    ],
)
def test_fail_closed_inputs(mutation):
    p, o, c = functional_sample()
    if mutation == "missing":
        o = replace(o, summary=o.summary[:1])
    elif mutation == "duplicate":
        o = replace(o, summary=(o.summary[0], o.summary[0]))
    elif mutation == "wrong_currency":
        o = replace(o, summary=tuple((tag, "EUR", value) for tag, _, value in o.summary))
    elif mutation == "stale":
        o = replace(o, started_at=T - timedelta(seconds=60))
    elif mutation == "positions":
        o = replace(o, position_count=1)
    elif mutation == "orders":
        o = replace(o, open_order_count=1)
    elif mutation == "incomplete":
        o = replace(o, orders_complete=False)
    elif mutation == "account":
        p = replace(p, account="U123456")
    elif mutation == "premises":
        c = replace(c, accepted=c.accepted[:-1])
    elif mutation == "risk":
        p = replace(p, maximum_risk=D(2001))
    elif mutation == "symbol":
        p = replace(p, contract=replace(p.contract, symbol="QQQ"))
    elif mutation == "contract":
        p = replace(p, contract=replace(p.contract, con_id=123))
    else:
        p = replace(p, fee_budget=D(0))
    with pytest.raises(ValueError):
        assess(p, o, c)


@pytest.mark.parametrize(
    "instant,open_now",
    [
        ("2026-11-23T14:29:59+00:00", False),
        ("2026-11-23T14:30:00+00:00", True),
        ("2026-11-23T21:00:00+00:00", False),
        ("2026-11-26T16:00:00+00:00", False),
        ("2026-11-27T17:59:59+00:00", True),
        ("2026-11-27T18:00:00+00:00", False),
        ("2026-11-28T16:00:00+00:00", False),
        ("2026-07-06T13:30:00+00:00", True),
    ],
)
def test_xnys_holiday_early_close_and_dst(instant, open_now):
    now = datetime.fromisoformat(instant)
    if open_now:
        require_rth(now)
    else:
        with pytest.raises(ValueError, match="functional_rth_required"):
            require_rth(now)


@pytest.fixture(params=("classic",))
def failed_slot(sdk, request, tmp_path, monkeypatch):
    monkeypatch.setattr(presend_tests, "sample", functional_sample)
    return presend_tests.failed_slot.__wrapped__(sdk, request, tmp_path, monkeypatch)


@pytest.mark.parametrize(
    "mode,expected",
    [
        ("submitted", "OPEN/PENDING"),
        ("filled", "FILLED_OBSERVED"),
        ("lost", "UNKNOWN"),
        ("partial", "PARTIAL"),
        ("missing_fee", "FILLED_FEES_PENDING"),
        ("fee_conflict", "CONFLICT"),
        ("over_fee", "CONFLICT"),
        ("final_decline", "DENIED"),
        ("missing_funds", "DENIED"),
        ("insufficient_fee", "DENIED"),
        ("wrong_currency", "DENIED"),
        ("wrong_account", "DENIED"),
        ("killed", "DENIED"),
        ("rth_closed", "DENIED"),
    ],
)
def test_functional_successor_end_to_end(failed_slot, sdk, request, monkeypatch, mode, expected):
    import alphaforge.ibkr.paper_buy_runtime as runtime
    import alphaforge.ibkr.paper_buy_workflow as workflow
    import alphaforge.ibkr.paper_functional_acceptance as functional

    path, original, _, _ = failed_slot
    initial_header, initial_entries, _ = read_slot(path)
    terminal = close_with_tty(failed_slot, sdk, monkeypatch)
    proposal = fresh_successor_proposal(path.parent, terminal)
    monkeypatch.setattr(workflow, "canonical_root", lambda: path.parent)
    rth_checks = []

    def synthetic_rth(now):
        rth_checks.append(now)
        # Explicit synthetic exchange clock, independent of test wall-clock time.
        require_rth(datetime(2026, 11, 23, 15, tzinfo=UTC))
        if mode == "rth_closed" and len(rth_checks) >= 3:
            raise ValueError("functional_rth_required")

    monkeypatch.setattr(functional, "require_rth", synthetic_rth)
    peer = full_peer(
        sdk,
        request.getfixturevalue("readiness_fake_socket"),
        replace(proposal, account="DUOTHER") if mode == "wrong_account" else proposal,
        mode=mode,
        summary_tags=FUNCTIONAL_TAGS[:1] if mode == "missing_funds" else FUNCTIONAL_TAGS,
        cash_values={"AvailableFunds": "104.99"} if mode == "insufficient_fee" else None,
        cash_currency="EUR" if mode == "wrong_currency" else "USD",
    )
    previous_init = runtime._BuyActivation.__init__

    def initialize(self, check):
        previous_init(self, check)
        self.test_factory = lambda: peer

    monkeypatch.setattr(runtime._BuyActivation, "__init__", initialize)
    prompts = []
    reader = terminal_reader(proposal.account, failure=mode)

    def read(self, prompt, **kwargs):
        prompts.append(prompt)
        return reader(self, prompt, **kwargs)

    monkeypatch.setattr(OperatorTerminal, "read", read)
    if mode == "killed":
        original_approve = runtime.PaperBuySlot.approve

        def approve_then_stop(self, *args):
            original_approve(self, *args)
            self.stop()

        monkeypatch.setattr(runtime.PaperBuySlot, "approve", approve_then_stop)

    def run(root=path.parent, successor=True):
        return runtime.run_once(
            proposal,
            sdk,
            root=root,
            source_sha256="a" * 64,
            deployment_sha256="b" * 64,
            terminal=terminal,
            source_check=lambda: None,
            _successor=successor,
            financial_profile=FUNCTIONAL_PROFILE,
        )

    with pytest.raises(ValueError):
        run(path.parent / "alternate")
    with pytest.raises(ValueError):
        run(successor=False)
    if expected == "DENIED":
        with pytest.raises(ValueError):
            run()
    else:
        assert run()["status"] == expected
    state = recover_slot(path)
    assert state["financial_profile"] == FUNCTIONAL_PROFILE
    assert state["settlement_status"] == state["financing_status"] == "NOT_VERIFIED"
    assert state["strict_contract_pass"] is False
    assert not state["reservation_released"] and not state["execution_authorized"]
    assert state["reserved_cash"] == proposal.limit
    assert state["reserved_fees"] == proposal.fee_budget
    assert sum(code == 203 for code, _ in peer.frames) == (expected != "DENIED")
    assert any("PAPER FUNCTIONAL ACCEPTANCE" in prompt for prompt in prompts)
    header, entries, checkpoint = read_slot(path)
    assert header == initial_header and entries[: len(initial_entries)] == initial_entries
    assert header.get("financial_profile") is None
    assert state["successor_attempt"]["header"]["financial_profile"] == FUNCTIONAL_PROFILE
    replay_slot(header, entries, checkpoint)
    # Same canonical occupied attempt remains unavailable, even if acknowledgments disappear.
    with pytest.raises(ValueError):
        run()
    assert sum(code == 203 for code, _ in peer.frames) == (expected != "DENIED")
    if expected != "DENIED":
        assert len(rth_checks) >= 5
        assert (path.parent / "native.sqlite3").exists() == (mode != "lost")
        review_prompt = next(prompt for prompt in prompts if "Type exactly:" in prompt)
        assert "NOT_VERIFIED" in review_prompt and FUNCTIONAL_PROFILE in review_prompt
        assert "SettledCash" not in review_prompt
