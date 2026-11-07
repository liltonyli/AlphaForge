"""Synthetic captured packages; no network, credential files or execution permission."""

import hashlib
import json
from dataclasses import replace
from datetime import UTC, date, datetime
from decimal import Decimal, localcontext
from pathlib import Path
from types import SimpleNamespace

import pytest
import test_alpaca_verification as prices
import test_corporate_verification as corporate

from alphaforge.backtesting import publication
from alphaforge.backtesting.engine import BacktestEngine
from alphaforge.backtesting.models import BacktestError, DataSource, PriceBasis
from alphaforge.verification import admission, alpaca, corporate_actions
from alphaforge.verification.admission import (
    AdmissionStatus,
    EvidenceKind,
    InspectionRequest,
    Reason,
    inspect_evidence,
)

EVALUATION = datetime(2026, 11, 8, tzinfo=UTC)
PRICE_REQUEST = InspectionRequest(EvidenceKind.PRICES, "SPY", "2026-06-01", "2026-06-06")
ACTION_REQUEST = InspectionRequest(
    EvidenceKind.CORPORATE_ACTIONS, "MSFT", "2024-03-01", "2024-07-01"
)


def sha(data):
    return hashlib.sha256(data).hexdigest()


def read(path):
    return json.loads(path.read_bytes())


def write(path, value):
    path.write_bytes((json.dumps(value, indent=2) + "\n").encode())


def rehash(package):
    """Adversary can recompute local hashes. This is not independent authentication."""
    path = package / "COMPLETE.json"
    manifest = read(path)
    manifest["artifacts_sha256"] = {
        name: sha((package / name).read_bytes()) for name in manifest["expected_artifacts"]
    }
    write(path, manifest)


def edit_report(package, edit):
    path = package / "verification.json"
    report = read(path)
    edit(report)
    write(path, report)
    rehash(package)


def edit_raw(package, edit):
    path = package / "raw/page-001.json"
    value = read(path)
    edit(value)
    write(path, value)
    report_path = package / "verification.json"
    report = read(report_path)
    page = report["pages"][0]
    page["sha256" if "sha256" in page else "raw_response_sha256"] = sha(path.read_bytes())
    write(report_path, report)
    rehash(package)


@pytest.fixture
def packages(tmp_path, monkeypatch):
    class FixedTime(datetime):
        @classmethod
        def now(cls, tz=None):
            return datetime(2026, 11, 7, 23, tzinfo=UTC)

    for module in (publication, alpaca, corporate_actions):
        monkeypatch.setattr(module, "datetime", FixedTime)
    identity = {"commit": "a" * 40, "dirty": False, "prototype_source_sha256": "b" * 64}
    monkeypatch.setattr(alpaca, "_code_identity", lambda: identity)
    monkeypatch.setattr(corporate_actions, "_code_identity", lambda: identity)
    monkeypatch.setattr(publication.uuid, "uuid4", lambda: SimpleNamespace(hex="c" * 32))
    count = 0

    def make(kind="prices", symbol="MSFT", query=None, rows=None):
        nonlocal count
        count += 1
        output = tmp_path / f"fixture-{count}"
        if kind == "prices":
            api, _ = prices.client(prices.reply(rows))
            api._clock = lambda: FixedTime(2026, 11, 7, tzinfo=UTC)
            return alpaca.verify(prices.QUERY if query is None else query, api, output).parent
        query = corporate.DIVIDEND if symbol == "MSFT" else corporate.SPLIT
        api, _ = corporate.client(corporate.reply(query=query))
        api._clock = lambda: FixedTime(2026, 11, 7, tzinfo=UTC)
        return corporate_actions.verify(query, api, output).parent

    return make


def inspect(package, request=PRICE_REQUEST):
    return inspect_evidence(package, request, evaluated_at_utc=EVALUATION)


def assert_rejected(decision, reason=None):
    assert decision.status == AdmissionStatus.REJECTED
    assert not decision.execution_eligible
    assert decision.to_dict()["historical_availability"] == "UNVERIFIED"
    if reason is not None:
        assert reason in decision.reasons


def test_valid_price_inspection_is_read_only_and_deterministic(packages):
    package = packages()
    before = {p: p.read_bytes() for p in package.rglob("*") if p.is_file()}
    decision = inspect(package)
    assert decision.status == AdmissionStatus.RESEARCH_ONLY
    assert decision.reasons == (Reason.STRUCTURE_VALID,)
    assert decision.observed_sessions == tuple(date(2026, 6, day) for day in range(1, 6))
    assert decision.acquired_at_utc == (prices.NOW,)
    assert decision.verified_at_utc == datetime(2026, 11, 7, 23, tzinfo=UTC)
    assert decision.evaluated_at_utc == EVALUATION
    assert decision.dataset_id.startswith("sha256:")
    assert {ref.artifact: ref.sha256 for ref in decision.evidence} == {
        p.relative_to(package).as_posix(): sha(value) for p, value in before.items()
    }
    assert Reason.UNVERIFIED_FINALITY in decision.limitations
    assert Reason.VOLUME_DISCREPANCY in decision.limitations
    assert Reason.INCOMPLETE_ACTIONS in decision.limitations
    assert decision.to_dict() == inspect(package).to_dict()
    assert {p: p.read_bytes() for p in before} == before
    assert not decision.execution_eligible


@pytest.mark.parametrize("symbol", ["MSFT", "NVDA"])
def test_action_time_axes_are_distinct_and_never_known_at(packages, symbol):
    request = (
        ACTION_REQUEST
        if symbol == "MSFT"
        else InspectionRequest(EvidenceKind.CORPORATE_ACTIONS, "NVDA", "2024-06-01", "2024-07-01")
    )
    decision = inspect(packages("actions", symbol), request)
    assert decision.status == AdmissionStatus.RESEARCH_ONLY
    assert not decision.observed_sessions  # A process-date query cannot attest price sessions.
    (event,) = decision.events
    assert event.first_independently_available_at_utc is None
    assert event.economic_ex_date == (date(2024, 5, 15) if symbol == "MSFT" else date(2024, 6, 10))
    if symbol == "NVDA":
        assert event.issuer_distribution_date == date(2024, 6, 7)
        assert event.economic_ex_date != event.issuer_distribution_date
        assert Reason.NVDA_DATE_SEMANTICS in decision.limitations
    else:
        assert event.issuer_announcement_date == date(2024, 3, 12)
        assert event.provider_record_date == date(2024, 5, 16)
        assert event.provider_payable_date == date(2024, 6, 13)
        assert Reason.MISSING_DECLARATION in decision.limitations
        assert Reason.GROSS_NOT_NET in decision.limitations
    assert Reason.PROCESS_DATE_WINDOW in decision.limitations
    assert Reason.UNVERIFIED_AVAILABILITY in decision.limitations
    assert Reason.INCOMPLETE_ACTIONS in decision.limitations


def test_different_shared_and_sidecar_source_hashes_are_expected(packages):
    package = packages("actions")
    report = read(package / "verification.json")
    assert report["prototype_source_sha256"] != report["git"]["prototype_source_sha256"]
    assert inspect(package, ACTION_REQUEST).status == AdmissionStatus.RESEARCH_ONLY


@pytest.mark.parametrize(
    "start,end,timestamp,scheduled,bucket",
    [
        (
            "2024-11-29",
            "2024-11-30",
            "2024-11-29T05:00:00Z",
            "2024-11-29T18:00:00+00:00",
            "2024-11-30T05:00:00+00:00",
        ),
        (
            "2024-03-11",
            "2024-03-12",
            "2024-03-11T04:00:00Z",
            "2024-03-11T20:00:00+00:00",
            "2024-03-12T04:00:00+00:00",
        ),
    ],
)
def test_early_close_and_dst_keep_scheduled_close_separate_from_bucket(
    packages, start, end, timestamp, scheduled, bucket
):
    query = alpaca.Query(start, end)
    package = packages(query=query, rows=[{**prices.bars()[0], "t": timestamp}])
    report = read(package / "verification.json")
    assert report["bar_completion"]["scheduled_close_utc"] == scheduled
    assert report["bar_completion"]["daily_bucket_end_utc"] == bucket
    request = InspectionRequest(EvidenceKind.PRICES, "SPY", start, end)
    assert inspect(package, request).status == AdmissionStatus.RESEARCH_ONLY
    edit_report(package, lambda r: r["bar_completion"].update(checked_at_utc=scheduled))
    assert_rejected(inspect(package, request), Reason.INCOMPLETE_DAILY_BAR)


def test_issuer_dates_are_not_copied_to_other_quarterly_events(packages):
    package = packages("actions")
    # A second internally valid event, deliberately outside the economic request
    # but within the vendor's process-date window. No issuer reference covers it.
    raw = read(package / "raw/page-001.json")
    second = dict(raw["corporate_actions"]["cash_dividends"][0])
    second.update(
        id="99999999-9999-4999-8999-999999999999",
        process_date="2024-06-14",
        ex_date="2024-08-14",
        record_date="2024-08-15",
        payable_date="2024-09-12",
    )
    api, _ = corporate.client(
        corporate.reply(
            [raw["corporate_actions"]["cash_dividends"][0], second], query=corporate.DIVIDEND
        )
    )
    api._clock = lambda: alpaca.datetime(2026, 11, 7, tzinfo=UTC)
    output = package.parent / "extra-quarter"
    new_package = corporate_actions.verify(corporate.DIVIDEND, api, output).parent
    decision = inspect(new_package, ACTION_REQUEST)
    assert decision.status == AdmissionStatus.RESEARCH_ONLY
    other = next(v for v in decision.events if v.event_id == second["id"])
    assert other.issuer_announcement_date is None
    assert other.issuer_record_date is None
    assert other.first_independently_available_at_utc is None


@pytest.mark.parametrize("damage", ["json", "unicode", "parquet", "truncated", "normalized"])
def test_malformed_or_divergent_artifacts_fail_closed(packages, damage):
    package = packages()
    if damage in {"json", "unicode"}:
        (package / "raw/page-001.json").write_bytes(b"{" if damage == "json" else b"\xff")
        edit_report(
            package,
            lambda r: r["pages"][0].update(
                raw_response_sha256=sha((package / "raw/page-001.json").read_bytes())
            ),
        )
    elif damage == "truncated":
        edit_raw(package, lambda r: r.update(next_page_token="another-page-is-missing"))
    else:
        path = package / "normalized.parquet"
        if damage == "parquet":
            path.write_bytes(b"malformed synthetic binary")
        else:
            import pandas as pd

            frame = pd.read_parquet(path)
            frame.loc[0, "volume"] += 1
            frame.to_parquet(path, index=False)
        edit_report(package, lambda r: r.update(normalized_dataset_sha256=sha(path.read_bytes())))
    assert_rejected(inspect(package))


def test_unknown_symbol_range_and_claimed_finality_cannot_expand_scope(packages):
    package = packages()
    assert_rejected(inspect(package, replace(PRICE_REQUEST, symbol="QQQ")))
    assert_rejected(inspect(package, replace(PRICE_REQUEST, end_exclusive="2026-06-05")))
    before = inspect(package).dataset_id
    edit_report(
        package, lambda r: r.update(vendor_finalization="verified", final_completeness=True)
    )
    assert_rejected(inspect(package))
    assert inspect(package).dataset_id != before


@pytest.mark.parametrize("marker", ["PENDING.json", "FAILED.json", "missing"])
def test_unfinished_or_failed_publications_are_rejected(packages, marker):
    package = packages()
    if marker == "missing":
        (package / "COMPLETE.json").unlink()
    else:
        (package / "COMPLETE.json").rename(package / marker)
    assert_rejected(inspect(package))


def test_missing_package_is_rejected(tmp_path):
    assert_rejected(inspect(tmp_path / ("run-" + "a" * 32)), Reason.MISSING_EVIDENCE)


@pytest.mark.parametrize("damage", ["hash", "missing", "extra", "duplicate", "run_id", "status"])
def test_corrupted_and_forged_manifests(packages, damage):
    package = packages()
    manifest = read(package / "COMPLETE.json")
    if damage == "hash":
        (package / "raw/page-001.json").write_bytes(b"{}")
    elif damage == "missing":
        (package / "normalized.parquet").unlink()
    elif damage == "extra":
        (package / "unexpected.txt").write_text("untrusted")
    else:
        if damage == "duplicate":
            manifest["expected_artifacts"].append("verification.json")
        else:
            manifest[damage] = "forged"
        write(package / "COMPLETE.json", manifest)
    assert_rejected(inspect(package))


@pytest.mark.parametrize(
    "filename",
    ["../outside", "/tmp/outside", "raw/../outside", "raw\\outside", "./verification.json"],
)
def test_manifest_path_traversal_is_rejected_before_open(packages, filename):
    package = packages()
    manifest = read(package / "COMPLETE.json")
    manifest["expected_artifacts"].append(filename)
    manifest["artifacts_sha256"][filename] = "0" * 64
    write(package / "COMPLETE.json", manifest)
    assert_rejected(inspect(package), Reason.UNSAFE_PATH)


@pytest.mark.parametrize("where", ["package", "ancestor", "raw", "artifact", "manifest"])
def test_symlinks_are_never_followed(packages, tmp_path, where):
    package = packages()
    if where in {"package", "ancestor"}:
        link = tmp_path / "linked"
        link.symlink_to(package if where == "package" else package.parent, target_is_directory=True)
        package = link if where == "package" else link / package.name
    elif where == "raw":
        raw = package / "raw"
        raw.rename(package.parent / "other-raw")
        raw.symlink_to(package.parent / "other-raw", target_is_directory=True)
    else:
        target = package / ("verification.json" if where == "artifact" else "COMPLETE.json")
        saved = package.parent / "outside.json"
        target.rename(saved)
        target.symlink_to(saved)
    assert_rejected(inspect(package), Reason.UNSAFE_PATH)


@pytest.mark.parametrize("target", ["COMPLETE.json", "verification.json"])
@pytest.mark.parametrize("version", [2, "1", True])
def test_unsupported_schema_versions(packages, target, version):
    package = packages()
    data = read(package / target)
    data["schema_version"] = version
    write(package / target, data)
    if target != "COMPLETE.json":
        rehash(package)
    assert_rejected(inspect(package), Reason.UNSUPPORTED_SCHEMA)


def test_duplicate_json_names_are_rejected(packages):
    package = packages()
    path = package / "COMPLETE.json"
    path.write_bytes(b'{"status":"complete",' + path.read_bytes()[1:])
    assert_rejected(inspect(package), Reason.INVALID_EVIDENCE)


@pytest.mark.parametrize(
    "edit",
    [
        lambda r: r.update(feed="iex"),
        lambda r: r.update(adjustment="all"),
        lambda r: r.update(symbol="QQQ"),
        lambda r: r.update(execution_admission=True),
        lambda r: r["local_interval"].update(end_exclusive="2026-06-05"),
        lambda r: r.update(provider="Yahoo"),
        lambda r: r.update(Authorization="synthetic-header"),
    ],
)
def test_forged_report_with_rehashed_manifest_is_rejected(packages, edit):
    package = packages()
    edit_report(package, edit)
    assert_rejected(inspect(package))


@pytest.mark.parametrize(
    "transform", [lambda rows: rows[:-1], lambda rows: rows + rows[-1:], lambda rows: rows[::-1]]
)
def test_missing_duplicate_unsorted_sessions_after_rehash(packages, transform):
    package = packages()
    edit_raw(package, lambda value: value.update(bars=transform(value["bars"])))
    assert_rejected(inspect(package), Reason.INCOMPLETE_SESSIONS)


@pytest.mark.parametrize(
    "field,value", [("o", 0), ("v", -1), ("v", 1.5), ("t", "2026-06-01T00:00:00Z")]
)
def test_invalid_price_volume_and_timezone_after_rehash(packages, field, value):
    package = packages()
    edit_raw(package, lambda data: data["bars"][0].update({field: value}))
    assert_rejected(inspect(package))


@pytest.mark.parametrize(
    "edit",
    [
        lambda r: r["bar_completion"].update(checked_at_utc="2026-06-05T19:59:59+00:00"),
        lambda r: r["bar_completion"].update(checked_at_utc="2026-06-05T21:00:00+00:00"),
        lambda r: r["bar_completion"].update(
            vendor_finalization="verified", final_completeness=True
        ),
        lambda r: r["validation"].update(missing_sessions=1),
        lambda r: r["pages"][0]["request_parameters"].update(feed="iex"),
        lambda r: r["pages"][0].update(acquired_at_utc="2099-01-01T00:00:00+00:00"),
    ],
)
def test_finality_and_provenance_claims_are_not_trusted(packages, edit):
    package = packages()
    edit_report(package, edit)
    assert_rejected(inspect(package))


def test_pinned_manifest_detects_valid_looking_provenance_rewrite(packages):
    package = packages()
    request = replace(
        PRICE_REQUEST, expected_manifest_sha256=sha((package / "COMPLETE.json").read_bytes())
    )
    assert inspect(package, request).status == AdmissionStatus.RESEARCH_ONLY
    edit_report(package, lambda r: r["git"].update(commit="d" * 40))
    assert_rejected(inspect(package, request), Reason.PIN_MISMATCH)
    # Fully consistent local replacement is not authenticatable without an external pin.
    decision = inspect(package)
    assert decision.status == AdmissionStatus.RESEARCH_ONLY
    assert Reason.UNVERIFIED_AUTHENTICITY in decision.limitations
    assert not decision.execution_eligible


@pytest.mark.parametrize(
    "damage", ["ratio", "duplicate", "currency", "record_date", "unknown_time"]
)
def test_raw_action_forgery_is_detected_despite_rehashed_manifest(packages, damage):
    package = packages("actions", "NVDA" if damage == "ratio" else "MSFT")
    request = (
        InspectionRequest(EvidenceKind.CORPORATE_ACTIONS, "NVDA", "2024-06-01", "2024-07-01")
        if damage == "ratio"
        else ACTION_REQUEST
    )

    def edit(data):
        rows = next(iter(data["corporate_actions"].values()))
        if damage == "ratio":
            rows[0].update(old_rate=10, new_rate=1)
        elif damage == "duplicate":
            rows.append(rows[0].copy())
        elif damage == "currency":
            del rows[0]["currency"]
        elif damage == "record_date":
            rows[0]["record_date"] = "2024-05-14"
        else:
            rows[0]["known_at"] = "2099-01-01T00:00:00Z"

    edit_raw(package, edit)
    decision = inspect(package, request)
    assert_rejected(decision)
    if damage == "currency":
        assert Reason.MISSING_CURRENCY in decision.reasons
    if damage == "duplicate":
        assert Reason.DUPLICATE_EVENT in decision.reasons


@pytest.mark.parametrize(
    "edit",
    [
        lambda r: r.update(action_schedule_complete=True),
        lambda r: r.update(historical_availability="VERIFIED"),
        lambda r: r.update(first_available_at_utc="2099-01-01T00:00:00+00:00"),
        lambda r: r["comparison"].update(event_id="forged"),
        lambda r: r["issuer_facts"].update(rate="0.76"),
    ],
)
def test_action_completeness_availability_and_issuer_claims_fail_closed(packages, edit):
    package = packages("actions")
    edit_report(package, edit)
    assert_rejected(inspect(package, ACTION_REQUEST))


def test_normalized_action_rate_cannot_disagree_with_raw(packages):
    package = packages("actions")
    path = package / "normalized.json"
    data = read(path)
    data[0]["fields"]["rate"] = "0.76"
    write(path, data)
    edit_report(package, lambda r: r.update(normalized_sha256=sha(path.read_bytes())))
    assert_rejected(inspect(package, ACTION_REQUEST), Reason.NORMALIZED_DIVERGENCE)


def test_canonical_normalized_rate_type_change_is_rejected(packages):
    package = packages("actions")
    path = package / "normalized.json"
    data = read(path)
    assert data[0]["fields"]["rate"] == "0.75"
    assert inspect(package, ACTION_REQUEST).status == AdmissionStatus.RESEARCH_ONLY
    raw = (package / "raw/page-001.json").read_bytes()
    data[0]["fields"]["rate"] = 0.75
    write(path, data)
    # Recompute every dependent hash: type validation must detect this independently.
    edit_report(package, lambda r: r.update(normalized_sha256=sha(path.read_bytes())))
    before = {p: p.read_bytes() for p in package.rglob("*") if p.is_file()}
    decision = inspect(package, ACTION_REQUEST)
    assert_rejected(decision, Reason.NORMALIZED_DIVERGENCE)
    assert (package / "raw/page-001.json").read_bytes() == raw
    assert {p: p.read_bytes() for p in before} == before


@pytest.mark.parametrize(
    "left,right",
    [
        (True, 1),
        (False, 0),
        (1, "1"),
        (Decimal("0.75"), "0.75"),
        (None, "null"),
        ([1], {"0": 1}),
        ([], {}),
        ({"rate": Decimal("0.75")}, {"rate": "0.75"}),
        ({"payments": [None, True]}, {"payments": ["null", 1]}),
        (Decimal("0.7500000000000000000000000001"), Decimal("0.75")),
        (2**63, 2**63 + 1),
        (10**63, 10**63 + 1),
        (Decimal("1e-1000"), 0),
    ],
)
def test_canonical_distinct_json_values_remain_distinct(left, right):
    with pytest.raises(admission._Rejected) as error:
        admission._same(left, right, Reason.NORMALIZED_DIVERGENCE)
    assert error.value.reason == Reason.NORMALIZED_DIVERGENCE


@pytest.mark.parametrize(
    "left,right",
    [
        (1, Decimal("1.000")),
        (Decimal("1e0"), Decimal("1.00")),
        (Decimal("0.7500"), Decimal("75e-2")),
        (Decimal("-0.000"), 0),
        (2**63 + 1, Decimal("9223372036854775809.0")),
        (Decimal("1e1000"), Decimal("10e999")),
        (Decimal("1e-1000"), Decimal("0.1e-999")),
        ({"b": [True, None], "a": 1}, {"a": Decimal("1.0"), "b": [True, None]}),
    ],
)
def test_canonical_exact_numeric_equivalence_is_context_independent(left, right):
    # Decimal.normalize() at this precision would lose significant financial digits.
    with localcontext() as context:
        context.prec = 3
        context.Emax = 9
        context.Emin = -9
        admission._same(left, right, Reason.NORMALIZED_DIVERGENCE)


@pytest.mark.parametrize(
    "value",
    [
        Decimal("NaN"),
        Decimal("sNaN"),
        Decimal("Infinity"),
        Decimal("-Infinity"),
        Decimal("1e1001"),
        Decimal("1e-1001"),
        Decimal("0e-1001"),
        Decimal("1e999999999999999999"),
        Decimal("1e-999999999999999999"),
        Decimal("1." + "1" * 64),
        10**64,
        float("nan"),
        float("inf"),
        0.75,  # Binary floats are unsupported; JSON numbers are parsed as int/Decimal.
        {1: "non-string key"},
        ("not", "a JSON array"),
        object(),
        {"event": {"rate": Decimal("NaN")}},
    ],
)
def test_canonical_unsupported_values_fail_closed(value):
    with pytest.raises((ValueError, TypeError)):
        admission._canonical(value)


def test_canonical_nested_financial_record_has_unambiguous_type_tags():
    numeric = admission._json(
        b'{"symbol":"MSFT","payments":[{"rate":0.75,"shares":9223372036854775809}],'
        b'"confirmed":true,"payment":null}'
    )
    textual = {
        "symbol": "MSFT",
        "payments": [{"rate": "0.75", "shares": "9223372036854775809"}],
        "confirmed": True,
        "payment": None,
    }
    assert numeric["payments"][0]["rate"] == Decimal("0.75")
    assert numeric["payments"][0]["shares"] == 9223372036854775809
    with pytest.raises(admission._Rejected):
        admission._same(numeric, textual, Reason.NORMALIZED_DIVERGENCE)
    # Canonical output must remain deterministic across JSON object insertion order.
    assert admission._canonical(numeric) == admission._canonical(dict(reversed(numeric.items())))


def test_canonical_fix_preserves_existing_dataset_identity(packages):
    decision = inspect(packages())
    assert decision.status == AdmissionStatus.RESEARCH_ONLY
    # Independent legacy identity formula, using only fixed JSON-native fields.
    payload = {
        "kind": "prices",
        "symbol": "SPY",
        "start": "2026-06-01",
        "end_exclusive": "2026-06-06",
        "evidence": [{"artifact": ref.artifact, "sha256": ref.sha256} for ref in decision.evidence],
    }
    assert decision.dataset_id == "sha256:" + sha(json.dumps(payload, sort_keys=True).encode())


@pytest.mark.parametrize("status", [AdmissionStatus.REJECTED, AdmissionStatus.RESEARCH_ONLY])
@pytest.mark.parametrize("provider", ["synthetic", "Alpaca", "EXECUTION_VERIFIED"])
def test_decisions_and_forged_labels_cannot_unlock_engine(packages, monkeypatch, status, provider):
    import test_corporate_actions as ledger

    from alphaforge.backtesting import engine

    decision = inspect(packages())
    decision = replace(decision, status=status)

    def forbidden(*args, **kwargs):
        pytest.fail("historical rejection must precede ledger and signal callbacks")

    monkeypatch.setattr(engine, "Portfolio", forbidden)
    with pytest.raises(BacktestError):
        BacktestEngine().run(
            {},
            DataSource(provider, decision.dataset_id, PriceBasis.RAW, True),
            "2026-06-01",
            "2026-06-06",
            forbidden,
        )
    # Even a hand-built, internally consistent Phase 2C contract cannot authorize execution.
    frames = {"SPY": ledger.frame()}
    with pytest.raises(BacktestError, match="historical execution disabled"):
        BacktestEngine().run(
            frames,
            ledger.SOURCE,
            ledger.START,
            ledger.END,
            forbidden,
            corporate_data=ledger.contract(frames),
        )
    with pytest.raises(ValueError, match="cannot issue"):
        replace(decision, status=AdmissionStatus.EXECUTION_VERIFIED)


def test_no_credential_read_network_or_publication_is_needed(packages, monkeypatch):
    package = packages()

    def forbidden(*args, **kwargs):
        pytest.fail("inspection must stay read-only and offline")

    monkeypatch.setattr(alpaca, "load_credentials", forbidden)
    monkeypatch.setattr(alpaca, "_http_get", forbidden)
    monkeypatch.setattr(publication, "publish_report", forbidden)
    monkeypatch.setattr(Path, "write_bytes", forbidden)
    decision = inspect(package)
    assert decision.status == AdmissionStatus.RESEARCH_ONLY
    serialized = json.dumps(decision.to_dict())
    assert str(package) not in serialized
    assert "Authorization" not in serialized
    assert prices.CREDS.key not in serialized and prices.CREDS.secret not in serialized


def test_explicit_v1_schema_and_ambiguous_final_markers(packages):
    package = packages()
    edit_report(package, lambda r: r.update(schema_version=1))
    manifest = read(package / "COMPLETE.json")
    manifest["schema_version"] = 1
    write(package / "COMPLETE.json", manifest)
    assert inspect(package).status == AdmissionStatus.RESEARCH_ONLY
    (package / "PENDING.json").write_bytes((package / "COMPLETE.json").read_bytes())
    assert_rejected(inspect(package), Reason.INCOMPLETE_PUBLICATION)


def test_incomplete_directory_cannot_be_promoted_by_a_complete_filename(packages):
    package = packages()
    moved = package.parent / ".incomplete-audit"
    package.rename(moved)
    assert_rejected(inspect(moved), Reason.INCOMPLETE_PUBLICATION)


def test_io_diagnostics_do_not_echo_sensitive_exception_text(packages, monkeypatch):
    package = packages()

    def denied(*args):
        raise PermissionError("dummy-do-not-echo-credential")

    monkeypatch.setattr(admission, "_read", denied)
    decision = inspect(package)
    assert_rejected(decision, Reason.INVALID_EVIDENCE)
    assert "dummy-do-not-echo-credential" not in json.dumps(decision.to_dict())


def test_forward_split_with_wrong_positive_factor_conflicts_with_issuer(packages):
    package = packages("actions", "NVDA")
    edit_raw(
        package, lambda data: data["corporate_actions"]["forward_splits"][0].update(new_rate=2)
    )
    request = InspectionRequest(EvidenceKind.CORPORATE_ACTIONS, "NVDA", "2024-06-01", "2024-07-01")
    assert_rejected(inspect(package, request), Reason.ISSUER_CONFLICT)


def test_other_event_id_cannot_hide_duplicate_economic_dividend(packages):
    package = packages("actions")

    def duplicate(data):
        rows = data["corporate_actions"]["cash_dividends"]
        rows.append({**rows[0], "id": "99999999-9999-4999-8999-999999999999"})

    edit_raw(package, duplicate)
    assert_rejected(inspect(package, ACTION_REQUEST), Reason.DUPLICATE_EVENT)


def test_legacy_missing_finality_is_rejected_without_metadata_repair(packages):
    package = packages()
    edit_report(package, lambda r: r.pop("bar_completion"))
    original = {p: p.read_bytes() for p in package.rglob("*") if p.is_file()}
    assert_rejected(inspect(package), Reason.MISSING_FINALITY)
    assert {p: p.read_bytes() for p in original} == original
