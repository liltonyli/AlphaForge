"""Manual GET-only compatibility checks; no capture storage or execution authorization."""

import os
import stat
from collections.abc import Callable
from datetime import UTC, datetime

from alphaforge.paper.alpaca_readonly import PAPER_HOST, AlpacaPaperReadOnly
from alphaforge.paper.codec import loads
from alphaforge.paper.evidence_bridge import (
    PaperEvidenceInputs,
    bridge_paper_observations,
    observation_fingerprint,
)
from alphaforge.paper.live_get_session import SingleMacPaperGETSession
from alphaforge.paper.market_evidence import MarketEvidenceClient, QuoteFeed
from alphaforge.paper.models import OrderIntent
from alphaforge.paper.paper_identity import load_identity
from alphaforge.paper.readiness_models import (
    EvidenceKind,
    EvidenceStamp,
    ReadinessCode,
    ReadinessOutcome,
    ReadinessPolicy,
    ReadinessRequest,
    SessionClockBasis,
)
from alphaforge.paper.readonly_models import (
    Endpoint,
    OrderSelection,
    OrdersQuery,
    PaperReadConfig,
    ReadErrorCode,
    ReadOnlyError,
    check,
    utc_time,
)
from alphaforge.paper.readonly_smoke import _emit, _SafeParser
from alphaforge.paper.reconciliation_models import EndpointFailure, RemoteSnapshot
from alphaforge.verification.alpaca import load_credentials

MISSING = ("asset", "quotation", "session", "fees", "funds", "local")


def _summary(mode: str) -> dict:
    return {
        "mode": mode,
        "status": "DRY_RUN" if mode == "OFFLINE" else "FAILED",
        "account_identity": "NOT_RUN",
        "account_request": "NOT_RUN",
        "orders_scope": "NOT_RUN",
        "orders_pagination": "NOT_RUN",
        "positions_request": "NOT_RUN",
        "bridge_mapping": "NOT_RUN",
        "missing_evidence": list(MISSING),
        "readiness": "INDETERMINATE",
        "trading_authorized": False,
        "reconciled": False,
        "atomic": False,
    }


def _owned_compatibility(config, request, policy, market_feed: QuoteFeed | None = None) -> dict:
    """Actual session-owned consumer. No imported report/client/source argument."""
    result = _summary("PAPER_GET_ONLY")
    if market_feed is not None:
        result["market_checks"] = {name: "NOT_RUN" for name in ("asset", "quotation", "session")}
    session = None
    try:
        session = SingleMacPaperGETSession(
            config, request, policy, allow_paper_get=True, market_feed=market_feed
        )
        report = session.consume(session.collect())
        result.update(
            account_identity="PASS",
            account_request="PASS",
            orders_scope="PASS",
            orders_pagination="PASS",
            positions_request="PASS",
            bridge_mapping="PASS",
            status="COMPATIBILITY_CHECKED",
            readiness=report.outcome.value,
        )
        if market_feed is not None:
            result["market_checks"] = {name: "PASS" for name in result["market_checks"]}
        result["findings"] = sorted({f.code.value for f in report.readiness.findings})
        result["missing_evidence"] = sorted(
            (set(MISSING) if market_feed is None else {"fees", "funds", "local"})
            | {
                f.subject
                for f in report.readiness.findings
                if f.code
                in (ReadinessCode.MISSING, ReadinessCode.PROVENANCE, ReadinessCode.SESSION_TIME)
            }
        )
    except BaseException as error:
        result.update(bridge_mapping="FAIL", readiness="ERROR")
        result["failure_category"] = (
            error.code.value if type(error) is ReadOnlyError else "owned_session_failed"
        )
        if type(error) is ReadOnlyError and error.code is ReadErrorCode.IDENTITY:
            result["account_identity"] = "FAIL"
    finally:
        if session is not None:
            session.close()
    return result


def check_compatibility(
    client: AlpacaPaperReadOnly,
    request: ReadinessRequest,
    policy: ReadinessPolicy,
    *,
    clock: Callable[[], datetime],
    market: MarketEvidenceClient | None = None,
) -> dict:
    """Assess in-memory captures. Injected transports/clocks are trusted test code.

    A returned adapter read establishes bounded traversal, not all-time history
    or atomicity. No public report contains input values, IDs or exception text.
    """
    result = _summary("PAPER_GET_ONLY")
    captures = {"account": None, "orders": None, "positions": None}
    failures = []
    supplemental = {name: None for name in MISSING}
    market_failed = False
    try:
        check(type(client) is AlpacaPaperReadOnly)
        check(type(request) is ReadinessRequest and type(policy) is ReadinessPolicy)
        request.__post_init__()
        policy.__post_init__()
        if market is not None:
            check(type(market) is MarketEvidenceClient)
            check(market.symbol == request.intent.request.symbol, ReadErrorCode.IDENTITY)
            result["market_checks"] = {
                name: "NOT_RUN" for name in ("asset", "quotation", "session")
            }
        query = OrdersQuery(status=OrderSelection.OPEN)
        for name, endpoint, read in (
            ("account", Endpoint.ACCOUNT, client.read_account),
            ("orders", Endpoint.ORDERS, lambda: client.read_orders(query)),
            ("positions", Endpoint.POSITIONS, client.read_positions),
        ):
            try:
                observation = read()
                check(observation.endpoint is endpoint)
                check(
                    observation.account_id == request.expected_account_id,
                    ReadErrorCode.IDENTITY,
                )
                if name == "orders":
                    check(observation.query == query, ReadErrorCode.PAGINATION)
                    # Do not consult Observation.pagination_exhausted (a convenience label).
                    result.update(orders_scope="PASS", orders_pagination="PASS")
                else:
                    result[name + "_request"] = "PASS"
                captures[name] = observation
                result["account_identity"] = "PASS"
            except Exception as exc:
                code = exc.code if type(exc) is ReadOnlyError else ReadErrorCode.DATA
                failures.append(EndpointFailure(endpoint, code))
                result["failure_category"] = code.value
                if code is ReadErrorCode.IDENTITY:
                    result["account_identity"] = "FAIL"
                if name == "orders":
                    result.update(orders_scope="FAIL", orders_pagination="INCOMPLETE")
                else:
                    result[name + "_request"] = "FAIL"
                break  # No further broker reads after a failed/partial operation.

        if market is not None and not failures:
            for name, read in (
                ("asset", market.read_asset),
                ("quotation", market.read_quotation),
                ("session", market.read_session),
            ):
                try:
                    capture = read()
                    supplemental[name] = capture.evidence
                    result["market_checks"][name] = "PASS"
                except Exception as exc:
                    code = exc.code if type(exc) is ReadOnlyError else ReadErrorCode.DATA
                    result["market_checks"][name] = "FAIL"
                    result["failure_category"] = code.value
                    market_failed = True
                    break

        remote = RemoteSnapshot(
            **captures,
            orders_complete=result["orders_pagination"] == "PASS",
            failures=tuple(failures),
        )
        result["missing_evidence"] = sorted(
            (
                *(name for name, value in supplemental.items() if value is None),
                *(name for name, value in captures.items() if value is None),
            )
        )
        observations = [o for o in captures.values() if o is not None]
        source = (
            EvidenceStamp(
                EvidenceKind.IMPORTED_UNVERIFIED,
                "alpaca-paper",
                "https://" + PAPER_HOST,
                min(o.started_at for o in observations),
                max(o.completed_at for o in observations),
                observation_fingerprint(remote),
            )
            if observations
            else None
        )
        inputs = PaperEvidenceInputs(remote, source, **supplemental)
        report = bridge_paper_observations(request, inputs, policy, evaluated_at=utc_time(clock()))
        result["readiness"] = report.outcome.value
        result["bridge_mapping"] = (
            "PASS"
            if report.evidence is not None and report.outcome is not ReadinessOutcome.ERROR
            else "FAIL"
        )
        # Fixed category names only; even caller-authored policy strings are not displayed.
        result["findings"] = sorted({f.code.value for f in report.readiness.findings})
        result["missing_evidence"] = sorted(
            set(result["missing_evidence"])
            | {
                f.subject
                for f in report.readiness.findings
                if f.code
                in (ReadinessCode.MISSING, ReadinessCode.PROVENANCE, ReadinessCode.SESSION_TIME)
            }
        )
        check(
            report.outcome
            in (ReadinessOutcome.BLOCKED, ReadinessOutcome.INDETERMINATE, ReadinessOutcome.ERROR)
        )
        if market_failed:
            # Acquisition errors are not silently converted to missing evidence success.
            result.update(readiness="ERROR", bridge_mapping="FAIL")
        if not failures and not market_failed and result["bridge_mapping"] == "PASS":
            result["status"] = "COMPATIBILITY_CHECKED"
    except Exception:
        result.update(status="FAILED", bridge_mapping="FAIL", readiness="ERROR")
        result["failure_category"] = "compatibility_failed"
    return result


def _assessment(path: str, account_id: str) -> tuple[ReadinessRequest, ReadinessPolicy]:
    """Existing canonical codec: (OrderIntent, deadline UTC, ReadinessPolicy), no UUID."""
    check(type(path) is str and path.endswith(".json"), ReadErrorCode.CONFIGURATION)
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(fd, "rb") as stream:
        check(stat.S_ISREG(os.fstat(stream.fileno()).st_mode), ReadErrorCode.CONFIGURATION)
        payload = stream.read(65_537)
    check(len(payload) <= 65_536, ReadErrorCode.CONFIGURATION)
    value = loads(payload.decode("utf-8"))
    check(type(value) is tuple and len(value) == 3, ReadErrorCode.CONFIGURATION)
    intent, deadline, policy = value
    check(type(intent) is OrderIntent and type(policy) is ReadinessPolicy)
    intent.__post_init__()
    policy.__post_init__()
    return ReadinessRequest(
        account_id, intent, "limit", "day", "simple", False, utc_time(deadline)
    ), policy


def main(argv: list[str] | None = None) -> int:
    parser = _SafeParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--allow-paper-get", action="store_true")
    parser.add_argument("--paper-host")
    parser.add_argument("--assessment-file", help="Canonical existing intent/deadline/policy JSON")
    parser.add_argument("--include-market-evidence", action="store_true")
    parser.add_argument(
        "--owned-session",
        action="store_true",
        help=(
            "Own account/OPEN orders/positions; optionally include Asset, Quote and Clock "
            "with --include-market-evidence and --quote-feed"
        ),
    )
    parser.add_argument("--quote-feed", choices=[v.value for v in QuoteFeed])
    parser.add_argument(
        "--market-clock-basis",
        choices=[v.value for v in SessionClockBasis],
        default=SessionClockBasis.UNVERIFIED.value,
    )
    args = parser.parse_args(argv)
    if not args.allow_paper_get:
        _emit(_summary("OFFLINE"))
        return 0
    result = _summary("PAPER_GET_ONLY")
    try:
        check(args.paper_host == PAPER_HOST, ReadErrorCode.CONFIGURATION)
        check(args.assessment_file is not None, ReadErrorCode.CONFIGURATION)
        check(
            not args.include_market_evidence or args.quote_feed is not None,
            ReadErrorCode.CONFIGURATION,
        )
        check(args.include_market_evidence or args.quote_feed is None, ReadErrorCode.CONFIGURATION)
        account_id = load_identity()
        request, policy = _assessment(args.assessment_file, account_id)
        check(request.deadline > datetime.now(UTC), ReadErrorCode.CONFIGURATION)
    except Exception:
        result["failure_category"] = "invalid_compatibility_configuration"
        _emit(result)
        return 2
    try:
        config = PaperReadConfig(
            enabled=True, credentials=load_credentials(), account_id=account_id
        )
        if args.owned_session:
            result = _owned_compatibility(
                config,
                request,
                policy,
                QuoteFeed(args.quote_feed) if args.include_market_evidence else None,
            )
            _emit(result)
            return 0 if result["status"] == "COMPATIBILITY_CHECKED" else 1
        client = AlpacaPaperReadOnly(config)
        market = (
            MarketEvidenceClient(
                request.intent.request.symbol,
                QuoteFeed(args.quote_feed),
                config,
                clock_basis=SessionClockBasis(args.market_clock_basis),
            )
            if args.include_market_evidence
            else None
        )
        result = check_compatibility(
            client, request, policy, clock=lambda: datetime.now(UTC), market=market
        )
    except Exception:
        result["failure_category"] = "credentials_or_client_failed"
    _emit(result)
    return 0 if result["status"] == "COMPATIBILITY_CHECKED" else 1


if __name__ == "__main__":
    raise SystemExit(main())
