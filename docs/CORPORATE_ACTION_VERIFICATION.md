# Phase 2D-C: corporate-action research verification

This sidecar prototype inspects two issuer cases. It does not construct
ExecutionContract, ActionSchedule or IndicatorData from vendor responses and does
not connect corporate-action data to BacktestEngine. No existing financial,
strategy, execution, ingestion or admission implementation is changed.

## Sources and query semantics

Official sources accessed and archived on 2026-11-07:

- [Alpaca Market Data corporate actions](https://docs.alpaca.markets/us/reference/corporateactions-1)
  at `GET https://data.alpaca.markets/v1/corporate-actions`.
- [NVIDIA split FAQ](https://investor.nvidia.com/files/doc_downloads/2024/06/nvidia-2024-stock-split_faq_investors.pdf).
- [Microsoft March 12 dividend announcement](https://news.microsoft.com/source/2024/03/12/microsoft-announces-quarterly-dividend-22/).

The legacy trading/broker announcements endpoints are not used. Access to stock
bars does not establish permission to access this endpoint. Official documentation
states that initial creation time is not guaranteed; provider receipt/processing
can lag issuer announcements. Historical availability is always UNVERIFIED.
An issuer document's stated date is not proof of when this API first exposed it.
The current NVIDIA FAQ itself is a later document, not a pre-event API snapshot.

Queries use explicit `symbols`, `types`, `region=us`, `data_quality=all`,
`limit=100`, `sort=asc`, and inclusive `start`/`end` **process_date** bounds:

| Symbol | Type | Inclusive process-date interval |
| --- | --- | --- |
| NVDA | forward_split | 2024-06-01 through 2024-06-30 |
| MSFT | cash_dividend | 2024-03-01 through 2024-06-30 |

These bounds are not announcement/ex-date filters. Empty results are not proof of
no actions. `data_quality=complete` is not an integrity guarantee: the documented
filter can still return incomplete records that have already been processed.
This prototype requests `all` and checks records independently.

`corporate_actions` is grouped by plural action type; `next_page_token` is required
and followed until null. Missing/repeated tokens, page limits and failed later
pages cannot produce success. Unexpected schema fields/groups fail closed.
Only the two scoped action types are inspected; other nonempty groups, due-bill
terms, special/foreign dividends and return of capital remain unsupported.

## Validation and evidence boundary

### Independent audit remediation

Publication now reparses the preserved raw page bytes and validates the exact
query parameters, token chain, terminal page, page/attempt limits and ordered UTC
acquisition timestamps before deriving normalized records or selecting an event.
Mutable cached records must agree with that reconstruction, including numeric
representation; divergence yields `FAILED/raw_record_divergence` without field
comparisons. Raw bytes remain unchanged. Matching hashes alone still establish
neither vendor authenticity nor historical availability.

`verify(..., imported=download)` explicitly inspects offline evidence without
calling the transport. Reports distinguish `offline_imported_evidence`,
`injected_client_or_transport` and `online_official_endpoint`. Only the unchanged
official client/transport path claims an observed HTTP status. Offline inspection
records zero new request attempts, retains `source_request_attempts` and the
original acquisition timestamp, and does not upgrade caller-supplied metadata to
authenticated evidence. Mode detection is local provenance, not a security barrier
against a malicious process replacing Python code. `vendor_authenticity` and
historical availability remain UNVERIFIED in every mode.

Invalid date/identity/currency strings, including isolated Unicode surrogates,
produce structured failure reports. Only Markdown display values are escaped;
original response bytes and normalized JSON field values are preserved. Filesystem
publication errors raise the fixed `report_publication_failed` code. Guarded
verification removes its own failed staging and handles Python-level interrupts.
It writes a guarded PENDING.json, renames the directory, then atomically promotes
that marker to COMPLETE.json or FAILED.json as the last commit step. Rename or
marker-promotion failures cannot leave a final marker in an incomplete run, even
when cleanup is denied. Such directories may remain with PENDING.json only.
Prior published runs are preserved.
Consumers must read only `run-*` directories and their manifests.

The synthetic split check bounds positive Decimal prices to at most 24 coefficient
digits, exponent -12 through 9 and value at most 1e9. Quantity and ratio terms
remain bounded positive integers. Exact Fraction products test conservation;
overflow, underflow and precision loss cannot turn unequal values into equality.

Credential checks inspect raw response bytes before the schema parser, decoded
JSON keys/values, nested JSON strings and literal, JSON-escaped, URL-encoded and
Base64 forms. Pair-preserving parsing rejects duplicate names at every level,
including Unicode-equivalent keys and objects inside serialized strings. No earlier
value can be overwritten before inspection. Malformed nested serialized objects
and excessive nesting fail closed. Both verification parsers use this guard.
Plain string contents are decoded token by token, so ordinary embedded quotes,
newlines and mixed literal/Unicode escapes cannot invalidate a whole-string wrapper
and bypass inspection. Invalid text escape representations are rejected, while
harmless Unicode/financial text is preserved. Binary containers such as Parquet
are searched for recoverable text/escapes without interpreting unrelated binary
control bytes as malformed JSON. This is not a claim to decrypt arbitrary encodings.
Detected secrets or ambiguous responses are never persisted, even for FAILED runs.
All assembled artifacts are checked before writes; persisted bytes are rechecked
and COMPLETE/FAILED manifest bytes checked before publication. Tests use independent
pair-preserving recovery assertions and only authored credentials, never .env values.

These changes leave the issuer comparisons, financial ledger, strategies and
Phase 2C historical execution admission unchanged. No new authenticated read is
required; existing provider evidence is retained, not silently regenerated.

The client reuses Phase 2D-B credential loading, GET/no-redirect transport,
configuration bounds, aware clock and JSON numeric safeguards. No real credentials
are read on import or in unit tests. Authentication is header-only. 401/403 are
terminal; the CLI skips subsequent queries after either. Network/selected 5xx/429
retries are bounded. Ambiguous/long Retry-After defers rather than retries early.
The CLI uses at most three pages and two attempts per page per case, ten-second
socket timeouts and at most 2 MiB per response. It never prints HTTP bodies or
arbitrary network exception text. Rejected secret echoes are never persisted.

UUIDs, canonical dates, exact numeric values, positive bounded ratios/rates,
currency, ordinary-dividend flags, process-date coverage/order, event IDs and
economic duplicates are checked. Numeric strings and booleans are not numbers.
Positive financial rates have at most 24 coefficient digits, 12 fractional places
and magnitude at most 1e9, within the stricter common JSON representation bounds.
CUSIP format/check digit and optional US ISIN/CUSIP consistency are mechanical
checks; neither authenticates issuer/security identity. Missing/ambiguous IDs fail.
Fields remain as reported: there is no fill, deduplication or date repair.

Cash currency must explicitly be USD. An absent/empty currency can mean USD or
unknown according to Alpaca, so US region cannot resolve it. A split ratio itself
is nonmonetary; absent split currency is retained, not invented as USD. Net cash
after withholding is never inferred from the declared dividend or API rate.

Normalized JSON preserves Decimal quantities as exact strings, with per-record
validation issues. Reports store original response bytes and page SHA-256,
per-page UTC acquisition times/query parameters, normalized hash, event ID/type,
provider date fields, issuer references and field comparisons. Source/schema/code
and software identity are recorded. No `known_at` is inferred from process_date.
The inspection module hash is recorded separately from the inherited transport hash.

Issuer facts are explicitly authored from reviewed references. They never replace
missing provider fields. MATCH means numerical/date-field agreement only.
PARTIAL means inspected fields agree with remaining limitations; FAILED means a
validation issue, missing/ambiguous target or field conflict. Neither admits data
to historical execution. `historical_availability=UNVERIFIED`,
`action_schedule_complete=false` and `execution_admission=false` are unconditional.

Every invocation publishes a new isolated run using the existing publisher.
FAILED inspections have a FAILED manifest; completed partial inspections have a
COMPLETE manifest for publication only. Both include exact inventories/hashes.
Guarded publication cleans up failed `.incomplete-*` staging; prior runs are preserved.
Malformed/authentication/failed-page attempts do not publish partial datasets.

## Issuer comparisons and actual API outcome

Two authenticated GETs were made on 2026-11-07. Each returned HTTP 200, one page,
one attempt. NVDA returned one event; MSFT returned two events in the process-date
window, with the target selected by its May 15 ex-date. No additional authenticated
request was made to repair evidence, fill missing fields or replace provenance.

| Case | Matched fields | Conflict or missing evidence | Outcome |
| --- | --- | --- | --- |
| NVDA | forward split, symbol, 10:1 new/old ratio, June 10 ex/new-unit trading date | Provider record June 7 vs issuer June 6; provider payable June 10 vs issuer distribution after June 7 close are different concepts; nonempty due-bill terms unsupported | FAILED, retained for research |
| MSFT | symbol, cash-dividend type, 0.75 rate, May 15 ex, May 16 record, June 13 payment | Currency field absent (comparison shows null); declaration date absent from documented schema; gross/net meaning and identifier identity unverified | FAILED, retained for research |

NVDA's issuer-effective split is after the June 7 close. June 10 is the first
trading session in new share units. The API's June 10 ex-date is compared to that
trading-unit date, never silently substituted for the after-close effective date.
The record-date mismatch is a documented discrepancy, not proof of its cause.
Microsoft's March 12 declaration comes from the issuer; API process_date is not a
replacement. A 0.75 numerical match cannot supply the missing currency field.

Original ignored evidence is under:

- `reports/corporate-action-verification/run-804cc07bb69247848de2365f3f851f3e/`
- `reports/corporate-action-verification/run-dd2e417fe7dd4627962a026a8df9d371/`
- `reports/phase2dc-issuer-evidence/run-eec248acb0cd41498e373b58ff3e162d/`

Acquisition-time dirty Git/source identity is preserved. Later local commits do
not change that record. Consumers must verify hashes; hashes prove byte identity,
not market truth. Generated/raw evidence remains out of Git.

## Independent financial reconciliation

`corporate_examples.accounting_examples()` calls only the unchanged low-level
ledger with explicitly synthetic actions/prices. It does not convert provider
events into executable actions. Starting capital is USD 2,000; fees are zero.

- Synthetic split: buy 10 at 100, cash 1,000, basis 1,000. A 10:1 split produces
  100 shares marked at 10. Cash/basis/equity stay 1,000/1,000/2,000. Integer-share
  transformations are exact; fractional results are rejected. A neutral fixture
  with post-split shares and pre-split price is rejected as mismatched units.
- Synthetic dividend: own 10 before ex, receivable/income `10*0.75=7.50`; cash
  remains 1,000. Mark 99.25 yields unrealized -7.50 and equity 2,000. Sell between
  ex/pay for 992.50: cash 1,992.50 plus receivable 7.50, realized -7.50. Payment
  moves receivable to cash 2,000 without new income. Duplicate/early payments are
  rejected; a purchase at ex open has no entitlement.

These checks verify accounting identities in authored zero-market-move examples.
They cannot distinguish arbitrary real market movement from mismatched quote
units or authenticate historical NVDA prices. Real execution-price/share-unit
compatibility, action coverage and settlement/net cash remain unverified.

## Reproduce locally

```bash
PYTHONPATH=src uv run --offline --locked python -m pytest tests/test_corporate_verification.py -q
PYTHONPATH=src uv run --offline --locked python -m pytest -q
uv run --offline --locked ruff check .
uv run --offline --locked ruff format --check .
```

An explicitly authorized fresh network inspection is:

```bash
PYTHONPATH=src uv run --offline --locked python -m alphaforge.verification.corporate_actions --live
```

The command reads the ignored project .env with the existing safe loader. A failed
verification exits nonzero, even when HTTP succeeded. The module and tests add no
dependencies or adapter permissions. Next: independent audit of parser/evidence
binding, date semantics and numerical checks; supplier clarification and additional
independent identity/publication evidence before proposing any execution adapter.
