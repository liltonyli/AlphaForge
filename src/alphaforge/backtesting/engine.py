"""Daily event loop: next-open fills, close marks, then immutable signal inputs."""

import json
from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass
from datetime import date
from types import MappingProxyType
from typing import Never

import pandas as pd

from alphaforge.backtesting.actions import ActionRecord, CashDividend, Split
from alphaforge.backtesting.contracts import CorporateData
from alphaforge.backtesting.execution import ExecutionCosts, ExecutionSimulator, RiskLimits
from alphaforge.backtesting.models import (
    UNIVERSE,
    BacktestError,
    Bar,
    CloseContext,
    DataSource,
    Event,
    Order,
    OrderRecord,
    OrderRequest,
    OrderStatus,
    PriceBasis,
    Snapshot,
    SplitNotice,
    Trade,
    UnsupportedDataError,
    decimal_math,
    number,
    price,
)
from alphaforge.backtesting.portfolio import Portfolio
from alphaforge.data.validation import expected_sessions, validate_daily

Signal = Callable[[CloseContext], Iterable[OrderRequest]]


@dataclass(frozen=True)
class BacktestResult:
    limits: RiskLimits
    costs: ExecutionCosts
    source: DataSource
    start: str
    end_exclusive: str
    snapshots: tuple[Snapshot, ...]
    orders: tuple[OrderRecord, ...]
    trades: tuple[Trade, ...]
    events: tuple[Event, ...]
    corporate_actions: tuple[ActionRecord, ...] = ()
    data_contract_json: str | None = None


def _validate_source(source: DataSource) -> None:
    if not isinstance(source, DataSource) or source.price_basis != PriceBasis.RAW:
        raise UnsupportedDataError("only explicitly declared raw executable OHLC is supported")
    if not source.provider.strip() or not source.dataset_id.strip():
        raise BacktestError("provider and dataset version are required")
    if any(name in source.provider.lower() for name in ("yahoo", "yfinance")):
        raise UnsupportedDataError("Yahoo historical OHLC is split-adjusted, not raw executable")


def _require_synthetic_source(source: DataSource) -> None:
    """Check consistency of an explicit demo call, never authenticate market data."""
    _validate_source(source)
    if source.provider != "synthetic" or source.illustrative is not True:
        raise UnsupportedDataError("synthetic demonstration requires explicit synthetic source")


def _historical_preflight(
    frames: Mapping[str, pd.DataFrame],
    source: DataSource,
    start: str,
    end: str,
    corporate_data: CorporateData | None,
) -> Never:
    """No approved historical adapter exists. Labels, URLs and hashes cannot unlock one."""
    _validate_source(source)
    if corporate_data is None:
        raise UnsupportedDataError("historical execution requires a complete execution contract")
    inputs = {symbol: frame.copy(deep=True) for symbol, frame in frames.items()}
    _prepare(inputs, source, start, end)
    corporate_data.prepare(inputs, source, start, end)
    raise UnsupportedDataError(
        "historical execution disabled: no independently approved data adapter; "
        "caller attestations cannot authorize execution"
    )


def _prepare(
    frames: Mapping[str, pd.DataFrame],
    source: DataSource,
    start: str,
    end: str,
) -> tuple[tuple[date, ...], dict[date, Mapping[str, Bar]]]:
    _validate_source(source)
    if not frames or not set(frames).issubset(UNIVERSE):
        raise BacktestError("frames must use the initial US equity/ETF universe")
    sessions = tuple(timestamp.date() for timestamp in expected_sessions(start, end))
    by_session: dict[date, dict[str, Bar]] = {session: {} for session in sessions}
    for symbol in sorted(frames):
        frame = frames[symbol].copy(deep=True)
        # Preflight the entire request before any ledger mutation or callback.
        validate_daily(frame, symbol, start, end)
        if frame[["stock_splits", "dividends", "capital_gains"]].ne(0).any().any():
            raise UnsupportedDataError("splits, dividends and capital gains are unsupported in v1")
        for row in frame.itertuples(index=False):
            session = row.date.date()
            by_session[session][symbol] = Bar(
                session,
                symbol,
                price(row.open),
                price(row.high),
                price(row.low),
                price(row.close),
                number(row.volume),
            )
    return sessions, {session: MappingProxyType(bars) for session, bars in by_session.items()}


class BacktestEngine:
    """Reusable configuration; each run creates an independent, empty ledger.

    The callback sees only the current completed bar and current portfolio. Like
    any Python callback it must not fetch or close over future market data.
    """

    def __init__(
        self,
        limits: RiskLimits | None = None,
        costs: ExecutionCosts | None = None,
    ) -> None:
        self.limits = limits if limits is not None else RiskLimits()
        self.costs = costs if costs is not None else ExecutionCosts()

    @decimal_math
    def run(
        self,
        frames: Mapping[str, pd.DataFrame],
        source: DataSource,
        start: str,
        end: str,
        signal: Signal,
        *,
        corporate_data: CorporateData | None = None,
    ) -> BacktestResult:
        """Historical entry point: fail closed, including forged synthetic labels.

        Use run_synthetic explicitly for illustrative simulations. No callable,
        order, ledger or report is created by this disabled historical path.
        """
        _historical_preflight(frames, source, start, end, corporate_data)

    @decimal_math
    def run_synthetic(
        self,
        frames: Mapping[str, pd.DataFrame],
        source: DataSource,
        start: str,
        end: str,
        signal: Signal,
        *,
        corporate_data: CorporateData | None = None,
    ) -> BacktestResult:
        """Explicit test/demo API; supplied numbers are NOT verified historical data.

        DataFrame origin cannot be authenticated in-process. This separate API
        never upgrades caller-supplied labels to historical execution permission.
        """
        _require_synthetic_source(source)
        frames = {symbol: frame.copy(deep=True) for symbol, frame in frames.items()}
        sessions, history = _prepare(frames, source, start, end)
        indicator_history = (
            corporate_data.prepare(frames, source, start, end) if corporate_data else None
        )
        schedule = corporate_data.actions.events if corporate_data else ()
        portfolio = Portfolio(self.limits.starting_cash)
        executor = ExecutionSimulator(self.limits, self.costs)
        orders: list[OrderRecord] = []
        pending: list[Order] = []
        trades: list[Trade] = []
        snapshots: list[Snapshot] = []
        events: list[Event] = []
        actions: list[ActionRecord] = []
        sequence = 0
        for index, session in enumerate(sessions):
            bars = history[session]
            splits = sorted(
                (
                    event
                    for event in schedule
                    if isinstance(event, Split) and event.session == session
                ),
                key=lambda event: event.event_id,
            )
            dividends = sorted(
                (event for event in schedule if isinstance(event, CashDividend)),
                key=lambda event: event.event_id,
            )
            for split in splits:
                actions.append(portfolio.apply_split(split))
                events.append(Event(session, "split", action_id=split.event_id))
                retained = []
                for order in pending:
                    if order.request.symbol == split.symbol:
                        portfolio.finish_order(order.order_id, OrderStatus.REJECTED)
                        orders.append(
                            OrderRecord(
                                order,
                                OrderStatus.REJECTED,
                                "split invalidated order units; create a fresh post-split intent",
                                session,
                            )
                        )
                        events.append(Event(session, "order_rejected", order.order_id))
                    else:
                        retained.append(order)
                pending = retained
            for dividend in dividends:
                if dividend.session == session:
                    actions.append(portfolio.accrue_dividend(dividend))
                    events.append(
                        Event(session, "dividend_entitlement", action_id=dividend.event_id)
                    )
            opens = {symbol: bar.open for symbol, bar in bars.items()}
            volumes = {symbol: bar.volume for symbol, bar in bars.items()}
            events.append(Event(session, "open"))
            for order in pending:
                try:
                    trade = executor.execute(order, portfolio, session, opens, volumes)
                except BacktestError as error:
                    orders.append(OrderRecord(order, OrderStatus.REJECTED, str(error), session))
                    events.append(Event(session, "order_rejected", order.order_id))
                else:
                    trades.append(trade)
                    orders.append(OrderRecord(order, OrderStatus.FILLED, "next-open fill", session))
                    events.append(Event(session, "fill", order.order_id))
            pending = []
            # A payment date is not proof of pre-open cash availability. Credit
            # at the modeled end of that exact date, after opening executions.
            for dividend in dividends:
                if dividend.payment_date == session:
                    actions.append(portfolio.pay_dividend(dividend.event_id, session))
                    events.append(Event(session, "dividend_payment", action_id=dividend.event_id))
            snapshot = portfolio.snapshot(
                session, {symbol: bar.close for symbol, bar in bars.items()}
            )
            events.extend((Event(session, "close_valuation"), Event(session, "signal")))
            context = CloseContext(
                session,
                bars,
                snapshot,
                tuple(SplitNotice(e.symbol, e.numerator, e.denominator) for e in splits),
                indicator_history[session] if indicator_history is not None else None,
            )
            for request in signal(context):
                if not isinstance(request, OrderRequest):
                    raise BacktestError("signal must return OrderRequest instances")
                sequence += 1
                eligible = sessions[index + 1] if index + 1 < len(sessions) else None
                order = Order(f"order-{sequence:06d}", request, session, eligible)
                portfolio.register_order(order)
                events.append(Event(session, "order_created", order.order_id))
                if request.symbol not in bars:
                    portfolio.finish_order(order.order_id, OrderStatus.REJECTED)
                    orders.append(
                        OrderRecord(
                            order, OrderStatus.REJECTED, "symbol outside input universe", session
                        )
                    )
                    events.append(Event(session, "order_rejected", order.order_id))
                elif eligible is None:
                    portfolio.finish_order(order.order_id, OrderStatus.EXPIRED)
                    orders.append(
                        OrderRecord(
                            order, OrderStatus.EXPIRED, "no next session within backtest", session
                        )
                    )
                    events.append(Event(session, "order_expired", order.order_id))
                else:
                    pending.append(order)
            snapshots.append(snapshot)
            if corporate_data is not None:
                events.append(Event(session, "snapshot"))
        # Records are returned in creation order, independent of resolution time.
        orders.sort(key=lambda record: record.order.order_id)
        return BacktestResult(
            self.limits,
            self.costs,
            source,
            start,
            end,
            tuple(snapshots),
            tuple(orders),
            tuple(trades),
            tuple(events),
            tuple(actions),
            json.dumps(
                corporate_data.description(),
                sort_keys=True,
                default=lambda value: value.isoformat() if isinstance(value, date) else str(value),
            )
            if corporate_data
            else None,
        )
