"""Synthetic schema-aware mutations of the complete financial report graph."""

from copy import copy
from dataclasses import fields, is_dataclass, replace
from datetime import datetime, timedelta, timezone, tzinfo
from decimal import Decimal
from enum import Enum
from zoneinfo import ZoneInfo

import pytest
import test_financial_evidence as fixtures
import test_readiness as readiness_fixtures
from test_financial_content import current

from alphaforge.paper import financial_evidence as financial
from alphaforge.paper.evidence_bridge import bridge_paper_observations
from alphaforge.paper.readiness import assess_readiness
from alphaforge.paper.readiness_models import ReadinessOutcome as O
from alphaforge.paper.readonly_models import PositionView


@pytest.fixture(autouse=True)
def isolation(monkeypatch):
    fixtures.isolation.__wrapped__(monkeypatch)


@pytest.fixture
def case():
    return fixtures.case.__wrapped__()


def replace_record_field(report, field):
    observation = report.evidence.account.observation
    record = copy(observation.records[0])
    value = getattr(record, field)
    encoded = (
        ("datetime", value.isoformat()) if field == "retrieved_at" else ("decimal", str(value))
    )
    object.__setattr__(record, field, encoded)
    account = replace(report.evidence.account, observation=replace(observation, records=(record,)))
    return replace(
        report,
        assessment=replace(report.assessment, evidence=replace(report.evidence, account=account)),
    )


@pytest.mark.parametrize("field", ["cash", "buying_power", "retrieved_at", "query_status"])
def test_astra_deep_observation_impostors_are_not_current(case, field):
    report = fixtures.integrated(case)
    if field == "query_status":
        orders = report.evidence.orders
        query = copy(orders.observation.query)
        object.__setattr__(query, "status", (type(query.status).__name__, query.status.value))
        evidence = replace(
            report.evidence,
            orders=replace(orders, observation=replace(orders.observation, query=query)),
        )
        bad = replace(report, assessment=replace(report.assessment, evidence=evidence))
    else:
        bad = replace_record_field(report, field)
    assert fixtures.digest(bad) == fixtures.digest(report)
    assert (
        assess_readiness(case.request, bad.evidence, case.policy, evaluated_at=fixtures.NOW).outcome
        is O.ERROR
    )
    assert current(case, bad) is False


@pytest.mark.parametrize("subject", ["fees", "funds"])
def test_astra_unimplemented_timezone_is_a_safe_rejection(case, subject):
    report = fixtures.integrated(case)
    value = getattr(report, subject)
    bad = replace(
        report,
        **{subject: replace(value, expires_at=value.expires_at.replace(tzinfo=tzinfo()))},
    )
    assert current(case, bad) is False


def graph_fields(value, prefix=()):
    """Independent traversal of actual fixture fields, including tuple members."""
    if is_dataclass(value):
        children = ((field.name, getattr(value, field.name)) for field in fields(value))
    elif type(value) is tuple:
        children = enumerate(value)
    else:
        return
    for key, child in children:
        path = (*prefix, key)
        yield path, child
        yield from graph_fields(child, path)


def substitute(value, path, replacement):
    """Reconstruct only the changed branch without invoking constructors."""
    key, *rest = path
    if type(key) is int:
        result = list(value)
        result[key] = substitute(result[key], rest, replacement) if rest else replacement
        return tuple(result)
    result = copy(value)
    object.__setattr__(
        result,
        key,
        substitute(getattr(value, key), rest, replacement) if rest else replacement,
    )
    return result


def tagged(value):
    if type(value) is datetime:
        return ("datetime", value.isoformat())
    if type(value) is Decimal:
        return ("decimal", str(value))
    if isinstance(value, Enum):
        return (type(value).__name__, value.value)
    return None


@pytest.mark.parametrize("family", ["none", "bool", "int", "str", "tuple", "list", "dict", "tag"])
def test_complete_report_field_mutation_matrix(case, family):
    report = fixtures.integrated(case)
    replacements = {
        "none": None,
        "bool": True,
        "int": 0,
        "str": "0",
        "tuple": (),
        "list": [],
        "dict": {},
    }
    checked = 0
    for path, value in graph_fields(report):
        replacement = tagged(value) if family == "tag" else replacements[family]
        if family == "tag" and replacement is None:
            continue
        if type(value) is type(replacement) and value == replacement:
            continue
        candidate = substitute(report, path, replacement)
        assert current(case, candidate) is False, (path, family)
        checked += 1
    assert checked > 0


def populated_report(case):
    """Valid observation types, although orders/positions block first-order scope."""
    report = fixtures.integrated(case)
    orders = report.evidence.orders
    positions = report.evidence.positions
    evidence = replace(
        report.evidence,
        orders=replace(
            orders,
            observation=replace(orders.observation, records=(readiness_fixtures.remote_order(),)),
        ),
        positions=replace(
            positions,
            observation=replace(
                positions.observation,
                records=(
                    PositionView(
                        readiness_fixtures.ASSET,
                        "SPY",
                        Decimal(1),
                        Decimal(99),
                        Decimal(99),
                        readiness_fixtures.END,
                    ),
                ),
            ),
        ),
    )
    return replace(report, assessment=replace(report.assessment, evidence=evidence))


def test_populated_order_position_and_fixed_tuple_schemas_are_traversed(case):
    report = populated_report(case)
    financial._validate_report_types(report)
    assert current(case, report) is False  # Existing activity is not first-order READY.
    checked = 0
    for path, value in graph_fields(report):
        replacement = tagged(value)
        if replacement is not None:
            with pytest.raises(ValueError):
                financial._validate_report_types(substitute(report, path, replacement))
            checked += 1
    assert checked > 0
    # An inner pair with list/extra/missing members is not a typed timestamp pair.
    times = report.evidence.orders.observation.records[0].timestamps
    for pair in ([*times[0]], (*times[0], "extra"), times[0][:1]):
        bad = substitute(
            report,
            ("assessment", "evidence", "orders", "observation", "records", 0, "timestamps", 0),
            pair,
        )
        with pytest.raises(ValueError):
            financial._validate_report_types(bad)


def test_coordinated_aliases_and_recomputed_digests_do_not_pass(case):
    report = fixtures.integrated(case)
    bad = report
    for path, value in graph_fields(report):
        replacement = tagged(value)
        if replacement is not None:
            bad = substitute(bad, path, replacement)
    assert fixtures.digest(bad) == fixtures.digest(report)
    assert current(case, bad) is False
    # Even new valid-looking SHA strings cannot replace independent validation.
    forged = fixtures.digest(("forged-projection", bad))
    bad = replace(
        bad,
        binding_sha256=forged,
        fees=replace(bad.fees, subject_sha256=forged, context_sha256=forged),
        funds=replace(bad.funds, subject_sha256=forged, context_sha256=forged),
    )
    assert current(case, bad) is False


@pytest.mark.parametrize("change", ["missing_default", "undeclared"])
def test_reconstructed_instance_fields_must_match_declared_schema(case, change):
    report = fixtures.integrated(case)
    capture = report.evidence.account
    observation = copy(capture.observation)
    if change == "missing_default":
        object.__delattr__(observation, "query")
        assert observation.query is None  # A class default must not conceal absence.
    else:
        object.__setattr__(observation, "unreviewed_extension", True)
    bad = replace(
        report,
        assessment=replace(
            report.assessment,
            evidence=replace(
                report.evidence,
                account=replace(capture, observation=observation),
            ),
        ),
    )
    assert fixtures.digest(bad) == fixtures.digest(report)
    assert current(case, bad) is False


@pytest.mark.parametrize("field", ["cash", "buying_power", "retrieved_at"])
def test_malformed_account_is_rejected_consistently_across_entry_points(case, field):
    report = replace_record_field(fixtures.integrated(case), field)
    account = report.evidence.account
    inputs = replace(case.inputs, remote=replace(case.inputs.remote, account=account.observation))
    assert current(case, report) is False
    assert (
        assess_readiness(
            case.request, report.evidence, case.policy, evaluated_at=fixtures.NOW
        ).outcome
        is O.ERROR
    )
    assert (
        bridge_paper_observations(
            case.request, inputs, case.policy, evaluated_at=fixtures.NOW
        ).outcome
        is O.ERROR
    )
    assert fixtures.funds(case, account=account).evidence is None
    integrated = financial.bridge_with_financial_evidence(
        case.request,
        inputs,
        case.policy,
        fee_policy=case.fees,
        funds_claim=case.funds,
        reviews=(fixtures.approval(case.fees), fixtures.approval(case.funds)),
        evaluated_at=fixtures.NOW,
    )
    assert integrated.outcome is O.ERROR and not integrated.trading_authorized


class UnsupportedClock(tzinfo):
    def utcoffset(self, dt):
        raise NotImplementedError("synthetic unsupported clock")


def test_all_nested_datetime_paths_and_financial_subjects_reject_unsupported_clocks(case):
    report = fixtures.integrated(case)
    for path, value in graph_fields(report):
        if type(value) is datetime:
            bad = substitute(report, path, value.replace(tzinfo=UnsupportedClock()))
            assert current(case, bad) is False, path
    fees = replace(case.fees, expires_at=case.fees.expires_at.replace(tzinfo=UnsupportedClock()))
    funds = replace(case.funds, expires_at=case.funds.expires_at.replace(tzinfo=UnsupportedClock()))
    # Do not hash an invalid timestamp to create a new reviewer assertion.
    assert fixtures.fee(case, fees, reviews=()).evidence is None
    assert fixtures.funds(case, funds, reviews=()).evidence is None
    bad = substitute(
        report,
        ("assessment", "evidence", "quotation", "quoted_at"),
        report.evidence.quotation.quoted_at.replace(tzinfo=UnsupportedClock()),
    )
    assert (
        assess_readiness(case.request, bad.evidence, case.policy, evaluated_at=fixtures.NOW).outcome
        is O.ERROR
    )


@pytest.mark.parametrize("zone", [ZoneInfo("America/New_York"), timezone(timedelta(hours=5.5))])
def test_complete_graph_preserves_equivalent_aware_timezones(case, zone):
    report = fixtures.integrated(case)
    equivalent = report
    for path, value in graph_fields(report):
        if type(value) is datetime and path != ("assessment", "evidence", "quotation", "quoted_at"):
            equivalent = substitute(equivalent, path, value.astimezone(zone))
    assert fixtures.digest(equivalent) == fixtures.digest(report)
    assert current(case, equivalent, evaluated_at=fixtures.NOW.astimezone(zone))
    assert (
        assess_readiness(
            case.request, equivalent.evidence, case.policy, evaluated_at=fixtures.NOW
        ).outcome
        is O.READY_FOR_FUTURE_AUTHORIZATION
    )


@pytest.mark.parametrize("zone", [ZoneInfo("America/New_York"), timezone(timedelta(hours=5.5))])
def test_same_instant_quote_representation_cannot_bypass_existing_utc_risk_contract(case, zone):
    report = fixtures.integrated(case)
    bad = substitute(
        report,
        ("assessment", "evidence", "quotation", "quoted_at"),
        report.evidence.quotation.quoted_at.astimezone(zone),
    )
    assert fixtures.digest(bad) == fixtures.digest(report)
    assert (
        assess_readiness(case.request, bad.evidence, case.policy, evaluated_at=fixtures.NOW).outcome
        is O.BLOCKED
    )
    assert current(case, bad) is False
