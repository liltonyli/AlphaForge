# Phase 2A historical simulation core

## Scope and entry points

The user explicitly authorized Phase 2A in the task attachment on 2026-11-06.
This extends the completed data pipeline with a local simulation library in
`alphaforge.backtesting`. It adds no broker, order routing, paid service, strategy
optimization, machine learning, short selling, leverage, options or Phase 2B work.
Existing data/CLI behavior and dependencies are preserved.

Use `BacktestEngine(limits=RiskLimits(...), costs=ExecutionCosts(...)).run_synthetic(...)`
for explicit synthetic demonstrations. Historical `run(...)` is fail-closed until
an independently approved data adapter exists; source labels cannot authorize it.
See [the admission boundary](CORPORATE_ACTIONS.md#execution-admission-and-trust-boundary-audit-remediation).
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
an isolated `run-*` inside Git-ignored `reports/backtesting/illustrative/`.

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

Starting available cash defaults to USD 2,000 and is initialized at cent precision.
All fills are long-only whole-share market orders. There is no margin switch.
Input/reference/execution/mark prices are quantized to six decimal places with
`ROUND_HALF_UP`. Principal notional is price times whole shares, without cent
rounding; cash and marked holdings retain these exact sub-cent amounts. Fees alone
are quantized to cents once per filled order. Convert input values using
`Decimal(str(value))`, never binary-float arithmetic for accounting. Values must
be finite, have absolute magnitude at most 1e18, and remain positive after price
rounding; order quantities must be built-in integers in [1, 1e9]. The data boundary
retains the existing pandas numeric contract. Positive sub-cent notionals are
accepted; they are not rounded to zero or rounded up into artificial proceeds.

Arithmetic uses a fresh 80-digit Decimal context, independent of the caller's
precision, rounding and traps. Ordinary source floats cannot recover precision
already lost by their producer. Integer holdings and exact sub-cent cash are authoritative;
displayed average costs are informational ratios, not separately rounded ledger
balances.

- Buy: `cash -= exact_notional + rounded_fee`; total position cost increases
  by that same amount. Multiple buys use pooled weighted average cost.
- Each buy starts a fixed allocation pool `(total_cost, quantity)` including the
  existing remaining cost. Partial sales do not reset that anchor. Remaining cost
  is `pool_cost * remaining_quantity / pool_quantity`, rounded once to **24 decimal
  places**; released cost is the old balance minus that new balance. This makes
  the allocation depend on cumulative shares sold, not their partition into orders.
  A finite decimal cannot exactly express all repeating average-cost ratios. The
  24-decimal allocation error versus the current pool ratio is at most 0.5e-24 USD;
  it shifts the realized/unrealized split only, never cash or total equity.
- Sell: `cash += exact_notional - rounded_fee`. A full close sets remaining cost
  to zero and releases the entire prior balance, including every allocation residual.
  Realized P&L is exact proceeds less sell fee and released cost. A subsequent buy
  starts a new pool from the current booked cost; prior residuals remain in that
  balance rather than being erased. This is a research convention, not tax advice.
- Unrealized P&L is exact marked value less the remaining fee-inclusive cost.
  Equity is cash plus marked holdings. Each valuation reconciles
  `equity = starting_cash + cumulative_realized_pnl + unrealized_pnl`.
- Fees are informational cumulative expense plus cash/basis entries; they are
  never subtracted again from equity or P&L. Failed orders incur no fee.
- A fill is checked fully before cash, positions, P&L, fee totals or filled-ID
  state change. Duplicate fills are errors. Negative cash and oversells are errors.

There is no per-order cent settlement of principal. Sub-cent cash remains available
under this simulated economic ledger, including after complete liquidation. Reports
show `final_cash_presentation.exact`, `rounded_cents` and a signed `retained_residual`
such that rounded cash plus residual equals exact cash. This rounding is for
presentation only; it does not write off residuals or feed back into buying power.
Real broker settlement/withdrawal rounding is not modeled. Partition invariance
applies to identical aggregate economic flows; per-order fees can legitimately make
otherwise similar order partitions have different total costs.

The ledger is a low-level accounting component; the execution simulator enforces
risk controls. Engine users receive immutable results, not the live ledger. Public
JSON monetary strings may now have more than two decimals; consumers must parse
them as Decimal rather than require fixed-width cent strings.

## Order identity and lifecycle

Each Portfolio owns one run's immutable order definitions and status registry.
An order transitions from `PENDING` to exactly one of `FILLED`, `REJECTED`, or
`EXPIRED`; all three are terminal. Engine creation registers orders, including
immediate universe rejections and end-of-range expirations. Direct execution or
ledger fill calls register new IDs automatically. Both paths reject terminal-ID
reuse, even with different parameters or a different ExecutionSimulator instance.
A conflicting payload cannot replace a registered pending definition.

Domain validation failures on an execution/fill attempt mark that identity rejected
without changing financial balances. This includes attempts made before eligibility:
wait until eligibility before calling execute; after a rejection, any deliberate
retry requires a new ID. Unexpected programmer/runtime errors abort rather than
pretending to be business rejections. A fresh Portfolio starts a fresh registry;
the implementation is sequential/in-memory and is not a concurrent order service.

## Execution and risk assumptions

Buy slippage increases the opening price; sell slippage reduces it:
`open * (1 +/- slippage_bps / 10000)`. Slippage must be in [0, 10000) bps.
Fees are `flat_fee + per_share_fee * quantity`, rounded once per fill.
Defaults are zero fee/slippage, 1,000 shares per order, $2,000 notional per order,
100% maximum gross exposure and 100% maximum weight for one position. Configure
these explicitly for research; defaults do not describe actual broker costs.
Fractional shares, negative/zero quantities and non-finite prices are rejected.

Buying power includes fees and adverse slippage. Buy exposure/position limits use
the hypothetical post-fill cash and **all** holdings, marked at the current open,
after fees and slippage. Buys must leave every position weight and gross exposure
within its limit, including previously held symbols. No current close is consulted
during execution. Limits apply to each order in sequence, not to a simultaneous
rebalance. Sell orders also obey order-size limits. Passive market-driven breaches
are not auto-liquidated; a sell may leave a pre-existing breach only if it does not
worsen that ratio. A sell cannot introduce a new breach or worsen another holding's
breach through costs. Thus risk-reducing partial sales remain possible, while a new
buy is rejected until all projected limits are met. Ratio comparisons use cross
multiplication to avoid division rounding at the boundary.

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

The default Phase 2A path still rejects any nonzero embedded `stock_splits`,
`dividends` or `capital_gains` before signals, fills or P&L. Phase 2C adds an
explicit, separate `corporate_data` contract for raw execution frames plus a
verified action schedule; embedded action columns must still be zero. Supported
integer-result splits and ordinary USD cash dividends use the existing ledger.
See [CORPORATE_ACTIONS.md](CORPORATE_ACTIONS.md) for schemas, ordering, hand-worked
examples and unsupported cases. Yahoo rejection is unchanged.

With that opt-in contract, equity additionally includes unpaid dividend receivables
and reconciles to initial cash plus trading realized/unrealized P&L plus dividend
income. Receivables are not buying power or stock exposure. Splits preserve total
booked cost and re-anchor the remaining allocation pool in new share units.
Payment converts a receivable to cash, never adding income a second time. The
Phase 2A identities above remain exact when these additional balances are zero.

## Reporting and reproducibility

The frozen `BacktestResult` contains every daily snapshot, final order status,
fill/trade record and event. `write_report` exports summary, orders, trades,
snapshots and events as JSON, plus an equity CSV and labelled PNG. Decimal values
serialize as strings; no non-finite JSON values are allowed. Reports include input
source/version, date bounds, limits, costs and the accounting/execution convention.
`write_report` returns `output/run-<id>/summary.json`; use this returned location.
It shares the research publisher's staging/atomic-rename protocol and adds a
COMPLETE manifest containing the exact expected inventory and file hashes. Repeated
exports preserve previous runs; interrupted attempts remain `.incomplete-*`.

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
