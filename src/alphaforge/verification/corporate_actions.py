"""Bounded corporate-action research inspection; never historical execution admission."""

import argparse
import hashlib
import json
import re
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal, DecimalException
from fractions import Fraction
from pathlib import Path
from urllib.parse import urlencode
from uuid import UUID

from alphaforge.backtesting.publication import publish_report
from alphaforge.data.storage import software_versions
from alphaforge.verification.alpaca import (
    MAX_BYTES,
    Credentials,
    Download,
    HistoricalClient,
    Page,
    Reply,
    VerificationError,
    _code_identity,
    _decimal,
    _http_get,
    _integer,
    _invalid_constant,
    _object,
    load_credentials,
)

ENDPOINT = "https://data.alpaca.markets/v1/corporate-actions"
DOCUMENTATION = "https://docs.alpaca.markets/us/reference/corporateactions-1"
NVDA_REFERENCE = "https://investor.nvidia.com/files/doc_downloads/2024/06/nvidia-2024-stock-split_faq_investors.pdf"
MSFT_REFERENCE = (
    "https://news.microsoft.com/source/2024/03/12/microsoft-announces-quarterly-dividend-22/"
)
GROUPS = {
    "forward_splits",
    "reverse_splits",
    "unit_splits",
    "cash_dividends",
    "stock_dividends",
    "spin_offs",
    "cash_mergers",
    "stock_mergers",
    "stock_and_cash_mergers",
    "redemptions",
    "name_changes",
    "worthless_removals",
    "rights_distributions",
    "partial_calls",
    "reorganizations",
    "capital_gains_distributions",
}
COMMON = {
    "id",
    "symbol",
    "cusip",
    "isin",
    "currency",
    "process_date",
    "ex_date",
    "record_date",
    "payable_date",
}
EXTRA = {
    "forward_split": {"old_rate", "new_rate", "due_bill_redemption_date"},
    "cash_dividend": {
        "rate",
        "special",
        "foreign",
        "sub_type",
        "due_bill_on_date",
        "due_bill_off_date",
    },
}
ISSUER_FACTS = {
    "NVDA": {
        "issuer": "NVIDIA common stock",
        "event_type": "forward_split",
        "ratio": "10",
        "record_date": "2024-06-06",
        "distribution_date": "2024-06-07",
        "effective_semantics": "after June 7 close, not the June 10 trading-unit timestamp",
        "trading_unit_date": "2024-06-10",
        "reference": NVDA_REFERENCE,
    },
    "MSFT": {
        "issuer": "Microsoft common stock",
        "event_type": "cash_dividend",
        "declaration_date": "2024-03-12",
        "ex_date": "2024-05-15",
        "record_date": "2024-05-16",
        "payable_date": "2024-06-13",
        "rate": "0.75",
        "currency": "USD",
        "reference": MSFT_REFERENCE,
    },
}


def _date(value: object) -> date:
    if not isinstance(value, str):
        raise ValueError
    parsed = date.fromisoformat(value)
    if parsed.isoformat() != value:
        raise ValueError
    return parsed


@dataclass(frozen=True)
class ActionQuery:
    symbol: str
    start: str
    end: str  # Inclusive provider process_date bounds, not ex/announcement dates.

    def __post_init__(self) -> None:
        try:
            if (
                self.symbol not in ISSUER_FACTS
                or not 0 <= (_date(self.end) - _date(self.start)).days <= 123
            ):
                raise ValueError
        except (ValueError, TypeError):
            raise VerificationError("invalid_corporate_action_query") from None

    @property
    def kind(self) -> str:
        return ISSUER_FACTS[self.symbol]["event_type"]

    def parameters(self) -> dict[str, str]:
        return {
            "symbols": self.symbol,
            "types": self.kind,
            "start": self.start,
            "end": self.end,
            "region": "us",
            "data_quality": "all",
            "limit": "100",
            "sort": "asc",
        }


QUERIES = (
    ActionQuery("NVDA", "2024-06-01", "2024-06-30"),
    ActionQuery("MSFT", "2024-03-01", "2024-06-30"),
)


def _parse(body: bytes, credentials: Credentials) -> dict:
    """Retain the audited numeric, secret-echo and duplicate-key safeguards."""
    if len(body) > MAX_BYTES:
        raise VerificationError("response_too_large")
    if credentials.contains_secret(body):
        raise VerificationError("sensitive_response_rejected")
    try:
        parsed = json.loads(
            body.decode("utf-8"),
            object_pairs_hook=_object,
            parse_int=_integer,
            parse_float=_decimal,
            parse_constant=_invalid_constant,
        )
        if credentials.contains_secret(parsed):
            raise VerificationError("sensitive_response_rejected")
        if not isinstance(parsed, dict) or set(parsed) != {"corporate_actions", "next_page_token"}:
            raise ValueError
        groups = parsed["corporate_actions"]
        if (
            not isinstance(groups, dict)
            or set(groups) - GROUPS
            or any(not isinstance(v, list) for v in groups.values())
        ):
            raise ValueError
        token = parsed["next_page_token"]
        if token is not None and (
            not isinstance(token, str)
            or not 0 < len(token) <= 4096
            or any(not 33 <= ord(c) <= 126 for c in token)
        ):
            raise ValueError
        return parsed
    except VerificationError:
        raise
    except (ValueError, TypeError, UnicodeError, RecursionError, OverflowError, DecimalException):
        raise VerificationError("invalid_corporate_action_schema_or_numeric_token") from None


class CorporateActionClient(HistoricalClient):
    """Reuse bounded HTTP configuration/aware clock, never the bars fetch path.

    Authentication rights for bars imply no rights for this separate data endpoint.
    The inherited transport is the audited GET-only, no-redirect implementation.
    """

    def _request(self, url: str) -> tuple[Reply, int]:
        for retry in range(self.attempts):
            try:
                reply = self._transport(url, self._credentials, self.timeout)
            except Exception:
                reply = Reply(0, b"")
            if reply.status == 200:
                return reply, retry + 1
            code = {
                0: "network_failure",
                401: "invalid_credentials",
                403: "access_denied",
                429: "rate_limited",
            }.get(reply.status, "http_failure")
            error = VerificationError(code, reply.status or None)
            error.attempts = retry + 1
            if reply.status not in {0, 429, 500, 502, 503, 504} or retry + 1 == self.attempts:
                raise error
            delay = 0.25 * 2**retry
            if reply.status == 429 and reply.retry_after is not None:
                try:
                    delay = float(reply.retry_after)
                except (ValueError, TypeError):
                    delay = float("inf")
                if not 0 <= delay <= 5:
                    error.args = ("rate_limited_retry_later",)
                    raise error
            self._sleep(delay)
        raise AssertionError("bounded request loop exhausted")

    def fetch(self, query: ActionQuery) -> Download:
        self._now()  # Reject ambiguous clocks before sending credentials.
        pages, records, seen = [], [], set()
        token, attempts = None, 0
        try:
            for _ in range(self.max_pages):
                params = query.parameters()
                if token is not None:
                    params["page_token"] = token
                try:
                    reply, used = self._request(ENDPOINT + "?" + urlencode(params))
                except VerificationError as error:
                    attempts += error.attempts
                    raise
                attempts += used
                parsed = _parse(reply.body, self._credentials)
                pages.append(Page(reply.body, self._now().isoformat(), params))
                for group, events in parsed["corporate_actions"].items():
                    if events and group != query.kind + "s":
                        raise VerificationError("unsupported_corporate_action_type")
                    for event in events:
                        if not isinstance(event, dict):
                            raise VerificationError("invalid_corporate_action_record")
                        records.append({"event_type": query.kind, "fields": event})
                token = parsed["next_page_token"]
                if token is None:
                    return Download(tuple(pages), tuple(records), attempts)
                if token in seen:
                    raise VerificationError("pagination_token_repeated")
                seen.add(token)
            raise VerificationError("pagination_limit_incomplete")
        except VerificationError as error:
            error.attempts, error.completed_pages = attempts, len(pages)
            raise


def _bind_raw(download: Download, query: ActionQuery, client: CorporateActionClient) -> Download:
    """Reparse immutable page bytes; validate the entire query/token/time chain.

    This binds evidence internally, not to authenticated historical market truth.
    Cached acquisition timestamps are checked but remain caller assertions.
    """
    try:
        if not 1 <= len(download.pages) <= client.max_pages:
            raise ValueError
        if type(download.attempts) is not int or not (
            len(download.pages) <= download.attempts <= len(download.pages) * client.attempts
        ):
            raise ValueError
        records, pages, seen = [], [], set()
        token, previous = None, None
        for index, page in enumerate(download.pages):
            if type(page.body) is not bytes:
                raise ValueError
            params = dict(page.parameters)
            if client._credentials.contains_secret((page.body, params, page.acquired_at_utc)):
                raise VerificationError("sensitive_response_rejected")
            expected = query.parameters()
            if token is not None:
                expected["page_token"] = token
            if params != expected:
                raise ValueError
            acquired = datetime.fromisoformat(page.acquired_at_utc)
            if acquired.utcoffset() != timedelta(0) or (previous and acquired < previous):
                raise ValueError
            if acquired > client._now():
                raise ValueError
            previous = acquired
            parsed = _parse(page.body, client._credentials)
            for group, events in parsed["corporate_actions"].items():
                if events and group != query.kind + "s":
                    raise VerificationError("unsupported_corporate_action_type")
                for event in events:
                    if not isinstance(event, dict):
                        raise VerificationError("invalid_corporate_action_record")
                    records.append({"event_type": query.kind, "fields": event})
            token = parsed["next_page_token"]
            if token is None:
                if index != len(download.pages) - 1:
                    raise ValueError
            elif token in seen or index == len(download.pages) - 1:
                raise ValueError
            else:
                seen.add(token)
            pages.append(Page(page.body, page.acquired_at_utc, params))
        return Download(tuple(pages), tuple(records), download.attempts)
    except VerificationError:
        raise
    except (ValueError, TypeError, AttributeError, OverflowError):
        raise VerificationError("invalid_raw_evidence_chain") from None


def _display(value: object) -> str:
    """Escape display only: raw bytes and normalized JSON remain unchanged."""
    return (
        str(value)
        .encode("utf-8", errors="backslashreplace")
        .decode("utf-8")
        .replace("\r", "\\r")
        .replace("\n", "\\n")
        .replace("|", "\\|")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
    )


def _positive(value: object) -> Decimal:
    if type(value) not in (int, Decimal):
        raise ValueError
    result = Decimal(value)
    if (
        not result.is_finite()
        or not 0 < result <= Decimal("1e9")
        or result.as_tuple().exponent < -12
        or len(result.as_tuple().digits) > 24
    ):
        raise ValueError
    return result


def _valid_cusip(value: object) -> bool:
    if not isinstance(value, str) or re.fullmatch(r"[A-Z0-9]{8}[0-9]", value) is None:
        return False
    numbers = [int(c) if c.isdigit() else ord(c) - ord("A") + 10 for c in value[:8]]
    doubled = [n * (1 if i % 2 == 0 else 2) for i, n in enumerate(numbers)]
    return (10 - sum(n // 10 + n % 10 for n in doubled) % 10) % 10 == int(value[-1])


def normalize(download: Download, query: ActionQuery) -> tuple[list[dict], list[dict]]:
    """No inferred fields, repaired dates, deduplication or no-event attestations."""
    records, issues, ids, keys = [], [], set(), set()
    last_process = None
    for index, event in enumerate(download.bars):
        fields = event["fields"]
        errors = []
        if set(fields) - (COMMON | EXTRA[query.kind]):
            errors.append("unexpected_event_fields")
        try:
            identifier = fields["id"]
            if not isinstance(identifier, str) or str(UUID(identifier)) != identifier:
                raise ValueError
            if identifier in ids:
                raise VerificationError("duplicate_event_id")
            ids.add(identifier)
        except VerificationError:
            raise
        except (KeyError, ValueError, TypeError, AttributeError):
            errors.append("missing_or_invalid_event_id")
        if fields.get("symbol") != query.symbol:
            errors.append("security_symbol_mismatch")
        cusip, isin = fields.get("cusip"), fields.get("isin")
        if not _valid_cusip(cusip):
            errors.append("missing_or_ambiguous_cusip")
        if isin not in (None, "") and (
            not isinstance(isin, str)
            or re.fullmatch(r"US[A-Z0-9]{9}[0-9]", isin) is None
            or isin[2:11] != cusip
        ):
            errors.append("invalid_or_conflicting_isin")
        dates = {}
        for name in ("process_date", "ex_date", "record_date", "payable_date"):
            try:
                dates[name] = _date(fields.get(name))
            except (ValueError, TypeError):
                errors.append("missing_or_invalid_" + name)
        if "process_date" in dates:
            current = dates["process_date"]
            if not _date(query.start) <= current <= _date(query.end):
                errors.append("process_date_outside_query")
            if last_process is not None and current < last_process:
                errors.append("unordered_process_dates")
            last_process = current
        if all(name in dates for name in ("ex_date", "record_date", "payable_date")):
            ex, record, pay = (dates[k] for k in ("ex_date", "record_date", "payable_date"))
            if (query.kind == "cash_dividend" and not ex <= record <= pay) or (
                query.kind == "forward_split" and (record > ex or pay < record)
            ):
                errors.append("conflicting_event_dates")
            key = (query.symbol, query.kind, ex)
            if key in keys:
                errors.append("duplicate_economic_event")
            keys.add(key)
        currency = fields.get("currency")
        if currency != "USD" and not (query.kind == "forward_split" and currency in (None, "")):
            errors.append("missing_or_invalid_currency")
        try:
            if query.kind == "forward_split":
                old, new = _positive(fields.get("old_rate")), _positive(fields.get("new_rate"))
                if new <= old:
                    raise ValueError
            else:
                _positive(fields.get("rate"))
                if (
                    fields.get("special") is not False
                    or fields.get("foreign") is not False
                    or fields.get("sub_type") not in (None, "")
                ):
                    errors.append("unsupported_nonordinary_dividend")
            if any(
                fields.get(k) not in (None, "")
                for k in ("due_bill_on_date", "due_bill_off_date", "due_bill_redemption_date")
            ):
                errors.append("unsupported_due_bill_terms")
        except (ValueError, TypeError):
            errors.append("missing_or_invalid_positive_rate")
        # Decimal values serialize as exact strings; raw wire tokens remain separately hashed.
        normalized = json.loads(json.dumps(event, default=str))
        normalized["validation_errors"] = errors
        records.append(normalized)
        issues.extend({"record_index": index, "code": code} for code in errors)
    return records, issues


def compare(records: list[dict], query: ActionQuery) -> dict:
    facts = ISSUER_FACTS[query.symbol]
    ex = facts.get("ex_date", facts.get("trading_unit_date"))
    candidates = [r for r in records if r["fields"].get("ex_date") == ex]
    if len(candidates) != 1:
        return {"status": "FAILED", "error_code": "target_event_missing_or_ambiguous", "fields": []}
    event = candidates[0]
    provider = event["fields"]
    comparisons = []

    def check(name: str, expected: object, actual: object, note: str = "") -> None:
        status = (
            "MISSING" if actual in (None, "") else "MATCH" if expected == actual else "MISMATCH"
        )
        comparisons.append(
            {
                "field": name,
                "issuer": str(expected) if isinstance(expected, Decimal | Fraction) else expected,
                "provider": str(actual) if isinstance(actual, Decimal | Fraction) else actual,
                "status": status,
                "note": note,
            }
        )

    check("symbol", query.symbol, provider.get("symbol"))
    check("event_type", facts["event_type"], event["event_type"])
    check(
        "ex_date",
        ex,
        provider.get("ex_date"),
        "NVDA: compared to first trading day in new units, not June 7 after-close effectiveness"
        if query.symbol == "NVDA"
        else "entitlement cutoff; not payment",
    )
    check("record_date", facts["record_date"], provider.get("record_date"))
    if query.symbol == "NVDA":
        try:
            if "missing_or_invalid_positive_rate" in event["validation_errors"]:
                raise ValueError
            ratio = Fraction(Decimal(provider["new_rate"])) / Fraction(
                Decimal(provider["old_rate"])
            )
            check("new_rate/old_rate", Fraction(10), ratio)
            for item in comparisons:
                if item["field"] == "new_rate/old_rate":
                    item.update(issuer=str(item["issuer"]), provider=str(item["provider"]))
        except (KeyError, ValueError, ArithmeticError):
            check("new_rate/old_rate", "10", None)
        comparisons.append(
            {
                "field": "payable_date_vs_distribution_date",
                "issuer": facts["distribution_date"],
                "provider": provider.get("payable_date"),
                "status": "MATCH_DATE_ONLY"
                if provider.get("payable_date") == facts["distribution_date"]
                else "UNVERIFIED",
                "note": "Provider payable date, issuer after-close distribution and trading-unit "
                "date are not interchangeable timestamps",
            }
        )
    else:
        check("payable_date", facts["payable_date"], provider.get("payable_date"))
        check("currency", facts["currency"], provider.get("currency"))
        try:
            if "missing_or_invalid_positive_rate" in event["validation_errors"]:
                raise ValueError
            actual_rate = Decimal(provider["rate"])
        except (KeyError, ValueError, ArithmeticError):
            actual_rate = None
        check(
            "rate",
            Decimal(facts["rate"]),
            actual_rate,
            "Numeric agreement only; provider rate does not establish net withholding "
            "or account cash",
        )
        comparisons.append(
            {
                "field": "declaration_date",
                "issuer": facts["declaration_date"],
                "provider": None,
                "status": "MISSING",
                "note": "Not a documented field of this API; process_date is not declaration_date",
            }
        )
    comparisons.extend(
        [
            {
                "field": "process_date",
                "provider": provider.get("process_date"),
                "status": "NOT_COMPARABLE",
                "note": "Provider processing date is neither issuer declaration "
                "nor initial publication time",
            },
            {
                "field": "cusip_isin_identity",
                "provider": {k: provider.get(k) for k in ("cusip", "isin")},
                "status": "UNVERIFIED",
                "note": "Syntax and internal consistency only; issuer references do not "
                "independently authenticate these identifiers",
            },
        ]
    )
    critical = [c for c in comparisons if c["field"] != "declaration_date"]
    failed = event["validation_errors"] or any(
        c["status"] in {"MISMATCH", "MISSING"} for c in critical
    )
    return {
        "status": "FAILED" if failed else "PARTIAL",
        "event_id": provider.get("id"),
        "fields": comparisons,
    }


def verify(
    query: ActionQuery,
    client: CorporateActionClient,
    output: Path,
    *,
    blocked: bool = False,
    imported: Download | None = None,
) -> Path:
    mode = "offline_imported_evidence" if imported is not None else "injected_client_or_transport"
    if (
        imported is None
        and type(client) is CorporateActionClient
        and client._transport is _http_get
        and getattr(client.fetch, "__func__", None) is CorporateActionClient.fetch
    ):
        mode = "online_official_endpoint"
    report = {
        "provider": "Alpaca Market Data Corporate Actions",
        "endpoint": ENDPOINT,
        "acquisition_mode": mode,
        "vendor_authenticity": "UNVERIFIED",
        "query": query.parameters(),
        "query_date_semantics": "inclusive process_date bounds",
        "generated_at_utc": datetime.now(UTC).isoformat(),
        "software": software_versions(),
        "git": _code_identity(),
        "prototype_source_sha256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
        "issuer_facts": ISSUER_FACTS[query.symbol],
        "documentation": DOCUMENTATION,
        "historical_availability": "UNVERIFIED",
        "action_schedule_complete": False,
        "execution_admission": False,
        "status": "FAILED",
        "api_error_status": None,
        "request_attempts": 0,
        "pagination_count": 0,
        "pages": [],
        "limitations": [
            "No guarantee of initial creation/publication time",
            "No approved historical execution adapter",
            "Issuer facts are manually reviewed references, not provider-supplied missing fields",
            "CUSIP/ISIN not independently authenticated",
            "No proof of gross/net withholding semantics",
        ],
    }
    artifacts = {}
    try:
        if blocked:
            raise VerificationError("not_attempted_after_access_failure")
        download = client.fetch(query) if imported is None else imported
        source = _bind_raw(download, query, client)
        report.update(
            request_attempts=0 if imported is not None else download.attempts,
            source_request_attempts=download.attempts,
            pagination_count=len(source.pages),
        )
        report["http_status"] = 200 if mode == "online_official_endpoint" else None
        for index, page in enumerate(source.pages, 1):
            name = f"raw/page-{index:03d}.json"
            artifacts[name] = page.body
            report["pages"].append(
                {
                    "path": name,
                    "http_status": report["http_status"],
                    "acquired_at_utc": page.acquired_at_utc,
                    "query": dict(page.parameters),
                    "sha256": hashlib.sha256(page.body).hexdigest(),
                }
            )
        report["acquired_at_utc"] = source.pages[-1].acquired_at_utc
        if download.bars != source.bars or json.dumps(
            download.bars, sort_keys=True, default=str, allow_nan=False
        ) != json.dumps(source.bars, sort_keys=True, default=str, allow_nan=False):
            raise VerificationError("raw_record_divergence")
        records, issues = normalize(source, query)
        report["validation_issues"] = issues
        report["comparison"] = compare(records, query)
        report["status"] = "FAILED" if issues else report["comparison"]["status"]
        normalized = (json.dumps(records, indent=2, allow_nan=False) + "\n").encode()
        artifacts["normalized.json"] = normalized
        report["normalized_sha256"] = hashlib.sha256(normalized).hexdigest()
    except VerificationError as error:
        report.update(error_code=str(error), api_error_status=error.status)
        if not report["request_attempts"]:
            report.update(request_attempts=error.attempts, pagination_count=error.completed_pages)
    except (ValueError, TypeError, UnicodeError, RecursionError, DecimalException):
        report.update(status="FAILED", error_code="invalid_verification_input")
    artifacts["verification.json"] = (json.dumps(report, indent=2, allow_nan=False) + "\n").encode()
    lines = [
        f"# {query.symbol} corporate-action inspection",
        "",
        f"Result: {report['status']}. Historical availability: UNVERIFIED. "
        "Execution admission: false.",
        "",
        f"Issuer reference: {ISSUER_FACTS[query.symbol]['reference']}",
        "",
        "| Field | Issuer | Provider | Outcome |",
        "| --- | --- | --- | --- |",
    ]
    for item in report.get("comparison", {}).get("fields", []):
        lines.append(
            f"| {_display(item['field'])} | {_display(item.get('issuer', ''))} | "
            f"{_display(item.get('provider', ''))} | {_display(item['status'])} |"
        )
    if "error_code" in report:
        lines.extend(
            [
                "",
                f"Safe error: {_display(report['error_code'])}; "
                f"HTTP status: {_display(report['api_error_status'])}.",
            ]
        )
    lines.extend(
        [
            "",
            "Vendor processing, acquisition, declaration, ex-date and payment are separate "
            "facts. Missing fields were not inferred. Full action coverage and historical "
            "price-unit compatibility remain unverified.",
        ]
    )
    artifacts["report.md"] = ("\n".join(lines) + "\n").encode()
    # Final defense also covers imported metadata and unexpected exception text.
    client._credentials.guard_artifact(artifacts)

    def writer(staging: Path, identifier: str, generated: str) -> None:
        for name, data in artifacts.items():
            client._credentials.guard_artifact(data)
            path = staging / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(data)

    status = "failed" if report["status"] == "FAILED" else "complete"
    try:
        return (
            publish_report(
                output,
                set(artifacts),
                writer,
                status=status,
                artifact_guard=client._credentials.guard_artifact,
            )
            / "verification.json"
        )
    except (OSError, UnicodeError):
        raise VerificationError("report_publication_failed") from None


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--live",
        action="store_true",
        required=True,
        help="explicit bounded read-only network opt-in",
    )
    args = parser.parse_args()
    del args
    try:
        client = CorporateActionClient(load_credentials(), attempts=2, max_pages=3)
        blocked, failed = False, False
        for query in QUERIES:
            path = verify(
                query, client, Path("reports/corporate-action-verification"), blocked=blocked
            )
            report = json.loads(path.read_bytes())
            print(
                json.dumps(
                    {
                        "symbol": query.symbol,
                        "report": str(path),
                        "status": report["status"],
                        "http_error_status": report["api_error_status"],
                        "request_attempts": report["request_attempts"],
                    }
                )
            )
            blocked = blocked or report["api_error_status"] in (401, 403)
            failed = failed or report["status"] == "FAILED"
        return int(failed)
    except VerificationError as error:
        print(json.dumps({"status": "FAILED", "error_code": str(error)}))
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
