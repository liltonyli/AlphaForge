# Phase 2D-B: bounded Alpaca historical-data verification

This is a read-only SPY verification prototype, not a provider integration or an
execution-data adapter. It adds no broker SDK, account/order calls, strategy run,
corporate-action processing or performance claims. Phase 2C admission is unchanged.
API success, declared raw adjustment and matching hashes do not authenticate prices.

## Run locally

Use the committed lockfile and existing Python 3.12 environment. No dependencies
were added. Put the two local credentials in the project-root `.env` under the
names `ALPACA_API_KEY` and `ALPACA_SECRET_KEY`. The loader checks Git ignores that
file, reads only those assignments, supports simple surrounding quotes, and never
executes shell expansions. Do not paste credentials into commands, source or reports.
A tracked/nonignored or symlinked credential file is rejected. Imports/unit tests
never load the real `.env` or call the network.

```bash
UV_NO_EDITABLE=1 uv run --reinstall-package alphaforge python -m alphaforge.verification.alpaca --start 2026-06-01 --end 2026-06-06
```

The only request endpoint is
`https://data.alpaca.markets/v2/stocks/SPY/bars`, using GET with explicit `1Day`,
`sip`, `raw`, USD and `asof=-` (disable automatic historical symbol mapping).
No caller-selectable hostname or redirect following is provided. Authentication
uses headers only; URLs and saved request parameters contain no credentials.

Supported intervals are canonical ISO `[start,end)` New York civil dates, at most
31 days and containing an XNYS session. An aware injected clock is compared first
with the last XNYS scheduled close (including early closes), then with midnight
after that session in America/New_York. Both boundaries must have elapsed before
HTTP. DST is resolved separately at each local bound. Weekend/holiday padding in
the requested interval does not postpone the last trading day's bucket end.
Scheduled close alone does not finish the vendor daily volume aggregation: extended
hours conditions may still add volume. Elapsed midnight also does not prove vendor
finalization or exclude later corrections. Every report retains
`vendor_finalization="unverified"` and `final_completeness=false`; successful
responses include the checked UTC time, scheduled close and daily bucket end.
The tool maps the exclusive local end to one microsecond
before New York midnight at that bound because the API end is inclusive. For the
five-session example the actual API bounds are:

- start: `2026-06-01T00:00:00-04:00`
- inclusive end: `2026-06-05T23:59:59.999999-04:00`

The client follows `next_page_token`, preserving provider order. Repeated tokens,
page limits or failed later pages fail the attempt; no partial success or silent
truncation. Defaults: 10-second socket timeout, two attempts per page, five pages,
and at most 2 MiB per response. Constructor limits cap these at 30 seconds, three
attempts and ten pages. Retries cover network failures, selected 5xx responses and
429; permanent errors including 401/403 are not retried. Numeric Retry-After up to
five seconds is respected; longer or ambiguous delays return a deferred failure
rather than retrying early. HTTP error bodies, reason strings and arbitrary
transport exception messages are never retained or printed.

## Validation and output contract

Daily timestamps must be timezone-aware and land at midnight in America/New_York.
For the live June sample, all five timestamps were `04:00:00Z`: these identify daily
bucket starts, not trades occurring at midnight. Winter midnight uses `05:00:00Z`.
The tool rejects naive/intraday timestamps instead of guessing their session.

Validation reuses Phase 1's XNYS and OHLC checks: exact session coverage, strictly
ascending unique dates, finite positive prices, consistent low/open/close/high,
and finite nonnegative integer volume in as-reported shares. Volume is checked on
the original JSON integer/Decimal before any float conversion: negatives, fractional
values, booleans, strings, nonfinite numbers and values outside `[0, 2**63-1]` fail.
Valid integers, including those above `2**53`, are preserved exactly as signed
int64 in pandas and Parquet. A mathematically integral decimal token such as
`1000.0` or `1e3` is accepted without rounding. Missing prices are never filled;
records are never sorted, deduplicated, silently discarded or repaired. Empty data is distinct from
HTTP or validation failure. Safe JSON parsing rejects nonstandard NaN/Infinity,
duplicate keys and malformed schemas. Numeric tokens are bounded to 128 characters,
64 coefficient digits and absolute explicit/adjusted decimal exponents at most
1000; integer tokens have at most 64 digits. Expected Decimal/conversion failures
become fixed structured error codes without retaining the offending token.
These limits are defensive representation bounds, not market plausibility claims.
Contradictory response feed/adjustment/
currency/timeframe metadata is rejected when supplied; the API response need not
attest every requested convention, so those remain request-level declarations.

The normalized Parquet has only date, symbol, original source timestamp and OHLCV.
It deliberately lacks `adj_close` and action columns and is not a Phase 2C execution
frame. A temporary in-memory validation view uses close as its compatibility
adj_close and zero action placeholders solely to reuse structural checks. Those
placeholders are not exported and are not observations or proof of no actions.
Source numeric bytes are preserved separately; normalization uses pandas numeric
prices without six-decimal ledger rounding, and exact int64 volumes. Full source
precision cannot be inferred beyond the vendor's response.

Each invocation publishes a new `reports/alpaca-validation/run-*/verification.json`
using the existing isolated report publisher. Reports and raw responses are ignored
by Git. A COMPLETE manifest means the **inspection attempt** finished publishing;
consumers must also inspect `status`, not infer valid data from COMPLETE alone.

A successful structural inspection contains:

- Original response bytes per page with SHA-256 and UTC acquisition times.
- Fixed official endpoint, safe exact query parameters, local/API interval semantics,
  returned timestamps, request-attempt count and page count.
- Normalized Parquet hash, actual coverage, structural results and software versions.
- Git commit/dirty state and prototype-source digest at invocation time.
- Explicit `execution_admission=false`, unknown corporate actions and pending
  independent-price verification.

A failed inspection is published atomically with a `FAILED.json` inventory/hash
manifest (`status="failed"`), never a successful `COMPLETE.json`. Report publication
failures and Python-level interruptions remove the guarded verification's own
`.incomplete-*` staging. Prior reports are preserved. Existing backtest and research
publishers retain their default publication protocol.
Guarded evidence uses PENDING.json until directory publication succeeds; a final
atomic rename commits COMPLETE.json or FAILED.json. If publication and cleanup both
fail, any surviving directory has no final marker and cannot attest completion.
A failure report contains only safe diagnostic codes, counts and HTTP status where
available. Request failures do not publish partially downloaded datasets. A fully
received but structurally invalid/empty response can be retained as rejected raw
evidence; no normalized dataset is marked valid. Literal, JSON-escaped and common
encoded echoes of the loaded credentials in successful responses are rejected
before persistence. Raw JSON is inspected using preserved object pairs; duplicate
names and malformed nested serialized objects fail closed before schema parsing
can discard a value. All assembled artifacts and actual artifact bytes are checked;
COMPLETE/FAILED manifest bytes are checked before they are written. Ambiguous or
sensitive raw bytes are never kept as rejected evidence. No authentication headers
or full Request objects are stored.
Mixed escapes in plain text are inspected independently of surrounding ordinary
quotes. Binary Parquet bytes are scanned without asserting that binary data is JSON;
normal Unicode financial text and the existing normalized datasets remain supported.
The tool is a local prototype, not protection against malicious in-process Python
code or an adversary controlling the process/filesystem.

## Official source semantics

Official documentation accessed 2026-11-07:

- [Historical bars](https://docs.alpaca.markets/us/reference/stockbarsingle-1):
  raw adjustment, inclusive bounds, feed, pagination, currency and symbol-asof rules.
- [Market data FAQ](https://docs.alpaca.markets/us/docs/market-data-faq):
  daily aggregation uses the New York day and trade-condition eligibility rules;
  historical SIP queries older than fifteen minutes can be available without the
  real-time subscription. Access must still be tested for the actual account.

A raw daily OHLCV bar does not prove an official opening auction price, executable
liquidity, historical availability at the close, or volume equality across vendors.
The full-day volume is not a pre-open tradability observation. No such execution
or causal-availability claim is made by this prototype.

## Actual bounded live inspection

One authenticated GET was performed on 2026-11-07 for the five-session example:
HTTP success, one attempt and one response page. Acquisition timestamp:
`2026-11-07T12:49:25.407803+00:00`. Five sessions, June 1 through June 5, were
received; missing/duplicate counts were zero and structural checks passed.
There was no paid endpoint, subscription upgrade, order or account API request.

Evidence is local and ignored:
`reports/alpaca-validation/run-8ec7bc9c83f1404982bdde2a3b27be02/verification.json`.
This report retains the acquisition-time Git/dirty identity and source hash;
a later local commit does not retroactively change those facts. Do not rerun the
live request merely to replace provenance or make it appear clean.

Audit remediation preserves this original run byte-for-byte. New normalized
outputs use int64 rather than float64 volume, so their Parquet hashes intentionally
differ from the earlier schema even though all five integer volumes are unchanged.
Repeated normalization under the same software/schema remains byte-reproducible;
source bytes/hashes and report manifests identify which representation was used.

## Separate-source corroboration and unresolved discrepancy

Attempted public records:

- [Yahoo SPY historical table](https://finance.yahoo.com/quote/SPY/history/?p=SPY)
  and its [Canadian publisher page](https://ca.finance.yahoo.com/quote/SPY/history/).
  Search-indexed rows were available on 2026-11-07, but direct page retrieval
  returned HTTP 429. This is limited public evidence, not a freshly archived page.
- [Nasdaq SPY history](https://www.nasdaq.com/market-activity/etf/spy/historical):
  the accessible page did not expose the requested dated rows.
- An independently acquired existing local Yahoo/yfinance SPY snapshot, acquired
  on 2026-11-06, was read with its original source/output hashes verified. The
  public table's close and volume agree with that stored observation at displayed
  precision. The source remains Yahoo split-adjusted history, not executable data.

For June 1, the Alpaca close matches the separately published close at cent
precision. The local Yahoo close has a small full-precision difference; the report
retains both values and does not claim bit-exact agreement. Volume differs by
108,407 shares (about 0.24844% versus Yahoo). This discrepancy is **unresolved**.
Session/trade-condition rules or later corrections are possible explanations,
not findings established by this investigation. No volume was changed to force
agreement. No Yahoo price was reverse-adjusted or relabelled.

Separate-source evidence, exact numerical comparison, URLs, acquisition identities
and limitations are recorded under `reports/alpaca-corroboration/run-*/corroboration.json`.
The authenticated Alpaca report is preserved with its original completion hashes;
corroboration is a separate artifact rather than a mutation of published evidence.

There is no authenticated independent consolidated-tape/auction record, no proof
of upstream independence between publishers, no action-completeness evidence and
no historical first-publication evidence. The overall result is **structural pass,
partial corroboration with a volume discrepancy; historical execution NOT approved**.

## Offline tests and next steps

```bash
UV_NO_EDITABLE=1 uv run python -m pytest tests/test_alpaca_verification.py -q
UV_NO_EDITABLE=1 uv run python -m pytest -q
UV_NO_EDITABLE=1 uv run ruff check .
UV_NO_EDITABLE=1 uv run ruff format --check .
```

Fixtures contain explicitly synthetic prices and mock HTTP responses; the normal
test suite never needs credentials or network access. Tests cover scope restrictions,
seasonal UTC offsets, inclusive/exclusive bounds, incomplete sessions, missing/
duplicate/invalid data, pagination, authentication/rate limits, malformed JSON,
redirect prevention, secret-safe artifacts and unchanged Phase 2C rejection.

Next, investigate the volume-methodology difference using separately licensed,
independently captured records and precise session/condition definitions. Obtain
complete action schedules and verified publication times, check source retention
and research licensing, and conduct an independent review of evidence binding.
Any future adapter/admission change requires its own reviewed implementation;
this command cannot unlock historical `run` or `run_research`.
