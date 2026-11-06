# Phase 2A historical simulation core

## Scope and entry points

The user explicitly authorized Phase 2A in the task attachment on 2026-11-06.
This extends the completed data pipeline with a local simulation library in
`alphaforge.backtesting`. It adds no broker, order routing, paid service, strategy
optimization, machine learning, short selling, leverage, options or Phase 2B work.
Existing data/CLI behavior and dependencies are preserved.

Use `BacktestEngine(limits=RiskLimits(...), costs=ExecutionCosts(...)).run(...)`.
Pass a mapping of symbols to daily frames, an explicit `DataSource`, ISO request
bounds `[start, end)`, and a callback `CloseContext -> Iterable[OrderRequest]`.
Only the initial SPY, QQQ, NVDA, AMD, MSFT universe is accepted. Not every symbol
must be traded. The callback is a signal interface, not an optimizer.

Run the supplied illustrative example offline:

```bash
UV_NO_EDITABLE=1 uv run --reinstall-package alphaforge python -m alphaforge.backtesting.example
```

This is an explicitly synthetic four-session SPY path, not an observation of
market performance. It buys ten shares at $10 and sells at $12, paying $1 per
fill. Final cash/equity is $2,018; realized P&L is $18, fees $2, and total return
0.9%. The flat-cash benchmark is also synthetic and illustrative. Files go to
the Git-ignored `reports/backtesting/illustrative/` directory.

## Modules and event chronology

| Module | Responsibility |
| --- | --- |
| `models.py` | Frozen records, enums, explicit errors, numerical conventions |
| `portfolio.py` | Cash, fee-inclusive cost basis, realized/unrealized P&L, snapshots |
| `execution.py` | Fees, directional slippage, buying power and research limits |
| `engine.py` | Full data preflight, chronological event loop, immutable close context |
| `metrics.py` | Total return, maximum drawdown, exactly aligned benchmark interface |
| `reporting.py` | Order/trade/event/snapshot JSON, equity CSV/PNG and summary |
| `example.py` | Reproducible synthetic accounting illustration |

1. Before starting, copy and validate every frame against the complete requested
   XNYS calendar using the Phase 1 contract. Reject missing, duplicate, unsorted,
   invalid or mismatched symbols and unsupported adjustments/actions. Preflight
   tests data integrity; it does not expose future observations to the callback.
2. At a session open, attempt orders created after the previous session's close.
   Execute in creation order using the current session open plus slippage. Each
   accepted request is eligible for exactly one session. Log fills/rejections.
3. At the close, value holdings at that session's raw close, then create a frozen
   portfolio snapshot. No stale-price or calendar-gap interpolation is permitted.
4. Only then give the callback the current completed OHLCV bars and snapshot.
   It receives no future frame or reference to the mutable ledger. Orders returned
   by this callback receive deterministic IDs and the next XNYS session in range
   as eligibility. They cannot alter the current close snapshot or fill on it.
5. On the last session, new orders expire explicitly. No order is silently carried
   into another session or beyond the requested range.

Events record the sequence within each session rather than fabricating intraday
timestamps from daily bars. Holidays/weekends have no equity snapshot; a missing
exchange session aborts the whole run before any signal or fill. Closing data is
treated as available at the close for signal generation only, never same-close
execution. Python cannot sandbox an arbitrary callback: callers must not capture
future data, perform external market-data lookups, or mutate hidden strategy
state across repeated runs. Determinism assumes the same pure callback behavior.

## Ledger and rounding

Starting available cash defaults to USD 2,000. All fills are long-only whole-share
market orders. There is no margin switch. USD balances, trade notional and fees
are quantized to cents with `ROUND_HALF_UP`; input/reference/execution/mark prices
are quantized to six decimal places with the same rule. Convert input values using
`Decimal(str(value))`, never binary-float arithmetic for accounting. Values must
be finite, have absolute magnitude at most 1e18, and remain positive after price
rounding; order quantities must be built-in integers in [1, 1e9]. The data boundary
retains the existing pandas numeric contract. Very small orders whose notional
rounds to zero are rejected.

Arithmetic uses a fresh 50-digit Decimal context, independent of the caller's
precision, rounding and traps. Ordinary source floats cannot recover precision
already lost by their producer. Integer holdings and cent balances are authoritative;
displayed average costs are informational ratios, not separately rounded ledger
balances.

- Buy: `cash -= rounded_notional + rounded_fee`; total position cost increases
  by that same amount. Multiple buys use pooled weighted average cost.
- Sell: `cash += rounded_notional - rounded_fee`; released cost is proportional
  to shares sold, rounded to cents. A full close releases the exact remaining
  cost, eliminating cumulative rounding residue. Realized P&L is sale proceeds
  less sell fee and released cost. This is a research convention, not tax advice.
- Unrealized P&L is rounded marked value less the remaining fee-inclusive cost.
  Equity is cash plus marked holdings. Each valuation reconciles
  `equity = starting_cash + cumulative_realized_pnl + unrealized_pnl`.
- Fees are informational cumulative expense plus cash/basis entries; they are
  never subtracted again from equity or P&L. Failed orders incur no fee.
- A fill is checked fully before cash, positions, P&L, fee totals or filled-ID
  state change. Duplicate fills are errors. Negative cash and oversells are errors.

The ledger is a low-level accounting component; the execution simulator enforces
risk controls. Engine users receive immutable results, not the live ledger.

## Execution and risk assumptions

Buy slippage increases the opening price; sell slippage reduces it:
`open * (1 +/- slippage_bps / 10000)`. Slippage must be in [0, 10000) bps.
Fees are `flat_fee + per_share_fee * quantity`, rounded once per fill.
Defaults are zero fee/slippage, 1,000 shares per order, $2,000 notional per order,
100% maximum gross exposure and 100% maximum weight for one position. Configure
these explicitly for research; defaults do not describe actual broker costs.
Fractional shares, negative/zero quantities and non-finite prices are rejected.

Buying power includes fees and adverse slippage. Buy exposure/position limits use
the hypothetical post-fill cash and holdings, marked at the current open, after
fees and slippage. No current close is consulted during execution. Limits apply
to each order in sequence, not to a simultaneous rebalance. Sell orders also obey
order-size limits. Reducing an existing position is permitted even if a lower
configured weight limit has been breached by market drift. Market-driven breaches
are not silently rebalanced or auto-liquidated.

Orders are all-or-none; no partial fills, volume participation, auctions, queues,
bid/ask, settlement, market impact, latency or funding model is implemented. Cash
sale proceeds are immediately reusable for simulation accounting, not a model of
settled cash in a real cash account. Missing/invalid open prices abort preflight;
a zero-volume eligible session rejects the pending order once. For held positions,
a present valid close may be used even if volume is zero; this does not establish
that the security was tradable. Halts with absent bars are unsupported and reject
the dataset. Daily OHLCV cannot prove intraday availability. Simulated fill prices
are not executable-price guarantees. Stop orders/stops are not implemented and
no loss cap is promised.

## Price conventions and corporate actions

Version 1 accepts explicitly declared **raw executable OHLC** only. Frames retain
the existing required columns, including `adj_close`, solely for compatibility;
adjusted close is never used for fills, position marks or strategy context. A
`DataSource` identifies the provider, immutable input version, price basis and
whether the run is illustrative. These are caller attestations, not independent
authentication of vendor conventions. Preserve the upstream source hashes and
versions alongside real experiments; the engine does not acquire market data.

**Current Yahoo/yfinance datasets are incompatible with executable simulation.**
Yahoo OHLC is already split-adjusted; `auto_adjust=False` does not restore original
quotes. Total-return-adjusted close also incorporates distributions. Both adjusted
price bases are explicitly rejected, and a declared Yahoo/yfinance provider is
rejected even if labelled raw. No automatic conversion or renaming is provided.

Full corporate-action simulation is deferred. Any nonzero `stock_splits`,
`dividends` or `capital_gains` in the entire input interval causes
`UnsupportedDataError` before signals, fills or P&L. This deliberately prevents
artificial split P&L and duplicate dividend adjustment; tests verify rejection
rather than claim successful action simulation. Listing changes, fractional split
entitlements, dividend payment dates/receivables and cash in lieu are unsupported.

## Reporting and reproducibility

The frozen `BacktestResult` contains every daily snapshot, final order status,
fill/trade record and event. `write_report` exports summary, orders, trades,
snapshots and events as JSON, plus an equity CSV and labelled PNG. Decimal values
serialize as strings; no non-finite JSON values are allowed. Reports include input
source/version, date bounds, limits, costs and the accounting/execution convention.

Total return is final equity / starting equity - 1. Maximum drawdown is the
positive maximum peak-to-trough decline, anchored at initial capital before the
first session, so early trading costs count. It is computed from daily closes and
does not describe intraday drawdown. There are no external cash flows. Benchmarks
must declare initial equity and match every date exactly; there is no filling or
silent alignment. Comparisons use return differences and drawdown, not alpha or
statistical significance. No benchmark data is downloaded automatically.

The final snapshot marks remaining holdings; there is no forced terminal sale.
Returns therefore include unrealized P&L and omit hypothetical liquidation costs.

Tests cover the fifteen requested financial scenarios; unsupported split/dividend
handling is covered by explicit rejection cases. Repeated runs use fresh ledgers
and deterministic IDs, including runs with reordered symbol mappings and different
caller Decimal settings. Existing Phase 1 tests remain unchanged. Generated reports
stay outside Git. No results here establish profitability or trading readiness.
