"""Synthetic adversarial provenance admission; no fixture can authenticate Broker data."""

import hashlib
import json
from copy import deepcopy
from dataclasses import replace
from datetime import timedelta, timezone
from decimal import Decimal
from pathlib import Path
from unittest.mock import Mock

import pytest
import test_recovery_get as fixtures
from test_recovery_get_process import FORK, run_probe

from alphaforge.paper.core import OfflinePaperCore
from alphaforge.paper.get_provenance import assess_get_provenance
from alphaforge.paper.get_provenance_models import (
    DeclaredGETRegistration,
    DeclaredIssuerState,
    DeclaredSource,
    GETProvenanceAssessment,
    ProvenanceCode,
)
from alphaforge.paper.get_provenance_models import (
    ProvenanceOutcome as O,
)
from alphaforge.paper.order_http import PaperOrderHTTPClient, PaperOrderHTTPTransport
from alphaforge.paper.order_http_models import HTTPCode, HTTPFault, HTTPReply, Operation
from alphaforge.paper.owner_session import OfflineOwnerSession
from alphaforge.paper.recovery_get import ControlledRecoveryGET


@pytest.fixture(autouse=True)
def offline(monkeypatch):
    fixtures.offline.__wrapped__(monkeypatch)

    def forbidden(*args, **kwargs):
        pytest.fail("wire / credentials / SQLite / authorization forbidden")

    monkeypatch.setattr(PaperOrderHTTPTransport, "exchange", forbidden)
    monkeypatch.setattr(PaperOrderHTTPClient, "submit", forbidden)
    for method in ("open", "rearm", "confirm", "run_once"):
        monkeypatch.setattr(OfflineOwnerSession, method, forbidden)
    monkeypatch.setattr(OfflinePaperCore, "submit", forbidden)
    original = Path.open

    def guarded_open(path, *args, **kwargs):
        if path.name.startswith(".env"):
            forbidden()
        return original(path, *args, **kwargs)

    monkeypatch.setattr(Path, "open", guarded_open)


def registration(context=None):
    return DeclaredGETRegistration(
        1,
        "untrusted-issuer-label",
        "declared-registration-1",
        DeclaredSource.SYNTHETIC,
        DeclaredIssuerState.ACTIVE,
        context or fixtures.context(),
    )


def setup(**body):
    context = fixtures.context()
    context, clock, collector = fixtures.setup(context, fixtures.response(context, **body))
    return registration(context), clock, collector, collector.collect()


def assess(declared, clock, collector, report, /, **changes):
    arguments = dict(
        declared=declared, current=declared, collector=collector, evaluated_at=clock.at
    )
    arguments.update(changes)
    result = assess_get_provenance(report, **arguments)
    assert result.authenticated is result.trading_authorized is False
    assert result.retry_authorized is result.durably_confirmed is False
    return result


def corrupt(value, **changes):
    value = deepcopy(value)
    vars(value).update(changes)
    return value


def test_default_is_incomplete_and_never_constructs_or_collects(monkeypatch):
    forbidden = Mock(side_effect=AssertionError("no implicit collection"))
    monkeypatch.setattr(ControlledRecoveryGET, "__init__", forbidden)
    monkeypatch.setattr(ControlledRecoveryGET, "collect", forbidden)
    result = assess_get_provenance()
    assert result.outcome is O.INCOMPLETE
    assert result.authenticated is False
    forbidden.assert_not_called()


def test_valid_original_receipt_stops_at_unavailable_authority():
    declared, clock, collector, report = setup()
    result = assess(declared, clock, collector, report)
    assert result.outcome is O.AUTHORITY_UNAVAILABLE
    assert result.code is ProvenanceCode.UNAVAILABLE
    assert result.response_sha256 == hashlib.sha256(report.response.body).hexdigest()
    assert report.authenticated is False
    with pytest.raises(TypeError):
        bool(result)
    assert assess(declared, clock, collector, report) == result


def test_assessment_does_not_mutate_original_evidence_or_issue_new_requests(monkeypatch):
    declared, clock, collector, report = setup()
    original = deepcopy((declared, report))
    forbidden = Mock(side_effect=AssertionError("must not collect again"))
    monkeypatch.setattr(ControlledRecoveryGET, "collect", forbidden)
    assert assess(declared, clock, collector, report).outcome is O.AUTHORITY_UNAVAILABLE
    assert (declared, report) == original
    forbidden.assert_not_called()


@pytest.mark.parametrize("label", ["Alpaca", "authenticated-broker", "trusted-issuer", "a" * 64])
def test_caller_fabricated_issuer_labels_and_hashes_never_authenticate(label):
    declared, clock, collector, report = setup()
    declared = replace(declared, issuer_label=label, registration_id=label)
    result = assess(declared, clock, collector, report)
    assert result.outcome is O.AUTHORITY_UNAVAILABLE
    assert result.declared_sha256 is not None


@pytest.mark.parametrize(
    "key", ["authority", "signature", "credentials", "transport", "authenticated"]
)
def test_no_caller_authority_or_runtime_activation_seam(key):
    with pytest.raises(TypeError):
        assess_get_provenance(**{key: "caller-controlled"})


def test_declarations_without_receipt_do_not_establish_issuance():
    declared, clock, collector, _ = setup()
    assert assess(declared, clock, collector, None).outcome is O.INCOMPLETE


@pytest.mark.parametrize("imported", [False, True])
def test_no_original_collector_and_imported_data_remain_unverified(imported):
    declared, clock, collector, report = setup()
    if imported:
        declared = replace(declared, source=DeclaredSource.IMPORTED)
    else:
        collector = None
    assert assess(declared, clock, collector, report).outcome is O.UNVERIFIED


@pytest.mark.parametrize("substitute", [True, {}, "registered-collector", object()])
def test_unknown_or_fabricated_collector_is_not_an_issuer(substitute):
    declared, clock, _, report = setup()
    assert assess(declared, clock, substitute, report).outcome is O.INVALID


@pytest.mark.parametrize("missing", ["declared", "current", "evaluated_at"])
def test_missing_mandatory_current_inputs(missing):
    declared, clock, collector, report = setup()
    assert assess(declared, clock, collector, report, **{missing: None}).outcome is O.INCOMPLETE


@pytest.mark.parametrize(
    "field,value",
    [
        ("issuer_label", "different-issuer"),
        ("registration_id", "replacement-registration"),
        ("source", DeclaredSource.IMPORTED),
        ("credential_context_id", "different-credential-same-account"),
        ("credential_epoch", 2),
        ("session_id", "replacement-session"),
        ("owner_id", "new-owner"),
        ("owner_epoch", 4),
        ("journal_sequence", 13),
        ("journal_sha256", "a" * 64),
        ("checkpoint_revision", 13),
        ("checkpoint_sha256", "b" * 64),
        ("account_revision", 5),
    ],
)
def test_stale_registration_credential_session_owner_or_journal_is_rejected(field, value):
    declared, clock, collector, report = setup()
    if field in ("issuer_label", "registration_id", "source"):
        current = replace(declared, **{field: value})
    else:
        current = replace(declared, lookup=replace(declared.lookup, **{field: value}))
    result = assess(declared, clock, collector, report, current=current)
    assert result.outcome is O.INVALID and result.code is ProvenanceCode.BINDING


def test_cross_account_replacement_with_internally_consistent_new_context_rejects():
    declared, clock, collector, report = setup()
    account = "90000000-0000-0000-0000-000000000009"
    previous = declared.lookup
    other = replace(
        previous,
        expected_account_id=account,
        order=replace(previous.order, account_id=account),
        database=replace(previous.database, account_id=account),
    )
    current = replace(declared, lookup=other)
    assert assess(declared, clock, collector, report, current=current).outcome is O.INVALID
    # Coordinating both declarations cannot make the old receipt match the new account.
    assert assess(current, clock, collector, report).outcome is O.INVALID


def test_replaced_order_and_database_context_remain_bound():
    declared, clock, collector, report = setup()
    other = replace(
        declared,
        lookup=replace(
            declared.lookup,
            order=replace(declared.lookup.order, client_order_id="another-client-order"),
            database=replace(declared.lookup.database, database_id="b" * 32),
        ),
    )
    assert assess(other, clock, collector, report).outcome is O.INVALID


@pytest.mark.parametrize(
    "state,expected",
    [(DeclaredIssuerState.REVOKED, O.REVOKED), (DeclaredIssuerState.UNKNOWN, O.INCOMPLETE)],
)
def test_declared_revocation_or_unknown_state_vetoes_but_active_never_authenticates(
    state, expected
):
    declared, clock, collector, report = setup()
    current = replace(declared, state=state)
    assert assess(declared, clock, collector, report, current=current).outcome is expected
    # Replaying an old all-ACTIVE declaration can only recover unavailable authority.
    assert assess(declared, clock, collector, report).outcome is O.AUTHORITY_UNAVAILABLE


def test_original_collector_local_revocation_is_not_overridden_by_active_declarations():
    declared, clock, collector, report = setup()
    collector.revoke()
    result = assess(declared, clock, collector, report)
    assert result.outcome is O.INVALID and result.code is ProvenanceCode.NOT_CURRENT


@pytest.mark.parametrize(
    "delta,expected", [(-1, O.AUTHORITY_UNAVAILABLE), (0, O.EXPIRED), (1, O.EXPIRED)]
)
def test_exact_report_expiration(delta, expected):
    declared, clock, collector, report = setup()
    clock.advance(timedelta(seconds=20, microseconds=delta))
    assert assess(declared, clock, collector, report).outcome is expected


@pytest.mark.parametrize("field", ["expires_at", "credential_expires_at"])
def test_registration_and_credential_expiration(field):
    original = fixtures.context()
    context = replace(original, **{field: fixtures.Clock().at + timedelta(seconds=1)})
    _, clock, collector = fixtures.setup(context)
    declared, report = registration(context), collector.collect()
    clock.advance(timedelta(seconds=1))
    assert assess(declared, clock, collector, report).outcome is O.EXPIRED


@pytest.mark.parametrize("clock_field", ["utc", "monotonic"])
def test_rollback_rejects_original_currentness(clock_field):
    declared, clock, collector, report = setup()
    if clock_field == "utc":
        clock.at -= timedelta(microseconds=1)
    else:
        clock.ns -= 1
    assert assess(declared, clock, collector, report).outcome is O.INVALID


def test_fixed_offset_equivalent_time_is_supported():
    declared, clock, collector, report = setup()
    equivalent = clock.at.astimezone(timezone(timedelta(hours=-8)))
    assert (
        assess(declared, clock, collector, report, evaluated_at=equivalent).outcome
        is O.AUTHORITY_UNAVAILABLE
    )


@pytest.mark.parametrize(
    "time_value", ["2026-11-12T16:00:00+00:00", ("datetime", "2026"), {}, 0, True]
)
def test_timestamp_impostors_fail_closed(time_value):
    declared, clock, collector, report = setup()
    assert assess(declared, clock, collector, report, evaluated_at=time_value).outcome is O.INVALID


def test_naive_time_and_ambiguous_nested_timezone_reject():
    declared, clock, collector, report = setup()
    assert (
        assess(
            declared, clock, collector, report, evaluated_at=clock.at.replace(tzinfo=None)
        ).outcome
        is O.INVALID
    )
    malformed = corrupt(
        declared, lookup=corrupt(declared.lookup, registered_at=clock.at.replace(tzinfo=None))
    )
    assert assess(malformed, clock, collector, report).outcome is O.INVALID


@pytest.mark.parametrize(
    "field,value",
    [
        ("schema_version", True),
        ("schema_version", 2),
        ("source", "OFFLINE_SYNTHETIC"),
        ("source", "AUTHENTICATED"),
        ("state", "ACTIVE"),
        ("state", True),
        ("issuer_label", None),
        ("lookup", {}),
        ("trusted", True),
    ],
)
def test_malformed_registration_types_and_added_trust_fields(field, value):
    declared, clock, collector, report = setup()
    assert (
        assess(corrupt(declared, **{field: value}), clock, collector, report).outcome is O.INVALID
    )


@pytest.mark.parametrize(
    "field,value",
    [
        ("credential_epoch", True),
        ("expected_account_id", None),
        ("paper_origin", "https://api.alpaca.markets"),
        ("paper_origin", "http://paper-api.alpaca.markets"),
        ("paper_origin", "https://paper-api.alpaca.markets@evil.invalid"),
        ("environment", "live"),
        ("journal_sha256", "fabricated"),
        ("order", {}),
        ("owner_epoch", "3"),
        ("registered_at", ("datetime", "2026")),
    ],
)
def test_nested_context_type_and_endpoint_substitution(field, value):
    declared, clock, collector, report = setup()
    malformed = corrupt(declared, lookup=corrupt(declared.lookup, **{field: value}))
    assert assess(malformed, clock, collector, report).outcome is O.INVALID


@pytest.mark.parametrize(
    "field,value",
    [
        ("outcome", "OBSERVED_UNVERIFIED"),
        ("context", None),
        ("request", None),
        ("response", {"status": 200, "body": b"{}"}),
        ("monotonic_started_ns", True),
        ("findings", []),
        ("raw_sha256", "a" * 64),
        ("authenticated", True),
    ],
)
def test_report_type_substitutions_and_forged_flags_reject(field, value):
    declared, clock, collector, report = setup()
    assert (
        assess(declared, clock, collector, corrupt(report, **{field: value})).outcome is O.INVALID
    )


@pytest.mark.parametrize("change", ["body", "broker", "amount", "request", "scope", "span"])
def test_coordinated_hash_and_nested_report_mutations_cannot_create_issuance(change):
    declared, clock, collector, report = setup()
    if change == "body":
        raw = report.response.body + b" "
        report = replace(
            report, response=HTTPReply(200, raw), raw_sha256=hashlib.sha256(raw).hexdigest()
        )
    elif change == "broker":
        report = corrupt(
            report, observation=corrupt(report.observation, order_id=fixtures.wire.ASSET)
        )
    elif change == "amount":
        report = corrupt(
            report, observation=corrupt(report.observation, filled_quantity=Decimal("2"))
        )
    elif change == "request":
        report = corrupt(report, request=corrupt(report.request, operation=Operation.SUBMIT))
    elif change == "scope":
        report = corrupt(report, request=corrupt(report.request, origin="https://evil.invalid"))
    else:
        report = corrupt(report, monotonic_completed_ns=report.monotonic_started_ns + 4_000_000_000)
    assert assess(declared, clock, collector, report).outcome is O.INVALID


def test_fabricated_source_account_and_recomputed_digest_cannot_rebind_receipt():
    declared, clock, collector, report = setup()
    payload = json.loads(report.response.body)
    payload["account_id"] = fixtures.wire.ASSET
    raw = json.dumps(payload).encode()
    altered = replace(
        report, response=HTTPReply(200, raw), raw_sha256=hashlib.sha256(raw).hexdigest()
    )
    assert assess(declared, clock, collector, altered).outcome is O.INVALID


def test_report_copies_are_only_same_collector_data_not_fresh_registration():
    declared, clock, collector, report = setup()
    copy = deepcopy(report)
    assert assess(declared, clock, collector, copy).outcome is O.AUTHORITY_UNAVAILABLE
    assert assess(declared, clock, None, copy).outcome is O.UNVERIFIED
    _, _, another = fixtures.setup(declared.lookup)
    another.collect()
    assert assess(declared, clock, another, copy).outcome is O.INVALID


@pytest.mark.parametrize(
    "reply,expected",
    [
        (HTTPReply(404, b""), O.AUTHORITY_UNAVAILABLE),
        (HTTPFault(HTTPCode.TIMEOUT, True), O.INCOMPLETE),
        (HTTPReply(200, b"{"), O.INVALID),
        (HTTPReply(503, b""), O.INCOMPLETE),
    ],
)
def test_404_timeout_malformed_and_uncertain_semantics(reply, expected):
    context = fixtures.context()
    _, clock, collector = fixtures.setup(context, replace(fixtures.response(context), reply=reply))
    report = collector.collect()
    result = assess(registration(context), clock, collector, report)
    assert result.outcome is expected
    assert report.retry_authorized is report.durably_confirmed is False


def test_interrupted_recheck_remains_incomplete(monkeypatch):
    declared, clock, collector, report = setup()

    def interrupted(*args):
        raise KeyboardInterrupt

    monkeypatch.setattr(ControlledRecoveryGET, "is_current", interrupted)
    assert assess(declared, clock, collector, report).outcome is O.INCOMPLETE


def test_unrelated_existing_reports_are_not_automatically_promoted():
    from alphaforge.paper.controlled_get import ControlledPaperGET

    declared, clock, collector, _ = setup()
    for candidate in (ControlledPaperGET().collect(), "READY", "MATCHED", "CONSISTENT_UNVERIFIED"):
        assert assess(declared, clock, collector, candidate).outcome is O.INVALID


def test_assessment_serialization_is_sanitized_and_never_a_permit():
    declared, clock, collector, report = setup()
    result = assess(declared, clock, collector, report)
    public = json.loads(result.to_json())
    assert public["authority_available"] is False
    assert public["currentness"] == "NOT_ASSESSED"
    for private in (
        declared.lookup.expected_account_id,
        declared.issuer_label,
        declared.lookup.credential_context_id,
        declared.lookup.database.path,
        report.raw_sha256,
        fixtures.wire.BROKER,
        "87.50",
    ):
        assert private not in result.to_json() + repr(result)
    forged = corrupt(result, outcome="AUTHENTICATED", authenticated=True)
    assert json.loads(forged.to_json())["outcome"] == "INVALID"


@pytest.mark.parametrize("forged", ["AUTHENTICATED", "READY", "MATCHED"])
def test_no_positive_authenticated_outcome_is_representable(forged):
    with pytest.raises(ValueError):
        GETProvenanceAssessment(1, forged, ProvenanceCode.UNAVAILABLE, None, None, None)


@FORK
@pytest.mark.parametrize("outcome", ["observed", "not_found"])
def test_real_process_replay_does_not_adopt_original_collector(outcome):
    value = run_probe(
        r"""
from alphaforge.paper.get_provenance import assess_get_provenance
from alphaforge.paper.get_provenance_models import (
    DeclaredGETRegistration, DeclaredSource, DeclaredIssuerState,
)
declared = DeclaredGETRegistration(1, "caller-label", "registration",
    DeclaredSource.SYNTHETIC, DeclaredIssuerState.ACTIVE, c)
collector = make()
report = collector.collect()
def assess_with(owner, observation):
    return assess_get_provenance(observation, declared=declared, current=declared,
                                collector=owner, evaluated_at=clock.at)
def child_use():
    inherited = assess_with(collector, report)
    fresh = make()
    own = fresh.collect()
    revived = assess_with(fresh, report)
    return {"inherited": inherited.outcome.value, "revived": revived.outcome.value,
            "own": assess_with(fresh, own).outcome.value, "authenticated": inherited.authenticated}
child = fork_value(child_use)
print(json.dumps({"child": child, "parent": assess_with(collector, report).outcome.value}))
""",
        outcome,
    )
    assert value["child"]["inherited"] == value["child"]["revived"] == "INVALID"
    assert value["child"]["own"] == value["parent"] == "AUTHORITY_UNAVAILABLE"
    assert not value["child"]["authenticated"]


@FORK
def test_process_change_during_assessment_rejects_diagnostic_publication():
    value = run_probe(r"""
from alphaforge.paper import get_provenance as module
from alphaforge.paper.get_provenance_models import (
    DeclaredGETRegistration, DeclaredSource, DeclaredIssuerState,
)
declared = DeclaredGETRegistration(1, "caller-label", "registration",
    DeclaredSource.SYNTHETIC, DeclaredIssuerState.ACTIVE, c)
collector = make()
report = collector.collect()
reader, writer = os.pipe()
role = {"child": False, "pid": None}
original = module._hash
def fork_hash(value):
    digest = original(value)
    pid = os.fork()
    if pid == 0:
        role["child"] = True
        os.close(reader)
    else:
        role["pid"] = pid
    return digest
module._hash = fork_hash
result = module.assess_get_provenance(report, declared=declared, current=declared,
                                     collector=collector, evaluated_at=clock.at)
if role["child"]:
    os.write(writer, json.dumps({"outcome": result.outcome.value,
                                "code": result.code.value}).encode())
    os.close(writer)
    os._exit(0)
os.close(writer)
try:
    status = reap(role["pid"])
    child = json.loads(os.read(reader, 4096))
    assert os.WIFEXITED(status) and os.WEXITSTATUS(status) == 0
finally:
    os.close(reader)
print(json.dumps({"child": child, "parent": result.outcome.value}))
""")
    assert value["child"] == {"outcome": "INVALID", "code": "process_changed_during_assessment"}
    assert value["parent"] == "AUTHORITY_UNAVAILABLE"
