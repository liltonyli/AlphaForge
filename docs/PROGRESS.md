# Progress

## Phase 1 — completed, 2026-11-06

Phase 1 acceptance criteria are met. Phase 2 has **not** started and requires
explicit investor approval. No live account, broker SDK, order submission,
strategy, backtest, or paid service was introduced.

### Implemented

- Python 3.12 package, CLI, Git repository, persistent engineering rules, and
  direct/transitive dependency lockfile.
- Configurable yfinance daily-history adapter with bounded retries and JSON logs.
- Strict OHLC, numeric, duplicate, symbol, timezone, corporate-action, and full
  XNYS session-coverage checks; no price filling or silent date truncation.
- Separate raw and processed Parquet snapshots, provider parameters, UTC acquisition
  times, software versions, adjustment conventions, SHA-256 integrity checks,
  immutable version identifiers, and atomic latest pointers.
- Exact-range cache reuse and conservative incremental extensions. Changed overlap
  or new corporate actions trigger a complete refresh. Invalid source snapshots
  are retained for diagnosis and do not replace a valid processed version.
- Adjusted-price comparison chart, dataset-linked chart metadata, offline
  validation, and automated synthetic tests.
- Run instructions, architecture, research decisions, and development budget ledger.

### Real provider run

The requested interval is **[2020-01-01, 2025-01-01)**. Actual first/last sessions
are **2020-01-02 / 2024-12-31**. Source: Yahoo via yfinance, downloaded on
2026-11-06; exact UTC timestamps appear in source manifests. These are real
provider observations, separate from synthetic unit-test fixtures.

| Symbol | Rows | Missing sessions | Duplicate sessions | Dividend events | Split events |
| --- | ---: | ---: | ---: | ---: | ---: |
| SPY | 1,258 | 0 | 0 | 20 | 0 |
| QQQ | 1,258 | 0 | 0 | 20 | 0 |
| NVDA | 1,258 | 0 | 0 | 20 | 2 |
| AMD | 1,258 | 0 | 0 | 0 | 0 |
| MSFT | 1,258 | 0 | 0 | 20 | 0 |

Total: **6,290 validated rows**. All five datasets align on the same sessions.
No validation warnings were returned for these datasets. NVDA's 4:1 split on
2021-07-20 and 10:1 split on 2024-06-10 were preserved in the action column.
The generated `reports/normalized_prices.png` uses adjusted close normalized to
100, with a labeled logarithmic axis. It is not a strategy-performance report.

The first integration attempt exposed a calendar-boundary bug when a request
starts on a holiday. Calendar construction was padded, regression tests were
added, and the complete real download/validate/plot pipeline then succeeded.
Rejected raw versions and their failure metadata remain available locally.

### Actual verification

Commands were run from the repository root. This managed environment has a
read-only home, so `UV_CACHE_DIR=/workspace/work/uv-cache` and
`MPLCONFIGDIR=/workspace/work/matplotlib` were used where needed. Portable
project-local cache settings are documented in README.md.

| Check | Actual result |
| --- | --- |
| `uv lock` then `uv sync --locked` | Successful resolution and installation |
| `uv run alphaforge run --config configs/phase1.toml` | Successful real download, validation and plot for all five symbols |
| `.venv/bin/pytest -q --junitxml=reports/test-results.xml` | **121 passed**, 58 deprecation warnings, 3.89 seconds |
| `.venv/bin/ruff check .` | Passed |
| `.venv/bin/ruff format --check .` | Passed; 19 Python files formatted |
| `git diff --check` | Passed |
| `uv build --out-dir /workspace/work/dist` | Source distribution and wheel built successfully |
| `UV_PROJECT_ENVIRONMENT=/workspace/work/alphaforge-clean-venv uv sync --locked` | New virtual environment installed successfully |
| Clean-environment `alphaforge --help` | Exit 0; all four CLI commands registered |
| Real-data cached `run`, provider fetch patched to raise on any call | Exit 0; all five cached, **zero provider fetches** |
| SHA-256 comparison before/after cached plot regeneration | **Byte-identical PNG** |

Tests cover normalization, holidays and exceptional closures, invalid prices,
duplicates, incomplete sessions, raw preservation, hashes, cache mismatch and
corruption, failure isolation, incremental lineage, revision/action-triggered
full refreshes, provider retries, CLI exit status, and chart alignment/math.
The 58 warnings concern NumPy generic timedelta deprecation through pandas and
exchange-calendars, including two test expressions. They are not suppressed;
no test failed. Review compatibility before future dependency upgrades.

Local evidence: `reports/test-results.xml`, `reports/initial-ingestion.json`,
`reports/cache-verification.json`, `reports/validation.json`,
`reports/normalized_prices.metadata.json`, plus per-symbol data manifests.
Generated evidence and market data are excluded from Git.

### Limits and budget

- No external network or package-installation blocker remains.
- Structural validation is not independent market-data verification. Yahoo
  historical prices can be revised and are not point-in-time executable quotes.
- Incremental overlap checks cannot detect arbitrary older vendor revisions;
  periodically perform a full refresh and retain exact experiment snapshots.
- The selected surviving universe does not eliminate survivorship bias.
- Provider adjustment metadata currently describes Yahoo. Add vendor-specific
  conventions before activating any different provider adapter.
- No profitability, statistical significance, or trading-readiness claim is made.
- **New purchases: USD 0.** No subscription, extra credits, or paid hosting was
  bought. Existing platform/account usage charges are not observable here.

### Next task

After explicit investor approval, implement the Phase 2 deterministic daily-bar
portfolio-accounting core with next-session execution and synthetic accounting
tests before interpreting any strategy performance.
