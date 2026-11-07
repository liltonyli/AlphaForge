"""Bounded SPY/SIP/raw daily-data verification, never execution-data admission."""

import argparse
import base64
import hashlib
import io
import json
import math
import subprocess
import time
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from datetime import UTC, date, datetime, timedelta
from datetime import time as day_time
from decimal import Decimal, DecimalException
from pathlib import Path
from urllib.error import HTTPError
from urllib.parse import quote, urlencode
from urllib.request import HTTPRedirectHandler, Request, build_opener
from zoneinfo import ZoneInfo

import exchange_calendars as xcals
import pandas as pd

from alphaforge.backtesting.publication import publish_report
from alphaforge.data.storage import software_versions
from alphaforge.data.validation import DataValidationError, expected_sessions, validate_daily

ENDPOINT = "https://data.alpaca.markets/v2/stocks/SPY/bars"
NEW_YORK = ZoneInfo("America/New_York")
MAX_BYTES = 2 * 1024 * 1024
MAX_NUMERIC_CHARS = 128
MAX_NUMERIC_DIGITS = 64
MAX_NUMERIC_EXPONENT = 1000
MAX_VOLUME = 2**63 - 1  # Exact, nonnegative signed-int64 shares in pandas/Parquet.


class VerificationError(ValueError):
    """Only fixed diagnostic codes/statuses; never carry response bodies or requests."""

    def __init__(self, code: str, status: int | None = None) -> None:
        super().__init__(code)
        self.status = status
        self.attempts = 0
        self.completed_pages = 0


class _AmbiguousJSON(ValueError):
    """A duplicate name makes a serialized object unsafe to inspect or persist."""


def _security_pairs(pairs: list[tuple[str, object]]) -> list[tuple[str, object]]:
    names = set()
    for name, _ in pairs:
        if name in names:
            raise _AmbiguousJSON
        names.add(name)
    return pairs  # Never discard a key/value before the security traversal.


def _decode_escape_content(text: str, *, strict: bool = True) -> str:
    """Decode JSON escape tokens in string contents, without wrapping ordinary quotes.

    This is inspection only: provider bytes and field values are never rewritten.
    Invalid escape representations cannot establish safety and fail closed.
    """
    decoded, index = [], 0
    while index < len(text):
        char = text[index]
        if char != "\\":
            decoded.append(char)
            index += 1
            continue
        if index + 1 == len(text):
            if strict:
                raise _AmbiguousJSON
            decoded.append(char)
            break
        code = text[index + 1]
        length = 6 if code == "u" else 2
        token = text[index : index + length]
        try:
            decoded.append(json.loads('"' + token + '"'))
        except (ValueError, UnicodeError):
            if strict:
                raise _AmbiguousJSON from None
            # Binary containers are searched, not asserted to be serialized JSON.
            decoded.append(char)
            index += 1
            continue
        index += length
    return "".join(decoded)


@dataclass(frozen=True)
class Credentials:
    key: str = field(repr=False)
    secret: str = field(repr=False)

    def __post_init__(self) -> None:
        for value in (self.key, self.secret):
            if (
                not isinstance(value, str)
                or not 8 <= len(value) <= 256
                or any(not 33 <= ord(c) <= 126 for c in value)
            ):
                raise VerificationError("invalid_local_credentials")

    def contains_secret(self, value: object) -> bool:
        """True for sensitive or ambiguous data; retain every decoded object pair."""
        variants = {
            variant
            for secret in (self.key, self.secret)
            for variant in (
                secret,
                quote(secret, safe=""),
                base64.b64encode(secret.encode()).decode(),
                json.dumps(secret)[1:-1],
            )
        }
        pending = [(value, 0, True)]
        while pending:
            item, depth, strict = pending.pop()
            if depth > 64:
                return True  # Cannot safely inspect an excessively nested/cyclic artifact.
            if isinstance(item, bytes):
                # Parquet is scanned for recoverable text without treating binary
                # control bytes/backslashes as a malformed JSON representation.
                strict = not (item.startswith(b"PAR1") and item.endswith(b"PAR1"))
                try:
                    item.decode("utf-8")
                except UnicodeError:
                    strict = False
                item = item.decode("utf-8", errors="replace")
            if isinstance(item, dict):
                pending.extend((v, depth + 1, strict) for pair in item.items() for v in pair)
            elif isinstance(item, (list, tuple)):
                pending.extend((v, depth + 1, strict) for v in item)
            elif isinstance(item, str):
                if any(variant in item for variant in variants):
                    return True
                serialized = item.lstrip().startswith(('"', "{", "["))
                if serialized:
                    try:
                        decoded = json.loads(
                            item,
                            object_pairs_hook=_security_pairs,
                            parse_int=lambda _: None,
                            parse_float=lambda _: None,
                        )
                    except _AmbiguousJSON:
                        return True
                    except (ValueError, UnicodeError):
                        # The primary response parser rejects malformed top-level JSON.
                        # Malformed nested serialized objects cannot safely be persisted.
                        if strict and depth > 0:
                            return True
                        continue
                    except RecursionError:
                        return True
                    pending.append((decoded, depth + 1, strict))
                elif "\\" in item:
                    try:
                        decoded = _decode_escape_content(item, strict=strict)
                    except _AmbiguousJSON:
                        return True
                    if decoded != item:
                        pending.append((decoded, depth + 1, strict))
        return False

    def guard_artifact(self, data: object) -> None:
        if self.contains_secret(data):
            raise VerificationError("sensitive_artifact_publication_rejected")


def load_credentials(path: Path = Path(".env")) -> Credentials:
    """Read only named assignments, without shell evaluation, expansion or logging."""
    if path.resolve() != (Path.cwd() / ".env").resolve() or path.is_symlink():
        raise VerificationError("credentials_require_project_env")
    try:
        ignored = subprocess.run(
            ["git", "check-ignore", "-q", "--", str(path)],
            capture_output=True,
            timeout=5,
        )
        if ignored.returncode != 0:
            raise VerificationError("credentials_file_not_ignored")
        values = {}
        for line in path.read_text(encoding="utf-8").splitlines():
            name, separator, value = line.strip().removeprefix("export ").partition("=")
            if separator and name.strip() in {"ALPACA_API_KEY", "ALPACA_SECRET_KEY"}:
                name, value = name.strip(), value.strip()
                if name in values:
                    raise VerificationError("duplicate_local_credentials")
                if value[:1] in {"'", '"'} and value[-1:] == value[:1]:
                    value = value[1:-1]
                values[name] = value
        return Credentials(values.get("ALPACA_API_KEY", ""), values.get("ALPACA_SECRET_KEY", ""))
    except VerificationError:
        raise
    except (OSError, UnicodeError, subprocess.SubprocessError):
        raise VerificationError("credentials_unavailable") from None


@dataclass(frozen=True)
class Query:
    start: str
    end: str  # local exclusive civil bound
    symbol: str = "SPY"
    timeframe: str = "1Day"
    feed: str = "sip"
    adjustment: str = "raw"

    def __post_init__(self) -> None:
        if (self.symbol, self.timeframe, self.feed, self.adjustment) != (
            "SPY",
            "1Day",
            "sip",
            "raw",
        ):
            raise VerificationError("only_SPY_1Day_sip_raw_supported")
        try:
            first, last = date.fromisoformat(self.start), date.fromisoformat(self.end)
            if (first.isoformat(), last.isoformat()) != (self.start, self.end):
                raise ValueError
            if not 0 < (last - first).days <= 31:
                raise ValueError
            expected_sessions(self.start, self.end)
        except (ValueError, TypeError):
            raise VerificationError("invalid_interval_require_1_to_31_days_with_sessions") from None

    def parameters(self) -> dict[str, str]:
        first = datetime.combine(date.fromisoformat(self.start), day_time(), NEW_YORK)
        last = datetime.combine(date.fromisoformat(self.end), day_time(), NEW_YORK)
        return {
            "timeframe": "1Day",
            "feed": "sip",
            "adjustment": "raw",
            "currency": "USD",
            "start": first.isoformat(),
            "end": (last - timedelta(microseconds=1)).isoformat(),
            "sort": "asc",
            "limit": "1000",
            "asof": "-",
        }


@dataclass(frozen=True)
class Reply:
    status: int
    body: bytes = field(repr=False)
    retry_after: str | None = None


class _NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None  # Never forward authentication to another URL, including same-host redirects.


def _http_get(url: str, credentials: Credentials, timeout: float) -> Reply:
    request = Request(
        url,
        headers={
            "APCA-API-KEY-ID": credentials.key,
            "APCA-API-SECRET-KEY": credentials.secret,
            "Accept": "application/json",
            "User-Agent": "AlphaForge-verification/0.1",
        },
        method="GET",
    )
    try:
        with build_opener(_NoRedirect()).open(request, timeout=timeout) as response:
            return Reply(response.status, response.read(MAX_BYTES + 1))
    except HTTPError as error:
        try:
            # Bodies, URLs, reason strings and other headers are deliberately discarded.
            return Reply(
                error.code, b"", error.headers.get("Retry-After") if error.headers else None
            )
        finally:
            error.close()


def _object(pairs: list[tuple[str, object]]) -> dict:
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError
        result[key] = value
    return result


def _invalid_constant(value: str) -> None:
    raise ValueError


def _decimal(token: str) -> Decimal:
    """Bound untrusted numeric tokens before any binary-float conversion."""
    if len(token) > MAX_NUMERIC_CHARS:
        raise ValueError
    value = Decimal(token)
    if not value.is_finite():
        raise ValueError
    parts = value.as_tuple()
    if (
        len(parts.digits) > MAX_NUMERIC_DIGITS
        or abs(parts.exponent) > MAX_NUMERIC_EXPONENT
        or abs(value.adjusted()) > MAX_NUMERIC_EXPONENT
    ):
        raise ValueError
    return value


def _integer(token: str) -> int:
    if len(token.removeprefix("-")) > MAX_NUMERIC_DIGITS:
        raise ValueError
    return int(token)


def _volume(value: object) -> int:
    """Validate original JSON units; never infer an integer from a rounded float."""
    if type(value) not in (int, Decimal):
        raise ValueError
    if isinstance(value, Decimal) and not value.is_finite():
        raise ValueError
    if not 0 <= value <= MAX_VOLUME:
        raise ValueError
    shares = int(value)
    if value != shares:
        raise ValueError
    return shares


def _parse(body: bytes, credentials: Credentials) -> dict:
    if len(body) > MAX_BYTES:
        raise VerificationError("response_too_large")
    if credentials.contains_secret(body):
        raise VerificationError("sensitive_response_rejected")
    try:
        result = json.loads(
            body.decode("utf-8"),
            object_pairs_hook=_object,
            parse_float=_decimal,
            parse_int=_integer,
            parse_constant=_invalid_constant,
        )
        if not isinstance(result, dict):
            raise ValueError
        # Detect secrets even when JSON unicode escaping hid them in the wire bytes.
        if credentials.contains_secret(result):
            raise VerificationError("sensitive_response_rejected")
        if result.get("symbol") != "SPY" or not isinstance(result.get("bars"), list):
            raise ValueError
        for name, expected in (
            ("feed", "sip"),
            ("adjustment", "raw"),
            ("timeframe", "1Day"),
            ("currency", "USD"),
        ):
            if name in result and result[name] != expected:
                raise VerificationError("response_convention_mismatch")
        if "adjusted" in result and result["adjusted"] is not False:
            raise VerificationError("response_convention_mismatch")
        token = result.get("next_page_token")
        if token is not None and (
            not isinstance(token, str)
            or not 0 < len(token) <= 4096
            or any(ord(c) < 33 or ord(c) > 126 for c in token)
        ):
            raise ValueError
        return result
    except VerificationError:
        raise
    except (ValueError, UnicodeError, TypeError, RecursionError, DecimalException, OverflowError):
        raise VerificationError("invalid_json_or_response_schema") from None


@dataclass(frozen=True)
class Page:
    body: bytes = field(repr=False)
    acquired_at_utc: str
    parameters: Mapping[str, str]


@dataclass(frozen=True)
class Download:
    pages: tuple[Page, ...]
    bars: tuple[dict, ...] = field(repr=False)
    attempts: int
    completion: Mapping[str, object] = field(default_factory=dict)


class HistoricalClient:
    def __init__(
        self,
        credentials: Credentials,
        *,
        timeout: float = 10,
        attempts: int = 2,
        max_pages: int = 5,
        transport: Callable[[str, Credentials, float], Reply] = _http_get,
        sleep: Callable[[float], None] = time.sleep,
        clock: Callable[[], datetime] = lambda: datetime.now(UTC),
    ) -> None:
        if (
            not math.isfinite(timeout)
            or not 0 < timeout <= 30
            or type(attempts) is not int
            or not 1 <= attempts <= 3
            or type(max_pages) is not int
            or not 1 <= max_pages <= 10
        ):
            raise VerificationError("invalid_client_bounds")
        self._credentials = credentials
        self.timeout, self.attempts, self.max_pages = timeout, attempts, max_pages
        self._transport, self._sleep, self._clock = transport, sleep, clock

    def _now(self) -> datetime:
        now = self._clock()
        if not isinstance(now, datetime) or now.tzinfo is None or now.utcoffset() is None:
            raise VerificationError("aware_clock_required")
        return now.astimezone(UTC)

    def fetch(self, query: Query) -> Download:
        # XNYS close and the vendor's New York daily bucket are separate bounds.
        now = self._now()
        last = expected_sessions(query.start, query.end)[-1]
        calendar = xcals.get_calendar(
            "XNYS", start=query.start, end=date.fromisoformat(query.end) + timedelta(days=7)
        )
        scheduled_close = calendar.session_close(last).to_pydatetime()
        bucket_end = datetime.combine(last.date() + timedelta(days=1), day_time(), NEW_YORK)
        if now < scheduled_close:
            raise VerificationError("interval_has_incomplete_session")
        if now < bucket_end:
            raise VerificationError("daily_bucket_incomplete")
        completion = {
            "checked_at_utc": now.isoformat(),
            "last_session": last.date().isoformat(),
            "scheduled_close_utc": scheduled_close.astimezone(UTC).isoformat(),
            "daily_bucket_end_utc": bucket_end.astimezone(UTC).isoformat(),
            "scheduled_session_complete": True,
            "daily_bucket_elapsed": True,
            "vendor_finalization": "unverified",
            "final_completeness": False,
        }
        pages, bars, seen = [], [], set()
        token = None
        attempts = 0
        try:
            for _ in range(self.max_pages):
                params = query.parameters()
                if token is not None:
                    params["page_token"] = token
                url = ENDPOINT + "?" + urlencode(params)
                for retry in range(self.attempts):
                    attempts += 1
                    try:
                        reply = self._transport(url, self._credentials, self.timeout)
                    except Exception:
                        # Network stacks can include authenticated request details
                        # in arbitrary exception messages. Never propagate them.
                        reply = Reply(0, b"")
                    if reply.status == 200:
                        break
                    code = {
                        0: "network_failure",
                        401: "invalid_credentials",
                        403: "access_denied",
                        429: "rate_limited",
                    }.get(reply.status, "http_failure")
                    if (
                        reply.status not in {0, 429, 500, 502, 503, 504}
                        or retry + 1 == self.attempts
                    ):
                        raise VerificationError(code, reply.status or None)
                    delay = 0.25 * 2**retry
                    if reply.status == 429 and reply.retry_after is not None:
                        try:
                            delay = float(reply.retry_after)
                        except (ValueError, TypeError):
                            raise VerificationError("rate_limited_retry_later", 429) from None
                        if not math.isfinite(delay) or not 0 <= delay <= 5:
                            raise VerificationError("rate_limited_retry_later", 429)
                    self._sleep(delay)
                parsed = _parse(reply.body, self._credentials)
                pages.append(Page(reply.body, self._now().isoformat(), params))
                bars.extend(parsed["bars"])
                token = parsed.get("next_page_token")
                if token is None:
                    return Download(tuple(pages), tuple(bars), attempts, completion)
                if token in seen:
                    raise VerificationError("pagination_token_repeated")
                seen.add(token)
            raise VerificationError("pagination_limit_incomplete")
        except VerificationError as error:
            error.attempts, error.completed_pages = attempts, len(pages)
            raise


def normalize(download: Download, query: Query) -> tuple[pd.DataFrame, dict]:
    if not download.bars:
        raise VerificationError("empty_data")
    rows = []
    try:
        for bar in download.bars:
            if not isinstance(bar, dict) or not isinstance(bar.get("t"), str):
                raise ValueError
            timestamp = pd.Timestamp(bar["t"])
            if pd.isna(timestamp) or timestamp.tzinfo is None:
                raise ValueError
            local = timestamp.tz_convert(NEW_YORK)
            if local != local.normalize():
                raise VerificationError("daily_timestamp_not_new_york_midnight")
            values = [bar[key] for key in ("o", "h", "l", "c")]
            if any(type(v) not in (int, float, Decimal) for v in values):
                raise ValueError
            rows.append(
                {
                    "date": local.tz_localize(None),
                    "symbol": "SPY",
                    "source_timestamp": bar["t"],
                    **dict(
                        zip(
                            ("open", "high", "low", "close"),
                            map(float, values),
                            strict=True,
                        )
                    ),
                    "volume": _volume(bar["v"]),
                }
            )
        frame = pd.DataFrame(rows)
        frame["volume"] = frame["volume"].astype("int64")
        # Structural validator view only: these are NOT supplied action observations.
        # The exported prototype frame deliberately lacks execution/action columns.
        view = frame.assign(
            adj_close=frame.close, dividends=0.0, stock_splits=0.0, capital_gains=0.0
        )
        validation = validate_daily(view, "SPY", query.start, query.end)
        return frame, {
            "rows": validation["rows"],
            "first_session": validation["first_session"],
            "last_session": validation["last_session"],
            "expected_sessions": validation["expected_sessions"],
            "missing_sessions": validation["missing_sessions"],
            "duplicate_sessions": validation["duplicate_sessions"],
            "calendar": "XNYS",
            "structural_validation": "passed",
            "timestamp_semantics": "New York midnight daily bucket labels, not execution instants",
        }
    except VerificationError:
        raise
    except (ValueError, TypeError, KeyError, OverflowError, DecimalException, DataValidationError):
        raise VerificationError("invalid_market_data_or_session_coverage") from None


def _code_identity() -> dict:
    try:
        commit = subprocess.run(
            ["git", "rev-parse", "HEAD"], capture_output=True, check=True, text=True, timeout=5
        ).stdout.strip()
        status = subprocess.run(
            ["git", "status", "--porcelain=v1"], capture_output=True, check=True, timeout=5
        ).stdout
        return {
            "commit": commit,
            "dirty": bool(status),
            "prototype_source_sha256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
        }
    except (OSError, subprocess.SubprocessError):
        return {"commit": None, "dirty": None}


def verify(query: Query, client: HistoricalClient, output: Path) -> Path:
    report = {
        "provider": "Alpaca Market Data",
        "endpoint": ENDPOINT,
        "symbol": "SPY",
        "timeframe": "1Day",
        "feed": "sip",
        "adjustment": "raw",
        "currency": "USD",
        "local_interval": {"start": query.start, "end_exclusive": query.end},
        "api_interval": query.parameters(),
        "api_end_semantics": "inclusive",
        "report_generated_at_utc": datetime.now(UTC).isoformat(),
        "git": _code_identity(),
        "software": software_versions(),
        "execution_admission": False,
        "vendor_finalization": "unverified",
        "final_completeness": False,
        "corporate_actions": "not requested; unknown, never inferred from bars",
        "independent_price_verification": "pending; HTTP success/hashes do not authenticate prices",
        "price_convention": "raw requested; not independently authenticated",
        "field_limitations": "no historical publication time or opening auction guarantee",
        "request_attempts": 0,
        "pagination_count": 0,
        "api_error_status": None,
    }
    artifacts: dict[str, bytes] = {}
    try:
        download = client.fetch(query)
        report.update(request_attempts=download.attempts, pagination_count=len(download.pages))
        report["bar_completion"] = dict(download.completion)
        report["pages"] = []
        for index, page in enumerate(download.pages, 1):
            name = f"raw/page-{index:03d}.json"
            artifacts[name] = page.body
            report["pages"].append(
                {
                    "path": name,
                    "acquired_at_utc": page.acquired_at_utc,
                    "request_parameters": dict(page.parameters),
                    "raw_response_sha256": hashlib.sha256(page.body).hexdigest(),
                }
            )
        report["returned_timestamps"] = [
            bar.get("t") if isinstance(bar, dict) and isinstance(bar.get("t"), str) else None
            for bar in download.bars
        ]
        report["acquired_at_utc"] = download.pages[-1].acquired_at_utc
        frame, validation = normalize(download, query)
        stream = io.BytesIO()
        frame.to_parquet(stream, index=False)
        artifacts["normalized.parquet"] = stream.getvalue()
        report["normalized_dataset_sha256"] = hashlib.sha256(stream.getvalue()).hexdigest()
        report["validation"] = validation
        report["status"] = "structurally_valid_unverified_prices"
    except VerificationError as error:
        report["status"] = "empty_data" if str(error) == "empty_data" else "verification_failed"
        report["error_code"], report["api_error_status"] = str(error), error.status
        if not report["request_attempts"]:
            report.update(request_attempts=error.attempts, pagination_count=error.completed_pages)
    artifacts["verification.json"] = (json.dumps(report, indent=2, allow_nan=False) + "\n").encode()
    client._credentials.guard_artifact(artifacts)

    def writer(staging: Path, identifier: str, generated: str) -> None:
        for name, data in artifacts.items():
            client._credentials.guard_artifact(data)
            path = staging / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(data)

    status = "complete" if report["status"] == "structurally_valid_unverified_prices" else "failed"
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
    parser.add_argument("--start", default="2026-06-01")
    parser.add_argument("--end", default="2026-06-06", help="exclusive New York civil-date bound")
    args = parser.parse_args()
    try:
        query = Query(args.start, args.end)
        client = HistoricalClient(load_credentials())
        result = verify(query, client, Path("reports/alpaca-validation"))
        report = json.loads(result.read_text())
        print(
            json.dumps(
                {
                    "report": str(result),
                    "status": report["status"],
                    "api_error_status": report["api_error_status"],
                }
            )
        )
        return 0 if report["status"] == "structurally_valid_unverified_prices" else 1
    except VerificationError as error:
        print(
            json.dumps(
                {
                    "status": "verification_failed",
                    "error_code": str(error),
                    "api_error_status": error.status,
                }
            )
        )
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
