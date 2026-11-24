# Display contract v1

Runtime validators: `backend/schema.py` and `src/api.ts`. Financial values remain
Decimal strings end-to-end, including arbitrary sub-cent precision. No string is
formatted through binary floating point. Unknown values remain JSON `null`.
Unsupported fields, schemas, statuses and nonfinite/oversized/invalid decimal forms fail closed.
Decimal magnitude is strictly below `1e100`; a value string is at most 128 characters.
Only SPY, QQQ, NVDA, AMD and MSFT, denominated in USD, are supported in this projection.
An out-of-scope source is rejected rather than silently filtered.

## Private disk snapshot

Exactly these keys are required:

| Field | Contract |
| --- | --- |
| `schema_version` | Integer `1`, not boolean |
| `exported_at` | Actual export UTC timestamp |
| `trust` | `OWNER_SELECTED_UNAUTHENTICATED_RESULT` |
| `source_sha256` | Exact `{account, quote}` mapping to approved source byte SHA-256 or null; disk only |
| `account` / `quote` | Projection described below, or null when not selected |

At least one projection is present. A projection has exactly `source_status`,
`observed_at`, `reason_codes`, and `data`. Export time does not replace observation
time. Source hashes preserve correspondence to Owner-selected bytes but are not
signatures, authentication, deployment approval or independent raw-evidence verification.
No account ID, private source path, attempt ID, lease/generation, raw reference, approval,
wire record or credential is persisted in the projection. Source hashes never enter API payloads.

Account projection:

- Accepts the `AccountPositionsReport.public()` shape, optionally with the exact
  published `evidence` reference shape. References are validated but never followed.
- Requires `OBSERVED`, an empty problems list, and literal true `finished`,
  `acquisition_complete`, `transport_closed`, `lease_released`, `reader_stopped`,
  `native_close_seen`.
- Requires the published redaction/provenance/identity strings and literal false
  funding/execution/trading/sell/authentication/full-snapshot flags.
- `data = {currency: "USD", values: {NetLiquidation, TotalCashValue, BuyingPower,
  AvailableFunds}, positions: [{symbol,currency,quantity,average_cost}], pnl: null}`.
- NetLiquidation must be present; unreported cash/buying power/available funds are null.
  Duplicate summary tags/symbols and unsupported currencies are rejected. Quantities
  may be signed Decimal strings; average costs must be nonnegative. No mark-to-market
  price, market value, aggregate allocation or P&L is inferred.
- `positions: []` means the completed **source report declares** zero holdings.
  It is distinct from `data: null`, and is not authenticated current empty-account proof.
- The current public contract contains no original observation timestamp. Accordingly
  `observed_at` is null and freshness always UNKNOWN, even after a new export.

Quote projection:

- Requires the exact completed `ibkr-spy-live-readonly-probe-v1` result shape, original
  `LIVE_QUOTE_OBSERVED`, no problems, successful cancellation and cleanup, published
  identity claim, no execution/order-freshness authorization and null exchange timestamp.
- Checks generation/lease UUID-hex bindings, request ID 9102, positive acquisition counters,
  raw/wire hash formats and both bid/ask callback records. Uses the exact Decimal strings;
  requires `0 < bid <= ask`. Callback times must precede completion by at most 120 seconds;
  completion must precede export. All timestamps must be UTC and not in the future.
- `data = {symbol: "SPY", currency: "USD", bid, ask, bid_received_at,
  ask_received_at, finished_at, exchange_timestamp: null, market_data_type: null,
  contract_verified: false}`.
- `observed_at` is the earlier bid/ask **local callback reception time**, not an exchange
  timestamp. Each original callback time is also retained.
- The source implementation validates SPY contract identity and live market-data type
  internally, but its public result does **not** publish those independent evidence fields.
  The Dashboard cannot verify them without prohibited raw inputs. It keeps the original
  status as a source assertion and explicitly labels `CONTRACT_AND_TYPE_NOT_PUBLISHED`.
  It never relabels that assertion as independently verified live data.

## Freshness and availability

These are independent axes:

| Axis | Values and interpretation |
| --- | --- |
| Availability | `LIMITED` for a valid imported source assertion; `UNAVAILABLE` for unconfigured/missing data; `ERROR` for failed validation; research can be `AVAILABLE` |
| Source status | Original `OBSERVED` / `LIVE_QUOTE_OBSERVED`, or null when unavailable; never rewritten by age |
| Freshness | Quote age 0–30 seconds inclusive: `RECENT`; older: `STALE`; unknown observation time: `UNKNOWN` |
| Trust | Fixed unauthenticated-result label; no independent provenance or current-connection claim |

There is deliberately no CURRENT or STREAMING state. RECENT remains a completed,
limited, one-shot observation. Future timestamps are rejected with zero tolerance;
clock skew can therefore cause a conservative rejection. Browser display ages the
quote on a one-second local timer, using its own wall clock; no network polling occurs.
Research is always historical/STALE. Export/read times never refresh old evidence.

Fixed reason codes:
`NO_SOURCE_CONFIGURED`, `NO_DATA`, `INVALID_SNAPSHOT`, `SOURCE_UNAUTHENTICATED`,
`OBSERVATION_TIME_NOT_PUBLISHED`, `CONTRACT_AND_TYPE_NOT_PUBLISHED`, `ONE_SHOT_ONLY`,
`OBSERVATION_EXPIRED`, `HISTORICAL_RESEARCH`, `INVALID_PUBLICATION`.

## HTTP API

All responses use no-store. No routes accept user-supplied paths, IDs or queries.
No POST, PUT, PATCH, DELETE, OPTIONS, HEAD, TRACE or CONNECT operation is supported.

`GET /api/v1/dashboard` returns:

```text
{schema_version: 1, read_at: UTC, execution_available: false,
 broker_connection: "UNKNOWN", account: Evidence<AccountData>, quote: Evidence<QuoteData>}

Evidence<T> = {availability, source_status, observed_at, exported_at, read_at,
               trust, freshness, reason_codes, data: T | null}
```

`GET /api/v1/research/runs` returns:

```text
{schema_version: 1, read_at: UTC, availability, reason_codes, runs: [
 {run_id, generated_at, strategy, illustrative,
  metrics: {total_return, maximum_drawdown, annualized_return},
  freshness: "STALE", reason_codes: ["HISTORICAL_RESEARCH"],
  verification: "COMPLETE_INVENTORY_SHA256"}
]}
```

Metric values are Decimal **ratio** strings or null, not percentages. Unknown metric
reasons are validated locally but arbitrary source prose is not forwarded. The four
existing built-in strategy names are supported. Custom/legacy research is rejected.

The exact COMPLETE inventory and every artifact hash are checked. In addition,
`backend/publication.py` validates the existing producer's JSON structures, provenance
schema/configuration digest, strategy/source declarations, duplicated metrics,
signal/order/fill relationships, and snapshot/CSV correspondence. Only the current
synthetic demonstration producer contract is admitted: synthetic provider, illustrative
classification and raw synthetic prices must agree across the publication. A label
cannot establish a historical adapter or authenticated provenance.

Declared benchmarks with supplied data require complete bundles, including unavailable
comparisons caused by no fills. Absent-input benchmarks require the published unavailable
reason and no bundle. Explicitly omitted optional benchmarks are allowed; undeclared
bundles and missing/contradictory corporate-action extensions are rejected. Recomputed
COMPLETE hashes do not waive these checks. Unsupported structures/schemas fail closed.

Nested paths remain limited to the existing strategy/benchmarks structure. File contents
are read twice under descriptor-relative checks before the response. Only selected
summary fields are projected; charts and arbitrary provenance are not served. PNG charts
remain opaque bounded hash-checked artifacts. Published arithmetic identities are checked,
but no new financial metrics are calculated. Internal consistency does not authenticate
the source, audit research methodology, or establish profitability.

`GET /api/v1/health` returns schema/read time, `service: "READ_ONLY"`, unknown Broker
connection, false execution availability, account/quote availability and freshness,
and research availability. It does not probe Broker services, risk state or Kill Switch.
Three API requests are separate reads; health is informational and is not a transactionally
bound account/quote bundle. The dashboard account/quote pair comes from one disk snapshot.

HTTP errors are fixed `{"error":"REQUEST_REJECTED"}` or
`{"error":"READ_UNAVAILABLE"}`. Data-level validation failures return HTTP 200 with
ERROR availability and null data/empty runs. Private exception text is never returned.

Limits: 8 KiB total request headers/line, 2-second absolute accepted-connection deadline
and socket inactivity timeout (one synchronous handler and one joined watchdog),
2 MiB per file/response, 16 MiB per publication, 64 entries per research directory,
64 publication files and eight explicitly selected research runs. Frontend API response
reading is independently limited to 64 KiB and a five-second deadline.
The deadline closes a slow client's socket even when bytes keep arriving. It does not
preempt OS-stalled filesystem operations; sustained local floods remain outside the
availability guarantee. Display reads also recheck the original directory identity and
the safely reopened configured path before returning a consumed snapshot.

See `synthetic-responses.json` for literal synthetic examples. They are test data,
not market/account observations. The server defaults to empty configuration, not these examples.
