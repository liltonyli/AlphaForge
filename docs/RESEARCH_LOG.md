# Research log

## 2026-11-06 — Phase 1 design decisions

**Scope.** Implement infrastructure only. The initial universe is SPY, QQQ,
NVDA, AMD, and MSFT. No strategy selection, hypothesis test, backtest, paper
trading, or live trading is performed. Phase 2 needs explicit investor approval.

**Acquisition window.** Use `[2020-01-01, 2025-01-01)` as a fixed set of completed
sessions. This is an engineering fixture for real-data ingestion, not a chosen
in-sample, validation, or untouched out-of-sample partition. Any later experiment
must define chronological partitions before inspecting strategy results.

**Provider choice.** Use yfinance for free prototyping behind an adapter. This
does not establish suitability for commercial use, redistribution, or production
trading. No paid provider is recommended or purchased at this stage. Evaluate
terms, price, coverage, and data quality before a future migration.

**Price conventions.** Yahoo historical OHLC is split-adjusted, even when
`auto_adjust=False`; adjusted close additionally reflects distributions. Preserve
both fields and corporate actions. Use only adjusted close in the normalized
comparison chart. Do not treat either the chart or retrospectively adjusted
prices as evidence of achievable historical execution or strategy returns.

**Integrity.** Preserve source-library output separately from normalized data.
Reject missing sessions, duplicates, non-finite prices, and inconsistent OHLC.
Keep acquisition metadata and version hashes. Do not fill gaps to make the
pipeline appear successful. Failed external access must be recorded in PROGRESS.

**Revisions.** Vendor history may change. An incremental overlap detects some
changes, while new corporate actions require a full refresh. Older revisions can
remain undetected until a full refresh. Retain exact experiment snapshots.

**Selection bias.** This small, currently selected liquid universe is convenient
for infrastructure development. It is not a point-in-time universe and does not
justify conclusions about a broad historical stock-selection strategy.

**Dependencies.** Use only the libraries required for data acquisition,
validation, Parquet storage, plotting, and tests. Defer statistical models,
DuckDB, machine learning, dashboards, and broker SDKs until a justified task.

**Evidence.** See `PROGRESS.md` for actual executed checks and data acquisition
results. Synthetic unit fixtures verify program behavior; they are not downloaded
market observations. No statistical significance, investment performance, or
collaborator approval is asserted by this log.
