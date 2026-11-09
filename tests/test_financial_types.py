"""Synthetic runtime type checks independent of the shared evidence hash codec."""

from dataclasses import fields, replace
from datetime import timedelta, timezone

import pytest
import test_financial_evidence as fixtures
from test_financial_content import current

from alphaforge.paper import financial_evidence as financial


@pytest.fixture(autouse=True)
def isolation(monkeypatch):
    fixtures.isolation.__wrapped__(monkeypatch)


@pytest.fixture
def case():
    return fixtures.case.__wrapped__()


@pytest.mark.parametrize("subject", ["funds", "fees"])
def test_astra_datetime_tuple_is_rejected_even_with_identical_hash(case, subject):
    report = fixtures.integrated(case)
    part = getattr(report, subject)
    bad = replace(
        report,
        **{subject: replace(part, expires_at=("datetime", part.expires_at.isoformat()))},
    )
    # This collision is present in the unchanged shared codec. Runtime type
    # validation must reject the candidate before any digest can establish trust.
    assert fixtures.digest(bad) == fixtures.digest(report)
    assert current(case, bad) is False


@pytest.mark.parametrize("subject", ["funds", "fees"])
@pytest.mark.parametrize("kind", ["list", "string", "dict", "naive", "missing"])
def test_expiration_requires_an_actual_aware_datetime(case, subject, kind):
    report = fixtures.integrated(case)
    part = getattr(report, subject)
    value = {
        "list": ["datetime", part.expires_at.isoformat()],
        "string": part.expires_at.isoformat(),
        "dict": {"datetime": part.expires_at.isoformat()},
        "naive": part.expires_at.replace(tzinfo=None),
        "missing": None,
    }[kind]
    bad = replace(report, **{subject: replace(part, expires_at=value)})
    assert current(case, bad) is False


@pytest.mark.parametrize("field", ["fees", "funds", "assessment", "readiness", "evidence"])
@pytest.mark.parametrize("value", [(), {}, "report"])
def test_nested_report_containers_cannot_be_impersonated(case, field, value):
    report = fixtures.integrated(case)
    if field in ("readiness", "evidence"):
        bad = replace(report, assessment=replace(report.assessment, **{field: value}))
    else:
        bad = replace(report, **{field: value})
    assert current(case, bad) is False


@pytest.mark.parametrize("subject", ["fees", "funds"])
@pytest.mark.parametrize("field", ["evidence", "findings", "subject", "digest"])
def test_financial_validation_contracts_are_checked(case, subject, field):
    report = fixtures.integrated(case)
    part = getattr(report, subject)
    changes = {
        "evidence": {"evidence": ("decimal", "2000")},
        "findings": {"findings": [*part.findings]},
        "subject": {"subject": "funds" if subject == "fees" else "fees"},
        "digest": {"subject_sha256": [part.subject_sha256]},
    }[field]
    assert current(case, replace(report, **{subject: replace(part, **changes)})) is False


def unchecked_copy(value, **changes):
    """Model an invalid reconstructed record without invoking its constructor.

    The currentness boundary must revalidate these objects; this does not claim
    protection against arbitrary code executing inside the Python process.
    """
    result = object.__new__(type(value))
    for field in fields(value):
        object.__setattr__(result, field.name, changes.get(field.name, getattr(value, field.name)))
    return result


@pytest.mark.parametrize("kind", ["evidence", "stamp", "status", "finding", "clock"])
def test_existing_nested_validators_run_again_on_reconstructed_objects(case, kind):
    report = fixtures.integrated(case)
    if kind == "evidence":
        invalid = unchecked_copy(report.funds.evidence, spendable_cash=("decimal", "2000"))
        bad = replace(report, funds=replace(report.funds, evidence=invalid))
    elif kind == "stamp":
        stamp = report.evidence.funds.stamp
        invalid_stamp = unchecked_copy(stamp, kind=(type(stamp.kind).__name__, stamp.kind.value))
        invalid_funds = unchecked_copy(report.evidence.funds, stamp=invalid_stamp)
        evidence = unchecked_copy(report.evidence, funds=invalid_funds)
        bad = replace(report, assessment=replace(report.assessment, evidence=evidence))
    elif kind == "status":
        invalid = unchecked_copy(
            report.readiness, evidence_kind=report.readiness.evidence_kind.value
        )
        bad = replace(report, assessment=replace(report.assessment, readiness=invalid))
    elif kind == "finding":
        finding = report.readiness.findings[0]
        invalid = unchecked_copy(finding, outcome=finding.outcome.value)
        bad = replace(report, fees=replace(report.fees, findings=(invalid,)))
    else:
        invalid = unchecked_copy(
            report.readiness, evaluated_at=report.readiness.evaluated_at.isoformat()
        )
        bad = replace(report, assessment=replace(report.assessment, readiness=invalid))
    assert current(case, bad) is False


def test_coordinated_hash_preserving_replacements_are_rejected_before_hashing(case, monkeypatch):
    report = fixtures.integrated(case)
    parts = {
        subject: replace(
            getattr(report, subject),
            expires_at=("datetime", getattr(report, subject).expires_at.isoformat()),
        )
        for subject in ("fees", "funds")
    }
    bad = replace(report, **parts)
    assert fixtures.digest(bad) == fixtures.digest(report)

    def forbidden_hash(*args, **kwargs):
        pytest.fail("malformed candidate reached digest recomputation")

    monkeypatch.setattr(financial, "_hash", forbidden_hash)
    assert current(case, bad) is False


@pytest.mark.parametrize("offset", [-8, 0, 5.5])
def test_equivalent_aware_timezones_remain_supported(case, offset):
    report = fixtures.integrated(case)
    zone = timezone(timedelta(hours=offset))
    valid = replace(
        report,
        fees=replace(report.fees, expires_at=report.fees.expires_at.astimezone(zone)),
        funds=replace(report.funds, expires_at=report.funds.expires_at.astimezone(zone)),
        assessment=replace(
            report.assessment,
            readiness=replace(
                report.readiness,
                evaluated_at=report.readiness.evaluated_at.astimezone(zone),
                expires_at=report.readiness.expires_at.astimezone(zone),
            ),
        ),
    )
    assert current(case, valid, evaluated_at=fixtures.NOW.astimezone(zone))


@pytest.mark.parametrize("delta,expected", [(-1, True), (0, False), (1, False)])
def test_valid_report_exact_expiration_boundary(case, delta, expected):
    report = fixtures.integrated(case)
    now = report.readiness.expires_at + timedelta(microseconds=delta)
    assert current(case, report, evaluated_at=now) is expected


def test_untouched_report_remains_deterministic_and_non_authorizing(case):
    report = fixtures.integrated(case)
    assert current(case, report)
    assert current(case, fixtures.integrated(case))
    assert report == fixtures.integrated(case)
    assert not report.trading_authorized
    assert not report.approval_authenticated
    assert not report.funds_source_authenticated
