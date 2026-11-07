"""Descriptive research metrics with explicit undefined cases and no parameter selection."""

from dataclasses import dataclass
from decimal import Decimal

from alphaforge.backtesting.actions import ActionRecord
from alphaforge.backtesting.engine import BacktestResult
from alphaforge.backtesting.metrics import performance
from alphaforge.backtesting.models import Side, decimal_math
from alphaforge.strategies.indicators import sample_std


@dataclass(frozen=True)
class Measure:
    value: Decimal | None
    unavailable_reason: str | None = None


@decimal_math
def evaluate(result: BacktestResult) -> dict[str, Measure | int]:
    initial = result.limits.starting_cash
    equity = [snapshot.equity for snapshot in result.snapshots]
    basic = performance(initial, equity)
    count = len(equity)
    annual = (equity[-1] / initial) ** (Decimal(252) / count) - 1
    metrics: dict[str, Measure | int] = {
        "total_return": Measure(basic.total_return),
        "annualized_return": Measure(annual),
        "maximum_drawdown": Measure(basic.maximum_drawdown),
        "executed_fills": len(result.trades),
        "transaction_fees": Measure(result.snapshots[-1].fees),
        "realized_pnl": Measure(result.snapshots[-1].realized_pnl),
        "unrealized_pnl": Measure(result.snapshots[-1].unrealized_pnl),
        "dividend_income": Measure(result.snapshots[-1].dividend_income),
        "dividend_receivables": Measure(result.snapshots[-1].dividend_receivables),
    }
    previous = [initial, *equity[:-1]]
    if any(value == 0 for value in previous):
        sharpe = sortino = Measure(None, "zero prior equity makes a daily return undefined")
    elif count < 2:
        sharpe = sortino = Measure(None, "fewer than two daily returns")
    else:
        returns = [value / prior - 1 for value, prior in zip(equity, previous, strict=True)]
        mean = sum(returns) / count
        deviation = sample_std(returns)
        downside = (sum(min(value, Decimal(0)) ** 2 for value in returns) / count).sqrt()
        sharpe = (
            Measure(mean / deviation * Decimal(252).sqrt())
            if deviation
            else Measure(None, "zero sample standard deviation")
        )
        sortino = (
            Measure(mean / downside * Decimal(252).sqrt())
            if downside
            else Measure(None, "zero downside deviation relative to zero target")
        )
    metrics.update(sharpe_ratio=sharpe, sortino_ratio=sortino)
    exposures = [
        snapshot.holdings / snapshot.equity for snapshot in result.snapshots if snapshot.equity > 0
    ]
    metrics["average_close_exposure"] = (
        Measure(sum(exposures) / len(exposures))
        if len(exposures) == count
        else Measure(None, "zero equity makes close exposure undefined")
    )
    metrics["maximum_close_exposure"] = (
        Measure(max(exposures))
        if len(exposures) == count
        else Measure(None, "zero equity makes close exposure undefined")
    )
    quantities: dict[str, int] = {}
    episode_pnl: dict[str, Decimal] = {}
    completed: list[Decimal] = []
    slippage = Decimal(0)
    timeline = sorted(
        [(a.session, 0, index, a) for index, a in enumerate(result.corporate_actions)]
        + [(t.fill.session, 1, index, t) for index, t in enumerate(result.trades)],
        key=lambda item: item[:3],
    )
    for _, _, _, trade in timeline:
        if isinstance(trade, ActionRecord):
            if trade.kind == "split" and trade.quantity_before:
                quantities[trade.symbol] = trade.quantity_after
            elif trade.kind == "dividend_entitlement" and trade.quantity_before:
                episode_pnl[trade.symbol] = (
                    episode_pnl.get(trade.symbol, Decimal(0)) + trade.dividend_income
                )
            continue
        request = trade.fill.order.request
        symbol = request.symbol
        direction = 1 if request.side == Side.BUY else -1
        quantities[symbol] = quantities.get(symbol, 0) + direction * request.quantity
        episode_pnl[symbol] = episode_pnl.get(symbol, Decimal(0)) + trade.realized_pnl
        slippage += (
            direction * (trade.fill.execution_price - trade.fill.reference_price) * request.quantity
        )
        if quantities[symbol] == 0:
            completed.append(episode_pnl.pop(symbol))
    metrics["slippage_cost"] = Measure(slippage)
    metrics["closed_round_trips"] = len(completed)
    metrics["open_position_episodes"] = sum(quantity > 0 for quantity in quantities.values())
    if not completed:
        metrics["win_rate_closed_round_trips"] = Measure(None, "no completed round trips")
        metrics["profit_factor_closed_round_trips"] = Measure(None, "no completed round trips")
    else:
        metrics["win_rate_closed_round_trips"] = Measure(
            Decimal(sum(value > 0 for value in completed)) / len(completed)
        )
        gains = sum(max(value, Decimal(0)) for value in completed)
        losses = -sum(min(value, Decimal(0)) for value in completed)
        metrics["profit_factor_closed_round_trips"] = (
            Measure(gains / losses) if losses else Measure(None, "no losing completed round trips")
        )
    return metrics
