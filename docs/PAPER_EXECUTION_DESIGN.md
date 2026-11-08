# Controlled Alpaca Paper execution design — Phase 3B-B3-A

Status: **DESIGN ONLY / OFFLINE ONLY**, 2026-11-08. Baseline: main
`781175b596a0e729fcc91b3b5858d55914b1fc14`. Nothing in this document enables
network order execution, supplies operator consent, or satisfies an implementation
gate. All types, components, operations and guarantees described as proposed
below require implementation, tests and independent approval. No runtime code,
SQLite schema, financial ledger, historical admission gate or credential flow
changes in B3-A. No monetary limit or first-order budget is authorized here.

## Existing components and reuse boundary

| Component today | Reuse in a future implementation | Boundary that must remain explicit |
| --- | --- | --- |
| `OfflinePaperCore`, `OrderIntent`, `OrderRecord`, `TRANSITIONS`, `PaperLimits` | Decimal validators, whole-share constraints, lifecycle rules and tested risk calculations | Core accepts exactly MockBroker; do not weaken its constructor or attach an HTTP broker |
| `DurablePaperCore`, `StateStore`, codec | Journal/checkpoint validation, transactional reservation pattern, single-owner lease and restart fencing | Schema v1 replays a concrete MockBroker; replay must never invoke a network method |
| `AlpacaPaperReadOnly`, typed observations, identity bootstrap | Audited TLS/origin isolation, parsing, expected UUID matching, redaction and observation provenance | GET permission and a local identity file convey no write permission; current endpoint allowlist stays unchanged |
| `reconcile`, immutable reports | Scoped consistency findings, freshness and missing-evidence diagnostics | `trading_authorized`, `atomic`, `account_wide_reconciled` stay false; MATCHED is no authorization |
| Existing Kill Switch and reservation logic | Stop-new-work and conservative unresolved-order semantics | Current account/quote inputs are caller-authored Mock assumptions, not a broker synchronization contract |

Proposed flow:

```text
operator consent + fixed Paper identity + explicit policy
                         |
private observation evidence -> readiness evaluator -> deny / short-lived permit
                                                       |
intent -> durable key + reservation + PREPARED -> final gate -> DISPATCH_COMMITTED
                                                                  |
                                                        isolated Paper adapter
                                                                  |
                                      ACKNOWLEDGED / REJECTED / UNRESOLVED
                                                                  |
                                          durable event validation + reconciliation
```

A future coordinator owns the authorization gate, journal and reservations. An
isolated adapter only encodes/validates bounded broker exchanges; it cannot mint
permits, choose risk limits, release reservations or disable the switch. Share
existing pure arithmetic/state rules through narrowly reviewed interfaces rather
than copying the financial logic. A new transport is not a substitute MockBroker.

## Proposed typed authorization contract

The following are specification names, **not importable public interfaces**.
Frozen data records describe evidence; constructing/deserializing them does not
authorize anything. The coordinator revalidates their origin, bindings and current
durable revision before each dispatch. A future private permit issuer keeps an
in-process registry; a public Boolean, enum, subclass or serialized token cannot
stand in for registry membership. This is protection against accidental misuse
by cooperating application code, not a sandbox against hostile same-process Python
or a malicious same-user filesystem. No persisted permit survives restart.

| Proposed type | Required typed content / validation |
| --- | --- |
| `PaperCapability` | Distinct `OBSERVE`, `SUBMIT_LIMIT_DAY` and `CANCEL_KNOWN_ORDER` scopes; observation scope cannot be promoted or cast into either write scope |
| `PaperEnvironmentEvidence` | Literal HTTPS origin `https://paper-api.alpaca.markets:443`, certificate/hostname verification policy, independent expected account UUID, matched runtime observation and evidence revision; a caller's `paper=True` label is insufficient |
| `ObservationEvidence` | Validated account/position/open-order observations, query scopes, pagination status, UTC request intervals, quote provenance/timestamps, digests, known changes and unresolved IDs; no secrets in serialization |
| `ExecutionPolicy` | Version, USD currency, finite positive Decimal exposure/notional/buying-power caps, allowed universe/subset, whole-share limit/DAY/regular-session rules, bounded observation ages/skew, deadlines, query budgets and fee policy; missing values deny |
| `RiskApproval` | Exact canonical intent digest, account/quote/inventory revisions, reservation revision, projected exposures, cost/fee bounds, policy version, decision and fixed reason codes; evaluator output, not caller attestation |
| `DurablePreparation` | Database/account/backend identity, persistent local order ID, idempotency key, client order ID, canonical payload digest, reservation and committed journal sequence |
| `OperatorConsent` | Explicit Paper-only action, account binding, exact intent/policy digest, session, expiry and one-attempt scope; separate from credential loading, identity discovery and read opt-in |
| `PaperDispatchPermit` | Opaque issuer-owned handle bound to all above, owner epoch, expiry and Kill Switch generation; single-use, nonexportable, revoked by any relevant revision change |
| `AuthorizationDecision` | `DENIED` or `READY_FOR_ONE_DISPATCH` with typed reasons; only the latter may reference an issuer-owned permit, and neither is proof of broker acceptance |

All requirements are conjunctive. Unknown, missing, stale, contradictory or
unsupported evidence yields DENIED. Account must be the expected ACTIVE USD Paper
account with supported restriction flags and no trading/account block. An unknown
flag/status is unsupported. Current observations cannot independently prove the
credential is intrinsically Paper-only: the fixed TLS origin and expected account
check enforce the application boundary; credential/account segregation is an
operator prerequisite. There is no live-origin configuration or fallback.

Preparation and consent alone do not reserve a permanent right to send. The final
gate checks policy/intent identity, freshness, recovery, current reservations,
owner lease, session, unconsumed permit and Kill Switch generation. Its transaction
consumes the permit and records DISPATCH_COMMITTED before the one transport attempt.
Failed validation has no broker call. No strategy callback, report label, hash,
identity bootstrap, successful GET, scoped MATCHED or historical execution decision
can issue this permit. Historical admission stays separately fail-closed.

## Intent identity, attempt state and broker lifecycle

Initially propose only simple whole-share USD equity/ETF limit orders with
`time_in_force=day`, `extended_hours=false`, long buys and sells of owned shares.
The operator must select an allowed subset of SPY, QQQ, NVDA, AMD, MSFT. Markets,
shorting, fractional shares, leverage, options, crypto, replacements, brackets,
auctions and extended/overnight sessions are excluded. This is a proposed subset,
not a representation of every order supported by Alpaca.

Persist an unpredictable namespace plus a sequence-backed stable client order ID
before dispatch, with a database uniqueness constraint and documented broker length/
character checks. Bind it to backend, account and the canonical typed intent; do
not derive it from mutable timestamps or reuse Mock IDs. Same idempotency key and
same intent returns the existing attempt without sending; same key/different
intent is a conflict. Reserve uniqueness across cooperating owners of one account,
including after backup/restore; independent copied databases are not a uniqueness
service. B3-C must detect/fence stale restored owners before any dispatch.

Keep a separate `SubmissionPhase` rather than mislabeling local preparation as
broker acceptance:

| Proposed attempt phase | Meaning and reservation policy |
| --- | --- |
| PREPARED | Intent/key/client ID, risk evidence, reservation and audit committed together; no send authorized yet |
| ABANDONED_UNSENT | Proven never DISPATCH_COMMITTED; explicit audited withdrawal can release preparation; no broker terminal state is invented |
| DISPATCH_COMMITTED | Durable single-attempt boundary crossed; request may have reached broker; all reservations retained until evidence resolves it |
| ACKNOWLEDGED | Valid response/query binds account, client ID, broker ID and economic request fields; not necessarily filled |
| DEFINITIVELY_REJECTED | Validated documented rejection for this exact attempt; ambiguous HTTP/error bodies never establish this phase |
| UNRESOLVED | Timeout, disconnect, crash, redirect, malformed/inconsistent response, duplicate-ID conflict, uncertain status or failed persistence; no automatic resend or release |

Broker `OrderState` remains a separate economic lifecycle. Normalize accepted/new
only to acknowledged open state after binding, and actual fills to partial/filled.
Validate cumulative quantity monotonicity, legal `TRANSITIONS`, event identity,
creation/event times and exact fill arithmetic. Canceled/rejected/filled states
are terminal under the supported contract. Do not synthesize globally contiguous
Alpaca sequence numbers: Mock `BrokerEvent.sequence` is not a vendor feed sequence.
Broker cumulative status/average updates are not distinct fills and must not be
multiplied or charged twice. Unsupported statuses, replacement chains, corrections,
rebates or fee semantics fence progress pending a separately reviewed model.

Current `OrderView` lacks limit-price and complete execution/fee evidence. Extend
future private execution observations only with reviewed provenance, never default
missing fees to zero or coerce them into the existing incremental Mock fee field.
Keep raw response integrity separate from broker authenticity and economic truth.
Store exact Decimal values with the existing bounded arithmetic rules; reject
nonfinite, lossy, unsupported-precision and invalid tick/quantity inputs. Broker
price-tick rules must be checked separately; Mock six-decimal prices do not prove
broker acceptance. No settlement or P&L ledger import is in these milestones.

## Transactions, crashes and restart

Proposed storage adds a versioned external-Paper backend and attempt/event schema
in B3-C, separate from Mock schema v1. Exact schema/migration is a B3-C review gate.
Existing v1 bytes, hashes and replay remain unchanged. Reject backend mismatch,
unsupported versions and ambiguous migrations; never reinterpret an old Mock
session as an Alpaca account. Credentials/permits are never database fields.

Within one SQLite transaction, commit key/ID uniqueness, intent/risk evidence,
reservation and corresponding journal/checkpoint update. A later transaction
records dispatch. A separate result transaction records validated acknowledgment/
events and any justified reservation change. Use an exclusive cooperating owner,
serialized risk/dispatch/switch operations and bounded storage failure handling.
There is **no atomic transaction across SQLite and Alpaca**, and no claim of
exactly-once network delivery or broker-side idempotency from client ID alone.

| Crash window | Required restart outcome |
| --- | --- |
| Before PREPARED commits | No accepted durable intent or transport; rollback local preparation |
| PREPARED committed, before dispatch transaction | Recover reservation/key; stay killed; explicit withdrawal or new reviewed consent is required, never automatic dispatch |
| DISPATCH_COMMITTED committed, before request or during send | Indistinguishable from broker receipt; mark unresolved, keep reservation and block new submissions |
| Broker accepts/rejects, before local result commit | Query the same client ID; no second submission, even if the original response was not saved |
| During fill/cancel/event commit | Roll back whole local transaction; re-observe/deduplicate by stable evidence identity; do not apply a fill twice |
| During checkpoint/journal or recovery completion | Replay/validate committed state only; corruption or disagreement fences startup; no usable writer before recovery publication succeeds |

Recovery never calls submit/cancel through replay, never silently retries, never
auto-disables the switch and never frees uncertain reservations. Open the journal
with writes fenced; validate schema, hash chain, projections, lease and backend;
rebuild reservations once; observe known broker/client IDs and reconcile supported
facts; commit recovery disposition. All opens start killed and invalidate prior
consent, permits and freshness assumptions. Fresh observations plus explicit
operator rearming remain required even when structural recovery succeeds.

Future query-after-timeout uses bounded, separately permitted Paper GETs by stable
client ID (and broker ID when known), never only an order-list time window. Empty
lists, 404, incomplete pagination and exhausted query budgets leave UNRESOLVED;
they do not prove nonacceptance. A matching query resolves identity/outcome only
after validating the request fields and supported lifecycle. Unknown remote orders,
missing fills, contradictory balances or unresolved cancellation remain fenced.
No automatic POST retry after timeout, 429, 5xx, transport failure or ambiguous
response. Only separately bounded GET retries may be designed; authentication/TLS/
identity/schema failures stop immediately. A deliberate new intent is not a retry
escape hatch for unresolved exposure. Manual investigation cannot fabricate a
rejection or force-release reservation without a separately reviewed procedure.

## Risk, observations and reservations

No monetary, age, session-buffer or retry limit defaults to a permissive value.
USD 2,000 research capital is not broker buying power or an authorized order cap.
Policy must be explicitly supplied and approved; all limits remain unimplemented
requirements here. Authorization expires on input change, clock rollback or restart.

| Check | Required future enforcement / evidence |
| --- | --- |
| Per-order notional | Whole quantity times conservative current quote/limit valuation, explicit fee bound; reject missing quote, invalid tick or missing policy |
| Symbol and gross exposure | All current holdings plus potential fills of every open/unresolved order and candidate; use conservative prices and projected post-fee equity; configured absolute caps and no leverage |
| Owned-share sales | Reserve remaining sell quantities; cannot oversell, short, or borrow expected proceeds/capacity from pending sales |
| Buying power | Distinguish cash, equity, settled funds and broker buying power; apply an explicit unlevered local budget and fee bound; use the lower justified spendable headroom |
| Open-order overlap | Map each local reservation to broker order/client ID and observation interval; broker buying power may already include remote holds, so never blindly subtract every local hold twice or assume all are included |
| Missing/unknown activity | Inventory all current open orders with confirmed pagination and targeted known unresolved IDs; unknown orders, identity changes or unsupported assets freeze new orders pending resolution |
| Freshness/coherence | Fresh UTC acquisition intervals and quote times, explicit age/skew budgets, nonregressing clocks, no known activity since observation; successful GETs are non-atomic and do not prove account-wide consistency |
| Session | XNYS scheduled regular session, holidays/early closes/DST, bounded pre-close dispatch cutoff and independently corroborated broker/session availability; disagreement or missing evidence denies |
| Kill Switch/recovery | Check current durable switch generation and recovery fence in final dispatch gate; fresh data cannot clear either implicitly |

Until buying-power overlap can be proved, conservatively charging both holds may
deny a feasible order; it must not be described as exact available funds. Missing
or contradictory semantics deny dispatch. For a minimal first order, require an
otherwise quiescent account, no unknown open/unresolved orders and explicit holdings
baseline. Serial local dispatch and bracketed reads reduce races but cannot make
remote observations atomic or stop dashboard/other-client activity. Any observed
change invalidates readiness. Independent pricing/feed provenance and account
restriction/tradable-asset checks are B3-E blockers, not values supplied by default.

Known partial fills transfer reservation accounting only against validated filled
quantity and a compatible refreshed balance baseline. Never count both settled
filled cash and its original unfilled reservation, or release unfilled quantity
on a status refresh alone. Cancel requests/HTTP success and DAY session end do not
prove cancellation/expiry; retain remaining reservations until supported terminal
evidence and fill/balance reconciliation. Unknown fees retain a conservative
approved bound and block stronger accounting claims. These transitions need
independent numerical tests in B3-C; no new ledger settlement is designed here.

## Kill Switch, cancellation and emergency stop

The switch defaults ON. Turning it OFF requires deliberate, account/session-bound
operator action after readiness and durable recovery checks. Turning it ON revokes
unconsumed permits and blocks later dispatch-boundary transitions. Switch changes
and final dispatch share one coordinator serialization gate. An attempt already
DISPATCH_COMMITTED is in flight and may still reach/fill at the broker; the switch
cannot atomically recall network bytes. Tests must exercise this race and report
it honestly. Do not promise immediate remote inactivity or an instantaneous switch
response while a serialized I/O operation is outstanding; bound that operation.

Emergency stop first fences new dispatch, then durably records the stop if storage
works. On storage failure fence memory, refuse further writes, emit only a fixed
safe diagnostic and require recovery. Do not claim an uncommitted switch survived
restart; every restart independently starts ON. Continue separately opted-in safe
observations of existing orders. Do not automatically liquidate or cancel all.

Cancellation is a separate scoped future capability, allowed while killed only
with explicit operator authority, known account/order identity and trustworthy
state. Persist cancel intent/attempt; handle fills racing cancellation. A request
acknowledgment is not terminal CANCELED. Timeout keeps cancellation unresolved and
reservations intact; a submit acknowledgment cannot resolve it. The first-order
gate requires an audited cancellation/terminal-observation procedure or an explicit
stop decision if one cannot be implemented safely. No cancellation method is added
in B3-A; blanket cancel-all, replacement and emergency liquidation remain excluded.

## Transport, credentials and safe audit evidence

Future write transport is separate from the unchanged GET-only adapter, uses only
fixed TLS Paper origin/port, strict internal method/path allowlists and no supplied
URLs, proxies, redirects, alternate hosts or live fallback. The minimum planned
write is order submission; scoped cancellation requires its own reviewed stage-C
contract. New by-client/by-broker ID reads also require review rather than changing
the observation allowlist implicitly. No generic authenticated request API.

The proposed future-only request map is `SUBMIT_LIMIT_DAY` to one order submission
at `/v2/orders`, `CANCEL_KNOWN_ORDER` to cancellation of one validated broker UUID
at `/v2/orders/{order_id}`, and separately permitted recovery reads at
`/v2/orders:by_client_order_id` or `/v2/orders/{order_id}`. Methods and exact path
construction must be fixed in the reviewed adapter; no replacement, cancel-all,
account-mutation or arbitrary path capability is proposed. This map is a design
allowlist, not an extension of the current observation client's endpoint enum.

Runtime credential provision is separately opted in through the approved local
mechanism; default/dry-run/fake tests load nothing. Read permission, SDK credential
presence, environment variables and cached identity never confer write capability.
No secrets/UUIDs in shell arguments, repr, logs or exception payloads. Certificate
verification is mandatory; injected transports are trusted offline test seams,
not an authority to redirect credentials. B3-B fake transport must be structurally
unable to create a socket even if accidentally enabled.

Private durable evidence stores only bounded validated fields needed for recovery,
UTC timestamps, event identity, intent/policy/input digests, owner epoch, attempt
phase and safe outcomes. Avoid whole authenticated requests, headers, error bodies
and automatic raw-response dumps. Scan any optional artifact before persistence;
malformed/ambiguous JSON, duplicate keys, Unicode/escaped-secret failures or failed
publication yield safe structured failure with no trusted-looking success artifact.
Operator-facing reports use fixed codes and redacted references; private ID mapping
must have restrictive local permissions and stay Git-ignored. Hashes are integrity
checks, not authentication, encryption or independent economic evidence.

## Staged acceptance gates — none authorized by this design

| Stage | Objective evidence required | Failure conditions and remaining limits |
| --- | --- | --- |
| B3-B: offline adapter/fake transport | Typed attempt/result mapping; exact payload validation; fake-only endpoint/method allowlists; synthetic accepted/rejected/uncertain cases; secret/Unicode/duplicate-key adversaries; socket and credential traps; existing regressions/Ruff green | Any real transport/credential load, automatic retry, false acceptance or leak blocks review. No SQLite integration, real authentication or order permission |
| B3-C: durable integration | Reviewed external-backend schema/migration; permit issuance/consumption; atomic preparation/reservations/audit; one dispatch attempt; kill/concurrency/process-crash tests at every tabled boundary; query-by-ID fake recovery; partial fills, fee uncertainty and cancel/fill races; all original tests retained | Unresolved outcomes must stay fenced; any duplicate attempt, premature release, forged permit or stale input blocks. Still fake-only; no claim of exactly-once remote delivery or power-loss/NFS durability |
| B3-D: independent adversarial audit | Astra review of exact B/C commits and schema; independently reproduced numeric reservations and all crash windows; hostile transport, legacy state, unknown activity, copied DB, time/kill races and publication tests; explicit PASS within supported scope | Material unresolved findings block E. Source review/test success cannot prove runtime identity, broker behavior or quotes; no real order authorized |
| B3-E: separately authorized first Paper order | Explicit user permission for exact account/intent/caps/session; reviewed fixed Paper runtime transport; independently matched identity; fresh restriction/asset/quote/balance/open-order evidence; successful recovery; reviewed non-atomic-read readiness policy; durable dry-run and audited cancellation/observation procedure | Missing limits/fees/prices/coherence, unexpected activity, stale data, kill ON, recovery gap, any environment mismatch or unresolved attempt means stop. Separate real-request consent is mandatory; this document grants none |

E must plan a single monitored attempt, no autonomous strategy loop, retries,
leveraged/fractional exposure or second order. Quantity and monetary limits must
be chosen later by the operator; none are suggested here. Preserve evidence and
end with the switch ON; record acknowledgment, partial/terminal/unresolved status
and remaining reservations. A paper fill is simulated broker activity, not proof
of live-market execution quality, ledger P&L or historical execution eligibility.

## Independent review questions and external references

Astra should challenge permit forgery/staleness, last-check/kill races, SQLite/
broker crash windows, copied database identities, double reservation/early release,
missing fills and fees, partial/cancel/replacement semantics, non-atomic observation
claims, snapshot/quote provenance and accidental credential/transport enablement.
Current unresolved entry requirements include trusted fresh quotes, full execution/
fee evidence, asset/session corroboration, buying-power overlap rules and safe
handling of broker changes. They are design blockers to stronger claims, not
implemented guarantees. Physical power loss, hostile same-user processes, multiple
independent trading clients and real-broker exactly-once behavior remain unproved.

Official documentation consulted **2026-11-08**, through documentation pages only:

- [Alpaca Paper Trading](https://docs.alpaca.markets/us/docs/paper-trading): separate
  Paper keys/base URL and simulation limitations; no account behavior was tested.
- [Placing Orders](https://docs.alpaca.markets/us/docs/orders-at-alpaca): client IDs,
  buying-power holds and lifecycle/session semantics. These motivate explicit
  overlap and session checks; broker rules must be rechecked before implementation.
- [Get Order by Client Order ID](https://docs.alpaca.markets/us/reference/getorderbyclientorderid):
  documented lookup path for future timeout investigation; no API request made.

Documentation provides protocol claims, not authenticated account evidence, a
deduplication guarantee or proof that any particular response reached the client.
The unchanged Phase 2C/2D historical admission, corporate-action and provenance
limitations remain applicable. No current Yahoo dataset becomes executable here.
