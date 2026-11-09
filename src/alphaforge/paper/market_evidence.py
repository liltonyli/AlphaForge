"""Narrow GET captures mapped to existing readiness evidence; never authority."""

import hashlib
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from enum import StrEnum
from typing import Protocol
from urllib.parse import urlencode
from uuid import UUID
from zoneinfo import ZoneInfo

import exchange_calendars as xcals

from alphaforge.paper.alpaca_readonly import (
    PAPER_HOST,
    AlpacaPaperReadOnly,
    _authorize,
    _get_https,
    _response,
)
from alphaforge.paper.readiness_models import (
    AssetEvidence,
    EvidenceKind,
    EvidenceStamp,
    QuotationEvidence,
    SessionClockBasis,
    SessionEvidence,
)
from alphaforge.paper.readonly_models import (
    SYMBOLS,
    PaperReadConfig,
    ReadErrorCode,
    ReadOnlyError,
    check,
    decimal_value,
    identity,
    timestamp,
    timestamp_ns,
)

DATA_HOST = "data.alpaca.markets"


class MarketEndpoint(StrEnum):
    ASSET = "asset"
    QUOTATION = "quotation"
    SESSION = "session"


class QuoteFeed(StrEnum):
    SIP = "sip"
    IEX = "iex"
    DELAYED_SIP = "delayed_sip"


@dataclass(frozen=True)
class MarketRequest:
    endpoint: MarketEndpoint
    symbol: str
    feed: QuoteFeed | None = None
    method: str = "GET"

    def __post_init__(self):
        check(
            type(self.endpoint) is MarketEndpoint and self.method == "GET", ReadErrorCode.FORBIDDEN
        )
        check(type(self.symbol) is str and self.symbol in SYMBOLS, ReadErrorCode.UNSUPPORTED)
        check(
            type(self.feed) is QuoteFeed
            if self.endpoint is MarketEndpoint.QUOTATION
            else self.feed is None,
            ReadErrorCode.FORBIDDEN,
        )

    @property
    def host(self) -> str:
        return DATA_HOST if self.endpoint is MarketEndpoint.QUOTATION else PAPER_HOST

    @property
    def path(self) -> str:
        if self.endpoint is MarketEndpoint.ASSET:
            return "/v2/assets/" + self.symbol
        if self.endpoint is MarketEndpoint.SESSION:
            return "/v2/clock"
        return "/v2/stocks/" + self.symbol + "/quotes/latest"

    def parameters(self) -> dict[str, str]:
        return {"feed": self.feed.value, "currency": "USD"} if self.feed is not None else {}


class MarketTransport(Protocol):
    """Trusted fake injection only; arbitrary Python is not sandboxed."""

    def get(self, request: MarketRequest, config: PaperReadConfig) -> tuple[int, bytes]: ...


def _wire(request: MarketRequest, config: PaperReadConfig, *, quote: bool):
    check(type(request) is MarketRequest, ReadErrorCode.FORBIDDEN)
    request.__post_init__()
    check((request.endpoint is MarketEndpoint.QUOTATION) is quote, ReadErrorCode.FORBIDDEN)
    check(type(config) is PaperReadConfig, ReadErrorCode.CONFIGURATION)
    config.__post_init__()
    _authorize(config)
    params = request.parameters()
    return _get_https(
        DATA_HOST if quote else PAPER_HOST,
        request.path + ("?" + urlencode(params) if params else ""),
        config,
    )


class PaperEvidenceHTTP:
    def get(self, request: MarketRequest, config: PaperReadConfig) -> tuple[int, bytes]:
        return _wire(request, config, quote=False)


class MarketDataHTTP:
    def get(self, request: MarketRequest, config: PaperReadConfig) -> tuple[int, bytes]:
        return _wire(request, config, quote=True)


@dataclass(frozen=True, repr=False)
class MarketCapture:
    """In-memory acquisition metadata, not a new readiness or authentication model.

    Broker strings retain nanoseconds; datetime readiness projections floor to
    microseconds. The stamp hash binds bytes only. Requests bind feed/currency choices.
    """

    request: MarketRequest
    evidence: AssetEvidence | QuotationEvidence | SessionEvidence
    original_timestamps: tuple[tuple[str, str | None], ...]
    clock_basis: SessionClockBasis

    def timestamp_ns(self, name: str) -> int | None:
        value = dict(self.original_timestamps)[name]
        return None if value is None else timestamp_ns(value)


def _optional_number(value):
    return None if value is None else decimal_value(value, positive=True)


def _times(data: dict, fields: tuple[str, ...]):
    values = tuple((name, data.get(name)) for name in fields)
    for _, value in values:
        if value is not None:
            timestamp_ns(value)
    return values


class MarketEvidenceClient:
    """One assessment symbol; explicit feed; default disabled, unverified clocks.

    The same approved runtime credentials are scoped to separate fixed transports.
    A 403 is terminal for the read, with no alternate feed or credential fallback.
    """

    def __init__(
        self,
        symbol: str,
        feed: QuoteFeed,
        config: PaperReadConfig | None = None,
        *,
        clock_basis: SessionClockBasis = SessionClockBasis.UNVERIFIED,
        paper_transport: MarketTransport | None = None,
        quote_transport: MarketTransport | None = None,
        clock: Callable[[], datetime] = lambda: datetime.now(UTC),
    ):
        MarketRequest(MarketEndpoint.QUOTATION, symbol, feed)
        check(type(clock_basis) is SessionClockBasis, ReadErrorCode.CONFIGURATION)
        self.symbol, self.feed, self.clock_basis = symbol, feed, clock_basis
        self._config = PaperReadConfig() if config is None else config
        # Reuse the monotonic, UTC acquisition clock validator without calling its GETs.
        self._clock = AlpacaPaperReadOnly(self._config, clock=clock)
        self._paper, self._quote = paper_transport, quote_transport

    def _read(self, endpoint: MarketEndpoint) -> MarketCapture:
        _authorize(self._config)
        self._config.__post_init__()
        request = MarketRequest(
            endpoint, self.symbol, self.feed if endpoint is MarketEndpoint.QUOTATION else None
        )
        start = self._clock._now()
        try:
            transport = (
                (self._quote if self._quote is not None else MarketDataHTTP())
                if endpoint is MarketEndpoint.QUOTATION
                else (self._paper if self._paper is not None else PaperEvidenceHTTP())
            )
            status, body = transport.get(request, self._config)
            data = _response(status, body, self._config.credentials)
            end = self._clock._now()
            check(type(data) is dict)
            stamp = EvidenceStamp(
                EvidenceKind.IMPORTED_UNVERIFIED,
                "alpaca-market-data" if endpoint is MarketEndpoint.QUOTATION else "alpaca-paper",
                "https://" + request.host + request.path,
                start,
                end,
                hashlib.sha256(body).hexdigest(),
            )
            if endpoint is MarketEndpoint.ASSET:
                check(data.get("symbol") == self.symbol, ReadErrorCode.IDENTITY)
                asset_id = data.get("id")
                if asset_id is not None:
                    identity(asset_id)
                    check(UUID(asset_id).int != 0, ReadErrorCode.IDENTITY)
                check(data.get("class") in (None, "us_equity"), ReadErrorCode.UNSUPPORTED)
                value = AssetEvidence(
                    self.symbol,
                    asset_id,
                    data.get("class"),
                    data.get("currency"),
                    data.get("status"),
                    data.get("tradable"),
                    _optional_number(data.get("price_increment")),
                    stamp,
                )
                times = ()
            elif endpoint is MarketEndpoint.QUOTATION:
                check(data.get("symbol") == self.symbol, ReadErrorCode.IDENTITY)
                check(data.get("feed", self.feed.value) == self.feed.value, ReadErrorCode.DATA)
                check(data.get("currency", "USD") == "USD", ReadErrorCode.UNSUPPORTED)
                quote = data["quote"]
                check(type(quote) is dict)
                times = _times(quote, ("t",))
                t = quote.get("t")
                # Cross-domain ordering is conditional, never inferred from TLS or a timestamp.
                compatible = (
                    self.clock_basis is SessionClockBasis.ACQUISITION_UTC
                    and t is not None
                    and timestamp_ns(t) <= timestamp_ns(end)
                )
                value = QuotationEvidence(
                    self.symbol,
                    _optional_number(quote.get("bp")),
                    _optional_number(quote.get("ap")),
                    timestamp(t) if compatible else None,
                    self.feed.value,
                    self.feed is QuoteFeed.DELAYED_SIP,
                    "unadjusted_current_quote",
                    stamp,
                )
            else:
                times = _times(data, ("timestamp", "next_open", "next_close"))
                value = self._session(data, stamp)
            return MarketCapture(request, value, times, self.clock_basis)
        except ReadOnlyError:
            raise
        except TimeoutError:
            raise ReadOnlyError(ReadErrorCode.TIMEOUT) from None
        except Exception:
            raise ReadOnlyError(ReadErrorCode.DATA) from None

    def _session(self, data: dict, stamp: EvidenceStamp) -> SessionEvidence:
        t, next_open, next_close = (data.get(k) for k in ("timestamp", "next_open", "next_close"))
        is_open = data.get("is_open")
        check(is_open is None or type(is_open) is bool)
        point = timestamp(t) if t is not None else stamp.completed_at
        day = point.astimezone(ZoneInfo("America/New_York")).date()
        calendar = xcals.get_calendar(
            "XNYS", start=day - timedelta(days=7), end=day + timedelta(days=14)
        )
        # A weekend end bound may lie after the last session in a bounded calendar.
        sessions = calendar.sessions_in_range(day.isoformat(), calendar.last_session)
        opens, closes = None, None
        if calendar.is_session(day.isoformat()):
            opens = calendar.session_open(day.isoformat()).to_pydatetime()
            closes = calendar.session_close(day.isoformat()).to_pydatetime()
        if t is not None:
            n = timestamp_ns(t)
            if is_open is not None:
                expected = opens is not None and timestamp_ns(opens) <= n < timestamp_ns(closes)
                check(is_open == expected)
            for supplied, getter in (
                (next_open, calendar.session_open),
                (next_close, calendar.session_close),
            ):
                if supplied is not None:
                    candidates = [getter(s).to_pydatetime() for s in sessions]
                    expected = next(x for x in candidates if timestamp_ns(x) > n)
                    check(timestamp_ns(supplied) == timestamp_ns(expected))
        compatible = (
            self.clock_basis is SessionClockBasis.ACQUISITION_UTC
            and all(v is not None for v in (t, next_open, next_close))
            and timestamp_ns(stamp.started_at)
            <= timestamp_ns(t)
            <= timestamp_ns(stamp.completed_at)
        )
        return SessionEvidence(
            day.isoformat(),
            opens,
            closes,
            is_open,
            stamp,
            timestamp(t) if compatible else None,
            SessionClockBasis.ACQUISITION_UTC if compatible else SessionClockBasis.UNVERIFIED,
        )

    def read_asset(self) -> MarketCapture:
        return self._read(MarketEndpoint.ASSET)

    def read_quotation(self) -> MarketCapture:
        return self._read(MarketEndpoint.QUOTATION)

    def read_session(self) -> MarketCapture:
        return self._read(MarketEndpoint.SESSION)
