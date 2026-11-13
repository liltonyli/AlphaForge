"""Fictional offline claims only; no SDK, broker, credentials or database access."""

import json
import socket
import sqlite3
from dataclasses import fields, replace
from datetime import UTC, datetime, timedelta, timezone
from decimal import Decimal as D
from decimal import Inexact, localcontext
from types import SimpleNamespace

import pytest

from alphaforge.backtesting.models import OrderRequest, Side
from alphaforge.ibkr import execution_admission as a
from alphaforge.ibkr import execution_evidence as e
from alphaforge.paper.financial_admission import AdmissionCode as C
from alphaforge.paper.financial_admission import AdmissionOutcome as O
from alphaforge.paper.financial_admission import validate_contract
from alphaforge.paper.financial_evidence import FeeCategory, FundsClaim
from alphaforge.paper.models import OrderIntent, PaperLimits
from alphaforge.paper.readiness_models import FundsEvidence

NOW = datetime(2026, 1, 2, 15, 0, tzinfo=UTC)
START = NOW - timedelta(seconds=1)


@pytest.fixture(autouse=True)
def no_io(monkeypatch):
    def forbidden(*args, **kwargs):
        pytest.fail("offline assessment attempted I/O or execution")

    from alphaforge.paper.durable_execution import DurableExecutionCore
    from alphaforge.paper.fake_execution import FakeExecutionAdapter
    from alphaforge.verification.alpaca import Credentials

    for obj, name in (
        (socket, "socket"),
        (socket, "create_connection"),
        (sqlite3, "connect"),
        (DurableExecutionCore, "open"),
        (FakeExecutionAdapter, "dispatch"),
        (FakeExecutionAdapter, "authorize"),
        (FakeExecutionAdapter, "set_kill_switch"),
        (Credentials, "__init__"),
    ):
        monkeypatch.setattr(obj, name, forbidden)


@pytest.fixture
def case():
    binding = e.Binding(
        "SYNTHETIC-ACCOUNT", "fictional-session", 17, "owner", 1, "lease", "db", 4, "p1"
    )
    contract = e.NativeContract(12345, "SPY", "STK", "USD", "SMART", "ARCA", "")
    candidate = e.Candidate(
        1,
        binding,
        contract,
        OrderIntent(OrderRequest("SPY", Side.BUY, 2), D("100"), D("1")),
        "LMT",
        "DAY",
        False,
    )
    policy = a.SimulatedBudgetPolicy(
        1,
        a.SEMANTICS,
        binding,
        e.Environment.PAPER,
        "USD",
        D("500"),
        PaperLimits(D("500"), D("1000"), D("1000"), ("SPY",), timedelta(seconds=30)),
        START,
        NOW + timedelta(seconds=20),
        timedelta(seconds=30),
        timedelta(seconds=5),
        True,
        False,
    )

    def stamp(name):
        return e.Provenance(
            1,
            name,
            e.SourceKind.SYNTHETIC,
            binding,
            "fictional-fixture",
            "a" * 64,
            "1052.1",
            START,
            NOW,
            NOW + timedelta(seconds=20),
        )

    evidence = e.ExecutionEvidence(
        1,
        e.SessionAttestation(stamp("session"), e.Environment.PAPER, True, True),
        e.AccountIdentity(stamp("identity"), (binding.account,), binding.account),
        e.AccountEligibility(stamp("eligibility"), "USD", True, True, False, True, D(0)),
        e.ContractEvidence(stamp("contract"), contract, True, D(".01")),
        e.FinancialObservation(
            stamp("financial"),
            True,
            e.NativeAmount("TotalCashValue", "USD", D("1000.123456789012345678")),
            e.NativeAmount("BuyingPower", "USD", D("2000")),
            e.NativeAmount("NetLiquidation", "USD", D("1000")),
        ),
        e.OutstandingOrders(stamp("orders"), True, True, False, ()),
        e.LocalReservations(stamp("local"), True, True, False, D(0), D(0), contract, D(0), False),
        e.LiabilityCoverage(stamp("liabilities"), True, START, NOW, False, *([D(0)] * 5)),
        e.FeeCoverage(
            stamp("fees"),
            a.budget_context_sha256(candidate, policy),
            a.FEE_SCOPE,
            "USD",
            True,
            True,
            tuple(e.FeeBound(c, D(".10"), "fictional total-order coverage") for c in FeeCategory),
        ),
        e.PositionOwnership(stamp("position"), contract, True, True, True, D(0), D(0), False),
        e.Quotation(stamp("quotation"), contract, D("99.99"), D("100"), NOW, True, True),
    )
    return SimpleNamespace(candidate=candidate, evidence=evidence, policy=policy)


def assess(c, now=NOW):
    return a.assess_execution_admission(c.candidate, c.evidence, c.policy, evaluated_at=now)


def change(c, subject, **kwargs):
    c.evidence = replace(c.evidence, **{subject: replace(getattr(c.evidence, subject), **kwargs)})


def rebind_fee(c):
    change(c, "fees", context_sha256=a.budget_context_sha256(c.candidate, c.policy))


def sell(c):
    c.candidate = replace(
        c.candidate, intent=replace(c.candidate.intent, request=OrderRequest("SPY", Side.SELL, 2))
    )
    change(c, "position", quantity=D(2), unreserved_shares=D(2))
    rebind_fee(c)


def assert_denied(report, outcome):
    assert report.outcome is outcome
    assert not report.execution_authorized
    assert not report.funding_admitted
    assert not report.identity_admitted
    assert not report.authenticated


@pytest.mark.parametrize("side", [Side.BUY, Side.SELL])
def test_consistency_is_never_admission_or_permission(case, side):
    if side is Side.SELL:
        sell(case)
    result = assess(case)
    assert_denied(result, O.CONSISTENT_UNVERIFIED)
    assert result.simulated_cap == D(500)
    assert result.fee_upper_bound == D(".60")
    assert result.candidate_reservation == (D(201) if side is Side.BUY else D(1))
    assert result.expires_at == case.policy.expires_at
    with pytest.raises(TypeError):
        bool(result)
    public = result.to_json()
    assert json.loads(public)["execution_authorized"] is False
    for private in (case.policy.binding.account, "fictional", "12345", "500", "source_sha256"):
        assert private not in public
    for old_contract in (FundsClaim, FundsEvidence):
        with pytest.raises(ValueError):
            validate_contract(result, old_contract)


@pytest.mark.parametrize(
    "environment,outcome",
    [(e.Environment.LIVE, O.BLOCKED), (e.Environment.UNKNOWN, O.INDETERMINATE)],
)
def test_live_and_unknown_session(case, environment, outcome):
    change(case, "session", environment=environment)
    assert_denied(assess(case), outcome)


@pytest.mark.parametrize(
    "name", [f.name for f in fields(e.ExecutionEvidence) if f.name != "schema_version"]
)
def test_every_required_evidence_node_missing_is_unknown(case, name):
    case.evidence = replace(case.evidence, **{name: None})
    assert_denied(assess(case), O.INDETERMINATE)


@pytest.mark.parametrize(
    "field,value",
    [
        ("account", "other"),
        ("session", "other"),
        ("client_id", 18),
        ("owner", "other"),
        ("owner_epoch", 2),
        ("lease_epoch", "other"),
        ("database", "other"),
        ("database_revision", 5),
        ("policy_version", "other"),
    ],
)
@pytest.mark.parametrize("subject", ["identity", "financial", "local", "fees"])
def test_exact_bindings(case, field, value, subject):
    node = getattr(case.evidence, subject)
    changed = replace(node.provenance.binding, **{field: value})
    change(case, subject, provenance=replace(node.provenance, binding=changed))
    assert_denied(assess(case), O.BLOCKED)


@pytest.mark.parametrize(
    "subject", ["identity", "eligibility", "financial", "position", "liabilities", "fees"]
)
@pytest.mark.parametrize("kind", [e.SourceKind.OPERATOR_ATTESTED, e.SourceKind.LOCAL_PERSISTED])
def test_operator_or_local_claims_cannot_replace_broker_facts(case, subject, kind):
    node = getattr(case.evidence, subject)
    change(case, subject, provenance=replace(node.provenance, kind=kind))
    assert_denied(assess(case), O.BLOCKED)


def test_declared_broker_provenance_still_does_not_authenticate(case):
    for field in fields(case.evidence):
        if field.name == "schema_version":
            continue
        node = getattr(case.evidence, field.name)
        role = {
            "session": e.SourceKind.OPERATOR_ATTESTED,
            "local": e.SourceKind.LOCAL_PERSISTED,
        }.get(field.name, e.SourceKind.BROKER_OBSERVED)
        change(case, field.name, provenance=replace(node.provenance, kind=role))
    assert_denied(assess(case), O.CONSISTENT_UNVERIFIED)


def test_unsupported_source_is_unknown(case):
    # Avoid a mixed synthetic/observed fixture: unsupported alone cannot add trust.
    for field in fields(case.evidence):
        if field.name != "schema_version":
            node = getattr(case.evidence, field.name)
            change(
                case, field.name, provenance=replace(node.provenance, kind=e.SourceKind.UNSUPPORTED)
            )
    assert_denied(assess(case), O.INDETERMINATE)


@pytest.mark.parametrize(
    "subject,field",
    [
        ("financial", "complete"),
        ("eligibility", "restrictions_complete"),
        ("orders", "end_observed"),
        ("orders", "all_clients_and_accounts_covered"),
        ("local", "recovery_complete"),
        ("liabilities", "complete"),
        ("fees", "all_fills_covered"),
        ("position", "all_positions_covered"),
    ],
)
@pytest.mark.parametrize("value", [None, False])
def test_incomplete_observations_never_mean_complete(case, subject, field, value):
    change(case, subject, **{field: value})
    assert_denied(assess(case), O.INDETERMINATE)


@pytest.mark.parametrize(
    "subject,field",
    [
        ("session", "account_confirmed"),
        ("eligibility", "trading_allowed"),
        ("eligibility", "borrowing_disabled"),
        ("position", "ownership_supported"),
        ("quotation", "non_delayed"),
        ("quotation", "regular_session"),
    ],
)
def test_unsupported_eligibility(case, subject, field):
    change(case, subject, **{field: False})
    assert_denied(assess(case), O.BLOCKED)
    change(case, subject, **{field: None})
    assert_denied(assess(case), O.INDETERMINATE)


@pytest.mark.parametrize(
    "subject,field",
    [
        ("eligibility", "borrowed_cash"),
        ("local", "cash"),
        ("local", "fees"),
        ("local", "shares"),
        ("liabilities", "pending_transfers"),
        ("liabilities", "gross_adjustments"),
        ("liabilities", "existing_fees"),
        ("liabilities", "order_obligations"),
        ("liabilities", "other_liabilities"),
    ],
)
def test_known_obligations_block_missing_stays_unknown(case, subject, field):
    change(case, subject, **{field: None})
    assert_denied(assess(case), O.INDETERMINATE)
    change(case, subject, **{field: D(1)})
    # Shares contradict the independently supplied unreserved amount.
    assert_denied(assess(case), O.INVALID if field == "shares" else O.BLOCKED)


@pytest.mark.parametrize(
    "value", [D("-1"), D("NaN"), D("Infinity"), D("1e19"), D("1e-25"), 100.0, True, "100"]
)
def test_invalid_balances(case, value):
    change(case, "financial", cash=replace(case.evidence.financial.cash, value=value))
    assert_denied(assess(case), O.INVALID)


def test_leverage_cannot_expand_cap_and_sales_do_not_fund_fees(case):
    change(case, "financial", cash=replace(case.evidence.financial.cash, value=D(200)))
    assert_denied(assess(case), O.BLOCKED)
    sell(case)
    change(case, "financial", cash=replace(case.evidence.financial.cash, value=D(0)))
    assert_denied(assess(case), O.BLOCKED)


@pytest.mark.parametrize(
    "field,value",
    [("schedule", "per-fill-minimum"), ("currency", "EUR"), ("context_sha256", "b" * 64)],
)
def test_unsupported_fees_and_binding(case, field, value):
    change(case, "fees", **{field: value})
    assert_denied(assess(case), O.BLOCKED)


def test_missing_insufficient_and_duplicate_fee_bounds(case):
    bounds = case.evidence.fees.bounds
    change(case, "fees", bounds=bounds[:-1])
    assert_denied(assess(case), O.INDETERMINATE)
    change(case, "fees", bounds=(replace(bounds[0], upper_bound=None), *bounds[1:]))
    assert_denied(assess(case), O.INDETERMINATE)
    change(case, "fees", bounds=(replace(bounds[0], upper_bound=D(2)), *bounds[1:]))
    assert_denied(assess(case), O.BLOCKED)
    change(case, "fees", bounds=(*bounds, bounds[0]))
    assert_denied(assess(case), O.INVALID)


def test_existing_order_unresolved_and_duplicate_order(case):
    order = e.OutstandingOrder(17, 5, 20, case.candidate.contract, D(1), D(100), D(1))
    change(case, "orders", orders=(order,))
    assert_denied(assess(case), O.BLOCKED)
    change(case, "orders", orders=(order, order))
    assert_denied(assess(case), O.INVALID)
    change(case, "orders", orders=(), unresolved=True)
    assert_denied(assess(case), O.BLOCKED)


@pytest.mark.parametrize(
    "quantity,free,outcome",
    [
        (D(1), D(1), O.BLOCKED),
        (None, None, O.INDETERMINATE),
        (D(2), D(3), O.INVALID),
        (D("2.5"), D("2.5"), O.BLOCKED),
    ],
)
def test_sell_supported_unreserved_shares(case, quantity, free, outcome):
    sell(case)
    change(case, "position", quantity=quantity, unreserved_shares=free)
    assert_denied(assess(case), outcome)


def test_share_reservations_not_double_spendable(case):
    sell(case)
    change(case, "local", shares=D(1))
    change(case, "position", unreserved_shares=D(1))
    assert_denied(assess(case), O.BLOCKED)


@pytest.mark.parametrize(
    "field,value", [("order_type", "MKT"), ("time_in_force", "GTC"), ("outside_rth", True)]
)
def test_unsupported_orders(case, field, value):
    case.candidate = replace(case.candidate, **{field: value})
    rebind_fee(case)
    assert_denied(assess(case), O.BLOCKED)


@pytest.mark.parametrize(
    "field,value",
    [
        ("con_id", 0),
        ("security_type", "OPT"),
        ("currency", "EUR"),
        ("exchange", "DIRECT"),
        ("primary_exchange", "UNKNOWN"),
        ("multiplier", "100"),
        ("symbol", "OTHER"),
    ],
)
def test_unsupported_contracts(case, field, value):
    case.candidate = replace(
        case.candidate, contract=replace(case.candidate.contract, **{field: value})
    )
    rebind_fee(case)
    assert_denied(assess(case), O.BLOCKED)


@pytest.mark.parametrize("subject", ["contract", "position", "quotation"])
def test_contract_evidence_mismatch(case, subject):
    change(case, subject, contract=replace(case.candidate.contract, con_id=54321))
    assert_denied(assess(case), O.BLOCKED)


def test_account_duplicate_and_mismatch(case):
    change(case, "identity", managed_accounts=("OTHER",))
    assert_denied(assess(case), O.BLOCKED)
    change(case, "identity", managed_accounts=(case.policy.binding.account,) * 2)
    assert_denied(assess(case), O.INVALID)


@pytest.mark.parametrize("field,value", [("tag", "SettledCash"), ("currency", "EUR")])
def test_native_cash_meaning_never_relabelled(case, field, value):
    change(case, "financial", cash=replace(case.evidence.financial.cash, **{field: value}))
    assert_denied(assess(case), O.BLOCKED)


def test_freshness_exclusive_expiry_and_clock_reversal(case):
    assert_denied(assess(case, now=case.policy.expires_at), O.BLOCKED)
    p = case.evidence.financial.provenance
    change(case, "financial", provenance=replace(p, started_at=NOW - timedelta(seconds=30)))
    assert_denied(assess(case), O.BLOCKED)
    change(case, "financial", provenance=replace(p, completed_at=NOW + timedelta(microseconds=1)))
    assert_denied(assess(case), O.INVALID)


def test_cutoff_covers_collection_and_not_future(case):
    change(case, "liabilities", covered_from=NOW)
    assert_denied(assess(case), O.INDETERMINATE)
    change(case, "liabilities", covered_from=START, covered_through=NOW + timedelta(seconds=1))
    assert_denied(assess(case), O.INVALID)


def test_duplicate_evidence_and_sdk_version(case):
    p = case.evidence.financial.provenance
    change(case, "financial", provenance=replace(p, evidence_id="identity"))
    assert_denied(assess(case), O.INVALID)
    change(case, "financial", provenance=replace(p, sdk_version="unknown"))
    assert_denied(assess(case), O.BLOCKED)


@pytest.mark.parametrize(
    "mutation",
    ["extra", "subclass", "oversize", "bool_id", "version", "negative", "naive", "offset"],
)
def test_closed_runtime_schema_rechecked(case, mutation):
    if mutation == "extra":
        object.__setattr__(case.evidence, "authenticated", True)
    elif mutation == "subclass":

        class Forged(e.ExecutionEvidence):
            pass

        case.evidence = Forged(**vars(case.evidence))
    elif mutation == "oversize":
        p = case.evidence.identity.provenance
        change(case, "identity", provenance=replace(p, source_reference="x" * 513))
    elif mutation == "bool_id":
        case.candidate = replace(
            case.candidate, binding=replace(case.candidate.binding, client_id=True)
        )
    elif mutation == "version":
        case.evidence = replace(case.evidence, schema_version=2)
    elif mutation == "negative":
        object.__setattr__(case.evidence.local, "cash", D(-1))
    elif mutation in {"naive", "offset"}:
        value = (
            NOW.replace(tzinfo=None)
            if mutation == "naive"
            else NOW.astimezone(timezone(timedelta(hours=1)))
        )
        change(case, "quotation", event_at=value)
    assert_denied(assess(case), O.INVALID)


def test_decimal_isolation_upward_rounding_and_input_hash(case):
    original = assess(case)
    with localcontext() as context:
        context.prec = 3
        context.traps[Inexact] = True
        assert assess(case) == original
    change(
        case,
        "financial",
        cash=replace(case.evidence.financial.cash, value=D("1000.123456789012345679")),
    )
    assert assess(case).input_sha256 != original.input_sha256
    change(
        case,
        "fees",
        bounds=tuple(replace(b, upper_bound=D(".100001")) for b in case.evidence.fees.bounds),
    )
    assert assess(case).fee_upper_bound == D(".66")


def test_existing_risk_interface_is_used_only_after_evidence_passes(case, monkeypatch):
    calls = []
    original = a.check_projection

    def checked(*args, **kwargs):
        calls.append(kwargs)
        return original(*args, **kwargs)

    monkeypatch.setattr(a, "check_projection", checked)
    assert assess(case).outcome is O.CONSISTENT_UNVERIFIED
    assert len(calls) == 1 and calls[0]["pending"] == ()
    assert calls[0]["buying_power"] == D(500)
    change(case, "liabilities", complete=None)
    assert_denied(assess(case), O.INDETERMINATE)
    assert len(calls) == 1


def test_risk_limits_and_known_blocks_win_over_unknown(case):
    case.policy = replace(
        case.policy, limits=replace(case.policy.limits, max_order_notional=D(100))
    )
    rebind_fee(case)
    assert any(f.code is C.RISK for f in assess(case).findings)
    change(case, "orders", unresolved=True)
    case.evidence = replace(case.evidence, liabilities=None)
    assert_denied(assess(case), O.BLOCKED)


@pytest.mark.parametrize("which", ["cash", "buying_power", "equity"])
def test_missing_native_amount_is_never_zero(case, which):
    financial = case.evidence.financial
    change(case, "financial", **{which: replace(getattr(financial, which), value=None)})
    assert_denied(assess(case), O.INDETERMINATE)


@pytest.mark.parametrize(
    "field,value",
    [
        ("environment", e.Environment.LIVE),
        ("environment", e.Environment.UNKNOWN),
        ("semantics", "settled_unlevered_available_cash"),
        ("semantics", "paper_simulated_spending_cap_v1"),
        ("currency", "EUR"),
        ("revoked", True),
        ("accept_non_atomic", False),
        ("explicit_budget", D(0)),
    ],
)
def test_policy_cannot_import_other_contracts_or_permissions(case, field, value):
    case.policy = replace(case.policy, **{field: value})
    rebind_fee(case)
    assert_denied(assess(case), O.BLOCKED)


@pytest.mark.parametrize(
    "field,value",
    [
        ("max_age", timedelta(0)),
        ("max_age", timedelta(minutes=6)),
        ("max_collection_span", timedelta(seconds=31)),
        ("schema_version", True),
    ],
)
def test_invalid_policy_is_invalid(case, field, value):
    case.policy = replace(case.policy, **{field: value})
    assert_denied(assess(case), O.INVALID)


def test_every_policy_and_intent_change_needs_new_fee_binding(case):
    case.policy = replace(case.policy, explicit_budget=D(300))
    assert_denied(assess(case), O.BLOCKED)
    rebind_fee(case)
    assert_denied(assess(case), O.CONSISTENT_UNVERIFIED)
    case.candidate = replace(case.candidate, intent=replace(case.candidate.intent, fee_budget=D(2)))
    assert_denied(assess(case), O.BLOCKED)


def test_risk_age_limit_cannot_be_weakened_by_policy(case):
    case.policy = replace(
        case.policy, limits=replace(case.policy.limits, max_state_age=timedelta(seconds=1))
    )
    rebind_fee(case)
    assert_denied(assess(case), O.BLOCKED)


def test_quote_crossed_zero_old_and_tick(case):
    change(case, "quotation", bid=D(101))
    assert_denied(assess(case), O.INVALID)
    change(case, "quotation", bid=D(0))
    assert_denied(assess(case), O.INVALID)
    change(case, "quotation", bid=D(99), event_at=NOW - timedelta(seconds=30))
    assert_denied(assess(case), O.BLOCKED)
    change(case, "quotation", event_at=NOW)
    change(case, "contract", minimum_tick=D(".03"))
    assert_denied(assess(case), O.BLOCKED)


def test_collection_bounds_and_independent_evidence_expiry(case):
    node = case.evidence.identity
    change(
        case, "identity", provenance=replace(node.provenance, started_at=NOW - timedelta(seconds=6))
    )
    assert_denied(assess(case), O.BLOCKED)
    change(case, "identity", provenance=replace(node.provenance, expires_at=NOW))
    # Completion must precede exclusive expiry; this is malformed, not a fresh receipt.
    assert_denied(assess(case), O.INVALID)
    change(
        case, "identity", provenance=replace(node.provenance, completed_at=START, expires_at=NOW)
    )
    assert_denied(assess(case), O.BLOCKED)


def test_bounded_inventory_and_duplicate_fee_claim(case):
    order = e.OutstandingOrder(17, 5, None, case.candidate.contract, None, None, None)
    change(case, "orders", orders=(order,) * 33)
    assert_denied(assess(case), O.INVALID)


def test_zero_fee_requires_explicit_complete_documented_bounds(case):
    bounds = tuple(replace(b, upper_bound=D(0)) for b in case.evidence.fees.bounds)
    change(case, "fees", bounds=bounds)
    assert_denied(assess(case), O.CONSISTENT_UNVERIFIED)
    change(case, "fees", bounds=(replace(bounds[0], applicability=" "), *bounds[1:]))
    assert_denied(assess(case), O.INVALID)


def test_sell_has_same_fee_limits_and_does_not_add_capacity(case):
    sell(case)
    case.policy = replace(case.policy, explicit_budget=D(".99"))
    rebind_fee(case)
    assert_denied(assess(case), O.BLOCKED)


def test_report_does_not_export_forged_free_text(case):
    report = assess(case)
    object.__setattr__(report, "findings", (a.Finding("PRIVATE-ACCOUNT", O.BLOCKED, C.BINDING),))
    with pytest.raises(ValueError):
        report.to_json()


@pytest.mark.parametrize(
    "subject,field",
    [("position", "other_positions_present"), ("local", "other_share_reservations_present")],
)
@pytest.mark.parametrize("value,outcome", [(True, O.BLOCKED), (None, O.INDETERMINATE)])
def test_other_contract_exposure_never_inferred_from_candidate_zero(
    case, subject, field, value, outcome
):
    change(case, subject, **{field: value})
    assert_denied(assess(case), outcome)


@pytest.mark.parametrize("which", ["fees", "reservation"])
def test_derived_amounts_remain_bounded_and_invalid_reports_are_exportable(case, which):
    if which == "fees":
        change(
            case,
            "fees",
            bounds=tuple(replace(b, upper_bound=D("1e18")) for b in case.evidence.fees.bounds),
        )
    else:
        case.candidate = replace(
            case.candidate, intent=replace(case.candidate.intent, limit_price=D("1e18"))
        )
        rebind_fee(case)
    result = assess(case)
    assert_denied(result, O.INVALID)
    assert json.loads(result.to_json())["execution_authorized"] is False
