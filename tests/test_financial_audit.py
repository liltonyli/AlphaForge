"""Independent synthetic regressions for the three reproduced financial audit defects."""

import json
from dataclasses import replace
from datetime import date
from decimal import Decimal

import pandas as pd
import pytest

from alphaforge.backtesting import (
    BacktestEngine,
    DataSource,
    ExecutionCosts,
    OrderRequest,
    PriceBasis,
    RiskLimits,
    Side,
)
from alphaforge.backtesting.execution import ExecutionSimulator
from alphaforge.backtesting.models import BacktestError, Fill, Order, OrderStatus
from alphaforge.backtesting.portfolio import Portfolio
from alphaforge.backtesting.reporting import write_report

D = Decimal
DAYS = (date(2024, 7, 2), date(2024, 7, 3), date(2024, 7, 5), date(2024, 7, 8))
SOURCE = DataSource("synthetic", "financial-audit-v1", PriceBasis.RAW, True)


def frame(symbol: str, value: float) -> pd.DataFrame:
    return pd.DataFrame(
        {
            "date": pd.to_datetime(DAYS),
            "symbol": symbol,
            "open": [value] * 4,
            "high": [value + 1] * 4,
            "low": [value / 2] * 4,
            "close": [value] * 4,
            "adj_close": [value] * 4,
            "volume": [10000] * 4,
            "dividends": [0.0] * 4,
            "stock_splits": [0.0] * 4,
            "capital_gains": [0.0] * 4,
        }
    )


def run_partition(buy_parts: list[int], sell_parts: list[int], value: float = 1.005):
    plan = {
        DAYS[0]: [OrderRequest("SPY", Side.BUY, q) for q in buy_parts],
        DAYS[1]: [OrderRequest("SPY", Side.SELL, q) for q in sell_parts],
    }
    return BacktestEngine().run_synthetic(
        {"SPY": frame("SPY", value)},
        SOURCE,
        "2024-07-02",
        "2024-07-09",
        lambda context: plan.get(context.session, ()),
    )


def test_p0_original_phantom_profit_reproduction():
    bulk = run_partition([1000], [1000])
    partitioned = run_partition([1000], [1] * 1000)
    assert bulk.snapshots[-1].equity == D("2000")
    assert partitioned.snapshots[-1].equity == D("2000")
    assert partitioned.snapshots[-1].realized_pnl == 0


def test_p1_existing_position_weight_reproduction():
    plan = {
        DAYS[0]: [OrderRequest("SPY", Side.BUY, 10)],
        DAYS[1]: [OrderRequest("QQQ", Side.BUY, 1)],
    }
    result = BacktestEngine(
        RiskLimits(max_position_weight=D("0.5")), ExecutionCosts(flat_fee=D("1"))
    ).run_synthetic(
        {"SPY": frame("SPY", 99.95), "QQQ": frame("QQQ", 100)},
        SOURCE,
        "2024-07-02",
        "2024-07-09",
        lambda context: plan.get(context.session, ()),
    )
    assert result.orders[0].status == "filled"
    assert result.orders[1].status == "rejected"
    assert result.snapshots[-1].cash == D("999.50")
    assert result.snapshots[-1].fees == D("1")


def test_p1_rejected_order_id_reproduction():
    ledger = Portfolio()
    executor = ExecutionSimulator(RiskLimits(), ExecutionCosts())
    rejected = Order("rejected", OrderRequest("SPY", Side.SELL, 1), DAYS[0], DAYS[1])
    opens, volumes = {"SPY": D("100")}, {"SPY": D("1000")}
    with pytest.raises(BacktestError, match="sell exceeds"):
        executor.execute(rejected, ledger, DAYS[1], opens, volumes)
    executor.execute(
        Order("buy", OrderRequest("SPY", Side.BUY, 1), DAYS[0], DAYS[1]),
        ledger,
        DAYS[1],
        opens,
        volumes,
    )
    with pytest.raises(BacktestError, match="terminal"):
        executor.execute(rejected, ledger, DAYS[1], opens, volumes)
    assert ledger.positions["SPY"].quantity == 1


@pytest.mark.parametrize("value", [1.005, 0.333333, 0.000001])
@pytest.mark.parametrize(
    "buy_parts,sell_parts",
    [
        ([1000], [333, 333, 334]),
        ([400, 600], [1000]),
        ([1] * 1000, [1000]),
        ([1000], [1] * 1000),
    ],
)
def test_constant_price_partition_conservation(value, buy_parts, sell_parts):
    result = run_partition(buy_parts, sell_parts, value)
    assert all(record.status == OrderStatus.FILLED for record in result.orders)
    for snapshot in result.snapshots:
        assert snapshot.equity == D("2000")
        assert snapshot.realized_pnl == snapshot.unrealized_pnl == 0
        assert snapshot.cash + snapshot.holdings == snapshot.equity
    assert not result.snapshots[-1].positions


@pytest.mark.parametrize("sell_parts", [[1000], [333, 667], [1] * 1000])
def test_fractional_cent_gain_is_not_lost_or_amplified(sell_parts):
    data = frame("SPY", 1.005)
    data.loc[2:, ["open", "close", "adj_close"]] = 1.007001
    plan = {
        DAYS[0]: [OrderRequest("SPY", Side.BUY, 1000)],
        DAYS[1]: [OrderRequest("SPY", Side.SELL, q) for q in sell_parts],
    }
    result = BacktestEngine().run_synthetic(
        {"SPY": data},
        SOURCE,
        "2024-07-02",
        "2024-07-09",
        lambda context: plan.get(context.session, ()),
    )
    # Independent cash flow: 2000 - 1000*1.005 + 1000*1.007001 = 2002.001.
    assert result.snapshots[-1].cash == D("2002.001")
    assert result.snapshots[-1].realized_pnl == D("2.001")
    assert sum((trade.realized_pnl for trade in result.trades), D(0)) == D("2.001")


def ledger_fill(ledger, identifier, side, quantity, value, fee="0"):
    return ledger.apply_fill(
        Fill(
            Order(identifier, OrderRequest("SPY", side, quantity), DAYS[0], DAYS[1]),
            DAYS[1],
            D(value),
            D(value),
            D(fee),
        )
    )


def test_cost_allocation_is_anchored_and_close_releases_every_residual():
    ledgers = [Portfolio(), Portfolio()]
    for ledger, parts in zip(ledgers, ([3], [1, 1, 1]), strict=True):
        ledger_fill(ledger, "buy", Side.BUY, 7, "0.333333", "0.01")
        for index, quantity in enumerate(parts):
            ledger_fill(ledger, f"sell-{index}", Side.SELL, quantity, "0.333333")
    # 2.343331 initial pooled cost. Same remaining quantity must have identical
    # high-precision cost and P&L, regardless of the partial-sale partition.
    assert ledgers[0].positions == ledgers[1].positions
    assert ledgers[0].snapshot(DAYS[1], {"SPY": D("0.333333")}) == ledgers[1].snapshot(
        DAYS[1], {"SPY": D("0.333333")}
    )
    for ledger in ledgers:
        ledger_fill(ledger, "final", Side.SELL, 4, "0.333333")
        snapshot = ledger.snapshot(DAYS[1], {})
        assert snapshot.cash == D("1999.99") and snapshot.realized_pnl == D("-0.01")
        assert not snapshot.positions and snapshot.unrealized_pnl == 0


def test_new_buy_resets_pool_after_a_partial_sale_without_losing_cost():
    ledger = Portfolio()
    ledger_fill(ledger, "buy-1", Side.BUY, 3, "1.005", "0.01")
    ledger_fill(ledger, "sell-1", Side.SELL, 1, "1.1")
    ledger_fill(ledger, "buy-2", Side.BUY, 1, "1.2", "0.01")
    ledger_fill(ledger, "sell-2", Side.SELL, 3, "1.3")
    # 2000 - 3.015 - .01 + 1.1 - 1.2 - .01 + 3.9 = 2000.765.
    snapshot = ledger.snapshot(DAYS[1], {})
    assert snapshot.cash == D("2000.765")
    assert snapshot.realized_pnl == D("0.765")
    assert snapshot.fees == D("0.02") and not snapshot.positions


def test_subcent_available_cash_is_preserved_and_cannot_be_overdrawn():
    ledger = Portfolio(D("1"))
    ledger_fill(ledger, "buy", Side.BUY, 1, "0.995")
    assert ledger.cash == D("0.005")
    with pytest.raises(BacktestError, match="insufficient cash"):
        ledger_fill(ledger, "too-much", Side.BUY, 1, "0.006")
    ledger_fill(ledger, "exact", Side.BUY, 1, "0.005")
    assert ledger.cash == 0


def test_report_cash_rounding_discloses_and_preserves_residual(tmp_path):
    data = frame("SPY", 1.005)
    plan = {DAYS[0]: [OrderRequest("SPY", Side.BUY, 1)]}
    result = BacktestEngine().run_synthetic(
        {"SPY": data},
        SOURCE,
        "2024-07-02",
        "2024-07-09",
        lambda context: plan.get(context.session, ()),
    )
    summary = write_report(result, tmp_path)
    presentation = json.loads(summary.read_text())["final_cash_presentation"]
    assert D(presentation["exact"]) == D("1998.995")
    assert D(presentation["rounded_cents"]) == D("1999.00")
    assert D(presentation["retained_residual"]) == D("-0.005")
    assert D(presentation["rounded_cents"]) + D(presentation["retained_residual"]) == D(
        presentation["exact"]
    )
    assert result.snapshots[-1].cash == D("1998.995")


@pytest.mark.parametrize(
    "costs",
    [
        ExecutionCosts(flat_fee=D("1")),
        ExecutionCosts(slippage_bps=D("10")),
    ],
)
def test_all_projected_weights_include_fees_and_slippage(costs):
    ledger = Portfolio()
    ledger_fill(ledger, "seed", Side.BUY, 10, "100")
    executor = ExecutionSimulator(RiskLimits(max_position_weight=D("0.5")), costs)
    order = Order("new", OrderRequest("QQQ", Side.BUY, 1), DAYS[0], DAYS[1])
    marks = {"SPY": D("100"), "QQQ": D("100")}
    before = ledger.snapshot(DAYS[1], marks)
    with pytest.raises(BacktestError, match="position weight exceeded: SPY"):
        executor.execute(order, ledger, DAYS[1], marks, {"QQQ": D("1000")})
    assert ledger.snapshot(DAYS[1], marks) == before
    assert ledger.order_status(order.order_id) == OrderStatus.REJECTED


def test_sale_can_reduce_passive_breach_without_forcing_full_rebalance():
    ledger = Portfolio()
    ledger_fill(ledger, "seed", Side.BUY, 100, "10")
    executor = ExecutionSimulator(
        RiskLimits(max_position_weight=D("0.5")), ExecutionCosts(flat_fee=D("1"))
    )
    marks = {"SPY": D("12")}
    before = ledger.snapshot(DAYS[1], marks)
    executor.execute(
        Order("reduce", OrderRequest("SPY", Side.SELL, 1), DAYS[0], DAYS[1]),
        ledger,
        DAYS[1],
        marks,
        {"SPY": D("1000")},
    )
    after = ledger.snapshot(DAYS[1], marks)
    assert after.holdings > after.equity * D("0.5")
    assert after.holdings * before.equity < before.holdings * after.equity


def test_sale_fee_cannot_introduce_a_breach_in_another_position():
    ledger = Portfolio()
    ledger_fill(ledger, "seed-spy", Side.BUY, 10, "100")
    ledger.apply_fill(
        Fill(
            Order("seed-qqq", OrderRequest("QQQ", Side.BUY, 5), DAYS[0], DAYS[1]),
            DAYS[1],
            D("100"),
            D("100"),
            D(0),
        )
    )
    marks = {"SPY": D("100"), "QQQ": D("100")}
    before = ledger.snapshot(DAYS[1], marks)
    executor = ExecutionSimulator(
        RiskLimits(max_position_weight=D("0.5")), ExecutionCosts(flat_fee=D("1"))
    )
    with pytest.raises(BacktestError, match="position weight exceeded: SPY"):
        executor.execute(
            Order("sale", OrderRequest("QQQ", Side.SELL, 1), DAYS[0], DAYS[1]),
            ledger,
            DAYS[1],
            marks,
            {"QQQ": D("1000")},
        )
    assert ledger.snapshot(DAYS[1], marks) == before


@pytest.mark.parametrize("failure", ["cash", "volume", "missing", "price", "timing"])
def test_every_execution_rejection_stays_terminal_across_executor_instances(failure):
    ledger = Portfolio()
    order = Order("x", OrderRequest("SPY", Side.BUY, 1), DAYS[0], DAYS[1])
    opens, volumes, session = {"SPY": D("10")}, {"SPY": D("100")}, DAYS[1]
    if failure == "cash":
        opens = {"SPY": D("3000")}
    elif failure == "volume":
        volumes = {"SPY": D(0)}
    elif failure == "missing":
        opens = {}
    elif failure == "price":
        opens = {"SPY": D("NaN")}
    else:
        session = DAYS[0]
    executor = ExecutionSimulator(RiskLimits(max_order_notional=D("10000")), ExecutionCosts())
    with pytest.raises(BacktestError):
        executor.execute(order, ledger, session, opens, volumes)
    assert ledger.order_status("x") == OrderStatus.REJECTED
    with pytest.raises(BacktestError, match="terminal"):
        ExecutionSimulator(RiskLimits(), ExecutionCosts()).execute(
            order, ledger, DAYS[1], {"SPY": D("10")}, {"SPY": D("100")}
        )
    assert ledger.cash == 2000 and not ledger.positions


def test_terminal_ids_cannot_be_bypassed_by_direct_fill_or_changed_payload():
    ledger = Portfolio()
    with pytest.raises(BacktestError, match="sell exceeds"):
        ledger_fill(ledger, "x", Side.SELL, 1, "10")
    with pytest.raises(BacktestError, match="terminal"):
        ledger_fill(ledger, "x", Side.BUY, 1, "10")
    ledger_fill(ledger, "y", Side.BUY, 1, "10")
    with pytest.raises(BacktestError, match="already filled"):
        ledger_fill(ledger, "y", Side.BUY, 2, "10")
    assert ledger.positions["SPY"].quantity == 1 and ledger.cash == 1990


def test_pending_identity_is_immutable_and_expiry_is_terminal():
    ledger = Portfolio()
    order = Order("x", OrderRequest("SPY", Side.BUY, 1), DAYS[0], DAYS[1])
    ledger.register_order(order)
    assert ledger.order_status("x") == OrderStatus.PENDING
    with pytest.raises(BacktestError, match="different details"):
        ledger.prepare_order(replace(order, request=OrderRequest("SPY", Side.BUY, 2)))
    ledger.finish_order("x", OrderStatus.EXPIRED)
    with pytest.raises(BacktestError, match="terminal"):
        ledger.prepare_order(order)


def test_engine_and_direct_execution_share_terminal_registry(monkeypatch):
    from alphaforge.backtesting import engine

    ledger = Portfolio()
    monkeypatch.setattr(engine, "Portfolio", lambda starting_cash: ledger)
    plan = {
        DAYS[0]: [OrderRequest("SPY", Side.BUY, 1), OrderRequest("QQQ", Side.BUY, 1)],
        DAYS[-1]: [OrderRequest("SPY", Side.SELL, 1)],
    }
    result = BacktestEngine().run_synthetic(
        {"SPY": frame("SPY", 10)},
        SOURCE,
        "2024-07-02",
        "2024-07-09",
        lambda context: plan.get(context.session, ()),
    )
    assert [record.status for record in result.orders] == [
        OrderStatus.FILLED,
        OrderStatus.REJECTED,
        OrderStatus.EXPIRED,
    ]
    for record in result.orders:
        assert ledger.order_status(record.order.order_id) == record.status
        with pytest.raises(BacktestError, match="terminal"):
            ledger.prepare_order(record.order)


def test_independent_hand_calculated_reconciliation():
    data = frame("SPY", 100)
    data["open"] = [95.0, 100.0, 120.0, 90.0]
    data["close"] = [100.0, 110.0, 115.0, 95.0]
    data["high"] = 121.0
    data["low"] = 89.0
    plan = {
        DAYS[0]: [OrderRequest("SPY", Side.BUY, 10), OrderRequest("SPY", Side.BUY, 30)],
        DAYS[1]: [OrderRequest("SPY", Side.SELL, 4), OrderRequest("SPY", Side.SELL, 7)],
        DAYS[2]: [OrderRequest("SPY", Side.SELL, 6)],
    }
    result = BacktestEngine(
        RiskLimits(max_order_notional=D("10000")), ExecutionCosts(D("1"), D("0.10"), D("100"))
    ).run_synthetic(
        {"SPY": data},
        SOURCE,
        "2024-07-02",
        "2024-07-09",
        lambda context: plan.get(context.session, ()),
    )
    # Literal expected values from cash flows, not from engine arithmetic helpers.
    expected = [
        ("2000", 0, "0", "0", "0", "2000", "0"),
        ("988", 10, "1012", "0", "88", "2088", "2"),
        ("1461.80", 6, "607.20", "69", "82.80", "2151.80", "3.40"),
        ("1994.80", 0, "0", "-5.20", "0", "1994.80", "5"),
    ]
    for snapshot, row in zip(result.snapshots, expected, strict=True):
        actual = (
            snapshot.cash,
            sum(p.position.quantity for p in snapshot.positions),
            sum((p.position.total_cost for p in snapshot.positions), D(0)),
            snapshot.realized_pnl,
            snapshot.unrealized_pnl,
            snapshot.equity,
            snapshot.fees,
        )
        assert actual == tuple(D(value) if isinstance(value, str) else value for value in row)
        assert snapshot.equity == snapshot.cash + snapshot.holdings
        assert snapshot.equity == D("2000") + snapshot.realized_pnl + snapshot.unrealized_pnl
    assert [trade.fill.execution_price for trade in result.trades] == [
        D("101"),
        D("118.80"),
        D("89.10"),
    ]
    assert [record.status for record in result.orders] == [
        OrderStatus.FILLED,
        OrderStatus.REJECTED,
        OrderStatus.FILLED,
        OrderStatus.REJECTED,
        OrderStatus.FILLED,
    ]
