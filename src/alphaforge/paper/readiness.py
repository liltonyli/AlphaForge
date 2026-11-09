"""Pure scoped assessment; no HTTP, credentials, storage, core handle or permit issuer."""

from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

import exchange_calendars as xcals

from alphaforge.backtesting.models import Side, decimal_math
from alphaforge.paper.alpaca_readonly import CLOSED_STATUSES
from alphaforge.paper.models import PaperError, Quote
from alphaforge.paper.readiness_models import (
    BrokerCapture,
    ReadinessEvidence,
    ReadinessFinding,
    ReadinessPolicy,
    ReadinessReport,
    ReadinessRequest,
    SessionClockBasis,
)
from alphaforge.paper.readiness_models import (
    ReadinessCode as C,
)
from alphaforge.paper.readiness_models import (
    ReadinessOutcome as O,
)
from alphaforge.paper.readonly_models import (
    AccountView,
    Endpoint,
    OrderSelection,
    OrderView,
    PositionView,
    check,
    utc_time,
)
from alphaforge.paper.reconciliation import _hash
from alphaforge.paper.risk import check_projection

PAPER_ORIGIN = "https://paper-api.alpaca.markets"


@decimal_math
def assess_readiness(
    request: ReadinessRequest,
    evidence: ReadinessEvidence,
    policy: ReadinessPolicy,
    *,
    evaluated_at: datetime,
) -> ReadinessReport:
    """Assess provided claims only. ERROR > BLOCKED > INDETERMINATE > scoped READY.

    V1 deliberately requires flat inventory and zero remote/local outstanding
    orders/reservations. No broker/local hold overlap is inferred or subtracted.
    Capture labels/hashes are not authenticated evidence; even READY is no permit.
    """
    findings, stamps, expirations = [], [], []
    now = expiry = fingerprint = version = kind = None

    def add(subject, outcome, code):
        findings.append(ReadinessFinding(subject, outcome, code))

    def report():
        return ReadinessReport(
            now,
            expiry,
            fingerprint,
            version,
            kind,
            tuple(sorted(set(findings), key=lambda f: (f.subject, f.outcome.value, f.code.value))),
        )

    def stamp(subject, value):
        if value is None:
            add(subject, O.INDETERMINATE, C.PROVENANCE)
            return
        stamps.append(value)
        check(value.completed_at <= now)
        expirations.append(value.started_at + policy.limits.max_state_age)
        if now >= expirations[-1]:
            add(subject, O.BLOCKED, C.STALE)
        if any(v is None for v in (value.provider, value.reference, value.artifact_sha256)):
            add(subject, O.INDETERMINATE, C.PROVENANCE)

    def source(subject, value, provider, reference):
        if value is not None:
            if value.provider is not None and value.provider != provider:
                add(subject, O.BLOCKED, C.PROVENANCE)
            if value.reference is not None and value.reference != reference:
                add(subject, O.BLOCKED, C.PROVENANCE)

    def missing(subject, values):
        if any(v is None for v in values):
            add(subject, O.INDETERMINATE, C.MISSING)
            return True
        return False

    try:
        now = utc_time(evaluated_at)
        for value, cls in (
            (request, ReadinessRequest),
            (evidence, ReadinessEvidence),
            (policy, ReadinessPolicy),
        ):
            check(type(value) is cls)
            value.__post_init__()
        version = policy.version
        # Reuse reconciliation's type-preserving dataclass fingerprint; no default=str.
        fingerprint = _hash(("paper-readiness-v2", request, evidence, policy))
        expirations.extend((now + policy.readiness_ttl, request.deadline))
        intent = request.intent
        if (
            request.order_type,
            request.time_in_force,
            request.order_class,
            request.extended_hours,
        ) != ("limit", "day", "simple", False):
            add("request", O.BLOCKED, C.ORDER)
        if (
            intent.request.side is not Side.BUY
            or intent.request.symbol not in policy.limits.allowed_symbols
        ):
            add("request", O.BLOCKED, C.ORDER)
        if request.deadline <= now:
            add("request", O.BLOCKED, C.SESSION)

        for subject in (
            "account",
            "orders",
            "positions",
            "asset",
            "quotation",
            "session",
            "fees",
            "funds",
            "local",
        ):
            value = getattr(evidence, subject)
            if value is None:
                add(subject, O.INDETERMINATE, C.MISSING)
                continue
            stamp(subject, value.stamp)

        account = None
        captures = (
            ("account", Endpoint.ACCOUNT, AccountView),
            ("orders", Endpoint.ORDERS, OrderView),
            ("positions", Endpoint.POSITIONS, PositionView),
        )
        for subject, endpoint, cls in captures:
            capture = getattr(evidence, subject)
            if capture is None:
                continue
            check(type(capture) is BrokerCapture)
            observation = capture.observation
            source(subject, capture.stamp, "alpaca-paper", PAPER_ORIGIN + endpoint.value)
            check(observation.endpoint is endpoint)
            if capture.stamp is not None:
                check(
                    (capture.stamp.started_at, capture.stamp.completed_at)
                    == (observation.started_at, observation.completed_at)
                )
            check(observation.completed_at <= now)
            # Observation itself does not validate each endpoint's record types.
            for value in observation.records:
                check(type(value) is cls)
                value.__post_init__()
                check(observation.started_at <= value.retrieved_at <= observation.completed_at)
            if observation.account_id != request.expected_account_id:
                add(subject, O.BLOCKED, C.IDENTITY)
            if capture.complete is not True:
                add(
                    subject,
                    O.INDETERMINATE if capture.complete is None else O.BLOCKED,
                    C.INCOMPLETE,
                )
            if subject == "account":
                check(len(observation.records) == 1 and len(observation.page_hashes) == 1)
                check(observation.query is None)
                account = observation.records[0]
                check(account.account_id == observation.account_id)
                check(observation.identity_hashes in ((), (observation.page_hashes[0],) * 2))
                if account.status != "ACTIVE" or any(
                    (
                        account.trading_blocked,
                        account.transfers_blocked,
                        account.account_blocked,
                        account.trade_suspended_by_user,
                    )
                ):
                    add(subject, O.BLOCKED, C.RESTRICTED)
            elif subject == "orders":
                query = observation.query
                if query is None:
                    add(subject, O.INDETERMINATE, C.SCOPE)
                else:
                    query.__post_init__()
                    if (query.status, query.symbols, query.side, query.after, query.until) != (
                        OrderSelection.OPEN,
                        (),
                        None,
                        None,
                        None,
                    ):
                        add(subject, O.BLOCKED, C.SCOPE)
                ids = [v.order_id for v in observation.records]
                clients = [v.client_order_id for v in observation.records]
                if len(set(ids)) != len(ids) or len(set(clients)) != len(clients):
                    add(subject, O.ERROR, C.DUPLICATE)
                if observation.records:
                    add(subject, O.BLOCKED, C.ACTIVITY)
                if query is not None and query.status is OrderSelection.OPEN:
                    check(all(v.status.value not in CLOSED_STATUSES for v in observation.records))
            else:
                check(observation.query is None)
                for attr in ("symbol", "asset_id"):
                    values = [getattr(v, attr) for v in observation.records]
                    if len(values) != len(set(values)):
                        add(subject, O.ERROR, C.DUPLICATE)
                if observation.records:
                    add(subject, O.BLOCKED, C.EXPOSURE)

        # Brackets are consistency evidence only, never an atomic snapshot token.
        if not policy.accept_quiescent_non_atomic:
            add("collection", O.INDETERMINATE, C.NON_ATOMIC)
        if evidence.account is not None:
            identity_hash = evidence.account.observation.page_hashes[0]
            for subject in ("orders", "positions"):
                capture = getattr(evidence, subject)
                if capture is not None and capture.observation.identity_hashes != (
                    identity_hash,
                    identity_hash,
                ):
                    add(subject, O.BLOCKED, C.CHANGED)

        local = evidence.local
        if local is not None:
            source("local", local.stamp, "local-inventory", "offline-local-inventory")
            if local.account_id != request.expected_account_id:
                add("local", O.BLOCKED, C.IDENTITY)
            missing(
                "local",
                (
                    local.inventory_complete,
                    local.recovery_complete,
                    local.kill_switch_enabled,
                    local.outstanding_order_ids,
                    local.unresolved_order_ids,
                    local.reserved_cash,
                    local.reserved_fees,
                    local.reserved_shares,
                    local.pending_adjustments,
                ),
            )
            if any(
                v is False
                for v in (
                    local.inventory_complete,
                    local.recovery_complete,
                    local.kill_switch_enabled,
                )
            ):
                add("local", O.BLOCKED, C.LOCAL)
            if (
                local.outstanding_order_ids
                or local.unresolved_order_ids
                or local.pending_adjustments
            ):
                add("local", O.BLOCKED, C.ACTIVITY)
            if local.reserved_cash or local.reserved_fees or local.reserved_shares:
                add("local", O.BLOCKED, C.OVERLAP)

        asset = evidence.asset
        if asset is not None:
            source(
                "asset", asset.stamp, "alpaca-paper", PAPER_ORIGIN + "/v2/assets/" + asset.symbol
            )
            if asset.symbol != intent.request.symbol:
                add("asset", O.ERROR, C.INVALID)
            missing(
                "asset",
                (
                    asset.asset_id,
                    asset.asset_class,
                    asset.currency,
                    asset.status,
                    asset.tradable,
                    asset.price_increment,
                ),
            )
            if any(
                value is not None and value != expected
                for value, expected in (
                    (asset.asset_class, "us_equity"),
                    (asset.currency, "USD"),
                    (asset.status, "active"),
                    (asset.tradable, True),
                )
            ):
                add("asset", O.BLOCKED, C.RESTRICTED)
            if (
                asset.price_increment is not None
                and intent.limit_price % asset.price_increment != 0
            ):
                add("asset", O.BLOCKED, C.ORDER)

        quote = evidence.quotation
        if quote is not None:
            source(
                "quotation",
                quote.stamp,
                policy.quote_provider,
                "https://data.alpaca.markets/v2/stocks/" + quote.symbol + "/quotes/latest",
            )
            if quote.symbol != intent.request.symbol:
                add("quotation", O.ERROR, C.INVALID)
            missing(
                "quotation",
                (
                    quote.bid,
                    quote.ask,
                    quote.quoted_at,
                    quote.feed,
                    quote.delayed,
                    quote.price_basis,
                ),
            )
            if quote.quoted_at is not None:
                check(quote.quoted_at <= now)
                if quote.stamp is not None:
                    check(quote.quoted_at <= quote.stamp.completed_at)
                expirations.append(quote.quoted_at + policy.max_quote_age)
                if now >= expirations[-1]:
                    add("quotation", O.BLOCKED, C.STALE)
            if (
                policy.quote_provider != "alpaca-market-data"
                or policy.quote_feed != "sip"
                or any(
                    value is not None and value != expected
                    for value, expected in (
                        (quote.feed, policy.quote_feed),
                        (quote.delayed, False),
                        (quote.price_basis, "unadjusted_current_quote"),
                    )
                )
            ):
                add("quotation", O.BLOCKED, C.QUOTE)

        fees = evidence.fees
        if fees is not None:
            source(
                "fees",
                fees.stamp,
                "approved-fee-policy",
                policy.fee_policy_reference,
            )
            missing("fees", (fees.total_upper_bound, fees.currency, fees.semantics))
            if (
                fees.currency not in (None, "USD")
                or fees.semantics not in (None, "nonnegative_total_charge_upper_bound")
                or (
                    fees.currency == "USD"
                    and fees.semantics == "nonnegative_total_charge_upper_bound"
                    and fees.total_upper_bound is not None
                    and fees.total_upper_bound > intent.fee_budget
                )
            ):
                add("fees", O.BLOCKED, C.FEES)

        funds = evidence.funds
        if funds is not None:
            source("funds", funds.stamp, "reviewed-cash-evidence", policy.funds_reference)
            if funds.account_id != request.expected_account_id:
                add("funds", O.BLOCKED, C.IDENTITY)
            missing("funds", (funds.spendable_cash, funds.currency, funds.semantics))
            if funds.currency not in (None, "USD") or funds.semantics not in (
                None,
                "settled_unlevered_available_cash",
            ):
                add("funds", O.INDETERMINATE, C.PROVENANCE)
            if account is not None and funds.currency == "USD" and funds.spendable_cash is not None:
                if funds.spendable_cash > account.cash:
                    add("funds", O.ERROR, C.INVALID)

        session = evidence.session
        if session is not None:
            source("session", session.stamp, "alpaca-paper", PAPER_ORIGIN + "/v2/clock")
            missing(
                "session",
                (
                    session.opens_at,
                    session.closes_at,
                    session.market_open,
                    session.observed_at,
                    session.clock_basis,
                ),
            )
            time_known = (
                session.clock_basis is SessionClockBasis.ACQUISITION_UTC
                and session.observed_at is not None
                and session.stamp is not None
            )
            if not time_known:
                add("session", O.INDETERMINATE, C.SESSION_TIME)
            else:
                check(session.stamp.started_at <= session.observed_at <= session.stamp.completed_at)
            day = date.fromisoformat(session.session_date)
            calendar = xcals.get_calendar(
                "XNYS", start=day - timedelta(days=7), end=day + timedelta(days=7)
            )
            if not calendar.is_session(session.session_date):
                add("session", O.BLOCKED, C.SESSION)
            else:
                opens = calendar.session_open(session.session_date).to_pydatetime()
                closes = calendar.session_close(session.session_date).to_pydatetime()
                for supplied, actual in ((session.opens_at, opens), (session.closes_at, closes)):
                    if supplied is not None and supplied != actual:
                        add("session", O.ERROR, C.INVALID)
                cutoff = closes - policy.session_buffer
                expirations.append(cutoff)
                if (
                    session.market_open is False
                    or not (opens <= now < cutoff)
                    or request.deadline > cutoff
                    or now.astimezone(ZoneInfo("America/New_York")).date() != day
                ):
                    add("session", O.BLOCKED, C.SESSION)
                if time_known:
                    start, end = session.stamp.started_at, session.stamp.completed_at
                    # Closed capture intervals crossing a boundary cannot attest a
                    # stable state, even if the nominated observation instant is open.
                    if (
                        any(start < boundary <= end for boundary in (opens, closes))
                        or start.astimezone(ZoneInfo("America/New_York")).date()
                        != end.astimezone(ZoneInfo("America/New_York")).date()
                    ):
                        add("session", O.INDETERMINATE, C.SESSION_TIME)
                    elif session.market_open is not None:
                        observed_open = opens <= session.observed_at < closes
                        if session.market_open != observed_open:
                            add("session", O.BLOCKED, C.SESSION)
                if quote is not None and quote.quoted_at is not None and quote.quoted_at < opens:
                    add("quotation", O.BLOCKED, C.QUOTE)

        if stamps:
            kinds = {s.kind for s in stamps}
            check(len(kinds) == 1)
            kind = next(iter(kinds))
            if (
                max(s.completed_at for s in stamps) - min(s.started_at for s in stamps)
                > policy.max_collection_span
            ):
                add("collection", O.BLOCKED, C.NON_ATOMIC)
        expiry = min(expirations)
        if not findings:
            # The zero-order/zero-reservation scope proves there is no hold overlap.
            # Cap by cash and explicit policy budget; never borrow margin buying power.
            spendable = min(
                account.cash, account.buying_power, funds.spendable_cash, policy.cash_budget
            )
            try:
                check_projection(
                    intent,
                    policy.limits,
                    positions=(),
                    pending=(),
                    quotations=(Quote(quote.symbol, quote.ask, quote.quoted_at),),
                    buying_power=spendable,
                    equity=account.cash,
                )
            except PaperError:
                add("risk", O.BLOCKED, C.RISK)
            else:
                add("assessment", O.READY_FOR_FUTURE_AUTHORIZATION, C.PREREQUISITES_MET)
        return report()
    except (ValueError, TypeError, AttributeError, KeyError, ArithmeticError, OverflowError):
        add("assessment", O.ERROR, C.INVALID)
        return report()


def readiness_is_current(
    report: ReadinessReport,
    request: ReadinessRequest,
    evidence: ReadinessEvidence,
    policy: ReadinessPolicy,
    *,
    evaluated_at: datetime,
) -> bool:
    """Reassess exact current inputs; this Boolean is never dispatch authorization."""
    try:
        check(type(report) is ReadinessReport)
        report.__post_init__()
        now = utc_time(evaluated_at)
        if report.outcome is not O.READY_FOR_FUTURE_AUTHORIZATION or not (
            report.evaluated_at <= now < report.expires_at
        ):
            return False
        current = assess_readiness(request, evidence, policy, evaluated_at=now)
        return (
            current.outcome is O.READY_FOR_FUTURE_AUTHORIZATION
            and current.context_fingerprint == report.context_fingerprint
        )
    except (ValueError, TypeError, AttributeError):
        return False
