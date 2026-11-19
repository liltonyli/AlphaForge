"""Explicitly synthetic Paper planning inputs; no network or authorization."""

from dataclasses import replace
from datetime import UTC, datetime, timedelta
from decimal import Decimal as D

import pytest

from alphaforge.ibkr.execution_evidence import NativeContract
from alphaforge.ibkr.paper_buy_financial import (
    PREMISES,
    TAGS,
    BuyProposal,
    CashObservation,
    PaperPremises,
    assess_paper_cash,
)

T = datetime(2026, 1, 2, 15, tzinfo=UTC)


def sample():
    p = BuyProposal(
        "DU123456",
        17,
        "synthetic-session",
        NativeContract(123, "SPY", "STK", "USD", "SMART", "ARCA", ""),
        1,
        D(100),
        D(5),
        D(105),
        "key-1",
    )
    o = CashObservation(
        p.account,
        p.client_id,
        p.session,
        T,
        T,
        tuple((tag, "USD", D(1000)) for tag in TAGS),
        True,
        True,
        True,
        0,
        0,
        "a" * 64,
    )
    c = PaperPremises(p.account, p.session, T, PREMISES, D(0))
    return p, o, c


def assess(p=None, o=None, c=None, **kwargs):
    a, b, d = sample()
    return assess_paper_cash(
        p or a,
        o or b,
        c or d,
        retained_reservations=kwargs.get("reserve", D(0)),
        now=kwargs.get("now", T),
    )


def test_scoped_consistency_is_never_d2_d4_or_execution_authority():
    report = assess()
    assert report.planned_debit == D(105)
    assert report.d2_proof == report.d4_proof == "INDETERMINATE"
    assert report.fee_semantics == "NOT_A_FEE_UPPER_BOUND"
    assert (
        not report.funding_admitted and not report.execution_authorized and not report.authenticated
    )
    with pytest.raises(TypeError):
        bool(report)


@pytest.mark.parametrize(
    "field,value",
    [
        ("account", "U123456"),
        ("quantity", True),
        ("quantity", 2),
        ("limit", D("NaN")),
        ("fee_budget", D(0)),
        ("maximum_risk", D(104)),
        ("maximum_risk", D(2001)),
    ],
)
def test_bad_proposals(field, value):
    with pytest.raises(ValueError):
        assess(p=replace(sample()[0], **{field: value}))


@pytest.mark.parametrize(
    "field,value",
    [
        ("account", "DU999999"),
        ("client_id", 18),
        ("session", "wrong"),
        ("summary_complete", False),
        ("orders_complete", None),
        ("positions_complete", 1),
        ("position_count", 1),
        ("open_order_count", 1),
        ("source_sha256", "missing"),
        ("started_at", T + timedelta(seconds=1)),
        ("completed_at", T - timedelta(seconds=1)),
        ("summary", (("NetLiquidation", "USD", D(999999)),)),
    ],
)
def test_missing_or_conflicting_cash(field, value):
    with pytest.raises(ValueError):
        assess(o=replace(sample()[1], **{field: value}))


@pytest.mark.parametrize("tag", TAGS)
@pytest.mark.parametrize("value", [D(104), D(-1), D("Infinity")])
def test_each_cash_constraint_is_enforced(tag, value):
    o = sample()[1]
    with pytest.raises(ValueError):
        assess(
            o=replace(o, summary=tuple((t, c, value if t == tag else v) for t, c, v in o.summary))
        )


def test_gross_reservations_obligations_and_expiry():
    with pytest.raises(ValueError):
        assess(reserve=D(896))
    with pytest.raises(ValueError):
        assess(c=replace(sample()[2], known_obligations=D(896)))
    with pytest.raises(ValueError):
        assess(now=T + timedelta(seconds=60))
    with pytest.raises(ValueError):
        assess(c=replace(sample()[2], accepted=PREMISES[:-1]))
    assert assess(
        p=replace(sample()[0], maximum_risk=D(1000)), reserve=D(895)
    ).observed_capacity == D(1000)


def test_fractional_cent_rounding_is_conservative():
    p, o, c = sample()
    p = replace(p, limit=D("100.0001"), maximum_risk=D("105.01"))
    o = replace(o, summary=tuple((t, u, D("105.0001")) for t, u, _ in o.summary))
    with pytest.raises(ValueError):
        assess(p=p, o=o)
    assert assess(p=p).planned_debit == D("105.01")
    with pytest.raises(ValueError):
        assess(reserve=D("0.0001"))
    with pytest.raises(ValueError):
        assess(c=replace(c, known_obligations=D("0.0001")))


@pytest.mark.parametrize(
    "field,value",
    [
        ("execution_authorized", True),
        ("authenticated", True),
        ("funding_admitted", True),
        ("d2_proof", "PASS"),
        ("d4_proof", "PASS"),
        ("fee_semantics", "GUARANTEED"),
    ],
)
def test_report_cannot_be_constructed_as_authority(field, value):
    with pytest.raises(TypeError):
        replace(assess(), **{field: value})
