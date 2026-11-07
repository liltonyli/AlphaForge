"""Close-information-only whole-share sizing; Phase 2A owns actual fill-time risk checks."""

from collections.abc import Mapping
from dataclasses import dataclass
from decimal import Decimal

from alphaforge.backtesting.execution import ExecutionCosts, RiskLimits
from alphaforge.backtesting.models import (
    BacktestError,
    check_quantity,
    decimal_math,
    money,
    number,
    price,
)


@dataclass(frozen=True)
class Allocation:
    max_weight: Decimal = Decimal("0.20")
    max_order_shares: int = 100
    max_order_notional: Decimal = Decimal("500")

    def __post_init__(self) -> None:
        object.__setattr__(self, "max_weight", number(self.max_weight))
        object.__setattr__(self, "max_order_notional", money(self.max_order_notional))
        check_quantity(self.max_order_shares)
        if not 0 < self.max_weight <= 1 or self.max_order_notional <= 0:
            raise BacktestError("allocation must have positive notional and weight in (0, 1]")


@decimal_math
def entry_size(
    close: Decimal,
    equity: Decimal,
    cash: Decimal,
    limits: RiskLimits,
    costs: ExecutionCosts,
    *,
    position_values: Mapping[str, Decimal] | None = None,
    symbol: str | None = None,
    noncash_assets: Decimal = Decimal(0),
) -> int:
    """Largest feasible estimate including fees/slippage, with logarithmic search.

    Supply the entire projected close-marked portfolio for all-symbol checks.
    Legacy callers without that mapping get aggregate exposure and candidate
    weight checks only. Unknown next-open gaps can still cause rejection.
    """
    mark = price(close)
    equity, cash = number(equity), number(cash)
    noncash_assets = number(noncash_assets)
    if cash < 0 or noncash_assets < 0 or cash + noncash_assets > equity:
        raise BacktestError("sizing requires nonnegative cash/receivables within equity")
    values = {key: number(value) for key, value in (position_values or {}).items()}
    if position_values is not None and (
        not symbol
        or any(value < 0 for value in values.values())
        or cash + noncash_assets + sum(values.values()) != equity
    ):
        raise BacktestError("projected positions must reconcile with equity and cash")
    gross = equity - cash - noncash_assets
    execution = price(mark * (1 + costs.slippage_bps / 10000))
    if cash <= 0 or equity <= 0:
        return 0
    upper = min(limits.max_order_shares, int(cash / execution))
    left, right = 0, upper
    while left < right:
        quantity = (left + right + 1) // 2
        principal = execution * quantity
        fee = money(costs.flat_fee + costs.per_share_fee * quantity)
        post_equity = equity - (execution - mark) * quantity - fee
        feasible = (
            principal + fee <= cash
            and principal <= limits.max_order_notional
            and values.get(symbol, Decimal(0)) + mark * quantity
            <= limits.max_position_weight * post_equity
            and gross + mark * quantity <= limits.max_gross_exposure * post_equity
            and all(
                value <= limits.max_position_weight * post_equity
                for key, value in values.items()
                if key != symbol
            )
        )
        if feasible:
            left = quantity
        else:
            right = quantity - 1
    return left


@decimal_math
def exit_size(close: Decimal, held: int, limits: RiskLimits, costs: ExecutionCosts) -> int:
    if type(held) is not int or held < 0:
        raise BacktestError("held quantity must be a nonnegative whole-share integer")
    execution = price(price(close) * (1 - costs.slippage_bps / 10000))
    return min(held, limits.max_order_shares, int(limits.max_order_notional / execution))
