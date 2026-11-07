# Phase 2B strategy research framework

## Scope and entry points

Phase 2B was explicitly authorized by the current task on 2026-11-06. Local
verification found Darwin, Python 3.12.16, and clean main at `22c848d`, containing
merged Phase 2A and financial fixes `03d0f30`. Work is on
`feature/phase2b-strategy-engine`. Phase 3 is not authorized by this implementation.

The `alphaforge.strategies` package adds fixed-configuration research models,
indicators, a descriptive regime filter, sizing, evaluation and report composition.
It reuses the unchanged Phase 2A engine, accounting, risk checks and reporting.
There is no live order API, broker, download, optimization or parameter search.
Capital defaults to USD 2,000; the development budget remains separate and no
spending is authorized. The universe remains SPY, QQQ, NVDA, AMD and MSFT.

```python
from pathlib import Path

from alphaforge.backtesting.models import DataSource, PriceBasis
from alphaforge.strategies import MovingAverageTrend, ResearchSpec, ResearchWindow, run_research
from alphaforge.strategies.research import write_research_report

# frames must already contain validated raw, action-free daily observations.
# This declaration describes actual synthetic fixtures; do not relabel Yahoo data.
source = DataSource("synthetic", "my-explicit-fixture-v1", PriceBasis.RAW, True)
window = ResearchWindow("2024-01-02", "2024-05-01", holdout_start="2027-01-01")
spec = ResearchSpec(MovingAverageTrend(), symbols=("SPY", "QQQ"))
result = run_research(frames, source, window, spec)
```

Use `write_research_report(result, Path("reports/my-research"))` to export locally.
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
cash; binary search chooses the largest feasible whole-share estimate. Cash is
reserved for queued buys, while unfilled sale proceeds are not credited. Sells
are emitted before buys and symbols are sorted for deterministic priority. This
is deliberately simple allocation, not a portfolio optimizer. The next open can
gap and cause rejection under cash, notional or concentration constraints.

## Data and execution compatibility

Frames use the existing complete XNYS `[start, end)` contract. Copying/preflight is
reused from Phase 2A; missing, duplicate, non-finite or unsorted observations fail.
Extra future rows fail rather than being silently sliced. `adj_close` stays a
required compatibility column but is not a strategy context or executable price.

**Current Yahoo history cannot be realistically executed by this engine.** Split-
and distribution-adjusted prices, declared Yahoo/yfinance sources, and any nonzero
split/dividend/capital-gain event are explicitly rejected by Phase 2A. No adapter
renames adjusted columns or invents actions/quotes. Standalone indicators can
describe a supplied research-price series, but that is not a realistic executable
backtest or a point-in-time information guarantee. Demonstrations use synthetic
raw fixtures with explicit provider/version labels and zero synthetic actions.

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
logs and snapshots for strategy and available benchmarks. Additional `signals.json`
and `research.json` contain parameters, implementation hashes, input frame hashes,
source/version, bounds, holdout policy, package versions, metrics and explanations.
Input SHA-256 covers a Parquet representation under locked versions, not provider
HTTP bytes. Decimal values serialize as strings. Repeated identical runs and
reports are checked for equality/byte identity under the same environment.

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
