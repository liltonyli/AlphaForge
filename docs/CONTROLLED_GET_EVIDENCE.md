# Controlled Paper GET evidence — offline contract

## Scope and entry points

`paper.controlled_get.ControlledPaperGET` orchestrates the existing
AlpacaPaperReadOnly and MarketEvidenceClient using an internal scripted transport.
It implements no HTTP wire client. It accepts no real credentials, client handles,
transport injection, production activation flag, database or financial approval.
There is no CLI. Default invocation is safe and entirely offline:

```python
from alphaforge.paper.controlled_get import ControlledPaperGET

report = ControlledPaperGET().collect()
assert report.outcome.value == "OFFLINE"
assert not report.trading_authorized
```

Explicit synthetic collection requires AcquisitionContext, a tuple of ScriptedGET
responses and a deterministic trusted clock. Authored placeholder tokens satisfy
the old parsers' credential-guard signatures only; no credential loader, actual
key material or credential-derived hash is used. Every client is constructed
internally with the exact script transport, so default wire fallbacks are unused.
Clocks are trusted Python test code, not sandboxed callbacks. This API does not
claim to prevent a malicious injected clock or monkeypatched Python from doing I/O.

## Versioned binding and receipts

AcquisitionContext schema 1 fixes collector implementation
`offline-controlled-paper-get-v1`. It binds:

- `alpaca-paper`, exact expected account UUID and Paper/Market Data origins;
- opaque credential-context ID, positive epoch, registration and exclusive expiry
  assertions (never a secret or a hash of a real secret);
- collection session ID and the complete existing intent/ReadinessPolicy;
- supported observation/readiness/Contract-B version identifiers;
- exact account, OPEN orders, positions, asset, quotation and session scopes;
- requested quote feed, declared clock basis and bounded pagination parameters.

`context_fingerprint` validates actual nested runtime types before hashing this
context. Each ScriptedGET must carry its context fingerprint, session and credential
context/epoch, unique response ID, exact GETRequestFact and bounded response bytes.
`request_fact` renders the existing typed requests. Expected script labels and
request facts must match the actual client request before a response is consumed.
No response may change method, host, path, parameters, symbol or feed. The parser
still independently validates returned account UUID, financial values and status.
Market Data payloads carry no account UUID: their association with this account
is the collector's configured credential/session context, not a broker-signed
account assertion or independent proof that actual credentials were used.

Each GETReceipt retains actual synthetic request origin/path/parameters, original
transport acquisition interval, status/fault, raw body hash and context identities.
Account/order/position Observations retain their original endpoint intervals,
receipt times, raw page hashes and identity brackets. MarketCapture retains the
original request, exact broker timestamp strings/nanoseconds and acquisition stamp.
Broker event times are not replaced with receipt times. Normalized Bridge hashes
remain separate from raw body hashes. Reports retain typed evidence in memory,
never raw response bodies or credential objects; the scripted input remains in
the collector's private memory. Nothing is persisted.

All labels, context identities, epochs and SHA-256 values remain claims about a
synthetic collection. They do not authenticate Alpaca, a credential owner or a
protected acquisition authority. Repackaging a copied response and recomputing
all labels/hashes can produce another internally coherent UNVERIFIED simulation.
The implementation does not claim to detect that as real-world forgery.

## Fixed scopes and completeness

| Scope | Origin and GET path | Exact request restrictions |
| --- | --- | --- |
| Account | paper-api.alpaca.markets `/v2/account` | No parameters; expected UUID |
| Orders | paper-api.alpaca.markets `/v2/orders` | status=open, direction=asc, nested=false, bounded limit and client-generated after_order_id cursor only; no date/side/symbol filters |
| Positions | paper-api.alpaca.markets `/v2/positions` | No parameters; expected account brackets |
| Asset | paper-api.alpaca.markets `/v2/assets/{symbol}` | Exact intent symbol |
| Quote | data.alpaca.markets `/v2/stocks/{symbol}/quotes/latest` | Exact symbol, explicit feed and currency=USD |
| Clock | paper-api.alpaca.markets `/v2/clock` | No parameters; intent symbol remains in typed request context |

The existing read client performs exhaustive bounded cursor traversal, detects
duplicate broker/client order IDs and unsupported statuses, and retains every
page hash. Successful return from that owned client, verified query and complete
consumption of the script establish only completion of the requested synthetic
traversal. Missing responses, failed later pages, repeated response IDs, wrong
cursors or unused extra responses cannot produce a complete bundle. Account
bracket bytes must also agree with the separately observed account snapshot.

An empty first page is not independent proof of zero real exposure or complete
activity history. Positions have no invented pagination protocol: their existing
single-response schema must parse completely. Partial/malformed/unsupported
responses never publish a partial usable Bridge bundle. Nonzero supported orders
or positions can be fully observed, but the existing Readiness reports BLOCKED.
Non-atomic endpoint reads never constitute complete account reconciliation.

Bounds: at most 32 scripted responses, 2 MiB per response and 8 MiB combined;
page size 1–500, at most 10 order pages. No automatic retry or alternate feed.
Errors/redirects/401/403/429/5xx and transport-fault scripts stop collection.

## Time and lifecycle

One shared acquisition-side clock checks UTC awareness, monotonic ordering,
registration/credential-context expiry and inclusive global collection duration
across all clients. Parsing, Bridge/calendar work, report construction, nested
validation and hashing occur before the terminal sampled gate. Endpoint and
receipt timestamps remain unchanged. `completed_at` conservatively records the
post-mapping capture time, before final report validation/hash/publication work.
The preconstructed report is selected for return after terminal clock/expiry
checks and assignment of its retained issuance digest; the in-process collection
lock is released on function exit. No network or filesystem publication occurs.
This is not
a hard real-time guarantee, proof of broker receipt time or continued validity.

Expiry is the earliest context/credential deadline, capture-age bound and existing
Readiness expiry. Quote freshness, XNYS session/DST/early-close rules and supported
clock-domain restrictions are reused from existing clients/Readiness. Broker and
local clocks are not assumed synchronized. UNVERIFIED is the conservative clock
basis; quote/session projections remain missing or unverified when compatibility
cannot be established. Explicit acquisition_utc is a caller assertion, not proof.
SIP remains required by existing Readiness; IEX and delayed SIP are not relabeled.
Missing asset currency/tick/eligibility fields remain missing.

Outcomes distinguish OFFLINE, COLLECTED_UNVERIFIED, INCOMPLETE, INVALID, EXPIRED and
REVOKED, with fixed ReadErrorCode diagnostics. EXPIRED denotes a failed time guard,
including deadline/duration failure or an untrustworthy acquisition clock; it is
not a broker order-expiration observation. Any unsuccessful collection keeps
receipts for inspection but exports no Bridge/market bundle and no complete scope.
COLLECTED_UNVERIFIED means only coherent bounded GET collection, not eligible
market data, zero exposure, financial approval or readiness for execution.

An instance permits one collection attempt, serialized against concurrent calls.
`is_current(report, evaluated_at=...)` validates the full actual nested report and
compares it with an internally retained digest and generated instance namespace.
It checks context continuity, expiry and nonregressing evaluation time, including
after an expiry check. It does not trust a candidate-provided digest. Altered
observations/receipts/context, raw enum/string/tuple impostors and report JSON
cannot inherit currentness. Equivalent unchanged copies can be checked repeatedly.
`revoke()` invalidates this volatile synthetic session only. Restart/replacement
creates a new instance namespace; it cannot attest an old report. There is no
durable/global replay registry, authoritative credential/revocation service or
protection against malicious in-process Python. Repeated or concurrent calls do
not issue a second acquisition, permit or network request.

## Financial and execution boundary

The existing Evidence Bridge is used with IMPORTED_UNVERIFIED provenance and
fees=None, funds=None, local=None. Activity/liability coverage is explicitly
missing. No PaperActivityCoverage, FeePolicy approval, settled FundsEvidence,
Paper spending policy, operator consent or permit is fabricated from GET data.
Ordinary Bridge financial validation remains NOT_ASSESSED. Contract A and B remain
separate; this collector does not call the spending-cap or financial-approval APIs.

Public JSON is a fixed redacted summary: no account/order/client UUIDs, balances,
credential IDs, paths, caller text, raw JSON or exception messages. It always
reports authenticated=false, trading_authorized=false, reconciled=false and the
four missing financial/local evidence categories. JSON is diagnostic output,
not an import format or authority token. Retained typed reports are also never
execution capabilities; even same-instance currentness is informational.

Production authenticated provenance would require a separately reviewed protected
credential/session authority, current revocation/version state, trusted receipt
issuance, account/environment binding and safe runtime collection. Inventory owner
handoff and financial source/coverage authority remain separate prerequisites.
No such authority or real GET permission is implemented here. Existing HTTP/TLS
controls, default-disabled order HTTP, SYNTHETIC execution gate, SIP requirement,
strict settlement contract, risk, reservations, SQLite and Kill Switch are unchanged.
An offline PASS authorizes neither a real Paper GET nor POST.
