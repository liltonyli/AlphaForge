# Controlled Alpaca Paper execution design — Phase 3B-B3-A

## Single-Mac owned GET acquisition and direct consumption

The [owned GET session](PAPER_TRADING.md#single-mac-owned-get-session) implements the
bounded in-process decision for Tony, one trusted Mac/account and one active
execution process. It reuses the real read-only GET stack and Bridge, preserving
private raw response association, exact scope, lifecycle checks and one-time handle
consumption. Production entry is an explicit optional compatibility CLI selection;
default is offline and real GET requires separate operator consent. No new TLS
stack, protected issuer, coordinator or execution authority is introduced. Financial
completeness and all existing risk/permit/SYNTHETIC/POST gates remain separate.
The optional combined selection acquires the assessment symbol's Asset, explicitly
selected-feed Quote and Paper Clock with the same owned handle. It replays those
receipts through the existing MarketEvidenceClient before Bridge consumption.
Unverified clock domains, imported provenance, SIP policy and missing financial/local
evidence continue to block execution readiness where applicable.

## PR #31 default-deny GET provenance boundary

The isolated [GET provenance admission contract](PAPER_GET_PROVENANCE.md) separates
caller declarations, collector-originated synthetic receipts and authenticated
Broker provenance. It reuses PR #30's exact lookup report and same-collector
reconstruction only. A successful offline recheck ends at AUTHORITY_UNAVAILABLE;
imported/caller evidence stays UNVERIFIED. No protected credential/session issuer,
authenticated acquisition, production activation or new receipt collector exists.
Existing GET, financial, readiness and reconciliation reports gain no authority.
Future protected runtime/source/revocation requirements are documented separately
from implemented offline checks. All execution and durable recovery gates remain.

## PR #29 offline orchestration boundary

The bounded offline Owner Session/challenge/outer permit layer now reuses PR #28's
pinned coordinator and exact journal/risk/recovery contracts. Its private registry
and continuation are volatile, expire within 15 seconds and never enable network
execution. See [offline Owner Session](OFFLINE_OWNER_SESSION.md). Earlier sections
describe the prerequisites at their original milestones; this increment implements
only their synthetic orchestration portion. Protected real operator/evidence
authority and any real Paper transport admission remain future, separately
authorized work. No persistent permit format or historical replay changes apply.

## PR #28 infrastructure implementation boundary

The new explicit fake-only HTTP-v2 profile implements independently pinned writer
startup and shared Stop/handoff admission arbitration. The exact implemented lock
order, durable decision/replay rules, candidate acceptance and crash limitations
are in [pinned execution infrastructure](PINNED_EXECUTION_INFRASTRUCTURE.md).
Admission precedes decision persistence and actual fake emission; later Stop cannot
undo that admission. No SQLite/transport atomicity or distributed fencing is claimed.
Existing legacy profiles are preserved. Full Owner Session, operator challenge/new
outer permit, protected registration lifecycle and real transport admission remain
future work. This increment grants no real GET/POST or trading authority.

## PR #27 controlled GET binding boundary

The offline collector reuses existing GET clients/parsers and Evidence Bridge,
with internal scripted responses only. Versioned context and retained receipt
facts establish synthetic acquisition consistency, never authenticated origin or
credential authority. There is no protected production session/credential issuer,
new GET opt-in, financial admission or execution capability. Report currentness
requires the same volatile collector instance and actual unmodified content;
missing financial/local/activity coverage remains missing. Real evidence admission
and owner handoff remain separate work. See the
[controlled GET contract](CONTROLLED_GET_EVIDENCE.md). Existing execution,
settlement, SIP, SYNTHETIC and disabled transport boundaries are unchanged.

## B3-E5 Paper simulated spending boundary

Contract B (`paper_simulated_spending_cap_v1`) is implemented only as an offline
consistency assessment, separate from Contract A's strict settled-cash semantics.
It cannot be converted to FundsEvidence, Readiness approval or dispatch authority.
Zero-exposure inputs, versioned policy, exact intent/fee/inventory binding and
independent currentness recomputation do not authenticate any caller assertions.
No execution profile, permit, journal codec or network path admits Contract B.
The future real-evidence authority and owner handoff remain prerequisites, as do
asset/session eligibility and all existing execution gates. See the
[financial trust contract](FINANCIAL_TRUST_CONTRACT.md).

## B3-E4B local inventory inspection boundary

The read-only local inventory reader supports pinned, quiescent schema-v2 offline
execution/coordination/fake-HTTP profiles. It uses an existing read-only lease fd,
a bounded descriptor-derived in-memory SQLite image with query_only, rollback-only
preflight, the shared StateStore validators
and a storeless historical replay replica. It never opens an execution owner,
performs new recovery, appends a record or changes financial/authorization state.
Unsupported schema, sidecars, unfinished journals and ambiguous identity return
no local inventory evidence. Verified blocked snapshots retain existing cash,
fee and share reservations without recomputation or release.

The account/database/path/inode/lease/owner/epoch/journal/checkpoint expectations
must come from a separately retained current registration. Their format and hash
consistency are not authentication or cross-host fencing. Same-database owners
must honor the stable lease; a running owner excludes inspection. Consequently,
the snapshot does not establish readiness for a later restarted owner: new owner
registration, recovery and fresh evidence invalidate its old anchor. An active
owner snapshot handoff and authenticated anti-rollback authority remain external
prerequisites before real execution. No CLI, auto-discovery or Paper POST is added.
SQLite receives no source pathname and cannot reopen a substituted WAL database.
Source bytes are copied only from the validated descriptor, with the stable lease
held through replay, candidate construction and final source/owner verification.
All resource cleanup and Decimal-context exit precede a terminal UTC/monotonic
publication gate. Registration and owner expiry are exclusive; collection-span
limits are inclusive and include constructor/verification/cleanup latency. A slow
UTC callback's latency is conservatively included. Successful publication directly
returns the existing report without intervening I/O, callbacks or constructors.
Expired candidates are discarded without evidence. This is a sampled validity
gate, not a hard real-time scheduling or continued-owner guarantee; the source can
change after lease release and consumers must revalidate at use. This design requires Python/SQLite deserialize
support and a source no larger than 64 MiB; missing support fails closed. Source
SQLite byte-range locks are not acquired: all supported writers must honor the
StateStore lease, including same-process users. No immutable URI or file fallback.
See [Paper Trading](PAPER_TRADING.md#b3-e4b-pinned-read-only-local-inventory).

## B3-E4A supporting financial evidence boundary

`paper.financial_evidence` adds pure, explicitly reviewed FeePolicy/FundsClaim
validation and an existing-Bridge composition function. It supplies no approved
policy, funds source, authentic review registry, acquisition path or monetary
default. Complete claims bind an exact account/order/risk-policy context; the
separate caller-supplied reviewer claims pin the subject and expire independently.
Review identity and source hashes are assertions, not authenticated broker truth.

Fees use bounded exact Decimal per-category upper-bound arithmetic and explicit
rounding/applicability coverage. Funds require a separately defensible settled,
unlevered, spendable-cash source; account cash or buying power cannot substitute.
Unknown or nonzero obligations stay missing/blocked, with no reservation netting.
Projections remain IMPORTED_UNVERIFIED. The full financial Bridge entry point
returns FinancialEvidenceReport, separating structural claim consistency from
the underlying generic assessment. Its status can only be
CLAIMS_CONSISTENT_UNVERIFIED or INCOMPLETE_OR_INVALID; no authenticated approval or
settlement status exists. Ordinary Bridge reports always expose NOT_ASSESSED for
financial validation, even when their informational Readiness outcome is READY.
Both paths explicitly expose unauthenticated approval/funds and no trading permit.

Any current E4A consistency claim requires financial_claims_are_current with all
current policy, funds and reviewer claims. It re-evaluates expiry/revocation,
bindings and evidence rather than accepting a generic READY or detached
projection. Binding covers exact subjects, account/order/policy context, source
and reviewer claim identities, versions and validity periods. Renaming/repackaging
claims cannot confer authentication; replayed caller registries cannot establish
authoritative revocation freshness. A future trusted admission authority remains
necessary for real approval/settlement authenticity. No legacy schema, journal,
ledger, risk algorithm, SIP rule or SYNTHETIC execution gate changes.

Currentness also rebuilds the candidate's complete original assessment from the
separately supplied inputs at its recorded evaluation instant and recomputes a
type-preserving fingerprint over every actual report field. This rejects altered
embedded evidence, nested fee/funds results or findings even when candidate digest
strings are copied/recomputed. A separate current-time evaluation enforces present
expiry/revocation without rejecting unchanged historical snapshot timestamps/TTL.

See [E4A review assumptions and limits](PAPER_TRADING.md#b3-e4a-offline-fee-policy-and-funds-claim-validation).
Local inventory capture and authenticated evidence admission remain separate work;
even fully supported claims do not authorize dispatch, rearm or network access.

## B3-E3 GET-only acquisition boundary

The compatibility diagnostic can explicitly extend its read scope with the exact
assessment symbol's Paper asset, Market Data latest quote with an explicit feed,
and Paper clock. Separate fixed transports reuse the bounded TLS GET primitive
and guarded exact JSON parser; no execution HTTP backend is connected. Existing
account/order/position request types and financial engines are unchanged.

Captures map to existing AssetEvidence, QuotationEvidence and SessionEvidence and
retain original timestamp strings/nanoseconds separately from acquisition stamps.
Asset currency/increment are not inferred. XNYS session bounds are derived and
never substituted for broker next_open/next_close. Clock compatibility is an
explicit operator assumption, default UNVERIFIED; exact out-of-interval/future
samples cannot silently become verified timing. Feed entitlement and origin
labels remain acquisition claims, with IMPORTED_UNVERIFIED provenance. Fees,
funds and local inventory stay missing, so this phase issues no readiness or
operator dispatch permission. No SQLite, journal or execution permit is touched.

See [E3 mappings, clock assumptions and limitations](PAPER_TRADING.md#b3-e3-asset-quote-and-clock-get-acquisition).
All tests use synthetic captures and fake HTTP only. Real authenticated GETs still
require separate manual authorization; Paper POST remains disabled.

## B3-E1 captured-evidence boundary

`paper.evidence_bridge` maps explicit captured RemoteSnapshot account/order/
position observations and separately attributed normalized asset, quote, session,
fee, funds and local-inventory evidence to the existing Readiness contracts.
Its closed input/report records have no transport, core, database or credential
handle. It reuses the existing risk/calendar evaluator and issues no permission.

The source stamp binds the normalized broker bundle, including page hashes,
failure/completion claims and query scope. Derived stamps bind each mapped
Observation without changing its records or event/acquisition timestamps. Public
origin labels and hashes remain unauthenticated claims. Imported data retains
IMPORTED_UNVERIFIED and is not accepted by the offline execution coordinator.
No real broker clock is silently promoted to the fake SHARED clock domain.

The supported scope remains a flat, quiescent USD whole-share BUY Limit/DAY
assessment, requiring explicit funds/fees and zero local/remote pending activity.
No reservation netting, settlement inference, account import, migration or new
broker endpoint is implemented. Matching account brackets are non-atomic
consistency evidence only. A current READY report still requires separately
designed execution authorization; neither READY nor MATCHED can dispatch.

See [bridge contracts and limitations](PAPER_TRADING.md#b3-e1-captured-paper-observation-evidence-bridge).
Authenticated acquisition and independent review remain external prerequisites;
this stage contains synthetic tests only and does not enable real Paper POST.

## B3-D5 implementation boundary

The new HTTPPaperCoordinator is a separate offline-single-order-http-v1 profile
on the existing SQLite-v2 journal. It connects the audited readiness/consent/risk
and durable dispatch gates to D4's typed codec through exact FakePaperHTTP only.
No network backend, activation flag, credential flow or runnable order CLI is
added. Original fake-only coordinators retain their original transport restriction.

The last-chance gate and fake handoff remain in the existing execution adapter;
small protected transport/playback/context hooks add no parallel ledger, risk
algorithm, lifecycle machine or journal. Safe HTTP evidence is included in the
existing transactional checkpoint and BROKER marker before final validation.
Replay invokes only a private recorded fake, not caller code or a network client.
Missing handoff proof can support an explicit query but cannot become confirmation.
Positive fills/terminal states retain full reservations and financial uncertainty
because HTTP average prices do not establish exact execution amounts or fees.

The D5 recovery repair adds a closed HTTPAttempt handling/clock envelope to the
existing schema-v2 codec, leaving original HTTPExchange bytes and hashes intact.
Response-processing and post-response exceptions enter BROKER as explicit
uncertain evidence with the exact acquisition-clock trace. Persistence/clock
failures fence the process; full replay validation is never skipped. Original
valid records remain readable; previously unreplayable or causally contradictory
records are not silently migrated to safety.

For the authored SHARED simulation clock, first recovery GETs and POST responses
both validate submitted_at against retained handoff, and updated_at against
handoff/acquisition using nanosecond comparisons. New projections use broker event
time, preserving receipt time separately. UNVERIFIED clock relationships cannot
confirm dispatch. A later coherent observation can resolve supported uncertainty
without discarding earlier evidence, resending, restoring permits or rearming.
This provides no real broker clock-synchronization guarantee.

The timestamp compatibility repair versions new evidence as `HTTPAttemptV2`
within the unchanged SQLite-v2 schema. Unwrapped legacy observations carry local
receipt time, V1/V2 projections carry broker event time; V2 orders history by the
exact broker timestamps retained in the bound HTTP records. A narrow chronology
hook preserves the generic fake validator's default and all existing lifecycle
and financial checks. Original V1/unwrapped validation outcomes and bytes replay
unchanged, including existing hard faults; there is no silent fault-clearing
migration. Handoff, receipt, broker submission/update and local recording samples
remain separate domains. Unknown schemas or missing source evidence fail closed;
UNVERIFIED clock relationships never establish trusted ordering with local time.

See [D5 contracts, crash matrix and limitations](PAPER_TRADING.md#b3-d5-durable-single-order-coordination-with-fake-http-only).
This implementation satisfies only the synthetic integration milestone. The real
Paper activation, authenticated evidence and operating gates below remain future
requirements; no readiness/reconciliation report or HTTP response authorizes them.

## B3-D4 implementation boundary

The isolated `paper.order_http` and `order_http_models` now implement exact Paper
POST Limit/DAY buy payloads and GET-by-client-ID queries, dormant verified-TLS wire
mechanics, immutable typed results and synthetic HTTP scripts. Official endpoint
and increment documentation was checked 2026-11-09 UTC. The public network backend
always returns disabled; no boolean, credentials, READY/MATCHED report, consent or
environment variable can enable it. Its private wire primitive is tested only
with mocked HTTPSConnection. Deliberate calls to private functions in trusted
Python are not a security sandbox or a supported execution path.

No new backend is attached to PaperCoordinator, DurableExecutionCore, the read-only
adapter or a CLI. Their exact fake transport restrictions remain. There is no
permission issuer, financial ledger, risk oracle, lifecycle engine or schema change.
HTTP response receipt, matching scoped order fields and durable execution
confirmation remain distinct. HTTP results always deny trading authorization and
durable confirmation, and cannot alter Kill Switch or reservation state.

The local attempt cache is not durable. A 404 lookup, duplicate-ID error, timeout,
unsupported status or changed broker identity never permits automatic POST retry.
GET request progress is not evidence of an earlier POST's progress. Validated
observations retain request/response hashes and exact timestamp/Decimal fields;
none is treated as a fake SHARED-clock observation or authenticated account proof.
No fill total or fee is invented from broker average price. See
[B3-D4 contracts and limitations](PAPER_TRADING.md#b3-d4-disabled-paper-http-protocol-and-client-id-lookup).

Future integration must independently implement the real last-chance handoff
boundary after blocking connection setup, durable attempted-client-ID ownership,
query recovery with no automatic resend, fresh authenticated identity/evidence,
and separately authorized network activation. This phase does not satisfy those
gates or authorize a real Paper request. The staged execution architecture below
continues to describe prerequisites, not implemented permission.

## B3-D3 implementation boundary

The offline `paper.coordination.PaperCoordinator` now binds the B3-D2 readiness
inputs, policy, exact whole-share simple limit/DAY buy and explicit synthetic
operator consent to the existing durable fake journal. Its immutable binding
includes account/database/owner/session, stable client ID/key, canonical payload
and evidence fingerprints, limits, fee bound, deadline and readiness expiry.
An independent nonce/owner-epoch-scoped approval is required to register an opaque
in-process FakePermit. Reports, labels, hashes and successful GETs are not permits.

This is a distinct SQLite-v2 profile, not a network backend or an upgrade of the
old fake database. The existing financial oracle, lifecycle, transactions and
interrupted replay are reused. Additional checks run before local acceptance and
after all blocking dispatch preparation. The initial scope is **one accepted
attempt per database lifetime**; it retains handed-off reservations after terminal
observations. Only its own exact local preparation/rearm is allowed to differ
from captured zero-inventory readiness. No general broker/local reservation netting,
settlement, terminal release or balance import is implemented.

Only synthetic evidence and exact FakeExecutionTransport are accepted. Imported
unverified inputs are blocked; no synthetic balance is authenticated as broker
state. Same-database exclusion is technical, while trusted single-instance account
ownership is an explicit operator restriction. Clones/rollback across independently
registered stores remain outside the guarantee. Old permits never survive open.
See [Paper Trading](PAPER_TRADING.md#b3-d3-durable-single-order-offline-coordination)
for the public operations, transaction/crash matrix and remaining prerequisites.
The real Paper HTTP transport and first-order stages remain unimplemented.

## B3-D2 implementation boundary

The original architecture below remains a future execution design. B3-D2 adds
only the pure `paper.readiness.assess_readiness()` assessment and immutable
`paper.readiness_models` records, documented in
[Paper Trading](PAPER_TRADING.md#b3-d2-offline-evidence-and-readiness).
`READY_FOR_FUTURE_AUTHORIZATION` is a dated, scoped finding about supplied claims,
not `READY_FOR_ONE_DISPATCH`, a permit, operator consent or an ownership lease.
Public constructors, imported capture labels and SHA-256 fingerprints confer no
trust or dispatch authority. This phase has no transport or credential acquisition.

The supported assessment is one simple whole-share USD limit/DAY buy on a flat,
quiescent account. Broker open-order scope must be unfiltered and acquisition
complete; local outstanding/unresolved IDs, adjustments and cash/share/fee
reservations must be explicitly empty/zero. Other inventory states block the
assessment instead of guessing broker/local hold overlap. All monetary and age
policies are explicit, with no default order budget. Unknown settlement/cash
semantics and fee bounds remain indeterminate. The initial scope does not include
sales, existing positions, non-SIP quotes, replacements or balance import.

Account/position/order observations reuse the existing read-only models. Additional
asset, quote, session, funds, fee and local-inventory records are authored or
imported normalized evidence contracts, not implemented Alpaca endpoint parsers.
Price increment, settlement and fee facts require separately reviewed provenance;
they must not be fabricated from absent vendor fields. The evaluator validates
capture intervals, identity bindings, supported semantics and XNYS session facts.
It never marks imported responses authenticated or treats vendor clocks as the
Fake adapter's SHARED simulation clock.

The readiness audit remediation requires an explicit session observation instant
and clock basis, bounded by its own capture interval. A pre-open capture claiming
open cannot become valid through a later evaluation. XNYS open/close, early-close
and New York date transitions during acquisition produce an ambiguity finding;
missing or unverified clock evidence cannot support READY. Definite state conflicts
block, while structurally contradictory time/schedule evidence is ERROR. Eligibility
at evaluation time remains an independent gate. See the session-time table in
[Paper Trading](PAPER_TRADING.md#session-observation-time-audit-remediation).
Known blocking facts must remain in findings even alongside missing fields.
The versioned readiness fingerprint binds these additional inputs; prior reports
are not implicitly upgraded. No authorization or execution interface is added.

Explicit policy acceptance permits only bounded, stable-bracket, quiescent
non-atomic evidence to satisfy the narrow assessment. Reports remain `atomic=false`
and `trading_authorized=false`. Equal account hashes do not establish an atomic
broker snapshot. A future authorization issuer must independently establish trusted
acquisition, ownership, current readiness, durable preparation and operator consent
at the reviewed dispatch boundary. No readiness result can disable Kill Switch.

`readiness_is_current()` reevaluates all current inputs and checks the original
expiry and context fingerprint. The immutable outcome is historical, not a
self-updating approval. Consumers must not reuse it based only on its label or
policy version. B3-D2 implements none of the later coordinator, HTTP, cancellation
or first-order gates described below.

Original B3-A design status: **DESIGN ONLY / OFFLINE ONLY**, 2026-11-08. Baseline: main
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
intent -> durable key + reservation + PREPARED -> DISPATCH_COMMITTED
                                                        |
                                      last-chance gate -> transport handoff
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
| `OperatorConsent` | Unique consent ID, explicit Paper-only action, account/local-order/idempotency-key binding, exact intent/policy digest, session, expiry and one-attempt scope; separate from credential loading, identity discovery and read opt-in |
| `PaperDispatchPermit` | Opaque issuer-owned handle bound to all above, account ownership/policy epoch, expiry and Kill Switch generation; single-use, nonexportable, revoked by any relevant revision change |
| `ExecutionOwnership` | Account/backend identity, registered database UUID and canonical path, process incarnation, policy/ownership epoch, expiry, registration mode and authority evidence; a database-local epoch is not account-wide fencing |
| `AuthorizationDecision` | `DENIED` or `READY_FOR_ONE_DISPATCH` with typed reasons; only the latter may reference an issuer-owned permit, and neither is proof of broker acceptance |

All requirements are conjunctive. Unknown, missing, stale, contradictory or
unsupported evidence yields DENIED. Account must be the expected ACTIVE USD Paper
account with supported restriction flags and no trading/account block. An unknown
flag/status is unsupported. Current observations cannot independently prove the
credential is intrinsically Paper-only: the fixed TLS origin and expected account
check enforce the application boundary; credential/account segregation is an
operator prerequisite. There is no live-origin configuration or fallback.

Preparation and consent alone do not reserve a permanent right to send. A durable
transaction claims the consent/permit for exactly one local order and records
DISPATCH_COMMITTED before any possible order transmission. It does **not** authorize
delayed transmission: the last-chance gate below revalidates account/order/intent,
policy and ownership epochs, freshness, recovery, current reservations, session,
consent expiry, deadline, claimed handle and Kill Switch generation immediately
before transport handoff. A claimed permit cannot be reused or issued again from
the same consumed consent. Failed validation has no order transmission. No strategy
callback, report label, hash,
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
intent is a conflict. Database uniqueness alone is not account-wide uniqueness.
Copied/restored files and restarted owners require the separate ownership rules
below; a locally valid epoch or hash chain cannot prove a copy is current.

Keep a separate `SubmissionPhase` rather than mislabeling local preparation as
broker acceptance:

| Proposed attempt phase | Meaning and reservation policy |
| --- | --- |
| PREPARED | Intent/key/client ID, risk evidence, reservation and audit committed together; no send authorized yet |
| ABANDONED_UNSENT | Explicit audited withdrawal before DISPATCH_COMMITTED; preparation can be released without inventing a broker terminal state |
| DISPATCH_COMMITTED | One attempt durably claimed; live owner still has to pass the last-chance gate. After a crash this marker alone means potentially sent; retain reservations |
| ABORTED_NOT_SENT | Live trusted transport proves no handoff/write attempt occurred; persist that evidence before releasing preparation. No retry or reuse of consumed consent |
| ACKNOWLEDGED | Valid response/query binds account, client ID, broker ID and economic request fields; not necessarily filled |
| DEFINITIVELY_REJECTED | Validated documented rejection for this exact attempt; ambiguous HTTP/error bodies never establish this phase |
| UNRESOLVED | Timeout, disconnect, crash, redirect, malformed/inconsistent response, duplicate-ID conflict, uncertain status or failed persistence; no automatic resend or release |

Allowed submission-phase edges are PREPARED -> DISPATCH_COMMITTED or
ABANDONED_UNSENT; DISPATCH_COMMITTED -> ACKNOWLEDGED, DEFINITIVELY_REJECTED,
UNRESOLVED or proven ABORTED_NOT_SENT; UNRESOLVED -> ACKNOWLEDGED or
DEFINITIVELY_REJECTED only through validated query evidence. Otherwise UNRESOLVED
remains fenced. There is no edge back to PREPARED or another dispatch attempt.
ABANDONED_UNSENT, ABORTED_NOT_SENT and DEFINITIVELY_REJECTED are terminal attempts;
their consumed keys/consent remain recorded. ACKNOWLEDGED ends the submission
attempt while the separate broker order lifecycle can continue. A cancellation
has its own scoped durable attempt, not a rewrite of the submit acknowledgment.

Broker `OrderState` remains a separate economic lifecycle. Normalize accepted/new
only to acknowledged open state after binding, and actual fills to partial/filled.
Validate cumulative quantity monotonicity, legal `TRANSITIONS`, event identity,
creation/event times and exact fill arithmetic. Canceled/rejected/filled states
are terminal under the supported contract. Do not synthesize globally contiguous
Alpaca sequence numbers: Mock `BrokerEvent.sequence` is not a vendor feed sequence.
Broker cumulative status/average updates are not distinct fills and must not be
multiplied or charged twice. Unsupported statuses, replacement chains, corrections,
rebates or fee semantics fence progress pending a separately reviewed model.

### Last-chance gate and dispatch linearization

Separate durable `SubmissionPhase` from `TransmissionState`: `NOT_SENT`,
`POTENTIALLY_SENT`, and `BROKER_CONFIRMED` (with acknowledged/rejected outcome).
NOT_SENT requires a live trusted owner's evidence that the handoff has not begun,
or a committed ABORTED_NOT_SENT record. DISPATCH_COMMITTED alone cannot establish
NOT_SENT on restart. A validated response/query can establish BROKER_CONFIRMED;
an HTTP success, cancel acknowledgment or partial response alone cannot.

The future coordinator must use one serialization gate for last-chance dispatch,
authorization revocation, ownership/policy changes and Kill Switch activation:

1. Commit DISPATCH_COMMITTED, the consumed consent ID and reservation/audit state.
   No order bytes may be emitted beforehand. Keep the claimed handle private.
2. Do any bounded transport setup without sending the order. A delayed/queued
   worker must return through the gate; no pre-authorized request can sit in a
   transport-owned queue waiting to send later without revalidation.
3. Acquire the gate and re-read the injected clock, expiry, session/cutoff, absolute
   deadline, current authority, snapshot/risk revisions and Kill Switch generation.
   Connection/setup or database latency is not a reason to reuse an earlier check.
   Deny on any changed, expired, unknown or revoked prerequisite. The trusted
   handoff operation must invoke this check just before its first possible write;
   any deliberate pause hook or queued/setup delay belongs before that check.
4. **Local dispatch linearization point:** while still holding that gate, admit
   the single claimed attempt into the trusted transport's first operation that
   may emit the fixed order request. Immediately classify it POTENTIALLY_SENT.
   No asynchronous handoff, second worker, implicit retry or reconnect may bypass
   this operation. Conservatively treat even an exception at this boundary as
   uncertain unless the trusted transport positively proves it never attempted
   an order write. Keep the gate through the bounded request-emission operation;
   response observation may be separate. The lock is not a SQLite/network transaction.
5. Persist a validated outcome, or UNRESOLVED with reservations retained. A failure
   before step 4 may commit ABORTED_NOT_SENT only while the same trusted owner can
   prove it; if the process crashes before that commit, recovery remains uncertain.

If stop/revocation linearizes first, step 4 is forbidden. If handoff linearizes
first, the stop cannot recall or roll back that attempt. A stop request waiting
for the gate is reported as pending, not already active; queued stop requests
must take precedence over subsequent admissions when the gate becomes available.
New admissions after completed Kill Switch activation are forbidden. Revoking a
consent after handoff never claims to revoke an order already accepted remotely.

This establishes local ordering among cooperating coordinator operations, not a
zero-duration interval between a clock read and physical transmission. Process
suspension, OS/TLS buffering and network delays can cross expiry or market close
after the final check, including during an admitted write. Expiry is an admission
cutoff, not a promise of broker receipt before that time. Bound setup/emission,
use explicit deadlines and a conservative session cutoff, and check again after
any known pause before handoff. If a real transport cannot enforce the reviewed
handoff ordering or adequate bounded operation, B3-E is blocked. Never hold an
order for later automatic dispatch after a failed check.

### Broker lifecycle projection

The following proposed external projection preserves Alpaca's original status and
terminal reason; it does not modify Mock `OrderState`, SQLite v1 or `TRANSITIONS`.
Reuse existing lifecycle rules only where semantics agree. Expiry needs a distinct
external terminal reason, not a fabricated cancellation. New submission below
means a **different** authorized order; the same accepted attempt is never resent.
Every conditional admission still requires all ownership/risk/consent checks and
counting existing reservations. B3-E remains a single-order trial.

| Alpaca status | Proposed external projection / terminal? | Other new submissions | Reservation treatment | Required broker evidence |
| --- | --- | --- | --- | --- |
| `new` / `accepted` | OPEN_ACKNOWLEDGED; no | Conditional, after fresh compatible observations | Keep unfilled quantity and fee bounds | Exact account/client/broker ID and economic terms; coherent quantities and timestamps; contradictory fills block |
| `partially_filled` | PARTIAL; no | Conditional only after fill/balance reconciliation | Transfer proved fills once to the refreshed baseline; retain remainder and unknown-fee bounds | Monotone cumulative quantity, supported fill/notional evidence, freshness and compatible account baseline |
| `filled` | FILLED; yes | Conditional after terminal/fill/balance reconciliation | No unfilled shares; do not free spent cash or unknown fees as available funds | Filled quantity equals intent; bound identity, validated cumulative economics and compatible refreshed balances |
| `pending_cancel` | CANCEL_PENDING; no | Block pending resolution | Keep all remaining reservations; process proved intervening fills once | Bound cancel/order evidence; monotone fills; a cancel request or acknowledgment is not terminal |
| `canceled` | CANCELED; yes | Conditional after terminal/fill/balance reconciliation | Release only proved unfilled remainder; retain unresolved fill/fee exposure | Fresh bound terminal observation, coherent partial-fill totals, cancellation outcome and refreshed balance baseline |
| `expired` | EXPIRED with expiry reason; yes | Conditional only after fresh terminal/fill/balance reconciliation | Same conservative release requirements as canceled; stale expiry or session end alone releases nothing | Explicit fresh broker expiry evidence, coherent cumulative fills and compatible balances; never infer expiry from DAY or a calendar |
| `rejected` | REJECTED; yes if definitive and coherent | Conditional after resolving this attempt | Release only reservations proved unused; unexpected positive fill quantity is contradictory and remains fenced | Validated definitive rejection bound to exact intent/account/client ID; missing or ambiguous response is not rejection |
| `pending_replace` / `replaced` | UNSUPPORTED_REPLACEMENT; no usable terminal closure (the original may be terminal but its successor is unresolved) | Block | Retain conservative potential exposure; never assume successor consumes no funds | Require reviewed predecessor/successor identity and execution evidence before future support; current scope quarantines both |
| Any unsupported/unknown state, including unreviewed transitional states | UNKNOWN; terminality unproved | Block | Retain existing and unresolved exposure bounds | Record safe raw-status identity privately, query/reconcile supported evidence; no guessed mapping or silent dropping |

Exact duplicate evidence is a no-op, not another fill or fee. A cumulative status
update without distinct execution details cannot be booked as a new execution.
Partial fill followed by pending cancellation stays nonterminal; cancellation
rejection/failure leaves the remaining order potentially open. Timeout requires
query-based recovery; neither a submit acknowledgment nor session end resolves it.
Late or conflicting events after a terminal observation invalidate readiness and
quarantine the affected order/account for refreshed evidence. Preserve them for
review, never silently drop them or automatically book an unsupported correction.
Recompute conservative exposure where evidence changes; an earlier release is not
proof that a later reported fill is impossible. No ledger mutation is introduced.

### Account-scoped execution ownership

An account execution registration must bind backend, expected account UUID,
database UUID, approved canonical path, owner process incarnation, policy digest,
policy/ownership epoch, expiry, revocation state and independently retained journal
sequence/digest watermark. Epochs must be checked at
preparation and last-chance handoff. Restart is a new incarnation: never reuse an
in-memory lease or consent. Validate journal/recovery, obtain a new registration,
refresh evidence and deliberately rearm; mismatch, stale epoch, expired authority
or missing authority leaves the owner fenced with reservations preserved.

The existing database-adjacent `flock` coordinates cooperating processes at that
one path. It does not lock an Alpaca account, detect a copied database elsewhere,
or distinguish a valid old backup from the latest state. SQLite uniqueness and
hash chains cannot detect rollback of the entire valid database. A copied epoch
is not an ownership credential, and a newly generated database UUID cannot create
fresh risk capacity for the same account.

Until a credible account-wide mechanism is implemented and validated, the only
permitted future operational mode is **manual single-instance operation**, subject
to separate review and authorization. Require one operator-designated host and
canonical database, an account-scoped stable local registration/lock outside the
session backup set, and an explicit session attestation that all other writers
are stopped. Serialize cooperating same-host registrations using that account
lock, not separate database locks. Disallow writes from copied databases, altered
paths, restored backups, mismatched registrations and ambiguous ownership. Do not
silently register a new database or reset an epoch as a recovery shortcut.

Detecting rollback within the same epoch also requires comparing the independently
retained journal watermark, not merely UUID/epoch equality. Updating the session
and independent registration is not one SQLite transaction: a missing, ahead,
behind or conflicting watermark is an unresolved synchronization gap that fences
dispatch until reviewed recovery. Do not pretend the second record was committed
if it was not. The independent registration can detect a restored session only if
the registration itself is current and has not been rolled back. If it is missing,
restored with the database, inaccessible or inconsistent, fail closed and require a reviewed
manual recovery/re-registration procedure. Ownership ambiguity does not release
reservations or erase unresolved broker attempts. Preserve old evidence; reconcile
account activity before any re-registration. Operator consent cannot override an
unknown old writer. No automatic takeover on lease expiry or inability to contact
an owner: a paused old owner may still hold working broker credentials.

Manual attestation and a local account lock do **not** prove that an unknown copy
on another host cannot run. This residual assumption must be stated at B3-D/E;
it is not reliable account-wide fencing. To claim that stronger guarantee requires
an independent, non-rollback authority with durable monotone epochs and serialized
account ownership plus an enforcement point that stale owners cannot bypass.
For example, a sole credential-holding egress coordinator could validate epochs
and serialize actual handoffs; workers must have no direct credential/egress path.
A distributed lease or shared registry alone cannot fence an old worker that
retains credentials, because this design has no broker-enforced epoch token.
In-flight requests remain uncertain even after authority revocation. Such external
coordination is a future prerequisite to stronger multi-host/takeover guarantees,
not infrastructure implemented or purchased here. If the required single-instance
assumptions cannot be established, no dispatch is permitted.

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
records the claimed attempt, not proof of transport. The last-chance handoff gate
is still mandatory after that transaction. A separate result transaction records
validated acknowledgment/events and any justified reservation change. Use an
exclusive cooperating owner, serialized risk/dispatch/switch operations and bounded
storage failure handling.
There is **no atomic transaction across SQLite and Alpaca**, and no claim of
exactly-once network delivery or broker-side idempotency from client ID alone.

| Crash window | Required restart outcome |
| --- | --- |
| Before PREPARED commits | No accepted durable intent or transport; rollback local preparation |
| PREPARED committed, before dispatch transaction | Recover reservation/key; stay killed; explicit withdrawal or new reviewed consent is required, never automatic dispatch |
| DISPATCH_COMMITTED committed, before request or during send | Without a committed trusted NOT_SENT result, recovery cannot distinguish nontransmission from broker receipt; mark unresolved, keep reservation and block new submissions |
| ABORTED_NOT_SENT committed after a failed last-chance check | Validate the no-handoff evidence; retain consumed key/consent and audit, release only unused preparation transactionally; never automatically retry |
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
unused or claimed-but-not-handed-off permissions and blocks later handoffs, using
the last-chance serialization gate above. DISPATCH_COMMITTED is not an exemption
from this check. Only an already admitted transport attempt is in flight and may
still reach/fill at the broker. Before handoff, an active stop prevents the request;
after handoff, the switch cannot recall network bytes or prove remote cancellation.
Show pending stop separately from completed activation. Do not promise immediate
remote inactivity or instantaneous activation during a bounded serialized emission.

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

## Design-level failure and acceptance matrix

These are required future deterministic test scenarios, **not tests run or behavior
implemented in B3-A**. Use injected clocks, pause barriers and controlled fake
responses; never sleep until a market event or call a broker. Assertions must
inspect the fake transport's actual send count and durable evidence where B3-C
adds persistence. All ERROR/unknown cases remain incapable of authorizing execution.

| Scenario / controlled interleaving | Expected state and submission blocking | Reservation treatment | Required recovery / evidence |
| --- | --- | --- | --- |
| Consent expires while paused after preparation or DISPATCH_COMMITTED, before last-chance handoff | NOT_SENT; ABORTED_NOT_SENT only after trusted no-handoff evidence commits; fake sends = 0, consumed consent cannot retry | Keep preparation until abort commits, then release only unused amounts | Fresh evaluation and new explicit consent for any later intent; restart before abort commit instead remains UNRESOLVED |
| Kill Switch activates after preparation, before handoff; reverse the gate acquisition order as a second case | Stop first: no handoff, sends = 0. Handoff first: POTENTIALLY_SENT, at most one send; later stop blocks all subsequent handoffs without claiming rollback | Unused preparation releasable only with proof; potentially sent reservations retained | Observe/query admitted attempt; verify no submit replay and distinguish stop pending from active |
| Known pause after final admission or during request emission crosses expiry/close | POTENTIALLY_SENT; block further requests, do not claim receipt before cutoff or successful revocation | Retain until broker outcome and supported reconciliation | Bound operation, preserve timing evidence, query by stable ID; explicit residual OS/network delay limitation |
| Two database clones attempt dispatch with known copy/registration ambiguity for the same account | Both blocked, sends = 0; no registration/epoch auto-reset | Preserve every known or uncertain reservation; no new risk capacity from cloning | Stop old writers, investigate independent registration and broker activity; approved re-registration only after ambiguity resolves; undetected cross-host copies remain an explicit unproved threat |
| Two cooperating processes open the same account/database | Exactly one registered owner; losing process cannot obtain dispatch capability | One authoritative reservation set | Test account registration lock as well as DB lease; losing owner remains read-only/fenced |
| Owner restarts with a stale policy/ownership epoch or restored backup | FENCED, switch ON, no permit/automatic takeover or replayed send | Rebuild valid reservations once; corrupt/ambiguous state cannot be released | Current independent registration and supported broker queries; stale/restored registration also blocks, never trust local epoch alone |
| Broker accepts request, response is lost or result transaction fails | UNRESOLVED / POTENTIALLY_SENT; no second send, even on 404 | Keep remaining cash/share/fee bounds | Bounded query by the same client ID, bind all supported terms; no match/missing result leaves fence intact |
| Partial fill followed by pending cancellation, including another fill during cancel | CANCEL_PENDING, nonterminal; block new submissions while unresolved | Apply distinct proved fills once against a compatible baseline; retain remaining quantity and fee bound | Fresh terminal observation plus cumulative fill/balance evidence; cancel error/timeout never releases remainder |
| DAY expiry is reported only in an old snapshot | Stale EXPIRED claim is insufficient; block until fresh evidence, not calendar-inferred terminality | Retain remaining reservation and unknown fees | Fresh bound expired/cumulative-fill observation and compatible balance reconciliation before release |
| Unknown broker lifecycle state or unexpected replacement | UNKNOWN / UNSUPPORTED_REPLACEMENT; blocked | Preserve conservative exposure and unresolved lineage | Safe diagnostic, targeted observation and reviewed semantics; never guess CANCELED, zero fills or zero fees |

Also test explicit consent revocation and owner/policy epoch change before handoff,
duplicate same-key calls, different concurrent intents competing for one budget,
partial/terminal replay, late conflicting events, cancellation rejection and storage
failure before/after the abort record. Revocation-first yields zero sends;
handoff-first allows only that already admitted attempt. Deterministic pause tests
must identify whether they pause before or after the defined linearization point.
They cannot establish zero-width real-world clock/network behavior.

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
| B3-B: offline adapter/fake transport | Typed attempt/transmission/lifecycle mapping; last-chance handoff and expiry/stop-order tests with fake authority; exact payload validation; fake-only endpoint/method allowlists; synthetic accepted/rejected/uncertain cases; secret/Unicode/duplicate-key adversaries; socket and credential traps; existing regressions/Ruff green | Any real transport/credential load, automatic retry, false acceptance or leak blocks review. No SQLite integration, real authentication, durable ownership guarantee or order permission |
| B3-C: durable integration | Reviewed external-backend schema/migration; account registration and stale/clone fences under explicit single-instance assumptions; permit/consent claiming; atomic preparation/reservations/audit; last-chance gate; abort/uncertain crash matrix; query-by-ID fake recovery; lifecycle projection and cancel/fill races; all original tests retained | Unresolved outcomes must stay fenced; any duplicate attempt, premature release, forged permit, stale input or unsupported takeover blocks. Still fake-only; no claim of account-wide fencing from local files, exactly-once remote delivery or power-loss/NFS durability |
| B3-D: independent adversarial audit | Astra review of exact B/C commits and schema; independently reproduced numeric reservations and all crash windows; hostile transport, legacy state, unknown activity, copied DB, time/kill races and publication tests; explicit PASS within supported scope | Material unresolved findings block E. Source review/test success cannot prove runtime identity, broker behavior or quotes; no real order authorized |
| B3-E: separately authorized first Paper order | Explicit user permission for exact account/intent/caps/session; independent review of the actual fixed Paper runtime transport and its handoff bounds (fake-only audit is insufficient); validated ownership mode/registration; independently matched identity; fresh restriction/asset/quote/balance/open-order evidence; successful recovery; reviewed non-atomic-read readiness policy; durable dry-run and audited cancellation/observation procedure | Missing limits/fees/prices/coherence, copied/ambiguous ownership, unexpected activity, stale data, kill ON, recovery gap, any environment mismatch or unresolved attempt means stop. Separate real-request consent is mandatory; this document grants none |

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
