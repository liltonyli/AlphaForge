# AlphaForge

Reproducible daily market-data infrastructure for US equities and ETFs. Phase 1
downloads, validates, versions, and plots data for **SPY, QQQ, NVDA, AMD, MSFT**.
It contains no strategy, backtest, brokerage connection, or order submission.
Phase 2 requires explicit investor approval.

## Quick start

Requirements: Python **3.12**, [uv](https://docs.astral.sh/uv/), and Internet access
for package installation and the initial market-data request. From this directory:

```bash
uv sync --locked
uv run alphaforge run --config configs/phase1.toml
```

The committed `uv.lock` pins direct and transitive dependencies. The default
configuration requests daily sessions from **2020-01-01 inclusive to 2025-01-01
exclusive**. This fixed range avoids an incomplete current session. Re-running a
valid cached request does not require another market-data download.
Relative data and chart paths resolve from the parent of the configuration
directory (the project root for `configs/phase1.toml`).

Run each pipeline stage separately:

```bash
uv run alphaforge ingest --config configs/phase1.toml
uv run alphaforge validate --config configs/phase1.toml
uv run alphaforge plot --config configs/phase1.toml
```

The comparison chart is saved to `reports/normalized_prices.png`. Raw provider
frames are stored under `data/raw/`; validated datasets and their provenance are
stored under `data/processed/`. Generated data, plots, caches, and credentials are
excluded from Git. See [PROGRESS](docs/PROGRESS.md) for the actual verification
results and any external access blocker.

If the home directory is read-only, set writable caches before running commands:

```bash
export UV_CACHE_DIR="$PWD/.cache/uv"
export MPLCONFIGDIR="$PWD/.cache/matplotlib"
```

## Refresh and extend data

To deliberately obtain a new source snapshot:

```bash
uv run alphaforge ingest --config configs/phase1.toml --refresh
```

To extend an existing range, retain its `start`, increase `end` in the TOML file,
then run:

```bash
uv run alphaforge ingest --config configs/phase1.toml --incremental
uv run alphaforge validate --config configs/phase1.toml
uv run alphaforge plot --config configs/phase1.toml
```

Incremental updates re-fetch an overlap and compare it against the stored data.
Changed historical values or new corporate actions trigger a full refresh to
avoid mixing adjustment bases. This cannot detect every revision outside the
overlap: periodically use `--refresh`, and retain the exact snapshot used by an
experiment. Do not modify a stored dataset to make validation pass.

## Data interpretation

- `open`, `high`, `low`, and `close` are Yahoo's **split-adjusted historical
  prices**, not the original executable quotes from each historical session.
- `adj_close` also reflects the provider's distribution adjustments. The chart
  uses only this column, divided by its first value and multiplied by 100.
- The chart is a comparison of adjusted historical prices, **not strategy
  performance**. It models no execution, trading costs, cash, or portfolio.
- Session labels are normalized to New York exchange dates and checked against
  the XNYS calendar, including market holidays. Missing or duplicate sessions,
  invalid prices, and inconsistent OHLC values cause validation failure.
  Missing prices are never synthesized or forward-filled.
- Historical adjustments and vendor corrections may be revised after the fact.
  These snapshots are not a point-in-time information database, and this
  hand-selected universe cannot establish absence of survivorship bias.

The initial adapter uses the community `yfinance` package. Yahoo data access and
use remain subject to the provider's current terms; package availability does not
grant redistribution or commercial data rights. This is a prototype data source,
not an institutional-quality guarantee. No paid data service is configured.

## Verify the project

```bash
uv run pytest
uv run ruff check .
uv run ruff format --check .
```

Unit tests use explicitly synthetic fixtures and do not require market-data
network access. A successful unit suite does not establish that Yahoo is reachable
or that downloaded observations are economically correct. Run the pipeline to
check external access and the downloaded dataset independently. Failed provider
requests must be resolved or recorded; they are never replaced with synthetic
market data.

## Project guide

- [AGENTS.md](AGENTS.md): persistent implementation and scope rules.
- [Architecture](docs/ARCHITECTURE.md): data contracts, validation, storage, and
  update semantics.
- [Progress](docs/PROGRESS.md): completed work, actual checks, and pending work.
- [Development budget](docs/DEVELOPMENT_BUDGET.md): approvals and expense ledger.
- [Research log](docs/RESEARCH_LOG.md): decisions and methodological limitations.

NumPy, pandas, PyArrow, yfinance, exchange-calendars, and Matplotlib supply the
Phase 1 runtime. Pytest and Ruff provide verification. DuckDB, statistical and
machine-learning libraries, dashboards, and broker SDKs are deferred until an
approved task needs them. Development expenditure is separate from the USD 2,000
research capital; no purchases are authorized by this repository.
