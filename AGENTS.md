# AlphaForge engineering rules

- Human summaries are Chinese; source code and documentation are English.
- Work is limited to Phase 1 until the investor explicitly approves Phase 2.
- US equities and ETFs only. Initial universe: SPY, QQQ, NVDA, AMD, MSFT.
- Never fabricate observations, test results, statistical evidence, or performance.
- No live brokerage integration, orders, paid services, or automatic purchases.
- Initial research capital is USD 2,000; development budget ceiling is USD 300
  over 12 weeks, with zero spending authorized. Keep the two budgets separate.
- Inspect and reuse existing code. Prefer small, independently testable changes.
- Use Python 3.12+, type hints, pytest, Ruff, and the committed uv.lock.
- Keep provider output separate from processed datasets. Never fill missing prices.
- Record UTC acquisition time, query bounds, provider, software versions, source
  and output hashes, calendar, adjustment semantics, and a dataset version.
- Yahoo OHLC is split-adjusted historical data, not original executable quotes.
  Adjusted close also reflects distributions. Do not mix their conventions.
- Tests use explicitly synthetic fixtures; network calls are not unit tests.
- Do not silently truncate requested coverage or accept missing exchange sessions.
- Generated data, credentials, .env files, caches, and plots stay out of Git.
- Update docs/PROGRESS.md after each coherent milestone. Record actual verification
  and external blockers; do not imply collaborator approval without evidence.
- Phase 1 commands: `uv sync --locked`, `uv run alphaforge ingest --config
  configs/phase1.toml`, `uv run alphaforge validate --config configs/phase1.toml`,
  `uv run alphaforge plot --config configs/phase1.toml`, `uv run pytest`,
  `uv run ruff check .`, `uv run ruff format --check .`.

## Data contract

Processed frames have one symbol and one row per New York session. Required
columns: `date` (timezone-naive normalized session date), `symbol`, `open`,
`high`, `low`, `close`, `adj_close`, `volume`, `dividends`, `stock_splits`,
`capital_gains`. Input range is [start, end), dates are ISO 8601. Prices must
be finite and positive. Volume and distributions must be finite and nonnegative;
split values are zero for no event and positive ratios for events. Rows are
strictly ascending and unique. Missing sessions are errors. No price imputation.
Use XNYS calendar sessions for the initial liquid US equity/ETF universe.
