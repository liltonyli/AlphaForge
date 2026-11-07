# Phase 2C corporate actions and data compatibility

Phase 2C adds an opt-in contract to the existing audited daily engine. It does not
replace the Phase 1 data pipeline, Phase 2A cash/basis/order implementation, or
Phase 2B strategy models. The user explicitly authorized this scope. No provider,
broker, paid dependency, optimization or real order routing was added.

**Real-market execution remains blocked for the available Yahoo datasets.**
Synthetic accounting support is not evidence that those datasets can be traded.

## Verified source semantics

The installed yfinance source and original dataset manifests were inspected.
`YFinanceProvider` requests `auto_adjust=False`, `back_adjust=False`, `actions=True`,
`repair=False`, `keepna=True`. In yfinance, `parse_quotes` copies Yahoo's chart
`indicators.quote` OHLCV and its separate `indicators.adjclose`. Its fallback when
`adjclose` is absent is close; a column name alone is not proof of adjustment.
`auto_adjust=True` would additionally multiply OHLC by `Adj Close / Close`; turning
it off does not undo Yahoo's upstream split adjustment.

| Existing field | Interpretation | Execution suitability |
| --- | --- | --- |
| open/high/low/close | Yahoo split-adjusted historical OHLC, without the additional dividend adjustment | Not original as-traded quotes |
| adj_close | Split- and distribution-adjusted close; retrospective total-return price proxy | Not an executable quote or a cash dividend ledger |
| volume | Preserved provider values; as-traded units not independently verified | Cannot attest raw historical share units |
| dividends/stock_splits/capital_gains | Provider-reported actions, potentially revised | No complete publication/payment-date evidence |
| data/**/raw | Unmodified provider DataFrame bytes, not HTTP responses | “raw” describes storage, not price convention |

Evidence includes NVIDIA's [2024 split FAQ](https://investor.nvidia.com/files/doc_downloads/2024/06/nvidia-2024-stock-split_faq_investors.pdf),
its [May 22 announcement](https://investor.nvidia.com/news/press-release-details/2024/NVIDIA-Announces-Financial-Results-for-First-Quarter-Fiscal-2025/),
and yfinance's [adjustment/repair notes](https://github.com/ranaroussi/yfinance/wiki/Price-repair).
The issuer specifies a 10-for-1 distribution after June 7 close, new share units
from June 10, and a $0.01 post-split dividend with June 11 record and June 28 payment.
The existing June 7 Yahoo close is about $120.888, June 10 about $121.790 with a
split factor 10. This is consistent with split-adjusted pre-event prices, not a
10-fold change in economic value. It does not independently establish the actual
unadjusted daily OHLC or volume. Multiplying those prices by a factor would be a
reconstruction, not independently verified quotes; this implementation does not do it.
The issuer's record date alone is not treated as an independently verified ex-date.

The five original snapshots, query bounds, acquisition times, raw and processed
hashes, installed provider-source hashes and actual coverage are recorded by the
compatibility report. Original files and dataset IDs are preserved. There is no
new download, silent price repair, source overwrite or missing-price imputation.

## Three separate contracts

Use `BacktestEngine.run_synthetic(..., corporate_data=CorporateData(...))` or
`run_synthetic_research(..., corporate_data=...)` for synthetic accounting tests.
Without the contract, these explicit demonstration APIs retain strict no-action
behavior. Historical `run` / `run_research` entry points are fail-closed as described
below. Imports are available from `backtesting.actions` and
`backtesting.contracts`. Tests in `tests/test_corporate_actions.py` provide runnable
synthetic construction examples.

1. **ExecutionContract**: the existing complete daily frame schema; normalized
   timezone-naive New York session dates; OHLC in USD per **as-traded share**;
   volume in as-traded shares; raw basis only. `adj_close` must equal raw `close`
   as a compatibility placeholder and is never used for fills. Embedded action
   columns must be zero: actions live only in the separate schedule. `DataSource`
   provider and dataset ID must match `Evidence`. Evidence carries UTC acquisition
   timestamp, upstream source SHA-256, and a source reference. Acquisition cannot
   predate the final completed bar. A separate verification reference is required
   (HTTPS for non-synthetic data); per-symbol frame hashes must match. Hashes cover
   the Parquet representation including the index, not vendor HTTP bytes.
2. **ActionSchedule**: exact `[start,end)` coverage and an explicit `complete=True`
   source attestation, including periods with no events. Each action has a unique
   ID, symbol, USD currency, source evidence and `known_at` timestamp. Effective/ex
   timestamps identify the XNYS open of the first session in the new units or
   without dividend entitlement. A source describing distribution after an earlier
   close must be mapped explicitly to that first open; arbitrary midnight or
   intraday timestamps are rejected. The action must have been known by that open
   and before its source snapshot. Same-symbol same-type same-date events with
   different IDs are also rejected; corrections need a new coherent input version.
3. **IndicatorData**, optional: separately hashed/evidenced complete frames, explicit
   units, `point_in_time_fixed_units` convention, and aware `available_at` on every
   row. Availability must be no later than that session close and its source
   acquisition. Only the current row is passed to the callback. This fixed-unit
   series is not rebased again by the engine. It never supplies fill prices,
   position marks or sizing prices. Retrospective Yahoo adjustments cannot be
   declared point-in-time without independent evidence of their historical availability.

These are explicit caller attestations plus mechanical checks, **not automated
vendor authentication**. A URL or checksum cannot prove a vendor's semantics,
action completeness or historical availability. No real data adapter has passed
this evidence requirement. Declared Yahoo/yfinance and adjusted execution bases
remain rejected, even with a corporate contract or a misleading raw label.

## Execution admission and trust boundary (audit remediation)

`DataSource` labels, an `illustrative` boolean, a URL and a SHA-256 do not prove
where numbers originated. The old public `run` path could therefore bypass the
execution contract. It is now separated explicitly:

- `BacktestEngine.run` and `run_research` are historical entry points. They require
  the complete contract, validate source/frames/contracts, and **still reject**:
  no independently approved historical provider adapter exists in this version.
  A renamed provider, `provider="synthetic"`, `illustrative=True`, or a fully
  self-authored contract cannot enable these paths. Rejection precedes ledger,
  order, strategy callback and report creation. There is no configuration flag
  or caller-provided approval token to unlock historical execution.
- `BacktestEngine.run_synthetic` and `run_synthetic_research` explicitly select
  illustrative testing. They require consistent metadata (`provider="synthetic"`,
  raw basis, `illustrative=True`); this is a consistency check, **not authentication**.
  They retain all frame/action/calendar/risk checks, require supplied corporate
  contracts to validate, and never produce verified historical execution claims.
  Reports/provenance identify `synthetic_demonstration_only`. Public publishers
  refuse results relabelled as historical sources.

Migration is intentional: synthetic callers must choose the synthetic API by name;
the old ordinary entry point never infers demo permission from source labels.
Existing numerical tests and examples use that explicit path, preserving their
financial assertions. Historical execution is not claimed to be supported.

No in-process Python API can distinguish a copied real price from an invented
number, stop a malicious caller from feeding real numbers into a demo function,
or stop callers from constructing/replacing dataclasses or monkeypatching code.
The security boundary is **which execution mode can be authorized**, not a claim
that labels authenticate synthetic origin. Deliberate misuse of the demo API
remains unverified illustration and cannot unlock the historical API. The low-level
Portfolio/ExecutionSimulator are accounting test primitives, not authenticated
market-data entry points. Enabling historical execution requires a separately
reviewed provider-bound verification mechanism, immutable price/action evidence
and tests that bind that evidence to the exact input; it must not be a label switch.

## Accounting and event order

Each session uses this deterministic sequence:

1. Apply splits effective at this open, sorted by event ID. Reject pending orders
   for that symbol as terminal: their old share units are unsafe. No fee is charged,
   no order is silently resized, and no rejected ID is reused. The strategy may
   create a fresh intent after this close for the following session.
2. Establish ordinary dividend entitlement using holdings carried into the
   ex-session, **after any same-session split and before opening trades**. Dividend
   amount is explicitly per ex-session share. Record a receivable and dividend
   income; do not change cash or trading cost basis.
3. Execute remaining next-open orders using raw prices and existing fee, slippage,
   cash, concentration, gross-exposure and terminal-ID rules.
4. On the exact verified payment date, convert receivable to cash after opening
   executions and before closing valuation. A date alone does not establish
   pre-open receipt; payment-day opening orders cannot spend this money. This is
   a conservative daily scheduling assumption, not an asserted intraday payment time.
5. Value raw closing holdings plus cash plus receivables; provide the immutable
   completed-close context, collect next-session intents, and log the final snapshot.

Ordinary entitlement follows ownership before the ex-date; buying at ex open does
not qualify, selling at ex open or between ex and pay does not erase entitlement.
See [Investor.gov's ex-dividend explanation](https://www.investor.gov/introduction-investing/investing-basics/glossary/ex-dividend-dates-when-are-you-entitled-stock-and).
An optional record date is retained as metadata and must lie between ex and pay;
absence does not require guessing because explicit ex and pay dates govern this
supported ordinary schedule. Missing pay dates, pay before ex, and non-session pay
dates are rejected. No shifting to a guessed business day. Special distributions
and due-bill rules are unsupported.

Split quantity is `old_quantity * numerator / denominator`, using exact integer
arithmetic. Forward and reverse splits are accepted only when the result is a
whole number of shares within the existing 1e9 quantity bound. Non-integral results
abort the run before that action mutates balances; no successful result is emitted.
Earlier callbacks may already have run, so this is not rollback of arbitrary caller
side effects. Cash-in-lieu is not invented. Cost remains exactly the booked total;
the remaining cost pool is re-anchored in new share units. A full sale still releases
all cost residuals. Both action identity and economic-event identity prevent duplicates.

Trading accounting retains six-decimal prices, 80-digit Decimal arithmetic,
24-decimal pooled partial-sale cost allocation, exact sub-cent principal/cash and
cent-rounded fees. Dividend amount times entitled quantity remains exact sub-cent
cash/receivable under that same economic settlement policy; cent rounding is for
presentation, not per-share principal rounding. Taxes and broker rounding are absent.

```
equity = cash + raw_marked_holdings + unpaid_dividend_receivables
       = starting_cash + realized_trading_pnl + unrealized_trading_pnl + dividend_income
```

Dividend income is recognized once at entitlement. Payment transfers an asset;
it adds no second income or return. Receivables count as equity but are neither
spendable cash nor gross stock exposure. Both execution risk checks and strategy
sizing respect this distinction. Splits introduce no economic weight change at
proportionately adjusted raw prices; market drift is handled by existing risk rules.
Passive breaches do not force liquidation; new orders still face all projected limits.

## Independent numerical checks (all prices synthetic)

Starting capital is $2,000; all unspecified fees/slippage are zero.

| Event / mark | Cash | Shares | Total basis | Trading realized | Trading unrealized | Receivable | Dividend income | Equity |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| June 3 close: intent to buy 10 | 2000 | 0 | 0 | 0 | 0 | 0 | 0 | 2000 |
| June 4 open: buy 10 at 100, close 100 | 1000 | 10 | 1000 | 0 | 0 | 0 | 0 | 2000 |
| June 5 ex $1/share, close 99 | 1000 | 10 | 1000 | 0 | -10 | 10 | 10 | 2000 |
| June 6 open: sell 10 at 99 | 1990 | 0 | 0 | -10 | 0 | 10 | 10 | 2000 |
| June 7 pay after open | 2000 | 0 | 0 | -10 | 0 | 0 | 10 | 2000 |

Hand calculations: purchase costs `10*100=1000`; entitlement `10*1=10`;
sale yields `10*99=990`; final cash `2000-1000+990+10=2000`. Payment leaves equity
unchanged. The test compares literal expected tuples to every engine snapshot.

Separate split cases start with 10 shares at $100 and $1,000 cash/basis: 2-for-1
produces 20 shares at $50; 10-for-1 produces 100 at $10; 1-for-2 produces 5 at $200.
All retain $2,000 equity and $1,000 basis. Three shares in a 1-for-2 split are rejected.
The sub-cent test buys 1,000 at $1.005, splits into 2,000 at $0.5025, then sells in
partitions 1/999/1,000: final cash $2,000, zero residual basis and zero trading P&L.

With $1 per-fill fee and 100 bps slippage, buy 10 against $100 open costs $1,011;
2-for-1 leaves 20 shares and $1,011 basis; sale against $50 open receives
`20*49.50-1=989`. Final cash is `2000-1011+989=1978`, trading loss $22,
fees $2 and directional slippage $20. No split profit is introduced.

## Strategy causality and reporting

Without separate indicators, the built-in adapter re-expresses its **already
observed prefix** in current share units only when a split becomes effective:
prior OHLC multiply by denominator/numerator, volumes by the reciprocal. The
current raw bar remains unchanged. Previously emitted signal records are immutable;
future split schedules are not provided to the strategy. Ordinary dividends do not
rebase this price-only series; a raw ex-dividend price drop may affect its signals.
Do not interpret it as a total-return signal series.

Explicit indicator series bypass this rebasing. Raw bars always determine sizing
and execution. Custom callbacks receive only the current raw/indicator bars,
current snapshot and applied split notices. They must handle their own historical
units and must not close over future input data; Python callbacks are not sandboxed.
Prefix tests change future prices and append data for all four strategy models;
the only excluded difference is the last truncated session's next-open eligibility,
which is `None` at the requested boundary, not a changed historical decision.

Benchmarks use the same action ledger and symbol-subset contracts. Equity and
trade statistics include income once; completed position episodes account for
split quantities and attribute ordinary dividend income at ex entitlement, even
if cash arrives after liquidation. Open episodes remain explicitly open.
Corporate runs export `corporate_actions.json`, contract metadata, dividend income
and receivables. Existing isolated research runs, COMPLETE manifests and provenance
remain in effect. Compatibility reports are also isolated and published only
when inspection completes; a complete inspection is not a successful backtest.

Both `write_report` and `write_research_report` now share the Phase 2B publication
protocol in `backtesting.publication`. The output argument is a container; use the
returned `run-<id>/summary.json` or `run-<id>/research.json` path. Each attempt writes
only into a fresh `.incomplete-*` directory. A predefined artifact inventory must
match exactly before `COMPLETE.json` is written and the directory is renamed
atomically. The manifest records expected paths, SHA-256 hashes, run ID and UTC
generation time. Missing/extra files or symlinks abort publication. An interrupted
attempt is never a published run, even if rename failed after writing its manifest:
consumers require both the `run-*` name and matching COMPLETE inventory/hashes.
Existing root files and prior completed runs are preserved, never mixed into the
new report. No automatic retention/deletion policy is introduced. This protocol
does not defend against hostile concurrent filesystem writers or post-publication
tampering; consumers must verify the hashes.

## Validation, boundaries and unsupported cases

All old calendar/price/session checks remain. Frame hashes reject source revisions;
no automatic revision repair occurs. An open or close move of **50% or more** from
the previous close, after an explicitly declared split, requires a sourced
`GapReview` explanation. The engine never infers a split from a gap. This heuristic
cannot detect all bad data or prove that a gap is economically valid. Redundant or
out-of-range gap acknowledgements are rejected.

Runs start with cash only: no imported holdings, pre-window dividend receivables,
or cross-run state. Actions effective before start or at/after exclusive end are
rejected. An action on the first session applies to zero initial holdings;
previous split history is not replayed into already-current execution units.
A declared in-range dividend paid after end stays a receivable in terminal equity;
there is no invented terminal payment or automatic liquidation.

Unsupported: fractional ownership/cash-in-lieu, special/stock dividends, capital
gain distributions, return of capital, spinoffs, mergers, symbol changes, delistings,
withholding/taxes, DRIP, currencies other than USD, settlement delays, non-session
payments, late/ambiguous action knowledge, and missing executable prices. Sale
cash remains immediately reusable under the existing research settlement assumption.
The low-level Portfolio methods require the engine's event ordering; they are not
an independently scheduled clearing/settlement service. Real deployment remains
outside scope.

## Reproduce evidence

```bash
UV_NO_EDITABLE=1 uv run --reinstall-package alphaforge python -m pytest -q --junitxml=reports/phase2c-tests.xml
UV_NO_EDITABLE=1 uv run ruff check .
UV_NO_EDITABLE=1 uv run ruff format --check .
UV_NO_EDITABLE=1 uv run python -m alphaforge.backtesting.compatibility
```

The last command is entirely offline. It verifies stored source/output hashes,
validates all five snapshots and attempts only the NVDA June 6–12, 2024 execution
gate with its truthful split-adjusted label. The expected outcome is a documented
refusal before any callback or fill; performance is explicitly unavailable.
It preserves prior reports under `reports/phase2c-compatibility/run-*` and records
Git state/source hashes rather than editing tracked files to determine provenance.
A verified independent as-traded OHLCV source, complete authoritative action dates
and historical availability evidence are the next prerequisites for a real run.
