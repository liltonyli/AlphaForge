"""Tony's live-scoped GET acquisition and direct Bridge consumer; never a permit.

Production owns its exact real GET transport. Tests may monkeypatch trusted Python,
but no public transport/client/report/source substitution interface exists.
"""

import os
from copy import deepcopy
from dataclasses import dataclass, replace
from datetime import UTC, datetime, timedelta
from hashlib import sha256
from threading import current_thread
from time import monotonic_ns
from zoneinfo import ZoneInfo

from alphaforge.paper.alpaca_readonly import (
    MAX_RESPONSE_BYTES,
    PAPER_HOST,
    AlpacaPaperReadOnly,
    PaperHTTPTransport,
)
from alphaforge.paper.evidence_bridge import (
    PaperEvidenceInputs,
    PaperEvidenceReport,
    bridge_paper_observations,
    observation_fingerprint,
)
from alphaforge.paper.financial_admission import validate_contract
from alphaforge.paper.financial_evidence import FeePolicy, IndependentReview, ReviewedSource
from alphaforge.paper.market_evidence import (
    MarketCapture,
    MarketDataHTTP,
    MarketEndpoint,
    MarketEvidenceClient,
    MarketRequest,
    PaperEvidenceHTTP,
    QuoteFeed,
)
from alphaforge.paper.paper_spending_cap import (
    ACTIVITY_COVERAGE,
    PaperActivityCoverage,
    PaperSpendingInputs,
    PaperSpendingPolicy,
    PaperSpendingReport,
    assess_paper_spending_cap,
    spending_policy_fingerprint,
)
from alphaforge.paper.readiness_models import (
    EvidenceKind,
    EvidenceStamp,
    LocalReadinessEvidence,
    ReadinessOutcome,
    ReadinessPolicy,
    ReadinessRequest,
    SessionClockBasis,
    SessionEvidence,
)
from alphaforge.paper.readonly_models import (
    ActivityView,
    Endpoint,
    Observation,
    OrderSelection,
    OrdersQuery,
    PaperReadConfig,
    ReadErrorCode,
    ReadOnlyError,
    ReadRequest,
    check,
    timestamp_ns,
)
from alphaforge.paper.reconciliation import _hash
from alphaforge.paper.reconciliation_models import RemoteSnapshot
from alphaforge.paper.recovery_get import ControlledRecoveryGET, _ns
from alphaforge.paper.recovery_get_models import _shape, date
from alphaforge.verification.alpaca import Credentials


def _utc_now() -> datetime:
    return datetime.now(UTC)


@dataclass(frozen=True, repr=False)
class _Receipt:
    request: ReadRequest
    started_at: datetime
    completed_at: datetime
    started_ns: int
    completed_ns: int
    status: int
    body: bytes


@dataclass(frozen=True, repr=False)
class _MarketReceipt:
    request: MarketRequest
    started_at: datetime
    completed_at: datetime
    started_ns: int
    completed_ns: int
    status: int
    body: bytes


@dataclass(frozen=True, repr=False)
class _MarketOriginal:
    """Immutable acquisition facts, detached from replay receipts and projections."""

    request: MarketRequest
    host: str
    path: str
    query: tuple[tuple[str, str], ...]
    started: tuple[datetime, int, int]
    completed: tuple[datetime, int, int]
    status: int
    body: bytes


@dataclass(frozen=True, repr=False)
class _ReadOriginal:
    request_facts: tuple
    started: tuple[datetime, int, int]
    completed: tuple[datetime, int, int]
    status: int
    body: bytes


def _read_facts(request: ReadRequest) -> tuple:
    """Detached value facts of the exact fixed-origin request at acquisition."""
    validate_contract(request, ReadRequest)
    return (
        request.method,
        "https://" + PAPER_HOST,
        request.endpoint.value,
        tuple(sorted(request.parameters().items())),
        request.activity_after,
        request.activity_until,
        request.cursor,
        request.limit,
    )


class _Capture:
    def __init__(self, owner):
        self.owner = owner

    def get(self, request, config):
        return self.owner._get(request, config)


class _MarketCapture:
    def __init__(self, owner):
        self.owner = owner

    def get(self, request, config):
        return self.owner._get_market(request, config)


class _Replay:
    """Private pure parser replay of session-owned bytes, never another GET."""

    def __init__(self, receipts, acquisitions, *, market=False):
        check(len(receipts) == len(acquisitions), ReadErrorCode.DATA)
        self.receipts, self.acquisitions, self.cursor = receipts, acquisitions, 0
        self.market = market

    def get(self, request, config):
        check(self.cursor < len(self.receipts), ReadErrorCode.PAGINATION)
        receipt = self.receipts[self.cursor]
        _shape(receipt, _MarketReceipt if self.market else _Receipt)
        capture = self.acquisitions[self.cursor]
        check(type(capture) is tuple and len(capture) == 3)
        original_request, start, end = capture
        for sample in (start, end):
            check(type(sample) is tuple and len(sample) == 3)
            date(sample[0])
            check(all(type(ns) is int and 0 <= ns < 2**63 for ns in sample[1:]))
        date(receipt.started_at)
        date(receipt.completed_at)
        check(
            all(
                type(ns) is int and 0 <= ns < 2**63
                for ns in (receipt.started_ns, receipt.completed_ns)
            )
        )
        check(start[0] <= end[0] and start[1] <= start[2] <= end[1] <= end[2], ReadErrorCode.CLOCK)
        if self.market:
            for value in (request, original_request, receipt.request):
                _shape(value, MarketRequest)
                value.__post_init__()
        else:
            validate_contract(original_request, ReadRequest)
            validate_contract(receipt.request, ReadRequest)
        check(request == receipt.request == original_request, ReadErrorCode.FORBIDDEN)
        check(
            (receipt.started_at, receipt.completed_at, receipt.started_ns, receipt.completed_ns)
            == (start[0], end[0], start[1], end[2]),
            ReadErrorCode.CLOCK,
        )
        self.cursor += 1
        return receipt.status, receipt.body


class SingleMacPaperGETSession:
    """One process/thread, one collection and one identity-handle consumption.

    Default is OFFLINE and never inspects config, clocks or credentials. Explicit
    opt-in is GET consent only; supplied Credentials must come from the existing
    approved local loader. No registry or authenticated EvidenceKind is introduced.
    """

    def __init__(
        self,
        config: PaperReadConfig | None = None,
        request: ReadinessRequest | None = None,
        policy: ReadinessPolicy | None = None,
        *,
        allow_paper_get: bool = False,
        market_feed: QuoteFeed | None = None,
        activity_after: datetime | None = None,
    ):
        check(type(allow_paper_get) is bool, ReadErrorCode.CONFIGURATION)
        check(market_feed is None or type(market_feed) is QuoteFeed, ReadErrorCode.CONFIGURATION)
        if activity_after is not None:
            date(activity_after)
        self._process_id, self._thread = os.getpid(), current_thread()
        self._enabled = allow_paper_get
        self._used = self._busy = self._consumed = self._revoked = False
        self._collecting = False
        self._handle = self._remote = self._config = self._request = self._policy = None
        self._credentials = self._context = self._binding = self._began = self._start = (
            self._last
        ) = None
        self._receipts, self._ticks = [], []
        self._tick_facts = ()
        self._acquisitions = []
        self._read_originals = ()
        self._activity_after = activity_after
        self._activity_until = None
        self._activities = None
        self._market_feed = market_feed
        self._market_captures = None
        self._market_receipts, self._market_ticks, self._market_acquisitions = [], [], []
        self._market_originals, self._market_tick_facts = (), ()
        self._clock, self._mono = _utc_now, monotonic_ns
        if not allow_paper_get:
            return
        self._owner()
        _shape(config, PaperReadConfig)
        _shape(config.credentials, Credentials)
        check(type(config.credentials.key) is str and type(config.credentials.secret) is str)
        config.__post_init__()
        check(config.enabled and config.account_id is not None, ReadErrorCode.CONFIGURATION)
        check(config.max_pages <= 10, ReadErrorCode.CONFIGURATION)
        validate_contract(request, ReadinessRequest)
        validate_contract(policy, ReadinessPolicy)
        date(request.deadline)
        check(request.expected_account_id == config.account_id, ReadErrorCode.IDENTITY)
        check(policy.limits.max_state_age <= timedelta(minutes=5), ReadErrorCode.CONFIGURATION)
        self._config = replace(
            config, credentials=Credentials(config.credentials.key, config.credentials.secret)
        )
        self._request, self._policy = deepcopy(request), deepcopy(policy)
        self._credentials = self._config.credentials
        self._context = (self._config.account_id, self._credentials.key, self._credentials.secret)
        self._binding = _hash((self._request, self._policy))
        self._http = PaperHTTPTransport()
        if market_feed is not None:
            self._paper_market_http = PaperEvidenceHTTP()
            self._quote_http = MarketDataHTTP()
        self._began = self._sample()
        self._activity_until = self._began[0] if activity_after is not None else None
        if activity_after is not None:
            check(activity_after < self._began[0], ReadErrorCode.CONFIGURATION)
            check(self._began[0] - activity_after <= timedelta(days=1), ReadErrorCode.CONFIGURATION)
        self._expiry = min(self._request.deadline, self._began[0] + self._policy.readiness_ttl)
        self._live(self._began)

    def __copy__(self):
        raise TypeError("GET sessions require explicit local initialization")

    def __deepcopy__(self, memo):
        raise TypeError("GET sessions require explicit local initialization")

    def __reduce_ex__(self, protocol):
        raise TypeError("GET sessions cannot be serialized")

    def __reduce__(self):
        raise TypeError("GET sessions cannot be serialized")

    def _owned(self) -> bool:
        # Reuse PR #33's PID and exact supported Thread-instance/liveness rules.
        return (
            type(self) is SingleMacPaperGETSession
            and ControlledRecoveryGET._same_process(self)
            and ControlledRecoveryGET._same_thread(self)
        )

    def _owner(self) -> None:
        check(self._owned(), ReadErrorCode.CONFIGURATION)

    def _sample(self):
        self._owner()
        before = self._mono()
        self._owner()
        at = date(self._clock())
        self._owner()
        after = self._mono()
        self._owner()
        check(
            type(before) is int and type(after) is int and 0 <= before <= after < 2**63,
            ReadErrorCode.CLOCK,
        )
        check(
            self._last is None or (at >= self._last[0] and before >= self._last[1]),
            ReadErrorCode.CLOCK,
        )
        self._last = at, after
        return at, before, after

    def _context_live(self):
        self._owner()
        check(self._enabled and not self._revoked, ReadErrorCode.CONFIGURATION)
        self._config.__post_init__()
        check(
            self._config.credentials is self._credentials
            and (self._config.account_id, self._credentials.key, self._credentials.secret)
            == self._context,
            ReadErrorCode.IDENTITY,
        )
        check(_hash((self._request, self._policy)) == self._binding, ReadErrorCode.CONFIGURATION)

    def _time_live(self, sample):
        self._owner()
        check(self._enabled and not self._revoked, ReadErrorCode.CONFIGURATION)
        at, _, ns = sample
        check(
            self._began[0] <= at < self._expiry
            and ns - self._began[1] < _ns(self._expiry - self._began[0]),
            ReadErrorCode.CLOCK,
        )
        if self._collecting and self._start is not None:
            check(
                at - self._start[0] <= self._policy.max_collection_span
                and ns - self._start[1] <= _ns(self._policy.max_collection_span),
                ReadErrorCode.CLOCK,
            )

    def _live(self, sample):
        self._context_live()
        self._time_live(sample)

    def _final(self):
        # Context validation/hashing precedes the terminal clock/lifecycle gate.
        self._context_live()
        self._time_live(self._sample())
        self._owner()

    def _tick(self):
        sample = self._sample()
        self._live(sample)
        self._ticks.append(sample[0])
        self._tick_facts += (sample,)
        return sample[0]

    def _market_tick(self):
        sample = self._sample()
        self._live(sample)
        self._market_ticks.append(sample[0])
        self._market_tick_facts += (sample,)
        return sample[0]

    def _get(self, request, config):
        self._owner()
        check(self._busy and config is self._config)
        validate_contract(request, ReadRequest)
        check(
            request.endpoint
            in (Endpoint.ACCOUNT, Endpoint.ACTIVITIES, Endpoint.ORDERS, Endpoint.POSITIONS)
        )
        if request.endpoint is Endpoint.ACTIVITIES:
            check(
                self._activity_after is not None
                and request.activity_after == self._activity_after
                and request.activity_until == self._activity_until
            )
        if request.endpoint is Endpoint.ORDERS:
            check(
                request.query == OrdersQuery(status=OrderSelection.OPEN), ReadErrorCode.PAGINATION
            )
            check(request.limit == self._config.page_size, ReadErrorCode.PAGINATION)
        saved = replace(
            request, query=replace(request.query) if request.query is not None else None
        )
        original_request = replace(
            saved, query=replace(saved.query) if saved.query is not None else None
        )
        original_facts = _read_facts(saved)
        start = self._sample()
        self._live(start)
        status, body = self._http.get(saved, self._config)
        end = self._sample()
        self._live(end)
        check(type(status) is int and 100 <= status <= 599)
        check(type(body) is bytes and len(body) <= MAX_RESPONSE_BYTES)
        body = (
            body if status == 200 else b""
        )  # Preserve redaction even with hostile test responses.
        self._credentials.guard_artifact(body)
        check(len(self._receipts) < 2 * self._config.max_pages + 9, ReadErrorCode.PAGINATION)
        check(sum(len(r.body) for r in self._receipts) + len(body) <= 8 * 1024 * 1024)
        self._receipts.append(_Receipt(saved, start[0], end[0], start[1], end[2], status, body))
        # Independent immutable samples/request snapshot: receipt fields are not
        # the oracle for their own later verification. No new authority is minted.
        self._acquisitions.append((original_request, start, end))
        self._read_originals += (_ReadOriginal(original_facts, start, end, status, body),)
        return status, body

    def _get_market(self, request, config):
        self._owner()
        check(self._busy and config is self._config and self._market_feed is not None)
        _shape(request, MarketRequest)
        request.__post_init__()
        check(request.symbol == self._request.intent.request.symbol, ReadErrorCode.IDENTITY)
        check(
            request.feed is self._market_feed
            if request.endpoint is MarketEndpoint.QUOTATION
            else request.feed is None,
            ReadErrorCode.FORBIDDEN,
        )
        saved, original_request = replace(request), replace(request)
        start = self._sample()
        self._live(start)
        transport = (
            self._quote_http
            if request.endpoint is MarketEndpoint.QUOTATION
            else self._paper_market_http
        )
        status, body = transport.get(saved, self._config)
        end = self._sample()
        self._live(end)
        check(type(status) is int and 100 <= status <= 599)
        check(type(body) is bytes and len(body) <= MAX_RESPONSE_BYTES)
        body = body if status == 200 else b""
        self._credentials.guard_artifact(body)
        check(len(self._market_receipts) < 3, ReadErrorCode.DATA)
        check(
            sum(len(r.body) for r in (*self._receipts, *self._market_receipts)) + len(body)
            <= 8 * 1024 * 1024
        )
        self._market_receipts.append(
            _MarketReceipt(saved, start[0], end[0], start[1], end[2], status, body)
        )
        self._market_acquisitions.append((original_request, start, end))
        self._market_originals += (
            _MarketOriginal(
                replace(original_request),
                original_request.host,
                original_request.path,
                tuple(sorted(original_request.parameters().items())),
                start,
                end,
                status,
                body,
            ),
        )
        return status, body

    def _market_client(self, transport, clock):
        return MarketEvidenceClient(
            self._request.intent.request.symbol,
            self._market_feed,
            self._config,
            clock_basis=SessionClockBasis.UNVERIFIED,
            paper_transport=transport,
            quote_transport=transport,
            clock=clock,
        )

    def _scoped_session(self, captures):
        """Derive only the owned Clock receipt instant, never Broker clock sync."""
        check(type(captures) is tuple and len(captures) == 3, ReadErrorCode.DATA)
        clock = captures[2]
        check(type(clock) is MarketCapture and type(clock.evidence) is SessionEvidence)
        check(len(self._market_originals) == 3 and len(self._market_tick_facts) == 6)
        original = self._market_originals[2]
        before, after = self._market_tick_facts[4:6]
        session = clock.evidence
        check(
            type(original) is _MarketOriginal
            and original.request == clock.request
            and original.request.endpoint is MarketEndpoint.SESSION
            and original.host == PAPER_HOST
            and original.path == "/v2/clock"
            and original.query == ()
            and original.status == 200
            and session.stamp is not None
            and session.stamp.artifact_sha256 == sha256(original.body).hexdigest(),
            ReadErrorCode.DATA,
        )
        # The normal parser remains UNVERIFIED. Only an exact owned wire bracket
        # can supply an acquisition-side observation; quote time is untouched.
        check(
            clock.clock_basis is SessionClockBasis.UNVERIFIED
            and session.clock_basis is SessionClockBasis.UNVERIFIED
            and session.observed_at is None,
            ReadErrorCode.CLOCK,
        )
        raw = dict(clock.original_timestamps)
        if (
            tuple(raw) != ("timestamp", "next_open", "next_close")
            or any(raw[name] is None for name in raw)
            or session.market_open is not True
            or session.opens_at is None
            or session.closes_at is None
        ):
            return captures
        broker_ns = clock.timestamp_ns("timestamp")
        start_ns = timestamp_ns(original.started[0])
        end_ns = timestamp_ns(original.completed[0])
        start, end = before[0], after[0]
        ny = ZoneInfo("America/New_York")
        if not (
            start_ns <= broker_ns <= end_ns
            and before[0] <= original.started[0] <= original.completed[0] <= after[0]
            and before[2] <= original.started[1] <= original.completed[2] <= after[1]
            and before[1] <= before[2] <= after[1] <= after[2]
            and after[2] - before[1] <= _ns(self._policy.max_collection_span)
            and end - start <= self._policy.max_collection_span
            and start.astimezone(ny).date() == end.astimezone(ny).date()
            and session.session_date == start.astimezone(ny).date().isoformat()
            and session.opens_at <= start <= original.completed[0] <= end < session.closes_at
            and session.stamp.started_at == before[0]
            and session.stamp.completed_at == after[0]
            and original.completed[0] < self._request.deadline
        ):
            return captures
        evidence = replace(
            session,
            observed_at=original.completed[0],
            clock_basis=SessionClockBasis.ACQUISITION_UTC,
        )
        return (*captures[:2], replace(clock, evidence=evidence, clock_basis=evidence.clock_basis))

    @staticmethod
    def _read_market(client):
        return (client.read_asset(), client.read_quotation(), client.read_session())

    @staticmethod
    def _read(client):
        return RemoteSnapshot(
            client.read_account(),
            client.read_orders(OrdersQuery(status=OrderSelection.OPEN)),
            client.read_positions(),
            True,
        )

    def _verify(self):
        self._live(self._sample())
        check(self._remote is not None and self._receipts)
        check(len(self._tick_facts) == len(self._ticks), ReadErrorCode.CLOCK)
        previous_tick = None
        for value, sample in zip(self._ticks, self._tick_facts, strict=True):
            check(type(sample) is tuple and len(sample) == 3, ReadErrorCode.CLOCK)
            date(sample[0])
            check(
                all(type(ns) is int and 0 <= ns < 2**63 for ns in sample[1:]), ReadErrorCode.CLOCK
            )
            check(value == sample[0] and sample[1] <= sample[2], ReadErrorCode.CLOCK)
            if previous_tick is not None:
                check(
                    previous_tick[0] <= sample[0] and previous_tick[2] <= sample[1],
                    ReadErrorCode.CLOCK,
                )
            previous_tick = sample
        check(len(self._read_originals) == len(self._receipts) == len(self._acquisitions))
        for receipt, acquisition, original in zip(
            self._receipts, self._acquisitions, self._read_originals, strict=True
        ):
            _shape(original, _ReadOriginal)
            check(
                type(original.request_facts) is tuple
                and original.request_facts
                == _read_facts(receipt.request)
                == _read_facts(acquisition[0]),
                ReadErrorCode.DATA,
            )
            check(
                (acquisition[1], acquisition[2]) == (original.started, original.completed),
                ReadErrorCode.CLOCK,
            )
            check(
                (
                    receipt.started_at,
                    receipt.completed_at,
                    receipt.started_ns,
                    receipt.completed_ns,
                    receipt.status,
                    receipt.body,
                )
                == (
                    original.started[0],
                    original.completed[0],
                    original.started[1],
                    original.completed[2],
                    original.status,
                    original.body,
                ),
                ReadErrorCode.DATA,
            )
        replay, ticks = (
            _Replay(tuple(self._receipts), tuple(self._acquisitions)),
            iter(tuple(self._ticks)),
        )
        expected = self._read(
            AlpacaPaperReadOnly(self._config, transport=replay, clock=lambda: next(ticks))
        )
        expected_activities = None
        if self._activity_after is not None:
            expected_activities = AlpacaPaperReadOnly(
                self._config, transport=replay, clock=lambda: next(ticks)
            ).read_activities(self._activity_after, self._activity_until)
        check(
            replay.cursor == len(self._receipts) and next(ticks, None) is None,
            ReadErrorCode.PAGINATION,
        )
        _shape(self._remote, RemoteSnapshot)
        self._remote.__post_init__()
        for observation in (self._remote.account, self._remote.orders, self._remote.positions):
            validate_contract(observation, Observation)
        check(expected == self._remote, ReadErrorCode.DATA)
        check(expected_activities == self._activities, ReadErrorCode.DATA)
        if self._activities is not None:
            check(type(self._activities) is Observation)
            self._activities.__post_init__()
            check(len(self._activities.records) <= 100 * self._config.max_pages)
            check(len(self._activities.page_hashes) <= self._config.max_pages)
            for activity in self._activities.records:
                check(type(activity) is ActivityView)
                activity.__post_init__()
            check(
                self._activities.endpoint is Endpoint.ACTIVITIES
                and self._activities.account_id == self._config.account_id,
                ReadErrorCode.IDENTITY,
            )
            check(
                self._activities.identity_hashes == (self._remote.account.page_hashes[0],) * 2,
                ReadErrorCode.IDENTITY,
            )
        bracket = (self._remote.account.page_hashes[0],) * 2
        check(
            self._remote.orders.identity_hashes
            == self._remote.positions.identity_hashes
            == bracket,
            ReadErrorCode.IDENTITY,
        )
        if self._market_feed is None:
            check(
                self._market_captures is None
                and not (self._market_receipts or self._market_ticks or self._market_acquisitions),
                ReadErrorCode.DATA,
            )
        else:
            check(
                type(self._market_captures) is tuple
                and len(self._market_captures) == 3
                and len(self._market_receipts) == 3,
                ReadErrorCode.DATA,
            )
            check(
                len(self._market_originals) == 3
                and len(self._market_tick_facts) == len(self._market_ticks) == 6,
                ReadErrorCode.DATA,
            )
            for index, (receipt, acquisition, original, capture) in enumerate(
                zip(
                    self._market_receipts,
                    self._market_acquisitions,
                    self._market_originals,
                    self._market_captures,
                    strict=True,
                )
            ):
                _shape(original, _MarketOriginal)
                original.request.__post_init__()
                check(
                    original.request == receipt.request == acquisition[0] == capture.request
                    and original.request.endpoint
                    is (MarketEndpoint.ASSET, MarketEndpoint.QUOTATION, MarketEndpoint.SESSION)[
                        index
                    ]
                    and original.request.symbol == self._request.intent.request.symbol
                    and (original.request.feed is self._market_feed)
                    == (original.request.endpoint is MarketEndpoint.QUOTATION),
                    ReadErrorCode.FORBIDDEN,
                )
                check(
                    original.host == original.request.host == receipt.request.host
                    and original.path == original.request.path == receipt.request.path
                    and original.query
                    == tuple(sorted(original.request.parameters().items()))
                    == tuple(sorted(receipt.request.parameters().items())),
                    ReadErrorCode.FORBIDDEN,
                )
                check(
                    (acquisition[1], acquisition[2]) == (original.started, original.completed)
                    and (
                        receipt.started_at,
                        receipt.completed_at,
                        receipt.started_ns,
                        receipt.completed_ns,
                        receipt.status,
                        receipt.body,
                    )
                    == (
                        original.started[0],
                        original.completed[0],
                        original.started[1],
                        original.completed[2],
                        original.status,
                        original.body,
                    ),
                    ReadErrorCode.DATA,
                )
                before, after = self._market_tick_facts[2 * index : 2 * index + 2]
                for sample in (before, after):
                    check(type(sample) is tuple and len(sample) == 3, ReadErrorCode.CLOCK)
                    date(sample[0])
                    check(all(type(ns) is int and 0 <= ns < 2**63 for ns in sample[1:]))
                check(
                    self._market_ticks[2 * index : 2 * index + 2] == [before[0], after[0]]
                    and before[0] <= original.started[0] <= original.completed[0] <= after[0]
                    and before[2] <= original.started[1] <= original.completed[2] <= after[1]
                    and capture.evidence.stamp.started_at == before[0]
                    and capture.evidence.stamp.completed_at == after[0],
                    ReadErrorCode.CLOCK,
                )
            check(
                self._acquisitions[-1][2][0] <= self._market_acquisitions[0][1][0]
                and self._acquisitions[-1][2][2] <= self._market_acquisitions[0][1][1],
                ReadErrorCode.CLOCK,
            )
            for previous, current in zip(
                self._market_acquisitions, self._market_acquisitions[1:], strict=False
            ):
                check(
                    previous[2][0] <= current[1][0] and previous[2][2] <= current[1][1],
                    ReadErrorCode.CLOCK,
                )
            market_replay = _Replay(
                tuple(self._market_receipts), tuple(self._market_acquisitions), market=True
            )
            market_ticks = iter(tuple(self._market_ticks))
            expected_market = self._read_market(
                self._market_client(market_replay, lambda: next(market_ticks))
            )
            expected_market = self._scoped_session(expected_market)
            check(
                market_replay.cursor == len(self._market_receipts)
                and next(market_ticks, None) is None,
                ReadErrorCode.DATA,
            )
            for capture in self._market_captures:
                _shape(capture, MarketCapture)
                capture.request.__post_init__()
                capture.evidence.__post_init__()
            check(expected_market == self._market_captures, ReadErrorCode.DATA)

    def _discard(self):
        self._revoked = True
        self._handle = self._remote = None
        self._receipts.clear()
        self._acquisitions.clear()
        self._read_originals = ()
        self._activities = None
        self._ticks.clear()
        self._tick_facts = ()
        self._market_captures = None
        self._market_receipts.clear()
        self._market_acquisitions.clear()
        self._market_ticks.clear()
        self._market_originals = self._market_tick_facts = ()

    def collect(self) -> object:
        self._owner()
        check(self._enabled, ReadErrorCode.OFFLINE)
        check(not (self._used or self._busy or self._revoked), ReadErrorCode.CONFIGURATION)
        self._used = self._busy = self._collecting = True
        try:
            self._start = self._sample()
            self._live(self._start)
            client = AlpacaPaperReadOnly(self._config, transport=_Capture(self), clock=self._tick)
            self._remote = self._read(client)
            if self._activity_after is not None:
                self._activities = client.read_activities(
                    self._activity_after, self._activity_until
                )
            if self._market_feed is not None:
                self._market_captures = self._scoped_session(
                    self._read_market(self._market_client(_MarketCapture(self), self._market_tick))
                )
            self._verify()
            handle = object()  # Identity only; no report/hash/source can recreate it.
            self._final()
            self._handle = handle
            return handle
        except BaseException as error:
            self._discard()
            code = error.code if type(error) is ReadOnlyError else ReadErrorCode.DATA
            raise ReadOnlyError(code) from None
        finally:
            if self._owned():
                self._busy = self._collecting = False

    def consume(self, handle: object) -> PaperEvidenceReport:
        self._owner()
        check(self._enabled, ReadErrorCode.OFFLINE)
        check(
            handle is self._handle
            and self._handle is not None
            and not (self._busy or self._consumed or self._revoked),
            ReadErrorCode.CONFIGURATION,
        )
        self._consumed = self._busy = True
        try:
            self._verify()
            observations = (self._remote.account, self._remote.orders, self._remote.positions)
            source = EvidenceStamp(
                EvidenceKind.IMPORTED_UNVERIFIED,
                "alpaca-paper",
                "https://" + PAPER_HOST,
                min(o.started_at for o in observations),
                max(o.completed_at for o in observations),
                observation_fingerprint(self._remote),
            )
            market = (
                tuple(capture.evidence for capture in self._market_captures)
                if self._market_captures is not None
                else (None, None, None)
            )
            inputs = PaperEvidenceInputs(self._remote, source, *market, None, None, None)
            report = bridge_paper_observations(
                self._request, inputs, self._policy, evaluated_at=self._sample()[0]
            )
            check(
                report.outcome in (ReadinessOutcome.BLOCKED, ReadinessOutcome.INDETERMINATE),
                ReadErrorCode.DATA,
            )
            self._final()
            return report
        except BaseException as error:
            self._discard()
            code = error.code if type(error) is ReadOnlyError else ReadErrorCode.DATA
            raise ReadOnlyError(code) from None
        finally:
            if self._owned():
                self._busy = False

    def consume_financial(
        self,
        handle: object,
        spending_policy: PaperSpendingPolicy,
        *,
        fee_policy: FeePolicy | None = None,
        reviews: tuple[IndependentReview, ...] = (),
        local: LocalReadinessEvidence | None = None,
    ) -> tuple[PaperEvidenceReport, PaperSpendingReport, Observation[ActivityView]]:
        """Consume the same owned GET facts through Bridge and Contract B.

        Recent activity is history, not complete pending-liability or settlement
        coverage. Missing fee/local evidence remains missing. Never a permit.
        """
        self._owner()
        check(
            self._activity_after is not None and self._activities is not None,
            ReadErrorCode.CONFIGURATION,
        )
        report = self.consume(handle)
        try:
            evidence = report.evidence
            check(evidence is not None, ReadErrorCode.DATA)
            account = self._remote.account.records[0]
            inputs = PaperSpendingInputs(
                spending_policy_fingerprint(spending_policy),
                spending_policy.inventory,
                evidence.account,
                evidence.orders,
                evidence.positions,
                local,
                evidence.quotation,
            )
            source = ReviewedSource(
                "alpaca-paper-observed-history",
                "https://" + PAPER_HOST + Endpoint.ACTIVITIES.value,
                _hash(self._activities),
                self._activities.started_at,
                self._activities.completed_at,
            )
            # Historical accrued fees and signed net adjustments do not prove
            # gross pending liabilities. Only explicit pending fields can block.
            pending_fee = account.pending_reg_taf_fees
            coverage = PaperActivityCoverage(
                1,
                ACTIVITY_COVERAGE,
                account.account_id,
                "alpaca-paper",
                "USD",
                spending_policy_fingerprint(spending_policy),
                _hash(evidence.account),
                source,
                self._activity_after,
                self._activities.completed_at,
                self._activities.completed_at + self._policy.readiness_ttl,
                None,
                None,
                account.pending_transfer_in,
                account.pending_transfer_out,
                None,
                None,
                pending_fee if pending_fee is not None and pending_fee > 0 else None,
                None,
                False,
            )
            inputs = replace(inputs, coverage=coverage)
            spending = assess_paper_spending_cap(
                self._request,
                inputs,
                spending_policy,
                fee_policy=fee_policy,
                reviews=reviews,
                evaluated_at=self._sample()[0],
            )
            self._final()
            return report, spending, self._activities
        except BaseException as error:
            self._discard()
            code = error.code if type(error) is ReadOnlyError else ReadErrorCode.DATA
            raise ReadOnlyError(code) from None

    def revoke(self) -> None:
        self._owner()
        self._discard()

    def close(self) -> None:
        self.revoke()
        self._config = self._credentials = self._context = self._request = self._policy = None
