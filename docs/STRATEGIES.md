# Phase 2B strategy research framework

## Scope and entry points

Phase 2B was explicitly authorized by the current task on 2026-11-06. Local
verification found Darwin, Python 3.12.16, and clean main at `22c848d`, containing
merged Phase 2A and financial fixes `03d0f30`. Work is on
`feature/phase2b-strategy-engine`. Phase 3 is not authorized by this implementation.

The `alphaforge.strategies` package adds fixed-configuration research models,
indicators, a descriptive regime filter, sizing, evaluation and report composition.
It reuses the audited Phase 2A accounting and risk checks with explicit simulation admission.
There is no live order API, broker, download, optimization or parameter search.
Capital defaults to USD 2,000; the development budget remains separate and no
spending is authorized. The universe remains SPY, QQQ, NVDA, AMD and MSFT.

```python
from pathlib import Path

from alphaforge.backtesting.models import DataSource, PriceBasis
from alphaforge.strategies import (
    MovingAverageTrend,
    ResearchSpec,
    ResearchWindow,
    run_synthetic_research,
)
from alphaforge.strategies.research import write_research_report

# frames must already contain validated raw, action-free daily observations.
# This declaration describes actual synthetic fixtures; do not relabel Yahoo data.
source = DataSource("synthetic", "my-explicit-fixture-v1", PriceBasis.RAW, True)
window = ResearchWindow("2024-01-02", "2024-05-01", holdout_start="2027-01-01")
spec = ResearchSpec(MovingAverageTrend(), symbols=("SPY", "QQQ"))
result = run_synthetic_research(frames, source, window, spec)
```

Use `write_research_report(result, Path("reports/my-research"))` to export locally.
The output argument is a container for isolated exports; use the returned
`reports/my-research/run-<id>/research.json` path to locate this report.
Historical `run_research` remains fail-closed even with self-declared source labels
or contracts: no independently approved historical adapter exists. Synthetic entry
points are explicitly illustrative; they do not authenticate the origin of supplied
numbers. See the trust boundary in `CORPORATE_ACTIONS.md`.

No existing CLI or data configuration is changed. Library callers provide frames,
source/version metadata, an explicit date window, optional Phase 2A `RiskLimits`
and `ExecutionCosts`, and a frozen dataclass strategy configuration.

## Strategy interface and indicator mathematics

A strategy exposes `name`, `warmup` (number of observed sessions), and
`decide(history, previous_target) -> Decision`. Built-in configurations are frozen
dataclasses. `history` is an immutable tuple of already observed frozen `Bar`
records; `previous_target` is the previous model intent, not an assumption that
an order filled. `Decision` contains LONG, FLAT or unavailable target, a reason,
and named indicator values. Custom implementations must be deterministic, stateless
apart from the supplied previous target, and version their own source code.

Indicator functions accept only a supplied observed prefix. They validate finite,
positive prices and explicit integer windows. Invalid observations raise errors;
warm-up results are `None`, never filled or backfilled. Computation uses the
existing isolated 80-digit Decimal context. Standard deviation of returns may
include negative values. Calculations use no fitted full-sample statistics.

| Model | Default configuration | Warm-up | Entry / exit |
| --- | --- | ---: | --- |
| MovingAverageTrend | short=20, long=100 | 100 closes | LONG when short SMA > long SMA; FLAT otherwise, including equality |
| BreakoutMomentum | lookback=20, exit_lookback=10 | 21 bars | LONG when close > prior high; FLAT when close < prior low; retain target otherwise |
| RSIMeanReversion | window=14, entry=30, exit=55 | 15 closes | LONG at RSI <= entry; FLAT at RSI >= exit; retain target between thresholds |
| ZScoreMeanReversion | window=20, entry=-2, exit=0 | 20 closes | LONG at z <= entry; FLAT at z >= exit; retain target between thresholds |

- SMA is the arithmetic mean of the last n closes, including the current completed
  close. Short window must be smaller than long window.
- Breakout entry threshold is max(high[t-n], ..., high[t-1]); the current high
  is excluded. Exit threshold is min(low[t-m], ..., low[t-1]) with independent
  configurable m. Warm-up is max(n, m)+1. Threshold equality retains the target.
  Nothing is known about the next session's high or open at decision time.
- RSI uses Wilder smoothing. For changes d, gain=max(d,0), loss=max(-d,0).
  Seed average gain/loss with arithmetic means of the first n changes; thereafter
  update each average as `(previous*(n-1)+current)/n`. RSI is
  `100*average_gain/(average_gain+average_loss)`. Gain-only histories give 100,
  loss-only histories give 0. Both zero gives **50 by explicit neutral convention**;
  this edge convention is not a claim of equivalence with every external library.
  The initial anchor is the first bar in the run, and histories are not silently
  truncated and reseeded. Entry < exit with thresholds in [0,100] is required.
- Z-score is `(current_close - trailing_mean)/trailing_sample_std`, using the
  current completed close in an n-close window, n>=2, and **ddof=1**. Zero variance
  is undefined: record `None` with a reason and retain the prior model target.
  Small windows can make some thresholds unreachable; defaults are not optimized.
  A low RSI or z-score is not evidence that a rebound is imminent.

## Regime filter

`classify_regime(prefix, RegimeConfig(...))` is independently callable. Defaults:
100-close trend average, 20 simple daily returns for sample volatility, 60-close
rolling peak, high-volatility threshold 0.30 annualized, trend band 0.01, drawdown
trigger 0.15. Warm-up is max(trend_window, volatility_window+1, drawdown_window).

Realized volatility is sample standard deviation of recent close-to-close simple
returns times sqrt(252). Current rolling drawdown is `1-close/max(recent_closes)`;
it is not full-sample drawdown. Classification priority is:

1. Volatility >= threshold: HIGH_VOLATILITY.
2. Drawdown >= trigger or close < SMA*(1-band): BEARISH.
3. Close > SMA*(1+band): BULLISH.
4. Otherwise: SIDEWAYS.

These are descriptive labels formed only from the available prefix, not hindsight
annotations or predictions. Filtering is disabled by default. When enabled, SPY
is the default common reference, independently of the traded symbol. Default
permitted regimes are BULLISH and SIDEWAYS. Unknown/warm-up or excluded regimes
force an effective FLAT intent, including an exit request for existing holdings.
The underlying model target is logged separately and retained during filtering.

## Timing, intents and risk

`StrategyAdapter` receives only Phase 2A's completed `CloseContext`. It appends
that session once and passes each model only its observed prefix. Model warm-up
is enforced before evaluation. Mismatched/future bars and repeated/nonascending
contexts are errors. Signal timestamps are actual XNYS session closes, including
early closes and DST. Eligible timestamps are the following in-range session's
scheduled open; weekends/holidays are skipped. A final-session intent has no
eligible in-range open and is expired by the existing engine.

The adapter's `SignalRecord` distinguishes raw model decision, effective filtered
target, indicator values, reason, timestamp, intended quantity and order ID. That
ID links to actual Phase 2A rejection/fill/expiry records. A signal is not a fill.
LONG means enter when flat and then hold, not continuously rebalance to a weight.
FLAT means request liquidation subject to order-size limits. Partial position
sales can require multiple sessions. A retained intent can emit a fresh next-close
order after rejection; each order has a new ID and one eligible session. No
terminal order is silently reused or carried forward.

`Allocation` defaults: maximum weight 20%, 100 shares/order, $500 principal/order.
These ceilings are intersected with Phase 2A limits for the strategy run. Position
weights can drift with prices; the original Phase 2A fill-time controls remain
authoritative. Entry sizing uses current close, known fees/slippage, and available
cash; binary search chooses the largest feasible whole-share estimate. The
adapter maintains a projected portfolio containing every current holding and
earlier queued buy, marked at the completed close. For candidate quantity q,
post-cost equity subtracts adverse slippage and cent-rounded fees; the test checks
available cash, order limits, **total** holdings / post-cost equity, and **every**
symbol's projected weight. Estimated buys reserve their full principal and fees,
add their marked holding, and reduce projected equity by costs before sizing the
next symbol. Thus later orders cannot spend the same cash or gross capacity.

Sells are emitted before buys and symbols are sorted for deterministic priority.
Pending sales reserve their estimated fees/slippage, but neither their proceeds
nor their exposure reduction become available to later buys. This deliberately
conservative envelope remains safe if an earlier sale fails; it can defer an
otherwise possible rotation until the next close. Pending orders from the previous
close have already filled/rejected before the adapter receives a new context.
Projected state is rebuilt each close, never carried across rejected orders.
Passive market-driven limit breaches do not trigger automatic liquidation; they
block new buys until the projected portfolio fits the limits. The unchanged
executor governs sales that reduce passive breaches and actual opening fills.

For example, at $100/share, $2,000 equity, a 20% per-symbol cap and 30% gross cap,
four QQQ shares leave room for two SPY shares. Fees and slippage can lower those
quantities. This is simple allocation, not a portfolio optimizer. Feasibility is
conditional on unchanged next-open marks and the stated costs; gaps, zero-volume
sessions and other execution constraints can still reject an intent. The original
Phase 2A executor remains the final authority. Standalone legacy `entry_size`
calls without `position_values` have only aggregate exposure and candidate-weight
information; supply the full reconciled mapping and symbol for all-position checks.

## Data and execution compatibility

Frames use the existing complete XNYS `[start, end)` contract. Copying/preflight is
reused from Phase 2A; missing, duplicate, non-finite or unsorted observations fail.
Extra future rows fail rather than being silently sliced. `adj_close` stays a
required compatibility column but is not a strategy context or executable price.

**Current Yahoo history cannot be realistically executed by this engine.** Split-
and distribution-adjusted prices, declared Yahoo/yfinance sources, and any nonzero
embedded split/dividend/capital-gain event are explicitly rejected. No adapter
renames adjusted columns or invents actions/quotes. Standalone indicators can
describe a supplied research-price series, but that is not a realistic executable
backtest or a point-in-time information guarantee. Demonstrations use synthetic
raw fixtures with explicit provider/version labels and zero synthetic actions.

Phase 2C extends `run_synthetic_research(..., corporate_data=...)` with a separate explicit
action schedule, evidenced raw execution frames and optional separately evidenced
point-in-time indicator frames. The default adapter causally normalizes its observed
history at effective splits; previously emitted decisions remain unchanged. Sizing
and fills always use raw prices. Receivables enter equity but never available cash
or gross stock exposure. Benchmarks receive matching symbol-subset contracts;
closed-episode statistics track split quantities and dividend income at entitlement.
See [CORPORATE_ACTIONS.md](CORPORATE_ACTIONS.md) for financial conventions,
availability requirements, boundary behavior and unsupported corporate actions.

Settlement, liquidity, partial order fills, exact opening-auction availability,
intraday risks and vendor truth remain outside the model. Daily zero-volume data
is an ex-post availability proxy inherited from Phase 2A. Python cannot prevent
an arbitrary custom strategy from capturing external future data; the built-in
models and prefix-isolation tests establish the supported interface's behavior.

## Evaluation and reports

Each run includes the entire requested window, including initial warm-up cash.
There are no external cash flows. Per-session return is `E[t]/E[t-1]-1`, with
starting capital as the first denominator. Annualization assumes 252 sessions:

- Total return and maximum daily-close drawdown reuse Phase 2A, including the
  initial-capital anchor. Annualized return is `(final/initial)^(252/n)-1`, where
  n includes every observed session. Final zero equity gives -100%.
- Sharpe is mean(simple daily returns)/sample_std(returns)*sqrt(252), with daily
  risk-free return fixed to zero. Sortino uses the same numerator and target zero;
  downside deviation is sqrt(mean(min(return,0)^2)) over **all** n observations.
- Ratios are unavailable for insufficient observations, zero denominators or
  undefined daily returns after zero equity. Unavailable fields contain JSON null
  plus a reason, not infinity or an invented zero. Annualized metrics on a short
  synthetic path are arithmetic illustrations, not statistical evidence.
- Executed fill count is separate from completed flat-to-flat position episodes.
  Episode P&L sums realized sale P&L until the symbol is flat, including allocated
  buy fees and sell fees. Win rate counts positive completed episodes / all
  completed episodes (break-even episodes remain in the denominator). Profit
  factor is positive episode P&L / absolute negative episode P&L; no losses or no
  completed episodes is explicitly unavailable. Open episodes are not counted as
  completed wins/losses; realized/unrealized ledger P&L remains separately reported.
- Costs separate actual fees and directional slippage loss relative to each fill's
  opening reference. Exposure is holdings/equity at daily closes; average and
  maximum exposure are unavailable if any denominator is zero. No intraday exposure
  or stop-loss guarantee is inferred.

SPY and QQQ references are independent whole-share buy-and-hold simulations using
the same starting cash, requested dates, costs and caller-supplied engine limits.
They submit one entry intent at the first close for the next open, preserving the
timing rule. They do not use the strategy-specific allocation/filter. A missing
reference or unfilled entry produces an explicit unavailable comparison and keeps
any rejection log; a cash-only failed entry is not labelled market exposure.
Comparisons use exact calendar alignment and total-return differences, not alpha
or significance. No reference prices are downloaded or filled automatically.

`write_research_report` composes the existing equity CSV/PNG, order/trade/event
logs and snapshots for strategy and available benchmarks. Each export uses a new
`run-<uuid>` child directory, including re-exports of an identical result. Old
experiments and legacy flat-layout artifacts are preserved, never silently reused
or removed. Missing/unfilled comparisons remain explicit with a reason; absent
benchmarks have no copied artifact directory in the new run.

Files are first written under `.incomplete-*` in the same output container. A
`COMPLETE.json` manifest records the predefined expected artifact inventory, export ID,
UTC report-generation timestamp,
and SHA-256 of every other artifact. Only then is the directory renamed atomically
to `run-<uuid>`. A valid published report requires **both** the `run-*` directory
name and a complete, matching manifest. Never discover results by recursively
opening arbitrary charts, old flat-layout files, or `.incomplete-*` directories.
Interrupted exports remain unpublished even if all their files were staged; retries
create fresh directories. No automatic retention/deletion policy is implemented.
This assumes local-filesystem atomic rename; it is not a power-loss durability or
concurrent hostile-filesystem guarantee.

`ResearchResult.provenance_json` stores an immutable run-time snapshot, captured
before callbacks and completed with validated dataset coverage. It includes:

- Git HEAD, dirty state (including ordinary untracked files), status/diff hashes,
  committed-environment lockfile hash and whether installed source matches the
  checkout. Git reads disable optional locks and never write tracked source.
- Source hashes for the entire installed AlphaForge package, including Phase 2A,
  plus the strategy class source file when available. Source/config changes
  detected during a run cause an error. Export does not re-read these identities.
- A canonical configuration and its SHA-256: strategy class/parameters, allocation,
  filters, requested window/holdout, provider/version, caller/effective risk limits
  and execution costs. The recorded parameters are frozen, not read back from a
  potentially mutated caller object during export.
- Per-symbol source/version, price basis, input-frame hash, actual first/last
  sessions, row count and successful complete-calendar/duplicate validation;
  relevant Python/package versions including plotting; execution assumptions.

Additional `signals.json` and `research.json` retain decisions, metrics and
benchmark explanations. Input SHA-256 covers a Parquet representation under
recorded versions, not provider HTTP bytes. Source/version remain caller
attestations; no acquisition timestamp is invented for supplied frames. Missing
Git or custom-class source is explicitly marked unavailable, never reported as
clean/verified. Source hashes describe files at run start: use a fresh process
after editing/reinstalling code; arbitrary monkey-patched code, external custom
dependencies and captured state are outside this provenance guarantee.

Decimal values serialize as strings. Economic results, frozen provenance and
financial artifacts remain deterministic under identical inputs/environment.
Export UUID/time intentionally differ, so report envelopes and their manifest
hashes are not expected to be byte-identical across exports. Tests compare the
economic payload and independently verify each export's manifest and UTC time.

## Demonstration and reserved period

```bash
uv sync --locked
UV_NO_EDITABLE=1 uv run --reinstall-package alphaforge python -m alphaforge.strategies.example
UV_NO_EDITABLE=1 uv run python -m pytest -q
UV_NO_EDITABLE=1 uv run ruff check .
UV_NO_EDITABLE=1 uv run ruff format --check .
```

The documented non-editable installation workaround is reused; dependencies and
`uv.lock` are unchanged. Reports go to Git-ignored `reports/strategies/`. The fixed
demo uses XNYS sessions [2024-01-02, 2024-05-01), with five scaled versions of an
explicit triangular price path. It runs MA(3,8), breakout(5,3), RSI(5,30,55), and
z-score(5,-1,0), with $0.10/fill and 5 bps slippage. Only the MA demo enables a
SPY regime filter (8,5,8 windows, high-volatility threshold 1). Smaller windows
make functional behavior visible; they were not selected by a historical search.
Every report labels this synthetic illustration. All four results are retained;
no best-performing combination is selected or recommended.

`ResearchWindow` defaults to a reserved holdout beginning **2027-01-01**, which is
future to the authorization date. Runs require `start < end <= holdout_start`;
no signal/benchmark/metric evaluates that reserved period. The boundary is explicit
and reproducible, never automatically advanced or optimized. Callers can configure
a predeclared boundary, but this cannot certify that they have not inspected other
data outside this application. Existing historical data inspection is not evidence
of an untouched historical holdout. Phase 2B performs implementation and fixed
demonstrations only; parameter evaluation, genuinely untouched out-of-sample
evaluation and statistical validation belong to separately authorized Phase 3 work.
