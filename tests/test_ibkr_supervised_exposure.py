"""Explicitly fictional M1 claims; no broker/SDK/private evidence or I/O."""

import builtins
import json
import socket
import sqlite3
import time
from dataclasses import fields, replace
from datetime import UTC, datetime, timedelta, timezone
from decimal import Decimal as D
from decimal import Inexact, localcontext
from pathlib import Path
from types import SimpleNamespace

import pytest

from alphaforge.backtesting.models import OrderRequest, Side
from alphaforge.ibkr import execution_evidence as e
from alphaforge.ibkr import supervised_exposure as a
from alphaforge.paper.fake_models import SessionWindow
from alphaforge.paper.financial_admission import AdmissionOutcome as O
from alphaforge.paper.financial_evidence import FeeCategory
from alphaforge.paper.models import OrderIntent, PaperLimits

NOW = datetime(2026, 1, 2, 15, 0, tzinfo=UTC)


def seal(c):
    c.approval = a.ApprovalClaim(
        1,
        "synthetic-approval",
        "0" * 64,
        NOW,
        NOW,
        NOW + timedelta(seconds=10),
    )
    c.approval = replace(
        c.approval,
        content_sha256=a.approval_content_sha256(c.context, c.policy, c.approval),
    )
    return c


@pytest.fixture
def case():
    binding = e.Binding("FICTIONAL-PAPER", "session", 17, "operator", 1, "lease", "db", 4, "p1")
    contract = e.NativeContract(12345, "SPY", "STK", "USD", "SMART", "ARCA", "")
    limits = PaperLimits(D(500), D(1000), D(1000), ("SPY",), timedelta(seconds=30))
    policy = a.ExposurePolicy(
        1,
        a.SEMANTICS,
        binding,
        e.Environment.PAPER,
        D("2000"),
        limits,
        NOW - timedelta(minutes=1),
        NOW + timedelta(seconds=30),
        timedelta(seconds=30),
        timedelta(seconds=30),
        False,
    )

    def stamp(name):
        return e.Provenance(
            1,
            name,
            e.SourceKind.SYNTHETIC,
            binding,
            "fictional",
            "a" * 64,
            "1052.1",
            NOW - timedelta(seconds=1),
            NOW,
            NOW + timedelta(seconds=20),
        )

    candidate = e.Candidate(
        1,
        binding,
        contract,
        OrderIntent(OrderRequest("SPY", Side.BUY, 1), D(100), D(".60")),
        "LMT",
        "DAY",
        False,
    )
    fees = tuple(
        a.FeeCommitment(f"{side.value}-{cat.value}", side, cat, D(0), D(".10"), D(".10"))
        for side in Side
        for cat in FeeCategory
    )
    claims = a.CurrentClaims(stamp("claims"), e.Environment.PAPER, *([True] * 12), False)
    cfg = a.ConfigurationClaim(
        provenance=stamp("config"),
        tws_instance="tws-instance",
        tws_build="synthetic-build",
        endpoint="127.0.0.1:7497",
        server_version=226,
        request_id=71,
        verified_at=NOW,
        generation=1,
        configuration_version="config-v1",
        maintain_and_resubmit=False,
        conflicting=False,
        restarted=False,
        reconnected=False,
        changed=False,
    )
    context = a.ExposureContext(
        1,
        candidate,
        "buy-intent",
        "buy-key",
        Side.BUY,
        a.RoundClaim("round", "buy-intent", D(100), D(100), False, False, D(0), False, False),
        fees,
        claims,
        cfg,
        "tws-instance",
        1,
        "config-v1",
        e.Quotation(stamp("quote"), contract, D("99.99"), D(100), NOW, True, True),
        SessionWindow("session", NOW - timedelta(minutes=1), NOW + timedelta(minutes=1)),
        D(".01"),
        D(2000),
        a.EVIDENCE_VERSION,
        "b" * 64,
        NOW,
    )
    history = a.HistoryClaim(1, binding, "round", NOW - timedelta(seconds=1), 4, D(100), fees, ())
    return seal(SimpleNamespace(context=context, policy=policy, history=history, approval=None))


def assess(c, now=NOW):
    return a.evaluate_supervised_exposure(
        c.context, c.policy, c.approval, c.history, evaluated_at=now
    )


def nested(c, node, **changes):
    c.context = replace(c.context, **{node: replace(getattr(c.context, node), **changes)})


def sell(c):
    used_buy = a.UsedClaim(
        c.context.round.round_id,
        Side.BUY,
        "prior-buy-approval",
        c.context.round.buy_intent_id,
        "prior-buy-key",
        a.approval_content_sha256(c.context, c.policy, c.approval),
    )
    c.history = replace(c.history, used=(used_buy,))
    candidate = c.context.candidate
    c.context = replace(
        c.context,
        intent_id="sell-intent",
        idempotency_key="sell-key",
        slot=Side.SELL,
        candidate=replace(
            candidate, intent=OrderIntent(OrderRequest("SPY", Side.SELL, 1), D(100), D(".60"))
        ),
        round=replace(c.context.round, buy_attempted=True, buy_resolved=True, owned_shares=D(1)),
    )
    return seal(c)


def isolated(report):
    assert not report.execution_authorized
    assert not report.funding_admitted
    assert not report.trading_authorized
    assert not report.authenticated
    with pytest.raises(TypeError):
        bool(report)
    public = json.loads(report.to_json())
    for name in ("execution_authorized", "funding_admitted", "trading_authorized", "authenticated"):
        assert public[name] is False
    assert "FICTIONAL-PAPER" not in report.to_json()
    assert report.content_sha256 is None or report.content_sha256 not in report.to_json()


@pytest.mark.parametrize("side", [Side.BUY, Side.SELL])
def test_valid_claims_are_only_locally_consistent(case, side):
    if side is Side.SELL:
        sell(case)
    first = assess(case)
    assert first.outcome is O.CONSISTENT_UNVERIFIED
    assert (first.principal, first.fees, first.exit_reserve, first.total) == (
        D(100),
        D(".60"),
        D(".60"),
        D("101.20"),
    )
    assert assess(case) == first
    isolated(first)


@pytest.mark.parametrize(
    "budget,outcome",
    [("101.20", O.CONSISTENT_UNVERIFIED), ("101.19", O.BLOCKED), ("2000.01", O.BLOCKED)],
)
def test_budget_equality_and_excess(case, budget, outcome):
    case.policy = replace(case.policy, budget=D(budget))
    seal(case)
    result = assess(case)
    assert result.outcome is outcome
    isolated(result)


def test_upward_per_component_rounding_and_caller_decimal_context(case):
    fees = tuple(
        replace(v, unresolved=D(".001"), initial_allocation=D(".001")) for v in case.context.fees
    )
    nested(case, "candidate", intent=replace(case.context.candidate.intent, fee_budget=D(".06")))
    case.context = replace(case.context, fees=fees)
    case.history = replace(case.history, fees=fees)
    seal(case)
    with localcontext() as ctx:
        ctx.prec = 2
        ctx.traps[Inexact] = True
        result = assess(case)
    assert result.outcome is O.CONSISTENT_UNVERIFIED
    assert result.total == D("100.12")


@pytest.mark.parametrize(
    "bad", [1, 1.0, True, "1", D(-1), D("NaN"), D("Infinity"), D("1e25"), D("1e-25")]
)
@pytest.mark.parametrize("target", ["principal", "observed", "budget", "risk_equity"])
def test_malformed_amounts_reject_without_coercion(case, bad, target):
    if target == "principal":
        nested(case, "round", principal=bad)
    elif target == "observed":
        case.context = replace(
            case.context, fees=(replace(case.context.fees[0], observed=bad), *case.context.fees[1:])
        )
    elif target == "budget":
        case.policy = replace(case.policy, budget=bad)
    else:
        case.context = replace(case.context, risk_equity=bad)
    result = assess(case)
    assert result.outcome is O.INVALID
    isolated(result)


@pytest.mark.parametrize("field", ["observed", "unresolved", "initial_allocation"])
def test_unknown_fee_never_becomes_zero(case, field):
    case.context = replace(
        case.context, fees=(replace(case.context.fees[0], **{field: None}), *case.context.fees[1:])
    )
    if field == "initial_allocation":
        case.history = replace(
            case.history,
            fees=(replace(case.history.fees[0], **{field: None}), *case.history.fees[1:]),
        )
    seal(case)
    assert assess(case).outcome is O.INDETERMINATE


@pytest.mark.parametrize(
    "field", [f.name for f in fields(a.CurrentClaims) if f.type == bool | None]
)
def test_missing_required_claims(case, field):
    nested(case, "claims", **{field: None})
    seal(case)
    if field == "commissions_complete":
        sell(case)
    assert assess(case).outcome is O.INDETERMINATE


@pytest.mark.parametrize(
    "field,value",
    [
        ("principal", None),
        ("owned_shares", None),
        ("buy_attempted", None),
        ("unresolved_order", None),
        ("principal", D("99.99")),
        ("owned_shares", D(".5")),
        ("unresolved_order", True),
        ("sell_attempted", True),
    ],
)
def test_partial_or_unknown_round_does_not_pass(case, field, value):
    nested(case, "round", **{field: value})
    seal(case)
    assert assess(case).outcome is not O.CONSISTENT_UNVERIFIED


@pytest.mark.parametrize(
    "field,value",
    [
        ("owned_shares", D(".5")),
        ("buy_resolved", False),
        ("buy_attempted", False),
        ("unresolved_order", True),
    ],
)
def test_sell_requires_resolved_one_share_ownership(case, field, value):
    sell(case)
    nested(case, "round", **{field: value})
    seal(case)
    assert assess(case).outcome is O.BLOCKED


@pytest.mark.parametrize(
    "field,value",
    [
        ("maintain_and_resubmit", True),
        ("maintain_and_resubmit", None),
        ("conflicting", True),
        ("restarted", True),
        ("reconnected", True),
        ("changed", True),
        ("tws_instance", "other"),
        ("generation", 2),
        ("configuration_version", "other"),
    ],
)
def test_h1_setting_and_session_change(case, field, value):
    nested(case, "configuration", **{field: value})
    seal(case)
    result = assess(case)
    assert result.outcome is (O.INDETERMINATE if value is None else O.BLOCKED)
    isolated(result)


def test_stale_configuration(case):
    cfg = case.context.configuration
    nested(
        case,
        "configuration",
        provenance=replace(cfg.provenance, started_at=NOW - timedelta(seconds=31)),
    )
    seal(case)
    assert assess(case).outcome is O.BLOCKED


@pytest.mark.parametrize(
    "field,value",
    [
        ("account", "other"),
        ("session", "other"),
        ("client_id", 18),
        ("owner", "other"),
        ("owner_epoch", 2),
        ("lease_epoch", "other"),
        ("database_revision", 5),
    ],
)
def test_provenance_binding_mismatch(case, field, value):
    cfg = case.context.configuration
    nested(
        case,
        "configuration",
        provenance=replace(
            cfg.provenance, binding=replace(cfg.provenance.binding, **{field: value})
        ),
    )
    seal(case)
    assert assess(case).outcome is O.BLOCKED


@pytest.mark.parametrize(
    "node,field,value",
    [
        ("candidate", "order_type", "MKT"),
        ("candidate", "time_in_force", "GTC"),
        ("candidate", "outside_rth", True),
        ("claims", "environment", e.Environment.LIVE),
        ("claims", "external_activity_absent", None),
        ("claims", "kill_switch_on", True),
        ("claims", "fee_coverage_complete", False),
        ("claims", "orders_absent", False),
    ],
)
def test_scope_or_unknown_external_activity(case, node, field, value):
    nested(case, node, **{field: value})
    seal(case)
    assert assess(case).outcome is (O.INDETERMINATE if value is None else O.BLOCKED)


@pytest.mark.parametrize(
    "field,value",
    [
        ("security_type", "OPT"),
        ("currency", "EUR"),
        ("exchange", "OTHER"),
        ("multiplier", "100"),
        ("con_id", 0),
        ("primary_exchange", "OTHER"),
    ],
)
def test_unsupported_native_contract(case, field, value):
    nested(case, "candidate", contract=replace(case.context.candidate.contract, **{field: value}))
    seal(case)
    assert assess(case).outcome is O.BLOCKED


@pytest.mark.parametrize(
    "target", ["terms", "risk", "evidence", "config", "account", "budget", "round", "key", "schema"]
)
def test_approval_is_bound_to_complete_context(case, target):
    if target == "terms":
        nested(case, "candidate", intent=replace(case.context.candidate.intent, limit_price=D(101)))
    elif target == "risk":
        case.policy = replace(
            case.policy, limits=replace(case.policy.limits, max_order_notional=D(400))
        )
    elif target == "evidence":
        case.context = replace(case.context, evidence_sha256="c" * 64)
    elif target == "config":
        nested(case, "configuration", configuration_version="new")
    elif target == "account":
        nested(case, "candidate", binding=replace(case.context.candidate.binding, account="new"))
    elif target == "budget":
        case.policy = replace(case.policy, budget=D(1500))
    elif target == "round":
        nested(case, "round", round_id="new")
    elif target == "key":
        case.context = replace(case.context, idempotency_key="new")
    else:
        case.context = replace(case.context, schema_version=2)
    assert assess(case).outcome is not O.CONSISTENT_UNVERIFIED


@pytest.mark.parametrize("identity", ["approval_id", "intent_id", "idempotency_key"])
def test_supplied_consumed_state_rejects_reuse(case, identity):
    values = dict(
        round_id="round",
        slot=Side.BUY,
        approval_id="other-approval",
        intent_id="other-intent",
        idempotency_key="other-key",
        content_sha256="c" * 64,
    )
    values[identity] = getattr(
        case.approval if identity == "approval_id" else case.context, identity
    )
    case.history = replace(case.history, used=(a.UsedClaim(**values),))
    assert assess(case).outcome is O.BLOCKED


def test_duplicate_intent_conflicting_content_is_invalid(case):
    used = a.UsedClaim("round", Side.BUY, "a1", "duplicate", "k1", "c" * 64)
    case.history = replace(
        case.history,
        used=(used, replace(used, approval_id="a2", idempotency_key="k2", content_sha256="d" * 64)),
    )
    assert assess(case).outcome is O.INVALID


@pytest.mark.parametrize(
    "now",
    [NOW + timedelta(seconds=10), NOW + timedelta(seconds=11), NOW - timedelta(microseconds=1)],
)
def test_expiry_equality_and_time_rollback(case, now):
    assert assess(case, now).outcome is not O.CONSISTENT_UNVERIFIED


@pytest.mark.parametrize("target", ["principal", "fee", "floor", "observed", "revision", "time"])
def test_no_reservation_release_or_supplied_history_rollback(case, target):
    if target == "principal":
        case.history = replace(case.history, principal=D(101))
    elif target == "fee":
        case.history = replace(
            case.history,
            fees=(replace(case.history.fees[0], unresolved=D(1)), *case.history.fees[1:]),
        )
    elif target == "floor":
        case.context = replace(
            case.context,
            fees=(replace(case.context.fees[0], initial_allocation=D(0)), *case.context.fees[1:]),
        )
    elif target == "observed":
        case.history = replace(
            case.history,
            fees=(replace(case.history.fees[0], observed=D(1)), *case.history.fees[1:]),
        )
    elif target == "revision":
        case.history = replace(case.history, minimum_database_revision=5)
    else:
        case.history = replace(case.history, evaluated_at=NOW + timedelta(seconds=1))
    seal(case)
    assert assess(case).outcome is not O.CONSISTENT_UNVERIFIED


def test_no_exit_double_counting_with_observed_entry_fee(case):
    sell(case)
    fee = case.context.fees[0]
    updated = replace(fee, observed=D(".10"), unresolved=D(0))
    case.context = replace(case.context, fees=(updated, *case.context.fees[1:]))
    case.history = replace(case.history, fees=case.context.fees)
    seal(case)
    result = assess(case)
    assert result.outcome is O.CONSISTENT_UNVERIFIED
    assert result.total == D("101.20")


@pytest.mark.parametrize("field", ["approval", "history"])
def test_missing_approval_or_history_is_unknown(case, field):
    setattr(case, field, None)
    assert assess(case).outcome is O.INDETERMINATE


def test_stricter_risk_limits_remain_authoritative(case):
    case.policy = replace(case.policy, limits=replace(case.policy.limits, max_order_notional=D(99)))
    seal(case)
    result = assess(case)
    assert result.outcome is O.BLOCKED
    assert any(f.subject == "risk" for f in result.findings)


def test_synthetic_claims_never_authenticate_real_broker_labels(case):
    nested(
        case,
        "claims",
        provenance=replace(case.context.claims.provenance, kind=e.SourceKind.BROKER_OBSERVED),
    )
    seal(case)
    result = assess(case)
    assert result.outcome is O.INDETERMINATE
    isolated(result)


def test_no_network_sdk_clock_io_or_execution(case, monkeypatch):
    from alphaforge.paper.durable_execution import DurableExecutionCore
    from alphaforge.paper.fake_execution import FakeExecutionAdapter

    def forbidden(*args, **kwargs):
        pytest.fail("pure evaluator used I/O, clock or execution authority")

    original_import = builtins.__import__

    def no_sdk(name, *args, **kwargs):
        if name == "ibapi" or name.startswith("ibapi."):
            forbidden()
        return original_import(name, *args, **kwargs)

    for obj, name in [
        (socket, "socket"),
        (socket, "create_connection"),
        (sqlite3, "connect"),
        (time, "time"),
        (time, "monotonic"),
        (time, "perf_counter"),
        (builtins, "open"),
        (Path, "open"),
        (Path, "read_bytes"),
        (Path, "write_bytes"),
        (DurableExecutionCore, "open"),
        (FakeExecutionAdapter, "dispatch"),
        (FakeExecutionAdapter, "authorize"),
        (FakeExecutionAdapter, "set_kill_switch"),
    ]:
        monkeypatch.setattr(obj, name, forbidden)
    monkeypatch.setattr(builtins, "__import__", no_sdk)
    result = assess(case)
    assert result.outcome is O.CONSISTENT_UNVERIFIED
    assert result == assess(case)
    isolated(result)


@pytest.mark.parametrize(
    "mutation",
    [
        "extra",
        "subclass",
        "oversize",
        "bool_id",
        "version",
        "naive",
        "float_price",
        "tuple_list",
        "bool_quantity",
    ],
)
def test_nested_frozen_graph_is_rechecked(case, mutation):
    if mutation == "extra":
        object.__setattr__(case.context, "unexpected", "injected")
    elif mutation == "subclass":

        class Forged(a.ExposureContext):
            pass

        object.__setattr__(case.context, "__class__", Forged)
    elif mutation == "oversize":
        object.__setattr__(case.context, "intent_id", "x" * 129)
    elif mutation == "bool_id":
        object.__setattr__(case.context.candidate.binding, "client_id", True)
    elif mutation == "version":
        object.__setattr__(case.context.claims.provenance, "schema_version", 2)
    elif mutation == "naive":
        object.__setattr__(case.context, "prepared_at", NOW.replace(tzinfo=None))
    elif mutation == "float_price":
        object.__setattr__(case.context.candidate.intent, "limit_price", 100.0)
    elif mutation == "bool_quantity":
        object.__setattr__(case.context.candidate.intent.request, "quantity", True)
    else:
        object.__setattr__(case.context, "fees", list(case.context.fees))
    result = assess(case)
    assert result.outcome is O.INVALID
    isolated(result)


@pytest.mark.parametrize("missing", ["fee_category", "principal", "tick", "equity"])
def test_missing_required_amounts_or_fee_categories(case, missing):
    if missing == "fee_category":
        case.context = replace(case.context, fees=case.context.fees[:-1])
    elif missing == "principal":
        nested(case, "round", principal=None)
    elif missing == "tick":
        case.context = replace(case.context, minimum_tick=None)
    else:
        case.context = replace(case.context, risk_equity=None)
    seal(case)
    assert assess(case).outcome is O.INDETERMINATE


@pytest.mark.parametrize("duplicate", ["id", "side_category"])
def test_duplicate_fee_obligation_cannot_be_double_counted(case, duplicate):
    first, second, *rest = case.context.fees
    duplicate_fee = replace(
        second,
        **(
            {"obligation_id": first.obligation_id}
            if duplicate == "id"
            else {"category": first.category}
        ),
    )
    case.context = replace(case.context, fees=(first, duplicate_fee, *rest))
    seal(case)
    assert assess(case).outcome is O.INVALID


@pytest.mark.parametrize("fee_budget", [".59", ".61"])
def test_full_candidate_fee_budget_is_reserved_exactly_once(case, fee_budget):
    nested(
        case, "candidate", intent=replace(case.context.candidate.intent, fee_budget=D(fee_budget))
    )
    seal(case)
    assert assess(case).outcome is O.BLOCKED


def test_known_blocker_wins_over_unknown(case):
    nested(case, "claims", external_activity_absent=None, kill_switch_on=True)
    seal(case)
    assert assess(case).outcome is O.BLOCKED


def test_report_has_no_conversion_to_financial_or_execution_types(case):
    from alphaforge.paper.fake_models import FakePermit
    from alphaforge.paper.financial_admission import validate_contract
    from alphaforge.paper.financial_evidence import FundsClaim
    from alphaforge.paper.one_time_permit import OneTimePermit
    from alphaforge.paper.readiness_models import FundsEvidence

    report = assess(case)
    assert not isinstance(report, (FakePermit, OneTimePermit))
    for expected in (FundsClaim, FundsEvidence, FakePermit):
        with pytest.raises(ValueError):
            validate_contract(report, expected)
    for field in ("execution_authorized", "funding_admitted", "trading_authorized"):
        with pytest.raises(AttributeError):
            object.__setattr__(report, field, True)
        assert getattr(report, field) is False


def test_public_diagnostics_reject_forged_free_text(case):
    from alphaforge.paper.financial_admission import AdmissionCode

    report = assess(case)
    object.__setattr__(
        report, "findings", (a.Finding("PRIVATE", O.BLOCKED, AdmissionCode.BINDING),)
    )
    with pytest.raises(ValueError):
        report.to_json()


def test_missing_fee_floor_does_not_hide_known_history_conflict(case):
    case.context = replace(
        case.context,
        fees=(replace(case.context.fees[0], initial_allocation=None), *case.context.fees[1:]),
    )
    seal(case)
    assert assess(case).outcome is O.BLOCKED


@pytest.mark.parametrize("when", ["approval", "evidence", "configuration"])
def test_future_or_inconsistent_times_reject(case, when):
    if when == "approval":
        case.approval = replace(case.approval, approved_at=NOW + timedelta(seconds=1))
    elif when == "evidence":
        nested(
            case,
            "claims",
            provenance=replace(
                case.context.claims.provenance, completed_at=NOW + timedelta(seconds=1)
            ),
        )
    else:
        nested(
            case,
            "configuration",
            provenance=replace(
                case.context.configuration.provenance, started_at=NOW + timedelta(seconds=1)
            ),
        )
    assert assess(case).outcome is O.INVALID


def test_approval_cannot_outlive_original_evidence_freshness(case):
    cfg = case.context.configuration
    nested(
        case,
        "configuration",
        provenance=replace(cfg.provenance, started_at=NOW - timedelta(seconds=25)),
    )
    seal(case)
    assert assess(case).outcome is O.BLOCKED


def test_sell_proceeds_and_high_exit_price_never_replenish_local_buy_capacity(case):
    sell(case)
    nested(case, "candidate", intent=replace(case.context.candidate.intent, limit_price=D(200)))
    case.policy = replace(case.policy, budget=D("101.19"))
    seal(case)
    result = assess(case)
    assert result.outcome is O.BLOCKED
    assert result.total == D("101.20")


def test_source_has_no_datetime_clock_or_broker_calls():
    import ast
    import inspect

    source = ast.parse(inspect.getsource(a))
    forbidden = {"now", "utcnow", "today", "placeOrder", "cancelOrder", "dispatch", "authorize"}
    assert not any(
        isinstance(node, ast.Call)
        and isinstance(node.func, ast.Attribute)
        and node.func.attr in forbidden
        for node in ast.walk(source)
    )


def test_changed_intent_id_cannot_reuse_an_already_attempted_round_slot(case):
    case.history = replace(
        case.history,
        used=(a.UsedClaim("round", Side.BUY, "old-approval", "old-intent", "old-key", "c" * 64),),
    )
    assert assess(case).outcome is O.BLOCKED


def test_sell_needs_claimed_prior_buy_slot_and_cannot_repeat_sell_slot(case):
    sell(case)
    case.history = replace(case.history, used=())
    assert assess(case).outcome is O.INDETERMINATE
    sell(case)
    case.history = replace(
        case.history,
        used=(
            *case.history.used,
            a.UsedClaim(
                "round", Side.SELL, "old-sell-approval", "old-sell", "old-sell-key", "c" * 64
            ),
        ),
    )
    assert assess(case).outcome is O.BLOCKED


@pytest.mark.parametrize("quantity", [2, 3])
def test_one_whole_share_scope(case, quantity):
    intent = case.context.candidate.intent
    nested(
        case, "candidate", intent=replace(intent, request=OrderRequest("SPY", Side.BUY, quantity))
    )
    seal(case)
    assert assess(case).outcome is O.BLOCKED


def test_observed_commission_cannot_release_an_unresolved_history_reserve(case):
    sell(case)
    fee = case.context.fees[0]
    case.context = replace(
        case.context,
        fees=(replace(fee, observed=D(".10"), unresolved=D(0)), *case.context.fees[1:]),
    )
    seal(case)
    assert assess(case).outcome is O.BLOCKED


@pytest.mark.parametrize(
    "field,value",
    [
        ("server_version", 218),
        ("verified_at", NOW + timedelta(seconds=1)),
        ("tws_build", "new-build"),
        ("endpoint", "other-endpoint"),
        ("request_id", 72),
    ],
)
def test_configuration_metadata_is_bound_and_supported(case, field, value):
    nested(case, "configuration", **{field: value})
    # No newly asserted approval: every metadata change invalidates the old digest.
    assert assess(case).outcome is not O.CONSISTENT_UNVERIFIED


def test_unsupported_configuration_server_does_not_pass_with_rebound_digest(case):
    nested(case, "configuration", server_version=218)
    seal(case)
    assert assess(case).outcome is O.BLOCKED


@pytest.mark.parametrize(
    "target", ["evidence_version", "server_version", "session", "preopen", "cutoff"]
)
def test_unknown_version_or_ineligible_session_cannot_pass_rebound_claims(case, target):
    if target == "evidence_version":
        case.context = replace(case.context, evidence_version="unsupported-v2")
    elif target == "server_version":
        nested(case, "configuration", server_version=227)
    elif target == "session":
        nested(case, "session_window", session_id="other-session")
    elif target == "preopen":
        nested(case, "session_window", opens_at=NOW + timedelta(seconds=1))
    else:
        nested(case, "session_window", cutoff_at=NOW)
    seal(case)
    assert assess(case).outcome is O.BLOCKED


def test_approval_expiry_cannot_extend_past_session_cutoff(case):
    nested(case, "session_window", cutoff_at=NOW + timedelta(seconds=5))
    seal(case)
    assert assess(case).outcome is O.BLOCKED


def test_preopen_quote_is_not_a_regular_session_quote(case):
    nested(case, "session_window", opens_at=NOW - timedelta(seconds=1))
    nested(case, "quotation", event_at=NOW - timedelta(seconds=2))
    seal(case)
    assert assess(case).outcome is O.BLOCKED


def test_original_expiry_extension_counterexample_stays_blocked():
    c = case.__wrapped__()
    original_digest = c.approval.content_sha256
    now = NOW + timedelta(seconds=11)
    original = assess(c, now)
    assert original.outcome is O.BLOCKED
    c.approval = replace(c.approval, expires_at=NOW + timedelta(seconds=19))
    assert c.approval.content_sha256 == original_digest
    extended = assess(c, now)
    assert extended.outcome is O.BLOCKED
    assert any(
        f.subject == "approval" and f.code.value == "binding_mismatch" for f in extended.findings
    )
    isolated(original)
    isolated(extended)


@pytest.mark.parametrize(
    "field,value",
    [
        ("approval_id", "replacement-approval"),
        ("approved_at", NOW + timedelta(seconds=1)),
        ("expires_at", NOW + timedelta(seconds=19)),
        ("evaluated_at", NOW - timedelta(seconds=1)),
    ],
)
def test_approval_identity_and_all_timestamps_change_canonical_content(case, field, value):
    original = case.approval
    mutated = replace(original, **{field: value})
    digest = a.approval_content_sha256(case.context, case.policy, mutated)
    assert digest != original.content_sha256
    case.approval = mutated
    report = assess(case, NOW + timedelta(seconds=2))
    assert report.outcome in (O.BLOCKED, O.INVALID)
    isolated(report)


def test_digest_field_is_excluded_and_canonical_encoding_is_deterministic(case):
    original = case.approval
    placeholder = replace(original, content_sha256="f" * 64)
    assert (
        a.approval_content_sha256(case.context, case.policy, placeholder) == original.content_sha256
    )
    assert a.approval_content_sha256(case.context, case.policy, original) == original.content_sha256


def test_old_context_only_digest_does_not_satisfy_new_binding(case):
    from alphaforge.paper.reconciliation import _hash

    case.approval = replace(
        case.approval, content_sha256=_hash((a.SEMANTICS, case.context, case.policy))
    )
    assert assess(case).outcome is O.BLOCKED


def test_newly_recomputed_digest_remains_only_an_unverified_claim(case):
    case.approval = replace(
        case.approval, approval_id="new-claim", expires_at=NOW + timedelta(seconds=19)
    )
    case.approval = replace(
        case.approval,
        content_sha256=a.approval_content_sha256(case.context, case.policy, case.approval),
    )
    report = assess(case, NOW + timedelta(seconds=11))
    assert report.outcome is O.CONSISTENT_UNVERIFIED
    isolated(report)


@pytest.mark.parametrize(
    "field,value",
    [
        ("approved_at", NOW - timedelta(seconds=1)),
        ("approved_at", NOW + timedelta(seconds=10)),
        ("expires_at", NOW),
        ("expires_at", NOW - timedelta(seconds=1)),
        ("evaluated_at", NOW + timedelta(seconds=1)),
    ],
)
def test_invalid_approval_time_ordering_rejects_even_with_recomputed_digest(case, field, value):
    case.approval = replace(case.approval, **{field: value})
    case.approval = replace(
        case.approval,
        content_sha256=a.approval_content_sha256(case.context, case.policy, case.approval),
    )
    assert assess(case).outcome is O.INVALID


@pytest.mark.parametrize("field", ["evaluated_at", "approved_at", "expires_at"])
@pytest.mark.parametrize(
    "value",
    [
        NOW.replace(tzinfo=None),
        NOW.astimezone(timezone(timedelta(hours=1))),
        "unsupported-time",
        True,
    ],
)
def test_unsupported_approval_timestamp_types_reject(case, field, value):
    case.approval = replace(case.approval, **{field: value})
    assert assess(case).outcome is O.INVALID
    with pytest.raises(ValueError):
        a.approval_content_sha256(case.context, case.policy, case.approval)


def test_unsupported_approval_schema_version_rejects(case):
    case.approval = replace(case.approval, schema_version=2)
    assert assess(case).outcome is O.INVALID
    with pytest.raises(ValueError):
        a.approval_content_sha256(case.context, case.policy, case.approval)
