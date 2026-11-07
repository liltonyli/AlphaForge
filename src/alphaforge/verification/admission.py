"""Read-only evidence inspection. No decision authorizes historical execution."""

import hashlib
import io
import json
import os
import re
import stat
from dataclasses import asdict, dataclass
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal, DecimalException
from enum import StrEnum
from pathlib import Path, PurePosixPath

import exchange_calendars as xcals
import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq

from alphaforge.backtesting.models import UNIVERSE
from alphaforge.data.validation import expected_sessions
from alphaforge.verification import alpaca
from alphaforge.verification import corporate_actions as actions


class AdmissionStatus(StrEnum):
    REJECTED = "REJECTED"
    RESEARCH_ONLY = "RESEARCH_ONLY"
    EXECUTION_VERIFIED = "EXECUTION_VERIFIED"  # Reserved; never issuable here.


class EvidenceKind(StrEnum):
    PRICES = "prices"
    CORPORATE_ACTIONS = "corporate_actions"


class Reason(StrEnum):
    STRUCTURE_VALID = "structure_valid"
    MISSING_EVIDENCE = "missing_evidence"
    UNSAFE_PATH = "unsafe_path"
    INCOMPLETE_PUBLICATION = "incomplete_publication"
    FAILED_PUBLICATION = "failed_publication"
    INVALID_MANIFEST = "invalid_manifest"
    UNSUPPORTED_SCHEMA = "unsupported_schema"
    HASH_MISMATCH = "hash_mismatch"
    PIN_MISMATCH = "manifest_pin_mismatch"
    INVENTORY_MISMATCH = "inventory_mismatch"
    INVALID_EVIDENCE = "invalid_evidence"
    SOURCE_MISMATCH = "source_mismatch"
    COVERAGE_MISMATCH = "coverage_mismatch"
    INVALID_PROVENANCE = "invalid_provenance"
    INVALID_TIME = "invalid_time"
    INCOMPLETE_SESSIONS = "incomplete_sessions"
    INVALID_PRICES = "invalid_prices_or_volume"
    INCOMPLETE_DAILY_BAR = "incomplete_daily_bar"
    MISSING_FINALITY = "daily_completion_evidence_missing"
    NORMALIZED_DIVERGENCE = "normalized_divergence"
    REPORT_DIVERGENCE = "report_divergence"
    DUPLICATE_EVENT = "duplicate_event"
    MISSING_CURRENCY = "missing_dividend_currency"
    INVALID_ACTION = "invalid_or_conflicting_action"
    ISSUER_CONFLICT = "issuer_provider_conflict"
    UNVERIFIED_FINALITY = "vendor_daily_finality_unverified"
    UNVERIFIED_AUTHENTICITY = "source_authenticity_unverified"
    UNVERIFIED_AVAILABILITY = "historical_first_availability_unverified"
    REVISABLE_DATA = "vendor_corrections_not_point_in_time"
    VOLUME_DISCREPANCY = "spy_vendor_volume_discrepancy_unresolved"
    INCOMPLETE_ACTIONS = "complete_action_coverage_unverified"
    PROCESS_DATE_WINDOW = "process_date_window_is_not_economic_coverage"
    NVDA_DATE_SEMANTICS = "nvda_record_distribution_due_bill_unresolved"
    MISSING_DECLARATION = "provider_declaration_evidence_missing"
    UNVERIFIED_CURRENCY = "msft_provider_currency_unverified"
    GROSS_NOT_NET = "gross_net_withholding_payment_unverified"
    EXECUTION_DISABLED = "historical_execution_disabled"


@dataclass(frozen=True)
class InspectionRequest:
    kind: EvidenceKind
    symbol: str
    start: str
    end_exclusive: str
    expected_manifest_sha256: str | None = None

    def __post_init__(self) -> None:
        if type(self.kind) is not EvidenceKind or self.symbol not in UNIVERSE:
            raise ValueError("unsupported evidence request")
        first, last = date.fromisoformat(self.start), date.fromisoformat(self.end_exclusive)
        if (first.isoformat(), last.isoformat()) != (self.start, self.end_exclusive) or not 0 < (
            last - first
        ).days <= 366:
            raise ValueError("request requires canonical half-open bounds within 366 days")
        expected_sessions(self.start, self.end_exclusive)
        if self.expected_manifest_sha256 is not None and not _digest(self.expected_manifest_sha256):
            raise ValueError("invalid manifest pin")


@dataclass(frozen=True)
class EvidenceReference:
    artifact: str
    sha256: str


@dataclass(frozen=True)
class EventTiming:
    event_id: str
    event_type: str
    provider_process_date: date
    economic_ex_date: date
    provider_record_date: date
    provider_payable_date: date
    issuer_announcement_date: date | None
    issuer_record_date: date | None
    issuer_distribution_date: date | None
    issuer_trading_unit_date: date | None
    # A date from the current API is never promoted to historical knowledge.
    first_independently_available_at_utc: datetime | None = None


@dataclass(frozen=True)
class AdmissionDecision:
    status: AdmissionStatus
    reasons: tuple[Reason, ...]
    limitations: tuple[Reason, ...]
    request: InspectionRequest
    dataset_id: str
    source_id: str
    source_endpoint: str
    evidence: tuple[EvidenceReference, ...]
    evaluated_at_utc: datetime
    verified_at_utc: datetime | None = None
    acquired_at_utc: tuple[datetime, ...] = ()
    observed_sessions: tuple[date, ...] = ()
    events: tuple[EventTiming, ...] = ()

    def __post_init__(self) -> None:
        if self.status not in (AdmissionStatus.REJECTED, AdmissionStatus.RESEARCH_ONLY):
            raise ValueError("Phase 2D-D cannot issue execution verification")

    @property
    def execution_eligible(self) -> bool:
        return False

    def to_dict(self) -> dict:
        """Safe fixed-schema inspection result; no raw text, headers or filesystem paths."""
        return {
            "schema_version": 1,
            **json.loads(json.dumps(asdict(self), default=lambda v: v.isoformat())),
            "execution_eligible": False,
            "historical_availability": "UNVERIFIED",
            "vendor_authenticity": "UNVERIFIED",
        }


class _Rejected(Exception):
    def __init__(self, reason: Reason) -> None:
        self.reason = reason


def _require(condition: bool, reason: Reason) -> None:
    if not condition:
        raise _Rejected(reason)


def _digest(value: object) -> bool:
    return isinstance(value, str) and re.fullmatch(r"[0-9a-f]{64}", value) is not None


def _sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _canonical(value: object) -> str:
    """Encode JSON types and exact numeric values without Decimal context rounding.

    Equivalent JSON numbers share a representation; strings never become numbers.
    Binary floats and non-JSON objects are unsupported. Numeric bounds match the
    raw evidence parser; this encoding does not change captured artifact bytes.
    """

    def tagged(item: object) -> list:
        if item is None:
            return ["null"]
        if type(item) is bool:
            return ["boolean", item]
        if isinstance(item, str):
            return ["string", item]
        if type(item) in (int, Decimal):
            number = alpaca._decimal(str(item))
            if number.is_zero():
                return ["number", 0, "0", 0]
            sign, coefficient, exponent = number.as_tuple()
            digits = list(coefficient)
            # Removing trailing zeros by tuple manipulation is exact at any context
            # precision/Emax/Emin, unlike Decimal.normalize() or float conversion.
            while digits[-1] == 0:
                digits.pop()
                exponent += 1
            return ["number", sign, "".join(map(str, digits)), exponent]
        if type(item) is list:
            return ["array", [tagged(element) for element in item]]
        if type(item) is dict and all(isinstance(key, str) for key in item):
            return ["object", [[key, tagged(item[key])] for key in sorted(item)]]
        raise TypeError("unsupported canonical JSON value")

    return json.dumps(tagged(value), ensure_ascii=True, allow_nan=False, separators=(",", ":"))


def _same(left: object, right: object, reason: Reason) -> None:
    # Avoid Python equality identifying True with 1 or hiding numeric/string changes.
    _require(_canonical(left) == _canonical(right), reason)


def _json(data: bytes) -> object:
    return json.loads(
        data.decode("utf-8"),
        object_pairs_hook=alpaca._object,
        parse_int=alpaca._integer,
        parse_float=alpaca._decimal,
        parse_constant=alpaca._invalid_constant,
    )


def _version(value: dict) -> None:
    # Existing publishers predate version fields: this exact legacy shape is v1.
    if "schema_version" in value:
        _require(
            type(value["schema_version"]) is int and value["schema_version"] == 1,
            Reason.UNSUPPORTED_SCHEMA,
        )


def _utc(value: str, latest: datetime) -> datetime:
    result = datetime.fromisoformat(value)
    _require(result.utcoffset() == timedelta(0) and result <= latest, Reason.INVALID_TIME)
    return result


def _read(path: Path) -> bytes:
    # No file is opened until all components have been checked. O_NOFOLLOW also
    # rejects replacement of the leaf with a symlink between lstat and open.
    for part in (path, *path.parents):
        _require(not part.is_symlink(), Reason.UNSAFE_PATH)
    with os.fdopen(os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK), "rb") as stream:
        metadata = os.fstat(stream.fileno())
        _require(stat.S_ISREG(metadata.st_mode), Reason.UNSAFE_PATH)
        _require(metadata.st_size <= alpaca.MAX_BYTES, Reason.INVALID_EVIDENCE)
        data = stream.read(alpaca.MAX_BYTES + 1)
        _require(len(data) <= alpaca.MAX_BYTES, Reason.INVALID_EVIDENCE)
        return data


def _package(
    path: Path, request: InspectionRequest, now: datetime, references: list[EvidenceReference]
) -> tuple[dict, dict[str, bytes]]:
    path = path.absolute()
    _require(".." not in path.parts, Reason.UNSAFE_PATH)
    for part in (path, *path.parents):
        _require(not part.is_symlink(), Reason.UNSAFE_PATH)
    _require(path.is_dir(), Reason.MISSING_EVIDENCE)
    _require(
        re.fullmatch(r"run-[0-9a-f]{32}", path.name) is not None, Reason.INCOMPLETE_PUBLICATION
    )
    _require(not (path / "PENDING.json").exists(), Reason.INCOMPLETE_PUBLICATION)
    _require(not (path / "FAILED.json").exists(), Reason.FAILED_PUBLICATION)
    _require((path / "COMPLETE.json").exists(), Reason.INCOMPLETE_PUBLICATION)
    manifest_bytes = _read(path / "COMPLETE.json")
    references.append(EvidenceReference("COMPLETE.json", _sha(manifest_bytes)))
    if request.expected_manifest_sha256 is not None:
        _require(_sha(manifest_bytes) == request.expected_manifest_sha256, Reason.PIN_MISMATCH)
    manifest = _json(manifest_bytes)
    _require(isinstance(manifest, dict), Reason.INVALID_MANIFEST)
    _version(manifest)
    _require(
        set(manifest) - {"schema_version"}
        == {
            "status",
            "run_id",
            "report_generated_at_utc",
            "expected_artifacts",
            "artifacts_sha256",
        },
        Reason.INVALID_MANIFEST,
    )
    _require(
        manifest["status"] == "complete" and manifest["run_id"] == path.name[4:],
        Reason.INVALID_MANIFEST,
    )
    _utc(manifest["report_generated_at_utc"], now)
    names, hashes = manifest["expected_artifacts"], manifest["artifacts_sha256"]
    _require(
        isinstance(names, list) and isinstance(hashes, dict) and 3 <= len(names) <= 13,
        Reason.INVALID_MANIFEST,
    )
    for name in names:
        _require(
            isinstance(name, str)
            and PurePosixPath(name).as_posix() == name
            and (
                name in {"verification.json", "report.md", "normalized.json", "normalized.parquet"}
                or re.fullmatch(r"raw/page-00[1-9]\.json|raw/page-010\.json", name) is not None
            ),
            Reason.UNSAFE_PATH,
        )
    _require(len(names) == len(set(names)) and set(names) == set(hashes), Reason.INVALID_MANIFEST)
    files = {}
    for entry in path.rglob("*"):
        _require(not entry.is_symlink(), Reason.UNSAFE_PATH)
        if entry.is_dir():
            _require(entry == path / "raw", Reason.INVENTORY_MISMATCH)
        else:
            _require(entry.is_file(), Reason.UNSAFE_PATH)
            relative = entry.relative_to(path).as_posix()
            _require(relative in {*names, "COMPLETE.json"}, Reason.INVENTORY_MISMATCH)
            files[relative] = _read(entry)
    _require(set(files) == {*names, "COMPLETE.json"}, Reason.INVENTORY_MISMATCH)
    for name, digest in hashes.items():
        references.append(EvidenceReference(name, _sha(files[name])))
        _require(_digest(digest) and _sha(files[name]) == digest, Reason.HASH_MISMATCH)
    _require(_read(path / "COMPLETE.json") == manifest_bytes, Reason.HASH_MISMATCH)
    return manifest, files


def _report_schema(report: dict, corporate: bool) -> None:
    _require(corporate or "bar_completion" in report, Reason.MISSING_FINALITY)
    common = {
        "provider",
        "endpoint",
        "software",
        "git",
        "execution_admission",
        "api_error_status",
        "request_attempts",
        "pagination_count",
        "pages",
        "acquired_at_utc",
        "status",
    }
    fields = (
        {
            "acquisition_mode",
            "vendor_authenticity",
            "query",
            "query_date_semantics",
            "generated_at_utc",
            "prototype_source_sha256",
            "issuer_facts",
            "documentation",
            "historical_availability",
            "action_schedule_complete",
            "limitations",
            "source_request_attempts",
            "http_status",
            "validation_issues",
            "comparison",
            "normalized_sha256",
        }
        if corporate
        else {
            "symbol",
            "timeframe",
            "feed",
            "adjustment",
            "currency",
            "local_interval",
            "api_interval",
            "api_end_semantics",
            "report_generated_at_utc",
            "vendor_finalization",
            "final_completeness",
            "corporate_actions",
            "independent_price_verification",
            "price_convention",
            "field_limitations",
            "bar_completion",
            "returned_timestamps",
            "normalized_dataset_sha256",
            "validation",
        }
    )
    _same(
        sorted(set(report) - {"schema_version"}), sorted(common | fields), Reason.INVALID_EVIDENCE
    )


def _provenance(report: dict) -> None:
    git = report["git"]
    _require(
        isinstance(git, dict)
        and set(git) == {"commit", "dirty", "prototype_source_sha256"}
        and isinstance(git["commit"], str)
        and re.fullmatch(r"[0-9a-f]{40}", git["commit"]) is not None
        and type(git["dirty"]) is bool
        and _digest(git["prototype_source_sha256"]),
        Reason.INVALID_PROVENANCE,
    )
    software = report["software"]
    _require(
        isinstance(software, dict)
        and set(software)
        == {"python", "alphaforge", "pandas", "numpy", "pyarrow", "yfinance", "exchange-calendars"}
        and all(
            isinstance(v, str) and re.fullmatch(r"[A-Za-z0-9.+_-]{1,64}", v)
            for v in software.values()
        ),
        Reason.INVALID_PROVENANCE,
    )


def _pages(
    report: dict,
    files: dict[str, bytes],
    query: alpaca.Query | actions.ActionQuery,
    now: datetime,
    corporate: bool,
) -> alpaca.Download:
    descriptions = report["pages"]
    _require(
        isinstance(descriptions, list) and 1 <= len(descriptions) <= 10, Reason.INVALID_EVIDENCE
    )
    _same(report["pagination_count"], len(descriptions), Reason.REPORT_DIVERGENCE)
    records, pages, seen = [], [], set()
    token, previous = None, None
    for index, description in enumerate(descriptions, 1):
        name = f"raw/page-{index:03d}.json"
        params = query.parameters()
        if token is not None:
            params["page_token"] = token
        expected_keys = (
            {"path", "acquired_at_utc", "query", "http_status", "sha256"}
            if corporate
            else {"path", "acquired_at_utc", "request_parameters", "raw_response_sha256"}
        )
        _require(set(description) == expected_keys, Reason.INVALID_EVIDENCE)
        _same(description["path"], name, Reason.UNSAFE_PATH)
        _same(
            description["query" if corporate else "request_parameters"],
            params,
            Reason.INVALID_PROVENANCE,
        )
        _same(
            description["sha256" if corporate else "raw_response_sha256"],
            _sha(files[name]),
            Reason.HASH_MISMATCH,
        )
        acquired = _utc(description["acquired_at_utc"], now)
        _require(previous is None or previous <= acquired, Reason.INVALID_TIME)
        previous = acquired
        raw = _json(files[name])
        _require(isinstance(raw, dict), Reason.INVALID_EVIDENCE)
        if corporate:
            _require(set(raw) == {"corporate_actions", "next_page_token"}, Reason.INVALID_EVIDENCE)
            groups = raw["corporate_actions"]
            _require(
                isinstance(groups, dict) and set(groups) <= actions.GROUPS, Reason.INVALID_ACTION
            )
            for kind, events in groups.items():
                _require(
                    isinstance(events, list) and (not events or kind == query.kind + "s"),
                    Reason.INVALID_ACTION,
                )
                records.extend({"event_type": query.kind, "fields": event} for event in events)
        else:
            _require(
                set(raw)
                <= {
                    "symbol",
                    "bars",
                    "next_page_token",
                    "feed",
                    "adjustment",
                    "timeframe",
                    "currency",
                    "adjusted",
                },
                Reason.INVALID_EVIDENCE,
            )
            _require(
                raw["symbol"] == "SPY" and isinstance(raw["bars"], list), Reason.SOURCE_MISMATCH
            )
            for key, value in {
                "feed": "sip",
                "adjustment": "raw",
                "timeframe": "1Day",
                "currency": "USD",
                "adjusted": False,
            }.items():
                if key in raw:
                    _same(raw[key], value, Reason.SOURCE_MISMATCH)
            for bar in raw["bars"]:
                _require(
                    isinstance(bar, dict)
                    and set(bar) >= {"t", "o", "h", "l", "c", "v"}
                    and set(bar) <= {"t", "o", "h", "l", "c", "v", "vw", "n"},
                    Reason.INVALID_PRICES,
                )
            records.extend(raw["bars"])
        token = raw.get("next_page_token")
        _require(
            token is None
            or isinstance(token, str)
            and re.fullmatch(r"[!-~]{1,4096}", token) is not None,
            Reason.INVALID_EVIDENCE,
        )
        _require(
            token is None
            and index == len(descriptions)
            or token is not None
            and token not in seen
            and index < len(descriptions),
            Reason.INVALID_EVIDENCE,
        )
        if token is not None:
            seen.add(token)
        pages.append(alpaca.Page(files[name], acquired.isoformat(), params))
    _same(report["acquired_at_utc"], descriptions[-1]["acquired_at_utc"], Reason.INVALID_TIME)
    attempts = report["source_request_attempts"] if corporate else report["request_attempts"]
    _require(
        type(attempts) is int and len(pages) <= attempts <= 3 * len(pages),
        Reason.INVALID_PROVENANCE,
    )
    return alpaca.Download(tuple(pages), tuple(records), attempts)


def _prices(
    report: dict, files: dict[str, bytes], request: InspectionRequest, now: datetime
) -> tuple[alpaca.Download, tuple[date, ...], tuple[EventTiming, ...]]:
    _require(request.symbol == "SPY", Reason.SOURCE_MISMATCH)
    query = alpaca.Query(request.start, request.end_exclusive)
    for key, value in {
        "provider": "Alpaca Market Data",
        "endpoint": alpaca.ENDPOINT,
        "symbol": "SPY",
        "timeframe": "1Day",
        "feed": "sip",
        "adjustment": "raw",
        "currency": "USD",
        "api_end_semantics": "inclusive",
        "execution_admission": False,
        "vendor_finalization": "unverified",
        "final_completeness": False,
        "corporate_actions": "not requested; unknown, never inferred from bars",
        "independent_price_verification": "pending; HTTP success/hashes do not authenticate prices",
        "price_convention": "raw requested; not independently authenticated",
        "field_limitations": "no historical publication time or opening auction guarantee",
        "status": "structurally_valid_unverified_prices",
    }.items():
        _same(report[key], value, Reason.SOURCE_MISMATCH)
    _same(
        report["local_interval"],
        {"start": request.start, "end_exclusive": request.end_exclusive},
        Reason.COVERAGE_MISMATCH,
    )
    _same(report["api_interval"], query.parameters(), Reason.COVERAGE_MISMATCH)
    source = _pages(report, files, query, now, False)
    last = expected_sessions(request.start, request.end_exclusive)[-1]
    calendar = xcals.get_calendar(
        "XNYS", start=query.start, end=date.fromisoformat(query.end) + timedelta(days=7)
    )
    scheduled = calendar.session_close(last).to_pydatetime().astimezone(UTC)
    bucket = datetime.combine(last.date() + timedelta(days=1), alpaca.day_time(), alpaca.NEW_YORK)
    completion = report["bar_completion"]
    checked = _utc(completion["checked_at_utc"], now)
    _require(
        scheduled <= checked
        and bucket <= checked
        and all(_utc(p.acquired_at_utc, now) >= checked for p in source.pages),
        Reason.INCOMPLETE_DAILY_BAR,
    )
    _same(
        completion,
        {
            "checked_at_utc": completion["checked_at_utc"],
            "last_session": last.date().isoformat(),
            "scheduled_close_utc": scheduled.isoformat(),
            "daily_bucket_end_utc": bucket.astimezone(UTC).isoformat(),
            "scheduled_session_complete": True,
            "daily_bucket_elapsed": True,
            "vendor_finalization": "unverified",
            "final_completeness": False,
        },
        Reason.INCOMPLETE_DAILY_BAR,
    )
    times = [bar["t"] for bar in source.bars]
    _require(
        len(times) == len(set(times))
        and times == sorted(times)
        and len(times) == len(expected_sessions(query.start, query.end)),
        Reason.INCOMPLETE_SESSIONS,
    )
    try:
        frame, validation = alpaca.normalize(source, query)
    except alpaca.VerificationError:
        raise _Rejected(Reason.INVALID_PRICES) from None
    _same(report["validation"], validation, Reason.REPORT_DIVERGENCE)
    _same(report["returned_timestamps"], times, Reason.REPORT_DIVERGENCE)
    data = files["normalized.parquet"]
    _same(report["normalized_dataset_sha256"], _sha(data), Reason.HASH_MISMATCH)
    metadata = pq.ParquetFile(io.BytesIO(data)).metadata
    _require(
        metadata.num_rows == len(frame) and metadata.num_columns == len(frame.columns),
        Reason.NORMALIZED_DIVERGENCE,
    )
    try:
        pd.testing.assert_frame_equal(frame, pd.read_parquet(io.BytesIO(data)), check_exact=True)
    except AssertionError:
        raise _Rejected(Reason.NORMALIZED_DIVERGENCE) from None
    return source, tuple(row.date() for row in frame.date), ()


def _actions(
    report: dict, files: dict[str, bytes], request: InspectionRequest, now: datetime
) -> tuple[alpaca.Download, tuple[date, ...], tuple[EventTiming, ...]]:
    _require(request.symbol in actions.ISSUER_FACTS, Reason.SOURCE_MISMATCH)
    query = actions.ActionQuery(
        request.symbol,
        request.start,
        (date.fromisoformat(request.end_exclusive) - timedelta(days=1)).isoformat(),
    )
    for key, value in {
        "provider": "Alpaca Market Data Corporate Actions",
        "endpoint": actions.ENDPOINT,
        "query_date_semantics": "inclusive process_date bounds",
        "vendor_authenticity": "UNVERIFIED",
        "historical_availability": "UNVERIFIED",
        "action_schedule_complete": False,
        "execution_admission": False,
        "status": "PARTIAL",
        "documentation": actions.DOCUMENTATION,
    }.items():
        _same(report[key], value, Reason.SOURCE_MISMATCH)
    _same(report["query"], query.parameters(), Reason.COVERAGE_MISMATCH)
    _same(report["issuer_facts"], actions.ISSUER_FACTS[request.symbol], Reason.INVALID_PROVENANCE)
    _same(
        report["limitations"],
        [
            "No guarantee of initial creation/publication time",
            "No approved historical execution adapter",
            "Issuer facts are manually reviewed references, not provider-supplied missing fields",
            "CUSIP/ISIN not independently authenticated",
            "No proof of gross/net withholding semantics",
        ],
        Reason.INVALID_PROVENANCE,
    )
    # The shared Git helper hashes alpaca.py; the sidecar separately hashes its
    # own corporate_actions.py. They identify different source files.
    _require(_digest(report["prototype_source_sha256"]), Reason.INVALID_PROVENANCE)
    mode = report["acquisition_mode"]
    _require(
        mode
        in {
            "online_official_endpoint",
            "injected_client_or_transport",
            "offline_imported_evidence",
        },
        Reason.INVALID_PROVENANCE,
    )
    _same(
        report["http_status"],
        200 if mode == "online_official_endpoint" else None,
        Reason.INVALID_PROVENANCE,
    )
    source = _pages(report, files, query, now, True)
    for page in report["pages"]:
        _same(page["http_status"], report["http_status"], Reason.INVALID_PROVENANCE)
    _same(
        report["request_attempts"],
        0 if mode == "offline_imported_evidence" else source.attempts,
        Reason.INVALID_PROVENANCE,
    )
    try:
        records, issues = actions.normalize(source, query)
    except alpaca.VerificationError:
        raise _Rejected(Reason.DUPLICATE_EVENT) from None
    if issues:
        codes = {i["code"] for i in issues}
        reason = (
            Reason.MISSING_CURRENCY
            if "missing_or_invalid_currency" in codes
            else Reason.DUPLICATE_EVENT
            if "duplicate_economic_event" in codes
            else Reason.INVALID_ACTION
        )
        raise _Rejected(reason)
    comparison = actions.compare(records, query)
    _require(comparison["status"] == "PARTIAL", Reason.ISSUER_CONFLICT)
    ex_dates = [date.fromisoformat(record["fields"]["ex_date"]) for record in records]
    calendar = xcals.get_calendar(
        "XNYS", start=min(ex_dates) - timedelta(days=7), end=max(ex_dates) + timedelta(days=7)
    )
    _require(all(calendar.is_session(day) for day in ex_dates), Reason.INVALID_ACTION)
    _same(report["validation_issues"], issues, Reason.REPORT_DIVERGENCE)
    _same(report["comparison"], comparison, Reason.REPORT_DIVERGENCE)
    _same(_json(files["normalized.json"]), records, Reason.NORMALIZED_DIVERGENCE)
    _same(report["normalized_sha256"], _sha(files["normalized.json"]), Reason.HASH_MISMATCH)
    timings = []
    for record in records:
        fields = record["fields"]
        # Process-date queries do not attest economic coverage. At least the
        # selected issuer case must be in the explicitly requested session range.
        if fields["id"] == comparison["event_id"]:
            _require(
                request.start <= fields["ex_date"] < request.end_exclusive, Reason.COVERAGE_MISMATCH
            )
        # The issuer reference corroborates only the selected target event, not
        # other quarterly events returned by the process-date query.
        facts = (
            actions.ISSUER_FACTS[request.symbol] if fields["id"] == comparison["event_id"] else {}
        )
        timings.append(
            EventTiming(
                fields["id"],
                record["event_type"],
                date.fromisoformat(fields["process_date"]),
                date.fromisoformat(fields["ex_date"]),
                date.fromisoformat(fields["record_date"]),
                date.fromisoformat(fields["payable_date"]),
                date.fromisoformat(facts["declaration_date"])
                if "declaration_date" in facts
                else None,
                date.fromisoformat(facts["record_date"]) if "record_date" in facts else None,
                date.fromisoformat(facts["distribution_date"])
                if "distribution_date" in facts
                else None,
                date.fromisoformat(facts["trading_unit_date"])
                if "trading_unit_date" in facts
                else None,
            )
        )
    return source, (), tuple(timings)


def inspect_evidence(
    package: Path, request: InspectionRequest, *, evaluated_at_utc: datetime | None = None
) -> AdmissionDecision:
    """Inspect captured bytes only; never read credentials, make HTTP calls or write files.

    Optional manifest pins bind previously recorded bytes, not vendor authenticity.
    Even a fully self-consistent fabricated package can at most be descriptive
    RESEARCH_ONLY. The unchanged historical engine guard remains authoritative.
    """
    if type(request) is not InspectionRequest:
        raise ValueError("an explicit InspectionRequest is required")
    now = evaluated_at_utc if evaluated_at_utc is not None else datetime.now(UTC)
    if not isinstance(now, datetime) or now.utcoffset() != timedelta(0):
        raise ValueError("evaluation requires a UTC timestamp")
    corporate = request.kind == EvidenceKind.CORPORATE_ACTIONS
    source_id = "alpaca-corporate-actions" if corporate else "alpaca-sip-raw"
    endpoint = actions.ENDPOINT if corporate else alpaca.ENDPOINT
    limitations = [
        Reason.UNVERIFIED_AUTHENTICITY,
        Reason.UNVERIFIED_AVAILABILITY,
        Reason.REVISABLE_DATA,
        Reason.INCOMPLETE_ACTIONS,
        Reason.EXECUTION_DISABLED,
    ]
    limitations.extend(
        [Reason.PROCESS_DATE_WINDOW, Reason.NVDA_DATE_SEMANTICS]
        if corporate and request.symbol == "NVDA"
        else [
            Reason.PROCESS_DATE_WINDOW,
            Reason.MISSING_DECLARATION,
            Reason.UNVERIFIED_CURRENCY,
            Reason.GROSS_NOT_NET,
        ]
        if corporate
        else [Reason.UNVERIFIED_FINALITY, Reason.VOLUME_DISCREPANCY]
    )
    references: list[EvidenceReference] = []
    acquired, sessions, events = (), (), ()
    verified = None
    try:
        manifest, files = _package(Path(package), request, now, references)
        report = _json(files["verification.json"])
        _require(isinstance(report, dict), Reason.INVALID_EVIDENCE)
        _version(report)
        _report_schema(report, corporate)
        _provenance(report)
        timestamp = report["generated_at_utc" if corporate else "report_generated_at_utc"]
        # The report's initial timestamp can precede HTTP acquisition. The final
        # manifest records publication after verification, not historical availability.
        verified = _utc(manifest["report_generated_at_utc"], now)
        _utc(timestamp, verified)
        _require(
            report.get("api_error_status") is None and "error_code" not in report,
            Reason.INVALID_EVIDENCE,
        )
        source, sessions, events = (_actions if corporate else _prices)(report, files, request, now)
        acquired = tuple(_utc(p.acquired_at_utc, now) for p in source.pages)
        _require(all(t <= verified for t in acquired), Reason.INVALID_TIME)
        expected = {
            "COMPLETE.json",
            "verification.json",
            "normalized.json" if corporate else "normalized.parquet",
        }
        if corporate:
            expected.add("report.md")
        expected.update(f"raw/page-{i:03d}.json" for i in range(1, len(source.pages) + 1))
        _same(sorted(files), sorted(expected), Reason.INVENTORY_MISMATCH)
        status, reasons = AdmissionStatus.RESEARCH_ONLY, (Reason.STRUCTURE_VALID,)
    except _Rejected as error:
        status, reasons = AdmissionStatus.REJECTED, (error.reason,)
    except FileNotFoundError:
        status, reasons = AdmissionStatus.REJECTED, (Reason.MISSING_EVIDENCE,)
    except (
        OSError,
        ValueError,
        TypeError,
        KeyError,
        IndexError,
        AttributeError,
        RecursionError,
        OverflowError,
        DecimalException,
        pa.ArrowException,
    ):
        # No response values, request headers or filesystem exception messages escape.
        status, reasons = AdmissionStatus.REJECTED, (Reason.INVALID_EVIDENCE,)
    # Preserve the existing identity format: this fixed payload contains only
    # JSON strings/arrays/objects, so it needs no Decimal fallback or type coercion.
    identity = json.dumps(
        {
            "kind": request.kind,
            "symbol": request.symbol,
            "start": request.start,
            "end_exclusive": request.end_exclusive,
            "evidence": [asdict(r) for r in sorted(references, key=lambda r: r.artifact)],
        },
        sort_keys=True,
        allow_nan=False,
    )
    return AdmissionDecision(
        status,
        reasons,
        tuple(limitations),
        request,
        "sha256:" + _sha(identity.encode()),
        source_id,
        endpoint,
        tuple(sorted(references, key=lambda r: r.artifact)),
        now,
        verified,
        acquired,
        sessions,
        events,
    )
