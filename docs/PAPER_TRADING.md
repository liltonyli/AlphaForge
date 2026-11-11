# Paper observation and offline order core

## U6 owned Clock receipt-time observation

The combined `SingleMacPaperGETSession` keeps the standalone
`MarketEvidenceClient` default at `UNVERIFIED`. For its own Paper `/v2/clock`
response only, the owned session now derives a scoped `ACQUISITION_UTC` Session
observation at the retained local wire-completion instant. It first requires the
exact original request, status, response bytes and hash to survive replay; the
original Broker timestamp, `next_open` and `next_close` must be present. The raw
Broker timestamp is compared at nanosecond precision with the independently
retained local wire-start and wire-end UTC samples. The surrounding UTC and
monotonic samples must be ordered, within the existing collection span, on one
New York date and wholly inside the same XNYS open session. The original Broker
timestamp string and acquisition interval remain unchanged. A missing,
contradictory, out-of-window or boundary-crossing Clock response stays
`UNVERIFIED` or fails closed; replay independently recomputes the projection
before Bridge consumption.

This is a bounded numerical consistency check under the documented Paper Clock
response semantics. It does not prove absolute local UTC accuracy, Broker clock
synchronization, server sampling age or authenticated provenance. Quotation time
remains independently unverified; IEX does not satisfy SIP. Fee, funds, local
inventory, authorization, Kill Switch and execution gates remain unchanged.
No GET or POST is activated by this change. Paper Execution remains NO-GO.

## U6 scoped Paper order-terms compatibility

The optional `OrderTermsEvidence` is a version-1, strictly typed, short-lived
diagnostic for one expected Paper account, Asset ID, symbol, client order ID,
exact `ReadinessRequest` and `ReadinessPolicy`. It binds to the fixed
`https://paper-api.alpaca.markets` origin and USD `us_equity` BUY, whole-share,
simple Limit/DAY scope without extended hours, LCT or FX conversion. Readiness
reuses `PaperOrder.__post_init__()` to reject, rather than round, prices off the
[documented Alpaca limit-price grid](https://docs.alpaca.markets/us/v1.4.2/docs/orders-at-alpaca):
cent increments at or above $1 and 0.0001 increments below $1. The U6 diagnostic
also checks the Decimal representation's 2/4-place maximum, so extra trailing
zero digits are not silently accepted as compliant request text.

The local rule identifier and source-fact digest are pinned in code and checked
against the supplied claim. `applicable_from` is the claim's local review-complete
time, and expiry is bounded by the existing state-age policy. Alpaca's public
documentation does not provide an independently verifiable effective-date token
or attest the current account configuration. The source label, digest, client
order ID and timestamps are consistency claims, not Broker authentication.
Changed requests, policies, scope, dates, raw Asset conflicts and expired claims
fail closed. A positive `order_terms` finding is issued only after the existing
risk checks, and remains informational.

Raw `AssetEvidence.currency` and `price_increment` are never filled from order
terms. Without applicable scoped evidence, either missing attribute retains an
`asset` missing finding and makes Readiness INDETERMINATE. For the exact supported
USD Paper order, applicable evidence can instead satisfy the order denomination
and price-grid checks; the report explicitly records that the Asset attributes
remain unobserved. It does not certify those Asset properties. Known conflicting
Asset values, missing Asset identity/eligibility, unsupported order types and
unrelated missing evidence still fail closed. The ordinary Bridge accepts the
optional claim; the owned GET session does not acquire or issue one. Legacy
reports and codec records retain their old shape. This addition does not relax
SIP, Clock, U1/U4, financial, Kill Switch, permit or execution gates. No real GET
or POST is activated; Paper Execution is NO-GO.

## Single-Mac owned GET session

V1.0 supports **Tony alone, one trusted Mac, one Alpaca Paper account and one active
execution process**. Application Python, the runtime and OS TLS trust store are
trusted; malicious same-process code and a compromised OS are outside this scope.
No multi-user service, signing/IPC system or distributed ownership is introduced.

`SingleMacPaperGETSession` connects actual existing GET acquisition to its own
direct Evidence Bridge consumer. A session internally constructs PaperHTTPTransport
and AlpacaPaperReadOnly, retains bounded original successful response bytes and
request/status/UTC/monotonic association, and issues an opaque identity-only handle.
Only that session can consume its handle once. It replays the private records
through the existing parsers and invokes the Bridge directly; imported reports,
source labels, hashes, copies and reconstructed handles cannot supply the source.
There is no public client/transport/response injection parameter.

The existing compatibility CLI has an explicit `--owned-session` selection, in
addition to the existing mandatory `--allow-paper-get`, exact `--paper-host` and
assessment-file validation. Without GET opt-in it remains OFFLINE and loads no
identity, credentials or client. The opt-in branch alone uses the existing local
identity pin and credential loader. Do not run it without separate Tony consent.
Development and automated tests use synthetic responses only. The original
selection collects account, **unfiltered OPEN orders** and positions. The optional
`--owned-session --include-market-evidence --quote-feed iex|sip|delayed_sip`
selection also collects the assessment symbol's Paper Asset, latest quotation and
Paper Clock within that same one-use session. It reuses MarketEvidenceClient,
PaperEvidenceHTTP, MarketDataHTTP and the existing bounded HTTPS GET primitive;
there is no new wire transport. The feed is explicit and never substituted.

An optional in-process `activity_after` scope (strictly earlier than acquisition,
at most 24 hours old) adds bounded, unfiltered Paper Account Activities GET to the
same owned session. `consume_financial(handle, spending_policy, ...)` consumes its
single-use handle through the existing Evidence Bridge and Contract B assessor.
It returns the Bridge report, Contract B report and scoped activity observation;
there is no financial CLI mode or automatic activity collection. The read-only
Account parser now retains separately observed pending transfers, accrued and
pending regulatory fees, intraday adjustments, non-marginable buying power and
margin multiplier as optional exact Decimals. Missing fields remain `None`.
Activity pages retain their original bytes, request, status and acquisition
interval in the session, and replay uses the existing parser. The GET uses the
fixed Paper origin, explicit `after`/`until` creation-time bounds, descending
order, at most 100 records per page and configured page bounds; failure or
incomplete traversal publishes no handle. Created-at values, when present, must
fall inside the requested window and descend across pages. Some supported
activity records lack created_at; their event/settlement dates cannot establish
creation-time scope or Broker ordering, so coverage remains unverified. Creation-time
comparisons use the original validated nanosecond timestamps at exclusive
`after`/`until` boundaries; a missing timestamp does not erase a previous known
ordering constraint. Signed activity amounts retain Decimal precision and sign,
including negative zero. Cursor progression and short-page termination still
need real Paper API compatibility
evidence before anyone relies on the bounded history as complete.

Account Activities is a historical transaction view, not a pending-liability or
settlement oracle. The session projects observed nonzero pending transfers or
charges as conservative Contract B blockers. It leaves activity coverage,
unresolved activity, order obligations and other liabilities unknown; empty
activity pages cannot fill them with zero. Without separately valid fee policy,
local inventory and full activity/liability coverage, Contract B remains
INDETERMINATE or BLOCKED and has no simulated headroom. It never creates
FundsEvidence or validates settled cash, and all reports remain unauthenticated
and non-authorizing. This programmatic path requires separate Tony consent before
any real authenticated GET; this PR's tests use synthetic responses only.
Original request method, fixed origin, path, canonical query, activity window and
cursor are retained as detached immutable values. Independent parser-clock samples
are checked against replay timestamps and the original HTTP receipt intervals;
Broker activity times are kept separate and never assumed synchronized with the
local clock. Signed amounts are parsed directly from their decimal strings under
the bounded numeric contract, without context-dependent unary arithmetic.

Call graph: compatibility CLI -> owned session -> existing real GET transport/client
-> private acquisition records -> pure parser replay -> existing Evidence Bridge
-> existing sanitized compatibility JSON. Previously, the CLI passed externally
held client observations directly to the Bridge. That helper remains informational
and cannot mint an owned-session handle. Only a full validated bundle gets PASS;
failed owned collection/consumption exports no usable partial bundle.

Source/account validation and session-local acquisition consistency are distinct
from financial completeness, Readiness and trading permission. Public schemas are
unchanged. The Bridge still receives IMPORTED_UNVERIFIED. The original owned mode
leaves asset, quotation, session, fees, funds and local evidence missing. Combined
mode supplies the three privately acquired market observations; fees, funds and
local evidence remain missing. Missing fields within market observations remain
missing. IEX and delayed SIP do not meet the existing SIP readiness requirement.
Broker clock basis stays UNVERIFIED. No authenticated=True or new EvidenceKind is
added. A valid scoped acquisition can still be BLOCKED or
INDETERMINATE. It cannot import balances, complete reconciliation/recovery, release
reservations, disable Kill Switch, issue a permit or authorize POST. Contract A/B,
SIP, SYNTHETIC and historical execution gates remain intact.

The session binds the actual PID and supported live Thread instance using the
PR #33 ownership rules. One collection and one consumption are irreversible.
Revocation/close, expiry, rollback, interruption or private context contradiction
invalidates its handle. New sessions, changed credentials or restarts cannot adopt
old handles. Context changes require closing the old session and explicitly opening
a new one; credential files are not monitored or silently reloaded. Revocation and
close are owner-thread operations, not an asynchronous network-cancellation API.
One-active-process deployment is an operator assumption, not cross-host fencing.

Supported resource bounds: existing 2 MiB per response and connect/read timeouts,
at most 10 order pages, at most max_pages+6 retained account/order/position requests
and three additional market requests, 8 MiB total raw bytes across both,
and the supplied policy's collection span. Lifetime ends exclusively at the earlier
of request deadline and opening time plus policy readiness_ttl, with max_state_age
capped at five minutes. UTC and integer monotonic time both constrain validity.
Socket timeouts are not a hard total wall-clock cancellation deadline; late data is
discarded rather than published. Account raw hashes must agree across all existing
brackets; this conservative quiescence check is not an atomic snapshot guarantee.
OPEN pagination exhaustion is a bounded traversal, not all-time account completeness.
Combined mode replays the three market receipts through MarketEvidenceClient and
checks request, feed, symbol, original bytes and UTC/monotonic receipt intervals
against independent acquisition facts before direct Bridge consumption.

All parsing, replay, Bridge work and final context validation precede the terminal
clock/lifecycle check for publication or consumption. No injected clock, parser,
hashing or report transformation follows that gate. Diagnostics are not a continuing
validity lease after return. Error response bodies remain discarded. Raw bytes and
credentials stay private and transient; no capture or database write is added.
Close drops references but does not promise secure Python-memory erasure.

Tests may monkeypatch trusted transport methods/clocks under socket, credential,
storage and execution traps. Passing those tests verifies association/lifecycle and
consumer behavior, not real TLS/Broker authenticity. Real GET still needs separate
Tony authorization and actual compatibility evidence; a completed GET cannot
establish instant knowledge of subsequent remote credential revocation or account
changes. Real order transport remains disabled and is not wired into this session.

## PR #29: offline Owner Session and one-time permit

`OfflineOwnerSession` exclusively opens one pinned HTTP-v2 coordinator and retains
its writer lease. Current empty canonical state and explicitly synthetic Readiness
evidence precede deliberate rearm, a detached full-scope challenge and identity-only
single-use permit. A private continuation validates each known prepare/authorize/
dispatch journal transition. It adds no schema, journal grammar, financial ledger
or real transport admission. Stop still linearizes under the original G control.
See [offline Owner Session](OFFLINE_OWNER_SESSION.md) for exact scope, 15-second
UTC/monotonic expiry, fault cleanup, restart semantics and trust limitations.

All authority here is synthetic fake execution only. Imported reports, READY,
MATCHED and Contract B remain non-authorizing; no real GET/POST or CLI is enabled.

## PR #28: pinned writer and shared fake handoff infrastructure

`ExecutionOpenAnchor` and staged writer acquisition validate independent pins and
full canonical replay before baseline promotion/recovery writes. The observer
releases its own lease; the writer independently retains one exclusive lease.
`GuardedHTTPPaperCoordinator` opts into fake-only HTTP-v2 Stop/admission arbitration,
versioned replay decisions and durable-stop checks. Restart stays killed with old
permits invalid. Schema v2, legacy profiles and canonical risk accounting remain.
See [pinned execution infrastructure](PINNED_EXECUTION_INFRASTRUCTURE.md) for lock
order, admission versus emission, crash semantics and trusted-filesystem limits.

No full Owner Session, new outer permit, real evidence admission, GET/POST
activation, retry or cross-host fencing is added. IMPORTED_UNVERIFIED remains
unverified; READY/MATCHED and an anchor are not dispatch permission.

## PR #27: controlled offline GET evidence binding

`ControlledPaperGET` owns the existing read-only and market clients with an exact
synthetic script transport. It binds versioned account/session/credential-context
claims to actual fixed GET requests, page/response hashes and original timestamps.
Default construction is offline. It accepts no credentials, runtime transport or
network activation. Partial/context-conflicting collections export no usable
Bridge bundle. Successful collections remain COLLECTED_UNVERIFIED; fees, funds,
local inventory and activity/liability coverage stay missing. Same-instance
currentness/revocation cannot authenticate sources or grant execution authority.
See [controlled GET evidence](CONTROLLED_GET_EVIDENCE.md) for exact request,
pagination, clock, lifecycle, privacy and future authority requirements.

## B3-E5: separate Paper simulated spending-cap contract

`paper_spending_cap` assesses `paper_simulated_spending_cap_v1` as offline,
non-authorizing Contract B. It reuses existing typed captures, inventory pins,
six-category fee validation and risk arithmetic, requires zero remote/local
exposure, and computes a downward-rounded simulated cap against an upward-rounded
candidate using the full fee budget. Outcomes never authenticate sources/reviewers
or issue permits. The strict settled-funds Contract A, ordinary Readiness,
SYNTHETIC gate, SIP rule, SQLite and disabled broker transport are unchanged.
See [Financial trust contracts](FINANCIAL_TRUST_CONTRACT.md) for exact inputs,
currentness, arithmetic, trust assumptions and remaining admission requirements.

## B3-E4B: Pinned read-only local inventory

`paper.local_inventory.inspect_local_inventory(expected, clock=...)` inspects one
quiescent, independently registered local SQLite file. There is no CLI, automatic
database discovery, registration bootstrap or connection to the GET checker.
It returns an immutable `InventoryReport` with optional existing
`LocalReadinessEvidence`; public JSON contains only fixed diagnostics. Account,
client/order identities, paths, balances and raw journal data are not logged.
All projections remain `IMPORTED_UNVERIFIED` and `trading_authorized=False`.

### Independent pins and supported environment

`InventoryExpectation` requires the existing ExecutionBinding (account UUID,
database ID, canonical absolute path), profile, filesystem device and database
and lease inodes, owner ID/epoch, applicable operator ID, exact journal sequence
and digest, exact checkpoint digest, registration verification/expiry timestamps,
an explicit collection-span bound (at most five seconds), and the explicit
`trusted_local_single_database` deployment assertion. There are no permissive
ownership defaults. These pins must be retained separately from the file being
inspected; deriving them from that same file cannot prove freshness or ownership.
The tests obtain pins from their synthetic writer, not a production reader API.

The supported environment is a trusted local POSIX filesystem, an owned mode-0700
parent directory, owned mode-0600 single-link regular database/lease files, and
cooperating owners using the stable StateStore lease. The reader does not change
permissions. Canonical paths exclude symlink components; final opens also use
O_NOFOLLOW. It rejects replacement inodes, hardlinks, missing leases and observed
path changes. The separately pinned lease inode detects replacement before
inspection while an old owner still holds the original lease.

This is not account-wide fencing or an authenticated registration authority.
Copied/restored databases fail relative to a current independent anchor; a
jointly rolled-back registration and database, forged pins, unknown copies on
other hosts, or a malicious same-user filesystem cannot be excluded. NFS, other
network filesystems, hostile path races, noncooperating SQLite connections
(including in the same process), and owners bypassing the lease are unsupported.
The deployment assertion is an operator prerequisite, not automatic filesystem
or ownership authentication. Stores larger than 64 MiB are explicitly unsupported.

### Descriptor snapshot and consistency boundary

The reader opens **existing** database/lease descriptors read-only, without
O_CREAT, and takes a nonblocking exclusive flock on the existing lease. A running
cooperating execution owner, including in the same process, blocks inspection.
The lease is held through validation and output construction and is never deleted.

The source is **never opened by SQLite**, including read-only URI opens and
`/dev/fd` aliases. The validated O_RDONLY descriptor supplies a bounded byte image
(at most 64 MiB). Its digest must agree with a separate descriptor read, its header
must be rollback format, and all `-journal`, `-wal` and `-shm` paths must be absent.
No WAL header rewriting, recovery or inclusion of sidecar bytes is attempted.

SQLite connects only to the literal `:memory:` and uses Python 3.12's
[`Connection.deserialize`](https://docs.python.org/3.12/library/sqlite3.html#sqlite3.Connection.deserialize)
to parse that image. This is a private memory database, not a writable connection
to a filesystem database. There is no temporary database file and no pathname
reopen of the source. A substituted WAL file therefore cannot make SQLite create
source-side WAL/SHM files. Missing deserialize support fails closed; there is no
filesystem fallback. The 64 MiB limit bounds the source image, not total process
memory (Python/SQLite copies, decoded records and replay also consume memory).

The parser uses `query_only=ON`, `trusted_schema=OFF`, memory-only temporary
storage, and a closed authorizer allowing only required SELECT/READ, introspection
PRAGMAs, BEGIN and ROLLBACK. Writes, ATTACH, schema changes, extension/function
invocation and disabling query_only are denied. It never uses `immutable=1` or
`nolock`. SQL capture/quick_check/schema validation occur in the private memory
transaction; SQLite is closed before replay/mapping finishes. Source consistency
comes from the cooperating-owner lease, independent pins, full-image comparison,
replay/checkpoint/order-row agreement and final descriptor/path verification,
**not** a SQLite read transaction on the source.

### Evidence publication and expiry

Acquisition/replay/mapping first produces a private candidate LocalReadinessEvidence
and InventoryReport. Candidate construction and all typed validation finish before
a final source digest, sidecar, parent identity, database/lease identity,
permissions, size and mtime/ctime verification under the existing lease. The
replayed owner object, identity, epoch, account/database binding, fencing and
expiry binding are rechecked. The candidate remains private to the publication gate.
Descriptor/lease cleanup and Decimal-context exit then complete.

The public function next samples UTC and a final monotonic clock value and applies
the **terminal publication gate**. Registration and owner expiry are exclusive;
maximum collection duration is inclusive and includes construction, final source
verification and cleanup. UTC must not precede the completed capture. Monotonic
elapsed time independently constrains duration and remaining registration/owner
budgets, so a stalled UTC clock cannot hide a constructor delay. The final UTC
callback's entire measured latency is conservatively charged against its reported
remaining validity and duration budget: an early sample returned by a slow clock
is not assumed current. Near a deadline this can reject an otherwise valid
snapshot when the available timing evidence is insufficient. No timeout is extended.

**Publication is the direct successful return of the preconstructed report after
this terminal gate.** Between the last clock sample and that return, the success
path performs only built-in scalar arithmetic/comparisons; it performs no I/O,
constructor, transformation, serialization, user callback, context exit or resource
cleanup. Failure returns a preconstructed INVALID report with no evidence. This
also discards expired-owner candidates that previously retained BLOCKED evidence.
Registration/owner expiry, excessive duration and backward or invalid clock values
never release an evidence-bearing candidate through this gate.

The stamp's completed_at remains the earlier capture timestamp, not a promise of
publication-time freshness; it is never moved forward to make old data look fresh.
The terminal publication check uses a separate, later UTC sample. The clock is
trusted local acquisition infrastructure; it may not modify files or replay objects.
There is no hard real-time scheduling guarantee: Python/OS suspension can occur
between instructions, and a caller may consume the report much later. After the
lease is released another owner may legitimately change the source and invalidate
its pins. Final source/owner consistency therefore attests to the leased snapshot,
not continued ownership or file immutability at return. Consumers must recheck
registration, revision/epoch and freshness at their own use boundary. This API
provides no execution authorization or self-refreshing currentness guarantee.

Ordinary atime is not a database-content change. No initialization, migration,
append, checkpoint write, lock creation or repair path is used. The memory parser
does not acquire the source's native SQLite byte-range locks. A bare BEGIN
EXCLUSIVE on a separate SQLite connection, without a lease or byte changes, is
not detected as an execution owner. Such connections are unsupported; all supported
writers must hold the stable StateStore lease. A cooperative owner and concurrent
inspection remain excluded throughout final verification and report construction.
Hostile replacements are checked for rejection, but detection cannot authenticate
arbitrary same-user activity or make the filesystem immutable after return.

The shared StateStore SQL/schema, codec, sequence/digest-chain and materialized
order-row checks are reused. A private storeless DurableExecutionCore replica
then reuses the existing deterministic replay for the exact allowlisted profile:

| Schema/profile | Inspection behavior |
| --- | --- |
| v2 `offline-fake-execution-v1` | Existing fake lifecycle/risk replay |
| v2 `offline-single-order-coordination-v1` | Existing coordination replay and operator binding |
| v2 `offline-single-order-http-v1` | Existing recorded fake-HTTP evidence replay; no external transport |
| v1 DurablePaperCore, unknown schema/profile | Reject; lacks the required execution binding or is unsupported; no migration |

The private replica has no StateStore and is never ready for public operations.
Historical fake permits, owner incarnations and Kill Switch transitions may be
reconstructed solely to verify already committed records; no handle escapes the
mapper. Already committed INTERRUPTED records use the existing replay rules.
An **unfinished** START/PREPARED/BROKER tail returns INCOMPLETE with no local
evidence: it never invokes open/restart/_recover_interrupted, applies a new
recovery transition, queries a broker, appends records or invents zero reservations.
Complete replay must equal the checkpoint, including every profile-specific field.
Checksums establish consistency with supplied pins, not external truth.

### Local evidence meaning

| Field | Source/meaning |
| --- | --- |
| account_id | Exact independent binding, verified against header and replayed owner |
| revision | Journal sequence + 1 (initial sequence 0 maps to positive revision 1) |
| inventory_complete | Complete supported local journal replay and order-row/checkpoint agreement only |
| recovery_complete | False for fresh-state requirements, existing recovery/protocol/baseline faults, unresolved/quarantined activity, fenced/expired owners or unsupported non-flat local holdings |
| kill_switch_enabled | Persisted adapter stop/kill state; not a command or a claim about a future owner |
| outstanding_order_ids | Prepared entries with open risk state or any retained reservation, including broker-terminal orders still awaiting accounting evidence |
| unresolved_order_ids | Claimed-but-unconfirmed, uncertain, malformed, quarantined or pending-cancellation entries |
| reserved_cash / reserved_fees / reserved_shares | Exact sums of the existing adapter reservation records, using the shared Decimal context; no fees, proceeds, balances or holds recomputed |
| pending_adjustments | Unknown (`None`) when a new balance baseline is required; empty only within the supported profile with no such requirement; no real-account adjustment proof |
| stamp | Actual collection interval, local-inventory source, imported-unverified provenance, fingerprint of the validated identity/journal/file snapshot |

Every materialized risk order is checked against its execution entry. Only a
zero-reservation REJECTED precheck record can exist without an entry. No known
obligation is omitted and no terminal reservation is automatically released.

OBSERVED means this pinned local snapshot satisfies the narrow inventory checks;
BLOCKED can still carry verified local facts for diagnosis. UNAVAILABLE, INVALID
and INCOMPLETE carry no fabricated partial inventory. Empty local orders do not
prove absence of remote broker orders. A snapshot may become stale immediately
after releasing the lease: a future owner open changes epoch and recovery state,
invalidating the old pins. This phase cannot collect an execution-owner-attached
fresh snapshot; such integration and authentic registration remain future work.
Fee/Funds validation, SIP, SYNTHETIC admission, disabled real HTTP, accounting and
historical execution gates are unchanged.

## B3-E4A: Offline fee policy and funds-claim validation

`paper.financial_evidence` validates separately supplied, reviewed supporting
claims and projects them to the existing FeeEvidence/FundsEvidence models. It
performs no acquisition, filesystem access, SQLite operation, settlement import
or execution. No approved policy, account-specific funds record, authentic review
registry or permissive monetary default is shipped. The GET checker still leaves
fees/funds/local inventory missing; this phase adds no CLI or automatic wiring.

### Sources, review and scope

ReviewedSource retains the material's author, reference, claimed SHA-256 and actual
collection interval. The module does not read that material or authenticate its
hash. FeePolicy/FundsClaim carry explicit versions and bind an exact Readiness
request and policy through `context_fingerprint()`. This includes account, symbol,
side, whole quantity, exact limit/fee budget, deadline, order contract and risk
policy. Changing any bound input invalidates the previous review.

IndependentReview is a legacy-named **reviewer claim**, supplied separately from
policy payloads. Separate arguments do not make the caller or registry trusted.
Each entry pins the complete subject hash,
reviewer, review record, approval decision and review/expiry times. Missing,
rejected, expired, self-authored, duplicate or nonmatching review entries cannot
produce structurally supported evidence. There is no signature verification or
authority registry loader. Independently establishing reviewer authority and
source truth/completeness is future external work, not a property of this result.
Different reviewer and author strings alone do not prove that two independent
people reviewed it. The legacy class name IndependentReview and provider label
`approved-fee-policy` remain for compatibility; neither is an authentication claim.
An attacker controlling the supplied registry can fabricate approval claims. Public
hashes, source names and records are not unforgeable capabilities or broker truth.
All projections remain IMPORTED_UNVERIFIED, including synthetic fixtures used to
exercise this future-import path. No actual independent approval is claimed here.

### Prospective fees

The supported profile is one Alpaca Paper, direct-retail, standard-route US
equity/ETF whole-share BUY, simple Limit/DAY order without extended hours. The
reviewed scope must establish applicability to that account and route; the
validator cannot discover them from an API response. Unsupported programs, routes,
currencies and contingent/per-fill fee semantics are rejected or left incomplete.

Every policy must explicitly cover commission, SEC, TAF, CAT, routing and OTHER,
with no duplicate categories. Every category requires nonnegative Decimal
per-share, per-dollar and fixed-order coefficients and a documented rationale.
Zero coefficients also require explicit reviewed applicability evidence. OTHER
asserts coverage of otherwise unmodeled charges; it is not a guessed buffer.
Missing coefficients, rationale or completeness never become zero. The supported
upper-bound calculation is, separately for each category:

`ceil_to_cent(per_share * quantity + per_dollar * quantity * limit_price + fixed)`

The sum must exactly equal the policy's declared total and fit the intent fee
budget. Arithmetic reuses the project's isolated 80-digit Decimal context and
bounded financial validators. Meaningful discrepancies are never rounded away;
no rebates, negative coefficients, tier transitions, per-execution minima or
unknown contingent charges are modeled. The policy must be independently reviewed
as a valid bound under its claimed daily-account/category rounding semantics and
the otherwise quiescent first-order scope. Multiple fills do not multiply a
fixed-order fee in this model. Policies requiring different semantics stay
unsupported, rather than being coerced into this formula.

Official sources consulted for this phase:

- [Alpaca Brokerage Fee Schedule](https://files.alpaca.markets/disclosures/library/BrokFeeSched.pdf),
  revision October 12, 2026: commission exceptions, BUY/SELL CAT applicability,
  daily per-account/category aggregation and upward cent rounding. No current
  rate table or zero-fee inference is installed by this implementation.
- [Paper Trading](https://docs.alpaca.markets/us/v1.4.2/docs/paper-trading): the
  simulator omits regulatory fees; this is distinct from a justified prospective
  conservative budget and does not prove all possible charges are zero.
- [Account reference](https://docs.alpaca.markets/us/reference/getaccount-1) and
  [Activities reference](https://docs.alpaca.markets/us/reference/getaccountactivities-2):
  accrued/pending account charges and historical activities do not quote a future
  order's total fees. They are not inputs to the prospective fee calculator.

### Funds and obligations

FundsClaim requires a separately reviewed `independent_settlement_record` with
explicit `settled_unlevered_available_cash` semantics. Cash, buying_power,
non_marginable_buying_power, an initial Paper balance, empty positions/orders or
operator assertion alone are unsupported substitutes. No existing Trading API
response was shown to establish this contract. Without independently defensible
source material, the expected result is unavailable evidence, not a synthetic
spendable amount or a reinterpretation of Paper credit as actual settled funds.

The claim binds the exact existing Bridge-projected account capture, an as-of
instant, covered-through instant, collection interval, complete-coverage claim,
currency, explicit expiry and the same request/policy context. Coverage must span
the account observation, finish by source receipt and remain fresh. Account
identity, restrictions, capture provenance/completeness and acquisition timestamps
are revalidated; a claim above observed cash is contradictory. UTC comparisons
presuppose the independently reviewed record's compatible timestamp semantics;
the module provides no broker-clock synchronization measurement.

Pending inbound/outbound transfers, adjustments, order obligations, fee/other
liabilities and local cash/fee reservations must each be explicitly known zero.
Unknown values remain missing; nonzero values block this narrow scope. Negative
adjustments, rebates and corrections are unsupported. These are scope checks,
never amounts subtracted from broker cash or buying power. The supplied net claim
is not recomputed by a settlement ledger. Existing Readiness separately requires
flat positions, complete unfiltered OPEN inventory, zero local work/reservations,
and fresh non-atomic captures. The existing minimum-headroom and risk algorithms
remain authoritative; no broker/local hold is deducted twice.

### Integration, validity and remaining gates

Use `bridge_with_financial_evidence(request, inputs, policy, fee_policy=...,
funds_claim=..., reviews=..., evaluated_at=...)`. It returns a frozen
`FinancialEvidenceReport` wrapping the existing informational PaperEvidenceReport,
plus fee/funds structural validation results and an exact binding fingerprint.
It overwrites legacy supplied
fee/funds assertions with newly validated projections or None, reuses the existing
Bridge/account mapping and risk assessment, preserves missing and known blocking
findings, and caps readiness expiry by source freshness, policy/claim/review expiry,
funds as-of/account freshness and order deadline. Re-evaluate at each use, including
after review revocation. Missing funds cannot produce READY. FinancialValidation
is immutable, bool conversion is forbidden, and sanitized JSON omits caller
values, amounts, account identities, references and exception text.

The boundary is enforced in result types and diagnostics, without changing
Readiness/risk calculations or legacy financial evidence schemas:

| Result | Financial validation status | Meaning |
| --- | --- | --- |
| Ordinary PaperEvidenceReport, including detached projections | NOT_ASSESSED | Informational assessment; never certifies E4A financial validation |
| FinancialEvidenceReport with all structurally supported financial claims | CLAIMS_CONSISTENT_UNVERIFIED | Exact claims were consistent at evaluation time; reviewers and sources remain unauthenticated |
| FinancialEvidenceReport with missing, invalid, expired or rejected financial claims | INCOMPLETE_OR_INVALID | Cannot assert current financial-claim consistency |

Both result types expose `approval_authenticated=False`,
`funds_source_authenticated=False` and `trading_authorized=False`. Standalone
FinancialValidation exposes the same explicit unverified status and
`source_authenticated=False`; its legacy `supported` Boolean means structural
consistency only. A settlement source label, source digest or reviewer entry
cannot promote any of these results to authenticated settlement or approval.
No authenticated financial status is implemented. Generic READY remains possible
for consistent caller assertions, including through the ordinary Bridge; its
financial status is always NOT_ASSESSED in both the typed result and public JSON.

For a current consistency claim, call
`financial_claims_are_current(report, request, inputs, policy, fee_policy=...,
funds_claim=..., reviews=..., evaluated_at=...)`. All subject/review arguments are
mandatory, including explicit None/empty values for absent evidence. This helper
re-evaluates the complete financial composition and checks original report expiry,
input bindings and new findings. It rejects ordinary Bridge reports, changed
accounts/orders/policies, content/version/effective-period changes, renamed
reviewer claims, missing/revoked/expired claims and expired report snapshots.
The binding includes reviewer identifiers/references/decisions and validity
periods, not just a source hash. Removing a claim does not inherit an older
projection. Repackaging an expired projection in a fresh ordinary report cannot
restore current E4A claim consistency.

Content validation rebuilds the expected original report from the separately
supplied inputs at the report's recorded evaluation instant. It recomputes
type-preserving fingerprints over the entire actual candidate and rebuilt report:
embedded ReadinessEvidence, account capture, fee/funds projections, nested
FinancialValidation records, findings, metadata, expiry and stored fingerprints.
Copied or recomputed candidate digest strings cannot conceal altered report
content. Independently rebuilding at the recorded instant preserves legitimate
snapshot timestamps and TTL; a separate full evaluation at the requested current
instant enforces freshness, expiry, revocation and applicability now. A valid
untouched report can therefore be checked later without changing its recorded
assessment. This is content consistency with supplied claims, not authentication.

Before any recomputation or digest comparison, a centralized runtime check
walks the complete graph using the trusted classes' existing field annotations.
It requires exact concrete types, optional/union alternatives, typed tuple members
and fixed tuple arity, and exact declared instance fields (class defaults cannot
hide missing fields). Candidate classes never supply the schema or validators.
After validating children, it reuses each existing semantic validator. This is
structural/semantic validation, not another risk or Readiness algorithm.

| Graph nodes | Runtime boundary |
| --- | --- |
| FinancialEvidenceReport, FinancialValidation, PaperEvidenceReport | Concrete report/projection types, fee/funds subject identity, evidence type, digest shape and every declared field |
| ReadinessReport and findings | Actual outcome/code/provenance enums, finding tuples, policy metadata, aware evaluation/expiry times |
| ReadinessEvidence and BrokerCapture | Every optional evidence child, capture completeness, Observation and EvidenceStamp |
| Observation | AccountView/OrderView/PositionView selected by endpoint, including every record; OrdersQuery and every query field even when records are empty; page/identity hashes and capture times |
| AccountView, OrderView, PositionView, OrdersQuery | Exact declared financial, flag, lifecycle, query, timestamp and nested timestamp-pair types; existing model validators |
| FeeEvidence, FundsEvidence, AssetEvidence, QuotationEvidence, SessionEvidence, LocalReadinessEvidence | Exact Decimal/bool/enum/scalar fields, optional evidence, local collection members and nested stamps; existing precision, chronology and bounds |
| EvidenceStamp | Actual provenance enum, attribution/hash fields and aware acquisition times |

Decimal, datetime and enum values cannot be impersonated by codec-tagged tuples,
strings or booleans, even if encoded bytes match. Unsupported timezone methods
raising NotImplementedError are normalized by the existing UTC validator to the
fixed invalid-clock error; currentness returns false and applicable assessments
report invalid evidence. UTC, fixed-offset and ZoneInfo representations of equal
instants remain supported wherever the existing domain contract allows them;
the risk core's quote timestamp must still be UTC. Unknown schema forms fail
closed. Normal constructors
and unchanged typed evidence remain compatible; no wire or journal migration is
performed. The shared codec and historical journal encodings remain unchanged.

Malformed candidates return false before independent financial recomputation.
The actual candidate evidence must also pass the existing assess_readiness at
the evaluation instant: normalized hash equality cannot conceal a representation
that the risk/calendar contracts reject. No duplicate Readiness rules are added.
Independent recomputation still checks actual content, expiry, approval
revocation and account / order / policy binding. Validation does not authenticate registries, settlement
sources or arbitrary Python code; it does not issue execution authority.

Reports and their statuses describe the recorded evaluation instant; they are
not self-updating approval objects. `readiness_is_current()` and
`paper_evidence_is_current()` retain their informational contracts and cannot
certify E4A review validity. An old caller-supplied registry can still conceal a
revocation: currentness checks do not discover external changes or authenticate
registry freshness. Even a true `financial_claims_are_current()` result therefore
means only consistency with the currently supplied, unauthenticated claims.
Public Python types and hashes are not unforgeable capabilities. Real independent
review and settlement authentication require a future trusted admission authority.

The plain legacy FeeEvidence/FundsEvidence records retain their existing layouts;
detaching them carries no E4A result. FinancialEvidenceReport retains the
`evidence`, `readiness`, `input_fingerprint`, `outcome` and `trading_authorized`
read interfaces through its `assessment` member. Its sanitized JSON explicitly
separates the financial result from the ordinary assessment. Legacy codecs,
fingerprints, database schemas and journal replay are unchanged. READY/MATCHED
never issue a permit.

No LocalReadinessEvidence acquisition is added. The SYNTHETIC execution gate, SIP
requirement, disabled real HTTP backend, Kill Switch, reservations and historical
execution restrictions remain unchanged. Real fee applicability, account-specific
settled-funds proof, local inventory/ownership capture, authenticated evidence
admission and separately authorized execution remain external/future gates.

## B3-E3: Asset, quote and clock GET acquisition

The compatibility checker optionally collects the exact assessment symbol's asset,
latest quote and Paper market clock through `paper.market_evidence`. Default
invocation is still offline; the original B3-E2 account/orders/positions-only mode
is preserved. No authenticated request was executed during development. No local
orders, SQLite, reservations, Kill Switch or execution permits are read or changed.

The current official contracts were inspected on 2026-11-09 UTC:

| Capture | Fixed GET endpoint | Mapping and limits |
| --- | --- | --- |
| Asset | [Paper `/v2/assets/{symbol}`](https://docs.alpaca.markets/us/reference/get-v2-assets-symbol_or_asset_id) | Exact requested symbol and canonical nonzero UUID; `class`, `status`, `tradable`, and only explicitly supplied `currency`/`price_increment` map to AssetEvidence |
| Quote | [Market Data `/v2/stocks/{symbol}/quotes/latest`](https://docs.alpaca.markets/us/reference/stocklatestquotesingle-1) | Explicit `feed` and `currency=USD`; exact symbol, positive Decimal `quote.bp`/`quote.ap`, original RFC3339 `quote.t` |
| Session | [Paper `/v2/clock`](https://docs.alpaca.markets/us/v1.1/reference/getclock-1) | Original `timestamp`, `is_open`, `next_open`, `next_close`; XNYS-derived current session bounds, separate from provider next-session fields |

`MarketRequest` has no user URL, host or extra-parameter slot. It permits only GET,
the existing five-symbol universe, and explicit typed SIP/IEX/delayed-SIP feeds.
PaperEvidenceHTTP accepts only asset/clock requests; MarketDataHTTP accepts only
quotes. Both use the existing verified-TLS, bounded two-megabyte read primitive,
now shared with the old account/order/position transport. The primitive also
checks fixed host/path pairs and exact parameter allowlists before connecting.
No live host, redirect following, environment-proxy forwarding or automatic retry
exists. The old public request enum/allowlist is unchanged. Custom transports and
clocks are trusted Python test seams, not a sandbox.

The approved loader is still called once, only after identity/context/opt-in
validation. Its existing credential pair is used in separate fixed Paper and
Market Data requests. Paper/account or historical-bar access does not establish
latest SIP entitlement. HTTP 403 is reported as authorization_failed and stops
subsequent market reads; there is no fallback credential, IEX or delayed feed.
A successful explicit-feed response supports only that request's claimed feed,
not independent verification of its content or future entitlements. IEX remains
IEX, delayed SIP remains delayed, and both block existing SIP-only readiness.

Missing asset identity/eligibility fields stay absent; missing currency or price
increment is never inferred from symbol, asset class, price or another endpoint.
The supported API shape may therefore remain INDETERMINATE even after a valid
asset GET. Unsupported asset classes and malformed identities fail closed;
inactive/nontradable/non-USD assets remain explicit restrictions. Missing quote
sides/timestamps stay missing; zero, negative, nonfinite, crossed or financially
nonrepresentable prices are rejected rather than rounded. Existing six-decimal
readiness price precision remains unchanged.

Each immutable, repr-redacted MarketCapture retains the existing evidence object,
exact request/feed/currency, declared clock basis and original broker timestamp
strings. Its `timestamp_ns()` exposes exact ordering without float conversion.
EvidenceStamp retains acquisition start/end, fixed origin and SHA-256 of original
response bytes. Broker strings are not overwritten by acquisition timestamps.
The existing datetime readiness projection floors sub-microsecond fractions; this
can conservatively expire a quote less than one microsecond early. Metadata is
in memory only and is discarded by the public diagnostic workflow; there is no
new artifact publisher, persistent capture, evidence codec or journal schema.
Raw-body hashes and IMPORTED_UNVERIFIED stamps never authenticate vendor truth.

Clock relationship defaults to UNVERIFIED. In this mode, original quote time is
retained in capture metadata but `QuotationEvidence.quoted_at` stays absent, and
SessionEvidence retains an unverified clock basis with no observation instant.
The checker cannot certify freshness/open-state timing from incomparable clocks.
The optional explicit `--market-clock-basis acquisition_utc` is an operator
assumption of compatible UTC clocks, not a measurement of broker synchronization.
It permits quote-time projection only when the exact broker nanoseconds do not
exceed receipt, and session-time projection only when all three clock fields are
present and the broker instant lies within its actual collection interval.
Future quotes or skewed clock samples remain unverified instead of being silently
clamped or assigned local time. Existing readiness handles supported quote age,
capture freshness, policy expiry and session-boundary uncertainty.

Session opening/closing bounds are explicitly derived from the configured XNYS
calendar for the broker clock's New York civil date (or the acquisition date when
the broker timestamp is missing, still unverified). `next_open` is checked as the
next strictly future scheduled opening, including during an already-open session;
it is never relabeled as today's opening. `next_close` is checked analogously.
Known provider claims conflicting with this supported calendar contract are
rejected, not repaired. Missing fields remain incomplete. This is a conservative
mapping assumption tested offline, not proof that every live broker clock response
uses identical boundary semantics. Weekends, holidays, DST and early closes are
covered; captures crossing open/close or a civil-date transition retain existing
Readiness uncertainty/blocking. No broker/local shared-clock guarantee is claimed.

For future separate manual authorization, with the same reviewed assessment file
and local identity pin described below:

```sh
PYTHONPATH=src uv run --offline --no-sync python -m alphaforge.paper.get_compatibility \
  --allow-paper-get --paper-host paper-api.alpaca.markets \
  --assessment-file /private/tmp/alphaforge-get-assessment.json \
  --include-market-evidence --quote-feed sip
```

There is no implicit Market Data feed selection; the extra flag is required to
extend the GET scope. Adding `--market-clock-basis acquisition_utc` separately
declares the conditional clock assumption above. Without `--allow-paper-get`,
even those flags load no identity, context or credentials and perform no network
operation. Empty successful broker captures plus the three market reads require
ten GETs (seven Paper account/orders/positions reads, two Paper asset/clock reads,
one Market Data quote); additional order pages add requests.

The existing Bridge receives only AssetEvidence, QuotationEvidence and
SessionEvidence, without a parallel readiness/risk engine. Fees, settled available
funds and local inventory remain `None`; there is no attempt to make READY.
`market_checks` reports request/parsing PASS/FAIL/NOT_RUN, not financial approval.
`missing_evidence` also preserves partially absent fields' categories. A market
read failure stops further reads and the overall result is FAILED/ERROR, even if
mapping the remaining missing inputs itself succeeds. Output contains only fixed
diagnostic labels: no asset/account/order UUIDs, prices, balances, timestamps, raw
responses, hashes or exception bodies. Trading authorization, reconciliation and
atomicity remain false. Real response shapes, quote entitlements, clock skew,
asset currency/increment provenance, fee/funds/local evidence and an independent
Astra security review remain outstanding before later authorized use.

## B3-E2: manual Paper GET compatibility checker

`python -m alphaforge.paper.get_compatibility` connects the existing read-only
adapter to the existing evidence bridge, entirely in memory. It does not acquire
asset, quote, session, fees, settled available cash or local inventory evidence.
Those six inputs are explicitly `None`. Even successful captures therefore remain
BLOCKED or INDETERMINATE. Invalid/failed captures produce ERROR; a surprising READY
is rejected. This entry point does not issue permits, open SQLite, operate a Kill
Switch or connect an execution transport.

Default invocation loads no identity, assessment file or credentials and makes no
requests:

```sh
PYTHONPATH=src uv run --offline --no-sync python -m alphaforge.paper.get_compatibility
```

The prospective assessment must be supplied explicitly: use the existing
`paper.codec.dumps((intent, deadline, policy))` encoding, with an existing
`OrderIntent`, timezone-aware UTC deadline and `ReadinessPolicy`. There is no new
evidence/configuration model. Construct these existing objects using explicitly
reviewed symbol, whole-share BUY quantity, limit price, fee budget, all monetary
limits, cash budget, allowed symbols, freshness/collection/expiry limits and policy
references. No monetary threshold, available funds or fee evidence is supplied by
the checker. A fee budget and a policy reference are not acquired fee evidence.

For an already constructed and reviewed context, the local preparation pattern is:

```python
import os
from alphaforge.paper.codec import dumps

# intent, deadline and policy are explicit existing typed objects, not defaults.
context_path = "/private/tmp/alphaforge-get-assessment.json"
# Use a trusted private directory and exclusive mode 0600; never overwrite a link.
fd = os.open(context_path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
with os.fdopen(fd, "w", encoding="utf-8") as stream:
    stream.write(dumps((intent, deadline, policy)))
```

The canonical encoding is exact and must not be pretty-printed or edited into
ordinary JSON. The bounded loader rejects symlinks, nonregular files, duplicate
keys, alternate encodings, wrong types and expired deadlines before credentials
are loaded. This operator context has no account UUID or credentials. Keep it
outside Git; it is not a captured account response or execution authorization.

After separate manual authorization, the proposed GET-only command is:

```sh
PYTHONPATH=src uv run --offline --no-sync python -m alphaforge.paper.get_compatibility \
  --allow-paper-get --paper-host paper-api.alpaca.markets \
  --assessment-file /private/tmp/alphaforge-get-assessment.json
```

This command has not been authenticated during development. It always loads the
existing private, account-number-confirmed local identity pin; neither a UUID nor
credentials are accepted as CLI arguments. The existing approved credential loader
is called only after all opt-in/configuration checks. `uv --offline` restricts
dependency access; the explicit application flag separately gates broker GETs.

The fixed Paper adapter reads account, then explicitly unfiltered OPEN orders,
then positions. Orders use `status=open`, `direction=asc`, `nested=false`, limit
500, and exclusive `after_order_id` for subsequent pages. There are no symbol,
side or date bounds. The existing ten-page bound, duplicate checks, status checks,
timeouts and no-retry behavior apply. A returned bounded adapter traversal plus
the exact returned query establishes the local completion assertion; the checker
never reads the always-true `pagination_exhausted` convenience property. A failed
page stops subsequent operations, marks pagination INCOMPLETE and supplies an
EndpointFailure to the bridge. No ALL observation is relabeled OPEN.

Empty successful captures make seven GETs: five account reads and one each for
orders/positions. Extra order pages add GETs. Account identity brackets are
preserved, as are record objects, original page hashes, query and acquisition
intervals. Normalized source fingerprints are constructed separately. Dynamic
account-body differences can conservatively block readiness even for legitimate
changes; this checker never rewrites those hashes to force agreement. Source kind
remains IMPORTED_UNVERIFIED, including when built-in authenticated GETs eventually
run. TLS collection, structurally valid data, bounded query traversal, atomic
account completeness and dispatch permission are separate claims. There is no
all-time activity/settlement proof, trusted capture signature or report persistence.

The one-line public JSON includes mode OFFLINE/PAPER_GET_ONLY, status, account
identity, account/positions request checks, order scope/pagination, bridge mapping,
missing categories, readiness and fixed diagnostic codes. NOT_RUN denotes an
unattempted check; PASS/FAIL denote attempted checks, and INCOMPLETE denotes an
unestablished traversal. `bridge_mapping=PASS` means mapping/assessment succeeded,
not that the account is ready. A later failure preserves earlier successful
checks while the overall status is FAILED. No inputs, paths, UUIDs, order IDs,
balances, raw JSON, hashes, caller policy strings or exception bodies are printed.
`trading_authorized`, `reconciled` and `atomic` are always false. Detailed captures
are discarded with process lifetime and never written by this checker.

Exit 0 means dry-run or successful compatibility assessment (including expected
BLOCKED/INDETERMINATE); 1 means read/mapping/client failure; 2 means invalid opt-in,
identity pin or assessment context. Tests inject only synthetic transports and
credentials and trap network, SQLite and execution operations. In-process injected
transports/clocks remain trusted test code, not a sandbox. No first real GET,
execution permission, Paper POST, new acquisition endpoint or subsequent execution
phase is authorized by this implementation.

## B3-E1: captured Paper observation evidence bridge

`paper.evidence_bridge.bridge_paper_observations(request, inputs, policy,
evaluated_at=...)` is a pure assessment over **already captured** data.
`PaperEvidenceInputs` accepts the existing `RemoteSnapshot` containing immutable
account/order/position `Observation` records, a source stamp, and the existing
asset, quotation, session, fee, funds and local-readiness evidence types. It has
no client, credential, path, clock callback or execution-core argument. Missing
inputs must be supplied explicitly as `None`; no financial value is defaulted.

The bridge does not acquire assets, quotes or the broker clock. These additional
records must already be normalized captures with their own provenance and field
semantics. The existing read-only adapter only acquires account, orders and
positions. New endpoint acquisition/parsing and real account verification remain
separate work. Tests use synthetic data, including a fake GET implementation of
the existing adapter; no actual Alpaca request has been performed for B3-E1.

### Mapping and attribution

| Input | Readiness mapping and source meaning |
| --- | --- |
| `RemoteSnapshot.account` | Same account identity, cash, buying power and restriction flags; broker-reported fields, not proof of settled spendable funds |
| `RemoteSnapshot.orders` | Same typed lifecycle, quantities, averages, timestamp text, query and raw page hashes; explicit `orders_complete` assertion required |
| `RemoteSnapshot.positions` | Same position records; any position blocks the flat-account scope |
| Asset / quote / session | Same existing normalized evidence, missing fields, acquisition stamps and separate event/observation timestamps |
| Fees / funds | Separately attributed total-charge bound and reviewed spendable-cash assertion; never inferred from buying power, declared zero or API success |
| Local inventory | Same explicit LocalReadinessEvidence revision, recovery/switch state, IDs, reservations and adjustments; no SQLite read, import or mutation |

`source` explicitly claims provider `alpaca-paper` and reference
`https://paper-api.alpaca.markets`; neither is inferred from a public Observation
object. Its interval must equal the minimum start / maximum end of the supplied
broker captures (or those present in an incomplete bundle). Its `artifact_sha256`
must equal `observation_fingerprint(remote)`, the versioned, type-preserving
**normalized bundle fingerprint**, including query scope, completion/failure
assertions and raw page hashes. This is not a raw-body hash, signature,
authenticated origin or independent proof of market truth. A changed bundle
requires a new attributed fingerprint; recalculating it does not establish trust.
Original `Observation.page_hashes` and identity-bracket hashes remain unchanged.

Derived `BrokerCapture` stamps bind their normalized Observation with a separate
fingerprint and retain its acquisition interval. Source kind is copied, never
upgraded: `IMPORTED_UNVERIFIED` remains imported/unverified and explicitly authored
`SYNTHETIC` fixtures remain synthetic. Supporting stamp kinds must agree. Neither
label establishes online-acquisition authentication. Account/position presence
represents a caller-supplied successful single-response capture; any associated
endpoint failure blocks export. Order completeness is explicitly asserted, never
inferred from the always-true `Observation.pagination_exhausted` convenience
property or an empty result.

### Assessment, timing and financial limits

The bridge reuses `assess_readiness`, its risk oracle, XNYS calendar and
`ERROR > BLOCKED > INDETERMINATE > READY_FOR_FUTURE_AUTHORIZATION` precedence.
It checks source bindings, reports endpoint failures/duplicates, then delegates
identity, restrictions, whole-share BUY Limit/DAY scope, freshness, pagination,
account brackets, session boundaries and risk. No second risk algorithm, ledger
or broker lifecycle model is added. Acquisition timestamps remain separate from
broker submitted/updated timestamps, quote event time and the session observation
instant. UNVERIFIED session clocks cannot establish a valid open observation.

Only flat, quiescent inventory is supported. Broker open orders, local outstanding
or unresolved orders, cash/share/fee reservations and pending adjustments block
readiness. No hold overlap is guessed or deducted twice. Existing risk arithmetic
caps capital by the minimum of broker cash, buying power, reviewed spendable cash
and explicit policy budget, with an explicit fee budget. No margin or future
settlement is inferred. Unknown fees/rebates, unsupported currencies/assets and
incomplete local inventory never become fabricated facts. Account brackets and
bounded collection spans are consistency checks only; observations are non-atomic.

`PaperEvidenceReport.evidence` exports reusable ReadinessEvidence only when bridge
source checks passed. Source errors do not export a valid-looking partial bundle.
`readiness` is the ordinary non-authorizing report; source findings remove any
preliminary success finding. `input_fingerprint` binds request, original inputs
and policy. `paper_evidence_is_current` rebuilds source/readiness bindings and
checks original expiry; changed evidence, order or policy invalidates the report.
`to_json()` exports fixed diagnostics/hashes, without account/order IDs or monetary
observations. Detailed typed inputs contain sensitive facts and are not a logging
API.

No READY/MATCHED field, fingerprint or report is a capability. The bridge cannot
submit orders, issue permits, disable Kill Switch or mutate reservations. Imported
evidence remains rejected by the existing fake/durable execution coordinator; no
production transport or order-entry CLI is connected. There is no SQLite schema
or codec change and no historical execution admission change. Authenticated broker
acquisition, reviewed funds/fee/asset provenance and independent adversarial review
remain prerequisites before any separately authorized execution work.

## B3-D5: durable single-order coordination with fake HTTP only

`paper.http_coordination.HTTPPaperCoordinator` connects the existing readiness,
single-order durable coordinator, opaque permit registry, reservation/risk oracle
and D4 HTTP codec through the exact `FakePaperHTTP` test seam. It has no CLI,
network-enable flag, credential input or HTTP connection factory. Create/open
requires that exact concrete seam; ordinary fake cores still accept only their
original exact transport. The real `PaperOrderHTTPTransport` remains disabled and
cannot be installed in this profile. Nothing calls its private wire primitive.

The separate **offline-single-order-http-v1** SQLite-v2 profile reuses StateStore,
the same journal/checkpoint/order-row transactions, lifecycle validation and
single-intent lifetime limit. It refuses existing D3/fake profiles without
migration. The closed codec gains only typed HTTP records/enums, never credentials
or raw unsafe JSON. Existing records and their hashes keep their original encoding.
Small protected transport/playback/recovery hooks retain exact-type checks by
default; they do not make arbitrary backends supported.

### D5 recovery remediation

New exchanges use a closed `HTTPAttemptV2` envelope extending the original
`HTTPAttempt` around the unchanged `HTTPExchange`. It records the authored
`FakeClockDomain` and an optional typed
`HTTPFailureStage`: response processing or post-response handling. A processing
failure stores a fixed uncertain result, never exception text. A handling failure
preserves the already validated response and its hashes without promoting it to
a confirmation. `http_evidence` retains its exchange-only interface;
`http_attempts` exposes the complete handling/clock history. A received successful
HTTP result inside a failed attempt is not a successful coordination outcome.
Received valid facts from a handling failure still pass through the inherited
lifecycle validator with an UNVERIFIED confirmation projection, so terminal and
partial-fill evidence cannot be erased by a later query. This reduces the claim;
the original source clock label stays intact in HTTPAttempt. Malformed,
unsupported or contradictory responses retain their hard quarantine semantics.

Both dispatch and refresh commit this envelope in the existing BROKER transaction
with the clock trace, checkpoint, order rows and reservations. Replay uses exactly
the recorded envelope and acquisition sample, with no pause, caller HTTP seam or
network call. It still compares the full clock/stop trace, outcome and state.
If acquisition-clock validation or persistence fails, the process is fenced and
cannot write a successful DONE; recovery uses the last committed boundary. A
failure before BROKER commit may lose uncommitted response facts, never the durable
identity or reservations. Process exit after BROKER commit retains the envelope
even without DONE. No transaction spans SQLite and a transport.

Schema v2 and the profile identity are unchanged. Original supported unwrapped
HTTPExchange records keep their encoding, hashes and receipt-time replay view;
new envelopes explicitly preserve broker event time and clock scope. Old valid
journal prefixes are not rewritten. Unknown envelope fields/stages, corrupt
hashes, missing records and inconsistent replay remain errors. This is not a
repair/migration tool for journals already created by the old exception defect,
or for old records containing the now-rejected causal contradiction; those fail
closed and require a separately reviewed recovery procedure.

For an explicitly SHARED synthetic clock, **every** POST acknowledgement and GET
observation with a retained handoff must satisfy submitted_at >= handoff_at and
handoff_at <= updated_at <= acquisition time. Comparisons use exact nanoseconds;
new lifecycle projections use the broker updated_at (datetime microsecond view),
not GET receipt time. Original timestamp text is retained. Identity, cumulative
quantity, average-price and lifecycle checks apply across all retained responses,
including responses whose later handling failed. A GET cannot invent a missing
handoff. Contradictions quarantine; a 404 cannot permit another POST.

SHARED is an authored offline test assumption, not proof of synchronized local
and real Alpaca clocks. Explicit UNVERIFIED evidence is retained without trusted
confirmation. A new coherent SHARED observation may resolve clock/ordinary handling
uncertainty while preserving the original labels; it cannot erase contradictory
facts or retroactively verify an old observation. Kill Switch remains on and old
permits stay invalid after restart. Positive fills, unsupported replacements and
missing execution amounts/fees retain their existing conservative semantics.
Future real transport clock alignment requires separate design and evidence.

### Timestamp domains and mixed-journal compatibility

The SQLite schema remains v2. The **codec record class** explicitly versions the
observation-order contract: original `HTTPExchange`, original `HTTPAttempt` (V1),
and new `HTTPAttemptV2`. V2 changes no monetary field or lifecycle rule. An older
reader without the registered V2 tag fails closed, rather than guessing a schema.

| Meaning | Actual retained field | Clock/domain and permitted comparison |
| --- | --- | --- |
| `handoff_at` | Durable order entry `handoff_at` / `FakeRequest.at` | Authored local dispatch boundary; compared to broker times only under SHARED simulation assumptions |
| `received_at` | `HTTPExchange.acquired_at`, also HTTP evidence `started_at` / `completed_at` | Local synthetic acquisition sample, not independent broker event time or physical network timing |
| `broker_submitted_at` | `OrderView.timestamps["submitted_at"]` | Broker-reported order creation/submission chronology; original text and nanoseconds retained |
| `broker_updated_at` | `OrderView.timestamps["updated_at"]` | Broker lifecycle event time; compared with prior broker event times for the same validated identity |
| `recorded_at` | BROKER journal payload `at` | Local validation/recording sample before the SQLite commit; not a measured commit time or broker event timestamp |

Original unwrapped projections store receipt time in `FakeObservation.occurred_at`.
V1/V2 envelopes store the datetime view of broker updated_at there. These values
must not be compared as one event-time sequence. Original records retain their
original validator during replay, including any already recorded protocol fault;
new V2 observations resolve each prior projection by its event ID to the retained
HTTP evidence and verify the projection's documented time basis. Exact broker
updated_at nanoseconds are then compared, preserving both original time domains.
The generic fake validator still compares its own same-domain event times.
Only this protected chronology comparison is specialized; identity, quantity,
amount/fee, terminal-state and partial-fill rules stay in the existing validator.

Example: broker update at 16:00:00, legacy GET received at 16:00:02, unchanged
V2 GET received at 16:00:03. The event comparison is 16:00:00 == 16:00:00; the
new event is not compared to the old receipt at 16:00:02. Identical repeats and
later broker updates do not create a protocol fault. A later receipt with an
actually earlier broker update, regressed fills, changed identity or invalid
lifecycle still fails closed. The supported broker clock is one stable authored
UTC event domain for the bound order; clock-reset/correction semantics are not
implemented.

No old payload, digest, event ID, checkpoint or journal prefix is rewritten.
Valid old observations can receive V2 evidence after restart. A pre-existing
V1-recorded hard fault remains a hard fault: this repair neither changes recorded
outcomes on replay nor provides a migration to remove prior false quarantines.
Unknown tags/versions, missing required raw broker timestamps, missing source
bindings or inconsistent projections are unsupported/corrupt evidence, never
reconstructed from a receipt time. Unreadable old state stays fail-closed and
needs a separately reviewed recovery procedure. Explicit UNVERIFIED provenance
retains ordinary uncertainty without claiming broker/local clock alignment; a
new coherent SHARED observation can resolve supported uncertainty without
rewriting original evidence or granting operator authorization.

### Operations and dispatch boundary

Use the existing prepare, authorize, dispatch, refresh, inspect, explicit kill,
revoke, context and account-freshness operations. Independent synthetic operator
consent must bind the readiness fingerprint, account, exact intent, policy,
session, database/owner epoch and expiry. A READY/MATCHED label or HTTP result is
never a permit. Restart clears all opaque handles and requires fresh baseline
evidence plus explicit operator enablement; it never rearms automatically.

The fake dispatch lock order remains core -> transport -> adapter gate -> owner.
Stop/revoke/context requests latch the existing stop signal before waiting for
the core lock. After transport lock acquisition and the SQLite declaration commit,
the inherited last-chance gate reevaluates readiness, authorization, deadline,
session, policy, ownership, risk and stop state. The bridge's sent-list append is
the **simulated handoff linearization point**. Work after that append, including
HTTP parsing, cannot turn the attempt into definitely NOT_SENT or revoke it.
Neither this local ordering nor SQLite is atomic with a future broker request.

FakePaperHTTP rejects nonempty unscoped constructor/script responses. After
canonical preparation, test code calls `coordinator.reserve_response(operation)`
and `transport.script_for(slot, reply)` to allocate one HTTPReply/HTTPFault to that
exact attachment, account, full database/path, owner/epoch and request. There is no
global reply FIFO. A separate one-response SyntheticOrderHTTP parses each claimed
allocation using fixed dummy credentials in memory, never a loader or caller
credential. Closing/restarting retires replies; an explicit recovery GET needs a
new allocation, never a carried-over response. Missing replies after handoff remain
uncertain with reservations protected. Slot allocation grants no dispatch authority.
See [Owner Session response lifecycle](OFFLINE_OWNER_SESSION.md#attachment-scoped-response-slots)
for state transitions and locking. Trusted same-process Python can mutate internals;
this is not a sandbox or authenticated broker acquisition.

### Evidence and financial semantics

Every completed exchange retains immutable operation/order scope, request hash,
safe HTTP result, acquisition instant, raw response hash when available, and
validated normalized OrderView evidence. Invalid raw bodies and provider error
text never enter SQLite. Hashes bind captured evidence, not external market truth.
HTTP disposition applies to that HTTP request; it does not supersede the durable
attempt's POTENTIALLY_SENT state. The BROKER marker contains these safe facts
before final validation/DONE, so recovery can inspect interrupted observations.

HTTP field validity, fake handoff, simulated lifecycle confirmation, durable DONE
and reconciliation remain separate. New records explicitly bind the synthetic
clock domain and broker event time; the original legacy replay view is described
above. Neither claims that a real broker shares the fake clock. Initial
submitted_at cannot precede handoff, including on the first recovery GET;
broker timestamps/nanoseconds remain in the HTTP evidence. Follow-ups preserve
broker identity, creation/submission times, nondecreasing update/fill quantities
and unchanged averages at unchanged positive quantity. Existing fake lifecycle
rules enforce terminal and partial transitions. Contradictions quarantine the
order without discarding either HTTP record. Exact duplicate observations and
zero/null unfilled averages remain compatible.

Zero-fill open observations can confirm only a simulated order acknowledgement.
Positive fills and terminal statuses remain financially uncertain: average price
is not an exact fill-amount ledger, and missing fees are never fabricated as zero.
Exact Decimal averages are retained; no fill amount is computed from them. Full
cash and fee reservations remain held, including after cancellation/rejection.
No local balance import, order settlement or automatic terminal release exists.

### Crash and explicit query recovery

| Last durable boundary | Recovery and supported next action | Reservations / repeat POST |
| --- | --- | --- |
| Before acceptance transaction | No accepted intent or remote handoff | No booked reservation; old handles invalid |
| Acceptance PREPARED / before dispatch declaration | Same accepted identity and key; restart killed | Full cash/fee bound; fresh explicit authorization needed for an unsent intent |
| Dispatch PREPARED declaration / no handoff proof | POTENTIALLY_SENT, never inferred NOT_SENT | Full bound; explicit client-ID GET allowed, no POST retry |
| Fake acceptance / before BROKER commit | Original declaration survives; missing response is uncertain | Full bound; explicit GET, never blind resend |
| BROKER commit / before validation or DONE | Replay safe HTTP evidence and inherited observation checks; no external call | Full bound; unsupported/malformed/contradictory records quarantined |
| Partial/cancel query interrupted before BROKER | Previous evidence survives but prior confirmation becomes uncertain | Full bound; new work blocked |
| Partial/cancel BROKER committed | Original and subsequent HTTP records survive; missing amount/fees stay uncertain | Full bound; no duplicate fill application or release |
| SQLite transaction/commit failure | Process fenced; inspect only after successful reopen/replay | Conservative full bound; no volatile confirmation trusted |

Reopen replays a private scripted bridge from recorded results, never the caller's
fake server and never any HTTP socket. A fresh process may explicitly GET by client
ID even if its retained sent-list is empty. A matching GET cannot invent missing
local handoff evidence: it stays uncertain in that case. 404, stale observations,
timeouts and other HTTP errors cannot prove an order absent or permit resubmission.
Consistent open zero-fill evidence can resolve an ordinary timeout when a genuine
retained fake handoff exists, while Kill Switch still requires explicit action.
Unsupported states and contradictions have no automatic recovery contract.

### Ownership and remaining gates

Supported deployment assumption: one trusted Mac, one Paper account, one canonical
registered database and one active execution process. Existing lifetime file lock,
path/database identity and process epochs block cooperating same-database owners,
ordinary copies at other paths and stale handles. They do not fence independent
database registrations, hostile same-user replacement/rollback, backups restored
at the canonical path or cross-host activity. Such ambiguity is unsupported and
must remain administratively blocked; no account-wide fencing is claimed.

Before real Paper POST: independent D5 integration audit; reviewed authenticated
account/evidence bridge; a separately reviewed real handoff gate after blocking
connection setup; durable remote query/recovery without network-on-replay; explicit
operator authorization for network activation and one exact order; fee/settlement
and snapshot synchronization evidence; operational ownership and emergency-stop
procedures. No test count establishes those external guarantees.

## B3-D4: disabled Paper HTTP protocol and client-ID lookup

`paper.order_http` implements the narrow wire codec, guarded JSON/order validation,
typed exchange results and offline scripts for a future Paper transport. This is
**not a runnable order-entry path**. `PaperOrderHTTPTransport.exchange()` always
rejects with `network_mode_disabled`, for both reads and writes; there is no enable
flag, environment switch, credential loader, CLI command or coordinator wiring.
The default client returns DISABLED/NOT_SENT without loading credentials or
opening a connection. Explicitly supplied configuration is validated in memory;
no credential source is consulted. Existing read-only permissions are unchanged.

The private `_wire_exchange()` is a dormant stdlib HTTPS primitive, called only
by tests with `HTTPSConnection` replaced by a synthetic connection. It implements
the eventual TLS exchange, but does **not** implement authorization. It must not
be called directly with real credentials. Trusted Python can deliberately import
private functions or monkeypatch modules; this isolation is not a sandbox against
same-process malicious code. Enabling a public runtime path requires separate
review of actual transport handoff, durable uncertainty and authorization gates.

### Exact wire contracts and official sources

Only the exact HTTPS origin `https://paper-api.alpaca.markets`, port 443, is accepted.
No arbitrary URLs, path arguments, redirects, proxies, alternative origins or
retries are supported. Cancellation, replacement and lookup by broker UUID are
outside this phase. TLS uses the standard verified context with hostname checks,
separate bounded connect/read timeouts, a bounded response body and truncation
checks. Non-200 bodies and redirect locations are discarded.

| Operation | Fixed method and target | Required scope |
| --- | --- | --- |
| SUBMIT | `POST /v2/orders` | Explicit stable client_order_id, allowed US symbol, positive integer quantity, buy, limit/DAY, simple, extended_hours=false |
| LOOKUP | `GET /v2/orders:by_client_order_id?client_order_id=...` | Same exact expected Paper account/asset/client ID/intent; optional independently retained broker UUID |

`PaperOrder` reuses OrderIntent and existing Decimal/quantity validation. Project
client IDs deliberately retain the existing identifier subset (64 ASCII characters,
letters/digits/underscore/dot/hyphen) within the vendor's 128-character limit.
The payload uses exact decimal strings, no float conversion, notional sizing,
fractional quantity, short/sell, extended hours, brackets or extra fields. Limit
prices obey the documented 2-decimal increment at >=USD1 and 4-decimal increment
below USD1; unsupported values are rejected rather than rounded. Fee budgets stay
local and are never serialized as broker fields. This validates a payload, not
its affordability, market eligibility, consent or dispatch timing.

Official documentation checked **2026-11-09 UTC** (public documentation only):

- [Create an order](https://docs.alpaca.markets/us/reference/postorder): endpoint,
  client ID, exact payload fields, 200/403/422 response definitions.
- [Get order by client order ID](https://docs.alpaca.markets/us/reference/getorderbyclientorderid):
  exact colon path and client_order_id query, 200 order response.
- [Orders at Alpaca](https://docs.alpaca.markets/us/docs/orders-at-alpaca): limit
  increments, DAY behavior, buying-power holds and lifecycle semantics.

Documentation is not runtime compatibility evidence. No authenticated call was
made, no credential values were inspected, and no real order was submitted.

### Results, uncertainty and identity limitations

`OrderHTTPResult` is immutable, rejects truth-value use and permanently reports
`trading_authorized=false` and `durably_confirmed=false`. Its safe JSON contains
only fixed codes, operation, request progress and validation flags, not raw bodies,
credentials, account/order/asset IDs or payloads. Credentials are explicit optional
configuration values with hidden repr, never implicitly acquired. The existing
audited duplicate-key/mixed-escape guard, exact JSON parser, OrderView and timestamp
validators are reused. There is no file publication or automatic logging.

| Result | Meaning; required future consumer behavior |
| --- | --- |
| DISABLED / BLOCKED | No request admitted by this client; no authority to try another route |
| ACCEPTED / OBSERVED | Supported returned order fields match the exact request; not durable confirmation, execution permission, account authentication or complete reconciliation |
| REJECTED | Validated order object explicitly has broker status rejected; no reservation release here |
| TIMEOUT / CONNECTION_LOST | Typed wire failure with conservative possible-send marker; retain durable uncertainty, never blind retry |
| MALFORMED / UNCERTAIN | Unsafe, truncated, contradictory, unsupported, stale or failed observation; no trusted order evidence returned |
| NOT_FOUND | This lookup returned 404; never proof the order was not accepted, canceled or absent from all broker state |

Disposition NOT_SENT/POTENTIALLY_SENT/RESPONSE_RECEIVED applies to **this HTTP
request**, identified by operation, and is not the existing durable Transmission
state. In particular a failed GET cannot establish that a previous POST was never
sent. The private primitive marks potentially sent before request() can write;
connect-time failures are definitely unsent for that exchange only. Any 3xx,
401/403/422/429/5xx or unexpected HTTP status remains non-confirming; even 422 can
mean a duplicate existing client ID. No error-body interpretation manufactures
negative order-existence evidence.

The offline client serializes its operations and pins attempted IDs/payloads and
observed broker IDs in memory. Both submit and lookup consume that local ID for
future submissions, including timeouts and 404. Duplicate/conflicting submissions
never dispatch again in that instance. Explicit GET follow-up remains possible.
These caches are **not durable idempotency** and do not survive a new client or
process. Future SQLite integration must supply durable identity and unresolved
attempts; a client ID alone is not exactly-once remote execution.

Order parsing validates quantity, price, symbol, asset UUID, client ID, expected
broker ID, lifecycle timestamps and supported status. accepted/new/pending_new,
partial/filled, pending_cancel/canceled, expired and rejected can be observed.
Replacement references, pending_replace/replaced and other unsupported states
remain uncertain. This is an observation allowlist using existing OrderView
rules, not another lifecycle transition engine. Cross-observation monotonicity,
late-event reconciliation and sticky quarantine remain coordinator obligations.
Neither a pending cancellation nor a terminal observation releases reservations.
Fees and exact aggregate execution amounts are not inferred from an average price.

Expected account UUID binds local scope; ordinary order objects do not establish
the owning account. If an account_id field is returned it must match, but even a
match is not independent account authentication. Fresh, separately matched account
observations and trusted acquisition are still required. Validated evidence binds
request and normalized OrderView hashes plus raw-response SHA-256 and acquisition
interval. Hashes establish captured input consistency, not broker truth.

Collection interval and maximum observation age are explicit policies. Local
rollback, excessive interval, future broker timestamps or an updated_at older than
the configured bound do not produce validated evidence. This conservative age
rule can reject a legitimate unchanged old order; updated_at is last mutation,
not proof of snapshot freshness. Nanosecond timestamps are retained without
conversion to the fake SHARED clock. Real clock skew remains unverified.

### Integration boundary and next acceptance gates

Only exact SyntheticOrderHTTP is admitted for offline exchanges. An arbitrary
callback/subclass/backend cannot redirect credentials. The unchanged durable fake
coordinator rejects both this scripted transport and the disabled HTTP backend.
READY/MATCHED/approval records cannot be supplied as order payloads, and none of
these HTTP results mint a FakePermit, rearm Kill Switch or touch SQLite, ledger,
reservations, strategy or historical admission. Risk and authorization remain in
the existing cores; they are not reimplemented or bypassed by a public network path.

Before enabling any actual Paper request: independently audit this phase, define
an authenticated acquisition/expected-account bridge, adapt durable declaration
and query-after-timeout replay without network-on-replay, establish the last-chance
authorization/stop boundary after connection setup, retain unresolved evidence and
reservations, and validate the trusted single-instance ownership/runbook. No
account-wide fencing, real-broker idempotency, cancellation transport, terminal
financial release or explicit first-order permission is implemented here.

## B3-D3: durable single-order offline coordination

`paper.coordination.PaperCoordinator` joins readiness evidence and explicit
synthetic operator consent to the audited durable fake execution core. It has no
HTTP client, endpoint option, credential loader or real Paper execution capability.
It accepts SYNTHETIC evidence only. IMPORTED_UNVERIFIED observations are blocked;
neither public capture labels nor a synthetic AccountState become authenticated
broker evidence. A future network adapter cannot be substituted into this profile.

### Supported registration and public contracts

Creation requires `deployment_mode="trusted_mac_single_operator_canonical_db"`,
an explicit `operator_id`, retained `ExecutionBinding`, synthetic account/risk
inputs, policy version, session, clock and optional exact FakeExecutionTransport.
This is an operator deployment restriction: one trusted Mac/operator/account,
canonical database and cooperating process, not account-wide technical fencing.
Same-path owners are excluded by the existing lifetime lock; copies at other paths
and mismatched registrations fail. Independent new databases, forged registrations
and whole-file rollback at the same path cannot be detected account-wide. They
must not be used. There is no takeover, distributed deployment or clone recovery.

| Contract / operation | Meaning |
| --- | --- |
| `CoordinationBinding` | Frozen expected account/database, prepared owner/epoch, exact PreparedOrder/key/client ID, limit/DAY contract, readiness fingerprint/expiry, policy fingerprint/version/limits, cash budget, fee bound and deadline |
| `binding.payload_fingerprint` / `binding.fingerprint` | Canonical typed payload identity / complete scope identity; integrity claims, not capabilities |
| `CoordinationApproval` | Explicit registered operator, unique nonce, complete binding fingerprint, current owner epoch, issue/expiry and `offline_single_limit_day_buy` scope |
| `prepare(request, evidence, policy, key)` | PreparationResult containing binding or fixed-code blocked/error report; exact duplicate returns existing binding, changed payload/evidence/policy/key conflicts |
| `authorize(binding, approval)` | AuthorizationResult containing an issuer-registered opaque FakePermit only after separate consent validation and durable recording |
| `dispatch(binding, permit)` | One simulated attempt through inherited risk/ownership/stop/chronology checks and additional readiness checks; repeated calls only return the prior result |
| `refresh(binding)` | Explicit fake query, never submission; inherited retained-handoff and observation-history rules apply |
| `inspect()` / report `to_json()` | Safe outcome, preparation/permit-record status, transmission, reached/unknown, reservation, quarantine, recovery and Kill Switch; no account/operator/order IDs or nonce |
| `set_kill_switch`, `revoke`, `change_context`, `fence_owner`, `refresh_account` | Explicit audited controls; none automatically grants consent or restores permits |

Creation starts killed. Capture the synthetic zero-inventory readiness claim while
killed, explicitly rearm through `set_kill_switch(False)`, then prepare, authorize
and dispatch as separate operations. Rearming creates no permit. The historical
zero-inventory claim is not silently rewritten after preparation: the only supported
local changes are explicit rearm and this exact coordinator-owned reservation.
All foreign orders, positions, unresolved work or preexisting reserves block.
The actual risk baseline must equal the evidenced cash, supported quote and
minimum of cash/broker buying power/independent spendable cash/policy cash budget.
The existing risk oracle reserves quantity*limit plus the full fee budget once.
The coordinator does not deduct its own reservation a second time or infer
broker-hold overlap. There is no balance import, fill accounting or second ledger.

This first implementation permits **one accepted attempt per database lifetime**,
which is narrower than one active order at a time. It never admits a second key
after terminal broker observations, even a rejection. Full handed-off reservations
remain until a future independently audited accounting/release contract exists.
Only inherited proven-NOT_SENT denial may release an unsent shadow reservation.
Expired preparation requires new evidence; this version does not replace the
bound plan or extend its original expiry. A retained expired binding is inspection
evidence, not permission to create another attempt or discard the database.

### Persistence, gates and recovery

SQLite user_version remains **2**, with a separate strict profile
`offline-single-order-coordination-v1` and operator/deployment header fields.
Old DurableExecutionCore profiles and this profile reject each other's files;
v1/v2 existing readers retain their original profiles. No migration is performed.
The closed codec now explicitly supports the readiness/observation records and
coordination bindings/approvals; unsafe nested inputs are round-trip validated
before START can persist. Unknown fields/types/versions still reject replay.

No new order state machine or storage transaction implementation is introduced.
A private subclass extends the existing complete checkpoint with the exact
request/evidence/policy, dated report, binding and scoped approval. Preparation
PREPARED atomically commits these references, order/key/client ID and reservations.
Authorization DONE commits consent consumption, handle registration and full scope
before returning the in-process permit. Dispatch PREPARED is a separate declaration
before handoff. The existing BROKER/DONE/interruption replay commits remain the
only path for observations and recovery; SQLite and the transport are not atomic.

The fake adapter has two narrow default-preserving seams: a preparation check
before risk acceptance, and a last-chance check after dispatch locks and SQLite
latency. The profile re-evaluates readiness and context, then samples the simulation
clock again after calendar/evidence work. Final expiry, scope, operator/owner epoch,
policy/session, stop and inherited permit checks precede the existing sent-list
append. Lock order remains writer -> transport -> adapter -> authority. Stop,
revocation and context changes latch before waiting for the writer. An admission
already handed off cannot be recalled. Process suspension between a clock read
and handoff is not a zero-width physical guarantee or a real broker clock contract.

| Crash window | Restart result |
| --- | --- |
| A: before accepted PREPARED | No accepted binding/reservation; no transport reached |
| B: accepted preparation, no dispatch declaration | Binding/key and full reservation survive; definitely no dispatch yet; Kill ON, old permits invalid |
| C: dispatch declaration, before handoff | POTENTIALLY_SENT; full reservation, no retry; declaration is not proof of actual sending |
| D: fake acceptance, response not persisted | Same conservative uncertainty; only explicit inherited query recovery with supported handoff evidence |
| E: BROKER committed, validation/DONE interrupted | Revalidate captured safe response; confirm coherent data or quarantine; no fabricated acknowledgement |
| F: partial-fill/cancel persistence interrupted | Replay/revalidate captured evidence without booking it twice; retain full original cash/fee reserve |
| G: unresolved/contradictory restart | Sticky quarantine, Kill ON, no new consent-based dispatch or automatic resubmission |

Every open advances the owner epoch, invalidates all old handles and requires a
compatible fresh synthetic baseline plus explicit rearm. A never-dispatched prepared
order can receive a new nonce/epoch-scoped permit only while its **original**
readiness evidence remains valid. `refresh_account()` is the inherited same-balance
freshness renewal, not authenticated broker reconciliation; fills/protocol faults
still block it. Queries and MATCHED/READY reports do not rearm or issue permits.
If the broker/receipt was lost, unsupported uncertainty remains quarantined.

Reports are frozen observations, not authorization tokens. `permit_issued_in_process`
describes registry issuance, not an assertion of current expiry/dispatch validity.
POTENTIALLY_SENT may have `transport_reached=None`. On a failed commit, reports
mark preparation durability unknown, withhold volatile confirmation and conservatively
retain the full reservation bound; reopening is required for persisted truth.
Database failures/corruption fence the process. Ordinary local SQLite/filesystem
durability is tested; power loss, hostile same-user mutation, NFS, real broker
idempotency and cross-host ownership remain unverified. Real first-order execution
still needs separately reviewed acquisition/authentication, external transport,
query/recovery and operator runbook. This phase enables none of those capabilities.

## B3-D2: offline evidence and readiness

`paper.readiness.assess_readiness(request, evidence, policy, evaluated_at=...)`
is a deterministic assessment of explicitly supplied claims. It takes no core,
database, transport, credential, clock callback or reconciliation report. It does
not acquire data, submit/cancel orders, update reservations, import balances or
change Kill Switch. A shared pure `risk.check_projection()` contains the existing
exposure arithmetic; `OfflinePaperCore` retains its original initialization,
freshness, sequence, lifecycle and stop guards. There is no new financial ledger.

| Outcome | Scoped meaning |
| --- | --- |
| READY_FOR_FUTURE_AUTHORIZATION | All supported predicates passed for these exact inputs and time; no permission to dispatch |
| BLOCKED | A known restriction, stale input, incomplete acquisition, unsupported scope or risk limit prevents readiness |
| INDETERMINATE | Required evidence, provenance, completion or supported semantics are missing/unknown |
| ERROR | Malformed or contradictory inputs invalidate the assessment |

Priority is ERROR > BLOCKED > INDETERMINATE > READY. No positive finding survives
an invalid assessment. Missing fields do not suppress independently known facts:
an unknown inventory-completeness flag plus a known cash reserve retains both
INDETERMINATE/missing and BLOCKED/overlap findings. The same applies to known
unresolved work, restrictions, quote quality and attributable financial facts.
Comparisons requiring unknown currency or semantics are not manufactured.
`ReadinessReport` is frozen, deterministic and deliberately
cannot be used as a truth-value authorization check. Its JSON contains fixed codes,
policy version, evaluation/expiry times, evidence kind and a SHA-256 context
fingerprint, not raw account IDs, orders, balances or quote data. The fingerprint
uses the existing reconciliation type-preserving encoding and binds the entire
request, policy and evidence, including capture hashes, scope, provenance and local
revision. Exact captured Decimal representations remain distinct fingerprints.
It establishes input identity/integrity, not vendor authenticity or market truth.

### Explicit input contracts

All fields must be supplied. Supported unknown optional values are explicit None;
they cannot silently become zero, empty inventory, current timestamps or valid
provenance. Frozen records revalidate nested existing models during assessment.

| Record | Required content for the initial READY scope |
| --- | --- |
| ReadinessRequest | Expected canonical account UUID; existing OrderIntent; exact simple limit/day, extended_hours=false; explicit UTC deadline; BUY only |
| ReadinessPolicy | Version, existing PaperLimits, unlevered cash budget, quote age, collection span, readiness TTL, pre-close buffer, approved quote provider/feed, fee/funds reference and explicit non-atomic policy acceptance |
| EvidenceStamp | Synthetic or imported-unverified kind; provider, reference, UTC acquisition interval and captured-artifact SHA-256 |
| BrokerCapture | Existing Observation with endpoint-specific validated records, matching acquisition interval and explicit completion assertion |
| AssetEvidence | Exact symbol/security UUID, active/tradable US equity, USD and reviewed price increment; no assumed mapping from absent asset API fields |
| QuotationEvidence | Exact symbol, positive bid/ask, quote event time, SIP feed, non-delayed unadjusted current-quote semantics and approved market-data provenance |
| SessionEvidence | Dated regular-session open/close, broker-open claim, provenance, explicit observed_at and SessionClockBasis; XNYS validates both observation and evaluation times |
| FeeEvidence | Explicit USD nonnegative total-charge upper bound within the intent's fee budget, with the policy-approved source reference; never an inferred realized zero fee |
| FundsEvidence | Matching account and supported settled/unlevered spendable-cash amount; separately attributed and policy-bound; never copied from cash or margin buying power without evidence |
| LocalReadinessEvidence | Matching account/revision, complete inventory/recovery, Kill Switch ON, empty outstanding/unresolved/adjustment IDs and explicitly zero cash/fee/share reservations |

These are public evidence claims, not unforgeable evidence or capabilities.
SYNTHETIC inputs can satisfy predicates only as a simulation. IMPORTED_UNVERIFIED
inputs remain unauthenticated even if their fields are coherent. JSON always
preserves that limitation. A future trusted acquisition/authorization layer must
establish provenance independently; renaming a provider or constructing a READY
report cannot authorize the existing Fake adapter or any later Paper transport.
No existing read-only endpoint allowlist or historical admission gate is expanded.

### Scope, freshness and financial assumptions

Only a flat account with no broker open orders or local outstanding work is
supported. The broker query must be OPEN with no symbols, side or time filters and
explicitly completed traversal. Partial/unknown pagination never proves no orders.
Duplicates/conflicting IDs, invalid endpoint record types and terminal records in
an OPEN query are errors. Any position, open order, unresolved local submission,
pending adjustment or nonzero reservation blocks readiness. There is no terminal
reservation release or netting logic here. Missing local inventory is not empty.

For that scope, available headroom is the minimum of broker cash, buying power,
separately evidenced spendable cash and the explicit policy cash budget. No local
reserve is deducted a second time: nonzero reserves make the scope unsupported.
The existing projection uses quantity*max(ask,limit) for order/exposure limits,
quantity*limit plus the whole intent fee budget for cash, and its existing
post-fee/no-leverage equity floor. Quiescent flat equity is the observed cash.
For an authored example, two shares at limit 100 with fee budget 1 require 201;
200.99 headroom blocks. These numbers are synthetic tests, not authorized limits.
Rebates, unknown charges, tax/settlement adjustments and balance synchronization
are not modeled. Missing/unsupported evidence stays indeterminate or blocked.

Acquisition freshness is measured from the start, not completion. Individual
retrieval times must lie in their intervals; future captures/quotes are invalid.
Quote age is independently bounded. Collection span must fit the explicit budget,
and order/position account brackets must match the account capture hash. Changed
or absent brackets block. Policy must explicitly accept this bounded non-atomic
scope; equal hashes still cannot prove absence of hidden intermediate activity.
Broker and local clocks are not treated as perfectly synchronized execution clocks.

### Session observation time (audit remediation)

`SessionEvidence.observed_at` and `clock_basis` are required constructor arguments;
unknown values must explicitly be None. No observation instant is inferred from
evaluation time, capture completion or an unreviewed vendor timestamp.
`SessionClockBasis.ACQUISITION_UTC` asserts that the state observation is attributable
to the acquisition clock and lies in the closed interval [started_at, completed_at].
Offset-aware representations compare as instants. This is a supplied clock-basis
claim, not authentication, measured vendor clock skew or an execution-clock guarantee.
An unconverted/uncertain vendor clock uses UNVERIFIED and cannot support READY.

| Evidence situation | Session finding |
| --- | --- |
| Stable acquisition interval; open-state claim contradicts XNYS at observed_at | BLOCKED |
| Interval crosses open/close (start < boundary <= end), including early close, or a New York date boundary | INDETERMINATE/session observation time ambiguous |
| Missing observation instant, capture interval or clock basis; UNVERIFIED clock | INDETERMINATE |
| Acquisition-clock observation outside its capture interval; contradictory supplied schedule | ERROR |
| Evaluation outside the eligible session, explicit closed-state claim, or invalid deadline | BLOCKED independently of observation ambiguity |

Calendar open is inclusive and close exclusive. A capture beginning exactly at
open can pass; one beginning before and ending exactly at open is ambiguous.
Even a nominated observation at open does not establish stable acquisition across
that transition. Current-session eligibility is checked separately against XNYS;
evaluation after open never repairs a contradictory pre-open observation.
Holiday, DST and early-close schedules use the configured XNYS calendar. Findings
are accumulated before precedence is applied, so a closed evaluation can yield
BLOCKED while retaining a transition-ambiguity finding. Quote freshness and
pre-open quote restrictions are independent and the original expiry bounds remain.

The context fingerprint domain is now paper-readiness-v2 and includes both new
session fields. Old reports require reevaluation with explicit session-time inputs;
there is no implicit timestamp upgrade. Report JSON layout remains schema version 1;
no SQLite schema or stored execution evidence is migrated.

Readiness expires at the earliest of policy TTL, request deadline, each evidence
start plus maximum age, quote time plus quote maximum age, and XNYS close minus
the explicit buffer. The request deadline cannot exceed that cutoff. Startup,
holiday/weekend, pre-open/after-cutoff, a false broker-open claim or contradictory
calendar fields cannot pass. `readiness_is_current(report, request, evidence,
policy, evaluated_at=...)` rejects clock rollback, original expiry or any changed
input/policy fingerprint and reevaluates current predicates. It is still no permit.

The next phase must independently audit acquisition binding, external order/cash/
fee semantics, persistent execution ownership and a separate authorization issuer.
This phase supplies no real HTTP parser/lookup, trusted raw-capture verifier,
SQLite changes, operator consent, transport, broker reconciliation completion or
actual Paper-order permission. Existing offline/core behavior and tests remain.

## Phase 3B-B3-C: durable offline execution coordination

`paper.DurableExecutionCore` combines the audited fake adapter with the existing
SQLite `StateStore`, typed codec, and `DurablePaperCore` checkpoint representation.
It **does not** call `DurablePaperCore.submit()` and then submit the order again.
There is one reservation/risk oracle: the adapter's existing `OfflinePaperCore`
and concrete `MockBroker`. The Mock acknowledgement used by this private oracle
is not evidence that the separate fake execution transport accepted anything.
No second ledger, fill settlement, balance importer or broker HTTP client is added.

### Public contract and registration

| Interface | Contract |
| --- | --- |
| `ExecutionBinding.new(path, account_uuid)` | Operator-retained synthetic database UUID, canonical path and account binding; retain it separately and supply it on open |
| `DurableExecutionCore.create(path, binding=..., account=..., limits=..., policy_version=..., session=..., clock=..., transport=...)` | New SQLite file, explicit synthetic inputs, exact concrete fake transport only; starts killed |
| `DurableExecutionCore.open(path, binding=..., clock=..., transport=...)` | Validate schema, hashes, full deterministic replay and materialized reservations; never query or dispatch to the supplied transport during open; invalidate authorizations and require fresh input |
| `prepare(intent, key)` / `authorize(order, approval)` / `dispatch(order, permit)` | Existing risk, stable identity, scoped opaque consent and last-chance gate; acceptance and consent records are durable before returning |
| `refresh(order)` | Explicit fake query only; never submit, clear Kill Switch or release a handed-off reservation |
| `refresh_account(account)` | Freshness renewal with increasing revision and correct Mock sequence; cash, buying power and holdings must equal the prior baseline; no possible fills/protocol faults allowed |
| `set_kill_switch(...)`, `revoke(permit)`, `change_context(...)`, `fence_owner()` | Serialized durable controls; stop/revocation/context/owner requests latch before waiting for the writer; pending stops prevent rearm |
| `orders`, `result(order)`, `reservation(order)`, `recovery_required`, `audit_json()` | Immutable views and safe diagnostic codes; `trading_authorized` remains false |

Binding is a **trusted operator assumption**, not an unforgeable account capability.
Open rejects symlink/changed paths and mismatched database/account registrations.
The existing lifetime file lease excludes cooperating processes on the same
canonical database. It does not exclude independently created databases or new
registrations for the same account. Unmodified copies at another path are rejected;
whole-file rollback at the original path cannot be detected without an independent
non-rollback watermark. Restored backups, independently copied/edited registrations,
multi-host operation and parallel account owners are unsupported and must not be
used. There is no automatic clone takeover, registration discovery or live mode.

### Transactions and replay

SQLite **user_version 2**, profile `offline-fake-execution-v1`, deliberately rejects
legacy `DurablePaperCore` v1 files; v1 continues to use its original code path and
encoding. No automatic migration is provided. Both profiles use the existing
header, hash-linked journal, checkpoint and unique-key order tables. Each append
atomically commits its journal record, exact checkpoint, order identities and
financial reservations using `BEGIN IMMEDIATE`, rollback journaling and
`synchronous=FULL`. These are ordinary local-filesystem guarantees, not verified
power-loss/NFS guarantees or authenticated evidence against a malicious local user.

The journal uses existing START / PREPARED / BROKER / DONE / INTERRUPTED kinds.
START identifies the operation; the surrounding operation determines PREPARED's
meaning. For `prepare`, PREPARED commits accepted intent/key/client identity and
reservations. For `dispatch`, PREPARED commits a consumed dispatch attempt before
any fake handoff. A dispatch PREPARED alone means **POTENTIALLY_SENT on recovery**,
even if a live test later demonstrates that no send occurred. Live proven denial
records NOT_SENT and releases only the unsent shadow reservation in DONE. A crash
before that DONE cannot inherit the volatile release.

BROKER preserves a structurally safe raw synthetic response, acquisition/validation
clock and pre-validation checkpoint. Invalid arbitrary objects use a fixed malformed
outcome, encoded explicitly as `{"kind":"malformed-response","version":1}` in
the response field. This closed tag cannot be a typed broker observation. Unknown
tags/versions, extra fields and other response types are corrupt records, even if
their hashes match. The arbitrary malformed response body is never persisted.
Existing schema-v2 `None` malformed markers remain readable; the original journal
bytes/hashes are preserved and only their outcome meaning is compared during
replay. Downgrading to a reader that predates the explicit encoding is unsupported.
Neither encoding authorizes default fake acceptance or a fabricated final state.

An interrupted malformed response recovers as MALFORMED/POTENTIALLY_SENT, retaining
the existing identity/key, full reservations and sticky quarantine. Its inherited
validator returns before reading a clock, so interrupted replay queues a validation
timestamp only for a typed observation that is not already quarantined. Repairs
are journaled and survive further restarts; an interrupted repair commit can be
retried by opening the database, without resubmitting the order. Schema, hash,
checkpoint and typed-outcome corruption still reject open rather than repairing
untrusted storage. DONE binds the validated result and post-state. Unverified/contradictory
typed observations remain in the journal; the adapter separately retains its
consistent-history tuple and sticky quarantine. Full replay executes the same
risk/lifecycle/authorization validation against a **private playback fake** and
compares every checkpoint, result, clock/control trace and order row. It never
submits to or reconstructs the caller's external fake broker as a recovered broker.
An interrupted operation is conservatively repaired and the repair is journaled.
Missing/invalid/incompatible records, mismatches or storage errors fail closed.

There is no transaction across SQLite and the fake transport. Journal commits occur
before transport and after observation. All possibly blocking dispatch locks are
acquired before the durable dispatch barrier; the inherited final clock, expiry,
owner, policy, session, freshness and stop checks run **after** that SQLite commit.
The existing sent-list append remains the fake handoff boundary. A stop admitted
first denies handoff; a stop after admission cannot recall the request. This is not
a guarantee against process suspension between a final clock read and handoff.
Lock order is coordinator writer -> fake transport -> adapter gate -> authority;
the small stop-control lock never waits for the writer. Public controls only latch
before writer acquisition, and no public operation acquires these locks in reverse.

### Crash-window matrix

| Window | Durable evidence / restart outcome | Reservations and recovery |
| --- | --- | --- |
| A: before acceptance commits | No accepted key; incomplete START discarded | No reservation; fresh input, new consent and explicit rearm required |
| B: after acceptance, before dispatch preparation | Accepted PREPARED/key survives; no dispatch claim | Full reservation; new consent after restart, no automatic dispatch |
| C: after dispatch PREPARED, before handoff | Claimed attempt becomes POTENTIALLY_SENT | Full reservation, no retry; absence from a query cannot prove NOT_SENT |
| D: fake broker accepted, response not recorded | Same conservative uncertainty | Same identity, full reservation; explicit query with retained simulated handoff evidence only |
| E: response committed, confirmation unfinished | Revalidate captured response; persist repair | Confirm only coherent identity/economics/clock evidence; malformed/uncertain stays fenced |
| F: partial-fill/cancel observation persistence interrupted | Replay committed observations; revalidate committed raw response; a query interrupted before evidence commit retains prior facts but becomes uncertain | No double application and no release; partial/terminal activity still needs a compatible balance-import contract |
| G: unresolved/contradictory evidence at restart | Uncertainty/quarantine survives; unsupported replacement remains isolated | Kill ON, no new submission, no blind retry |

An uncertain attempt lacking a durable exact handoff timestamp cannot be made
confirmed using a caller's status label. `refresh()` can recover that timestamp
only from the retained concrete fake transport's actual matching sent-list entry.
If the fake broker was lost with the process, this evidence is unavailable:
refresh stays uncertain without querying/resending. If an exact handoff was
already durable, a new authored query can resolve an ordinary lost response.
These are simulation evidence rules, not real broker timestamp or reconciliation
guarantees. A future external broker requires a reviewed query/identity/clock and
durable evidence contract, not fabricated sent-list records.

### Restart, accounting and limits

Every open advances the local incarnation, kills submissions, invalidates all old
opaque permits and preserves consumed consent IDs. It requires compatible fresh
account/quote inputs plus explicit operator rearm and new consent. A query never
does these steps automatically, and a scoped reconciliation MATCHED is never input
to this authorization path. An unresolved dispatch cannot be authorized again.

All handed-off cash/share/fee reservations remain at their full original bound,
including terminal observations. Possible fills, unknown/replacement states and
contradictions block further preparation. There is deliberately no automatic
cash/position mutation or terminal-reservation release: those need a reviewed
balance/fee reconciliation importer. For example, partial gross amounts 99.123456
and 99.765432 sum exactly to 198.888888; fee totals remain exact Decimals. Observing
these cumulative amounts does not debit a second ledger or create available cash.
Supported unchanged-balance zero-fill recovery can explicitly resume under the
original conservative reservations. Rebates, corrections and reordered cumulative
status snapshots remain unsupported as in B3-B.

Remaining limits: local trusted single-instance ownership; no remote exactly-once
promise; no broker-side idempotency; no independent authenticity from SHA-256;
full replay/checkpoints grow with history and codec records are capped at 16 MB.
No compaction, ledger importer or automatic release is implemented. B3-D must audit
both incomplete-command reducers and normal replay, crash/stop interleavings,
clock traces, profile isolation, copied-state assumptions and receipt recovery.
B3-E remains blocked: no network execution transport or real Paper authorization
exists in B3-C.

## Phase 3B-B3-B: isolated fake execution experiment

`paper.fake_execution.FakeExecutionAdapter` implements the offline subset of the
approved [execution design](PAPER_EXECUTION_DESIGN.md). It is an in-memory test
foundation, separate from `OfflinePaperCore`, `DurablePaperCore`, the public paper
package exports, SQLite, the GET-only client and all historical admission gates.
No CLI, HTTP client, URL/credential argument, network transport factory, broker
submission/cancellation method or automatic network conversion is added.

### Interfaces and evidence

| Interface | Implemented contract |
| --- | --- |
| `FakeOwnershipAuthority.claim(...)` | Explicit synthetic account/database/owner/epoch/expiry registration; only `simulated_single_instance` mode is supported |
| `FakeExecutionAdapter(..., transport=FakeExecutionTransport(...))` | Exact concrete types, fixed in-memory transport and injected clock; starts killed |
| `set_kill_switch(False/True)` | Explicit simulated rearming / priority stop; never cancels a remote order |
| `prepare(OrderIntent, key)` | Stable synthetic order/client IDs and a private reservation/risk decision from existing core logic; same key returns the same preparation, changed intent conflicts |
| `authorize(prepared, OperatorApproval(...))` | Account/order/intent digest/policy/session/expiry/consent binding; returns an identity-owned `FakePermit`, not a transferable serialized Boolean |
| `dispatch(prepared, permit)` | One volatile attempt claim, optional bounded test pause, last-chance gate, at most one fake send; repeated calls return the recorded result or reject an in-progress duplicate |
| `refresh(prepared)` | Read scripted cumulative evidence / resolve a simulated lost response, never send again or rearm |
| `reservation(prepared)` / `audit_json()` | Immutable conservative reservations / fixed safe diagnostic codes and times; no automatic file output |

Types in `fake_models.py` include `SessionWindow`, `OperatorApproval`,
`PreparedOrder`, identity-only `FakePermit`, `FakeObservation`, `DispatchResult`,
`DispatchOutcome`, `Transmission`, `Lifecycle` and `Reservation`. `intent_digest()`
reuses the typed financial codec. `SessionWindow` is an authored synthetic interval,
not an authenticated XNYS/broker clock. The immutable `PaperLimits`, `AccountState`,
quotes and risk inputs are explicit caller-authored simulation data. Reconciliation
reports, source labels and constructed/rehydrated permit/preparation lookalikes
are not authority. All results and diagnostic JSON have `trading_authorized=False`.

The fake transport accepts only scripted `FakeStep` replies, concrete `FakePause`
barriers and built-in failure enums. It has no configurable method/origin/path.
Responses are typed cumulative `FakeObservation` facts, not HTTP/JSON responses;
bytes/dicts/strings are malformed, not parsed into trusted evidence. No runtime
credential redactor is necessary to send nothing: credentials are not an accepted
input. Diagnostic output never echoes response bodies, exception text or private
identifiers. Scripts/private records remain inspectable by trusted test code;
this is not protection against hostile same-process mutation.

### Authorization, concurrency and exact dispatch boundary

The private risk oracle is a fresh `OfflinePaperCore(MockBroker(), ...)` owned by
this adapter, not an existing production session. Its normal audited `submit()`
computes risk and reserves pending orders during preparation. The shadow mock
acknowledgment does not mean the fake external request was sent. This reuses
per-order/symbol/gross caps, no-leverage equity floor, cash/fee and owned-share
checks without copying their financial calculations. Limits and input quotes stay
fixed for this experiment; `change_context()` changes policy/session bindings,
not risk caps or a broker balance. No remote fills are imported into the oracle.

A gate serializes adapter operations. Dispatch claims an attempt in memory, waits
at any setup pause outside that gate, then acquires locks in this order:
**transport -> adapter gate -> simulated authority**. While transport is occupied,
dispatch does not hold the adapter gate: revocation, stop and context changes can
complete before dispatch proceeds. Construction uses transport -> authority;
refresh uses transport -> adapter gate. No path holds the adapter gate or authority
while subsequently waiting to acquire transport for the first time.
**After all dispatch locks are acquired**, read the clock again and validate the
current policy/session, account/quote age, consent expiry, owner expiry, private
risk/reservation revision, permit revocation and Kill Switch/stop-request latch.
The linearization point is appending the fixed request to the concrete transport's
private sent-request list. Its internal RLock re-entry cannot block the owning
thread after the final check. The transport, gate and authority locks cover that
operation and bounded fake emission. Stop requests announce a priority latch before
waiting for the gate; rearming cannot erase a queued stop. Stops winning the gate prevent send;
handoffs winning it may already be accepted, and later stops cannot recall them.
Pending activation is distinguishable from completed activation.

Preparing a new reservation or changing policy/session/switch invalidates older
grant revisions. Consent IDs are one-use within this instance; callers need a new
explicit approval for an unclaimed preparation after a revision change. A consumed
attempt is never reissued. Public construction, copying a permit/preparation or
passing MATCHED is rejected by type and private identity membership checks.
No local mechanism claims zero delay between a clock read and physical networking;
there is no physical networking in B3-B.

### Simulated event clock and chronology

Each claimed attempt records a private `handoff_at`, using the same injected UTC
clock sample as `FakeRequest.at` immediately before the sent-list append. This is
the local admission timestamp; it does not promise zero elapsed CPU/scheduler time
between sampling and append, or completion before consent expiry after admission.
All blocking dispatch locks precede that sample. Expiry, owner/session deadlines,
snapshot freshness and stop/revocation changes during lock waiting are checked
again. A request already handed off remains potentially sent when consent expires
or is revoked later; it cannot be rolled back or automatically retried.

`FakeObservation.clock_domain` is typed `FakeClockDomain`. Its default `SHARED`
means the synthetic fixture author asserts that observation times use the adapter's
injected simulation clock; it is not independent clock verification. Initial
acknowledgments and every later observation, including query recovery, must satisfy
`prepared_at <= handoff_at <= occurred_at <= observation_time`. Existing per-order
event monotonicity, uniqueness, lifecycle, quantity and monetary checks still apply.
An event before handoff is malformed, keeps full reservations and fences the
instance; it is never a trusted broker confirmation.

Python datetime timestamps are compared exactly at microsecond precision. Equal
handoff/event times and later times are valid; even a one-microsecond negative
offset is not rounded away. No timestamp parsing, nanosecond conversion or clock
skew tolerance is introduced. Fixtures with unrelated clocks, unknown skew or
coarse timestamps that cannot establish ordering must explicitly use `UNVERIFIED`.
Such evidence returns UNCERTAIN/POTENTIALLY_SENT, retains reservations and leaves
the switch ON. It cannot confirm chronology merely by carrying a UTC offset.
Unknown clock alignment does not excuse identity, lifecycle, quantity or financial
contradictions; those still produce a malformed response and quarantine.
Later coherent shared-clock evidence can resolve uncertainty through `refresh()`,
without resubmission or automatic rearming. No real broker clock is supported.

### Retained uncertain evidence and recovery scope

Each order keeps an in-memory tuple of structurally valid, identity-bound and
mutually consistent cumulative observations, including `UNVERIFIED` observations.
The latest observation is not necessarily clock-verified. Retention never changes
an original clock label or event time. Broker IDs and event IDs are bound before
clock-only uncertainty is returned; exact duplicates are no-ops, and changing a
clock label or payload under the same event ID is a protocol contradiction.

Every new observation must respect all retained quantity, known gross-notional
and nonnegative-fee constraints, using exact Decimal arithmetic. Values cannot
regress or disappear; unchanged filled quantity cannot add a second charge or
change known notional. Incremental gross amounts must respect the original limit.
These are cumulative status snapshots in arrival order, not distinct execution
fills. Stale-query rollback, rebates and execution corrections are unsupported
and fail closed rather than overwrite evidence. Latest effective lifecycle rules
still enforce terminality and sticky pending cancellation until explicit rejection
or a supported terminal outcome. Shared-clock event times also respect every
prior shared-clock anchor; unrelated clock timestamps are retained but not compared
as synchronized wall clocks.

Possible fills or terminal observations require a new compatible balance baseline
even if their clock is unverified. This phase has no such import API. Replacements
and unknown statuses quarantine the order regardless of clock labels. A protocol
contradiction or unsupported lifecycle sets a persistent per-order quarantine as
well as the session fault: subsequent queries cannot relabel that order confirmed
or erase its fault reason, including empty/failed queries. Invalid contradictory
inputs are not appended to the consistent-history tuple; retained earlier evidence
and the sticky quarantine cannot be cleared by later plausible responses.

Supported recovery remains narrow: a lost response can be resolved through the
known-ID fake query, and clock-only uncertainty can receive a **new**, coherent
shared-clock observation with matching identities, nonregressing cumulative facts
and valid lifecycle/time evidence. This confirms only the new observation, not
the old event's clock. Previously missing amount/fee fields can become known;
no missing value is invented as zero. A coherent zero-fill OPEN observation can
permit later explicit rearming under normal freshness/authorization checks.
Partial/terminal activity still blocks rearming until a balance baseline exists;
pending cancellation stays blocked until supported resolution. Protocol and
unsupported-state quarantine has no recovery interface in B3-B. No query disables
the Kill Switch, grants operator consent, releases a handed-off reservation or
retries an order. These tuples/flags are neither durable recovery nor a replay log.

Results distinguish NOT_SENT, POTENTIALLY_SENT and BROKER_CONFIRMED, where the last
means a validated **synthetic** broker observation. Pre-handoff denial can cancel
only this adapter's unsent shadow reservation. Any exception after handoff retains
uncertainty, including exceptions whose type is also used for local validation.
Timeout/connection failures never retry. A scripted acceptance followed by timeout
can be resolved by `refresh()` without another send; missing observations remain
uncertain. Resolution leaves the switch ON until deliberate rearming with fresh
inputs. Protocol/unsupported-state faults stay fenced for the instance.

### Lifecycle and conservative reservation policy

`accepted/new` project to OPEN; partial/filled, pending_cancel/canceled,
expired/rejected retain their distinct lifecycle meanings. Replacements and unknown
states are unsupported and fence new orders. Cumulative quantities, gross notional
and known nonnegative fees cannot regress. Known notional deltas must respect the
whole-share minimum tick and request limit. IDs, event uniqueness, timestamps,
quantity/status coherence and exact request fields are revalidated. Duplicate
observations are no-ops; changed payload under an existing event ID is malformed.

Pending cancellation is sticky across intervening partial updates unless explicit
synthetic cancel-rejection evidence resolves it; fills may complete during cancel.
Cancel requests, stale expiry or a successful query alone never release funds.
Late contradictory terminal events quarantine the session instead of silently
booking/dropping them. Fees/notional can remain unknown; they are not invented as
zero or treated as execution-level detail. No financial ledger or P&L is updated.

**All handed-off orders retain their original full cash/share/fee reservations**,
even after confirmed rejection or another terminal observation. Partial fills and
terminal states require a new compatible balance baseline; this experiment has no
such import/release/recovery API and therefore blocks new submissions. Pending
cancel and uncertain outcomes also stop new work. This is intentionally conservative
and may reject feasible orders. For example, two shares at limit 100 and fee bound
1 retain cash 200 and fee reserve 1 after a one-share fill at 99 with fee .10;
those diagnostic reservations are not claimed as exact broker buying power.
Only a positively unsent denial can release its shadow preparation in memory.

### Ownership, restart and B3-C prerequisites

One shared `FakeOwnershipAuthority` object serializes cooperating registrations.
Conflicting owner/database claims fence the existing owner as well as the new one;
forged/stale token copies fail identity checks. Copies/restores/multi-host modes are
explicitly rejected, transport/owner reattachment is rejected, and lease expiry
does not permit takeover. These are **process-local simulation guarantees only**.
Independent authority objects cannot detect one another. There is no file lock,
account-wide fencing, independent epoch watermark, database copy detection, durable
idempotency or crash recovery. Creating a new object/process is a new synthetic
experiment, never a valid recovery procedure for real broker activity. No execution
deployment mode is supported, including an authenticated Paper-only mode.

B3-C requires a separately reviewed backend/schema and independent account
registration protocol, durable intent/key/consent/reservation/attempt atomicity,
crash-window tests, known-ID recovery, fill/fee/balance alignment and safe reservation
transfer. The existing SQLite v1/Mock replay must remain unchanged. Full broker
status/correction semantics, authenticated quotes/assets/session evidence, non-atomic
account consistency and actual runtime transport review remain later prerequisites.
Safe diagnostics here are not a durable/replayable execution journal. No network
adapter can be attached without new reviewed code; these tests grant no permission
for B3-C or a real Paper order.

Phase 3B-B3-A adds the [controlled Paper execution design](PAPER_EXECUTION_DESIGN.md).
Its authorization types, dispatch phases, crash matrix and B3-B/C/D/E gates are
proposed contracts only. This milestone changes documentation, not runtime behavior;
it grants no write capability or permission for a first Paper order. Existing
Mock execution, GET-only observations and read-only reconciliation remain as below.

The architecture audit remediation defines a last-chance transport handoff gate,
NOT_SENT versus potentially sent outcomes, explicit broker lifecycle projection
(including pending cancellation and expiry), and a design failure matrix. Preparation
or a dispatch journal marker never bypasses expiry, session or Kill Switch checks.
Account ownership is separately registered: local database locks do not fence
copies or other hosts. Until stronger fencing is validated, future operation is
restricted to reviewed manual single-instance assumptions; copied/restored or
ambiguous ownership stays blocked. These are future acceptance requirements only.

The Phase 3A/3B-A execution core remains an offline foundation. Only the concrete
`MockBroker` is enabled for execution. Its interfaces have no network transport,
credential loader, broker URL, SDK, live mode or automatic fallback. The separate
Phase 3B-B1 observation client below can only read a fixed Paper API origin and
cannot be attached as an execution broker. Caller-provided quotes/accounts remain simulation
inputs, not authenticated market observations. No real-money order is possible
through the supplied implementation. Arbitrary hostile Python/in-process mutation
is not sandboxed by type checks.

## Phase 3B-B1: read-only Paper observations

`paper.alpaca_readonly.AlpacaPaperReadOnly` is separate from `Broker`,
`OfflinePaperCore`, `DurablePaperCore` and SQLite. It exposes `read_account()`,
`read_orders(OrdersQuery(...))` and `read_positions()`. It does not submit, modify,
cancel or liquidate orders. It has no polling loop, credential discovery, report
writer, automatic account-state conversion or reconciliation. A separate manually
opted-in smoke CLI is described below.
The historical execution admission gates are unchanged.

### Manual read-only smoke CLI

First-time operators who only know the Dashboard account number can establish a
local UUID pin using the separate bootstrap below. This does not remove the smoke
adapter's expected-UUID check.

Run from the repository root with the existing locked environment. The default
command loads no credentials, constructs no client and makes no requests:

```sh
PYTHONPATH=src uv run --offline --no-sync python -m alphaforge.paper.readonly_smoke
```

Only a later, separately authorized manual invocation should enable network reads:

```sh
PYTHONPATH=src uv run --offline --no-sync python -m alphaforge.paper.readonly_smoke \
  --allow-paper-get \
  --paper-host paper-api.alpaca.markets \
  --expected-account-id '<independently obtained Paper account UUID>'
```

Replace the placeholder with an independently obtained Paper account UUID, never
with an identity inferred from the response being tested. Shell history/process
arguments may retain this operator-supplied UUID; stdout/stderr redact it. The
host must exactly match the literal hostname, without a scheme, port or path.
Flag abbreviations are disabled. Invalid opt-in arguments fail before credentials
are loaded. `uv --offline` controls dependency access; `--allow-paper-get` is the
separate application network gate. No authenticated smoke invocation was performed
during implementation.

After all opt-in checks, the entry point calls only the existing approved
`verification.alpaca.load_credentials()` mechanism: named assignments in the
ignored, untracked local project `.env`, without shell evaluation. It does not
accept credentials as CLI arguments, discover credentials or provide alternate
configuration paths. Use only credentials independently confirmed as belonging to
the intended Paper account. The entry point delegates every request and all data
validation to `AlpacaPaperReadOnly`; it never implements HTTP or broker writes.

It reads account, orders and positions in that order, stopping on the first error.
Identity checks around order/position reads add account GETs. All three may be
non-atomic observations of different moments. Existing limits (500 orders/page,
10 pages, bounded socket timeouts, no retries) remain in effect. Unsupported
account/order/position representations fail closed under the adapter's documented
subset; this smoke test cannot broaden supported broker data.

Output is one JSON summary containing only authored operation/status labels and
booleans. No account/order/asset IDs, balances, symbols, quantities, raw response
bodies, hashes or exception text are printed or written to files. Argument errors
also omit the supplied values. `request_success` means the whole adapter read
returned validated data; on error, the CLI does not infer whether individual HTTP
requests succeeded. `schema_validation=not_confirmed` preserves that uncertainty.
Order `pagination=traversal_exhausted` means bounded API traversal completed, not
proof of complete vendor history. Failed order reads retain `not_confirmed` and
a typed failure category. Prior successful checks remain visible when a later
check fails; the overall status is FAILED. Exit codes are 0 for dry-run/validated
reads, 1 for credential/read failures and 2 for invalid operator arguments.

`reconciled` and `atomic` are always false. There is no report publication,
SQLite access, local order/reservation update, Kill Switch change or execution
authorization. Mocks exercise all automated tests; real authenticated runtime
behavior remains unverified.

### First-use Paper account identity bootstrap

The [official account endpoint](https://docs.alpaca.markets/us/reference/getaccount-1)
is `GET https://paper-api.alpaca.markets/v2/account`. The
[official Python model](https://github.com/alpacahq/alpaca-py/blob/master/alpaca/trading/models.py)
distinguishes the UUID `id` from string `account_number` (documentation consulted
2026-11-08 UTC). A Dashboard number must never be substituted for the API UUID.
Documentation is not evidence that any particular response is genuine.

From the repository root, the bootstrap default is entirely offline: no prompt,
credential loading, identity-directory creation or network connection:

```sh
PYTHONPATH=src uv run --offline --no-sync python -m alphaforge.paper.readonly_bootstrap
```

Only after separate manual authorization, run:

```sh
PYTHONPATH=src uv run --offline --no-sync python -m alphaforge.paper.readonly_bootstrap \
  --allow-account-discovery --paper-host paper-api.alpaca.markets
```

At the hidden terminal prompt, type the **Paper account number independently
displayed in the Dashboard**. It is not a command argument or environment variable
and does not enter shell history; the program never prints it. Lack of a secure
terminal input path fails rather than falling back to echoing input. Only the
supported conservative ASCII alphanumeric subset (1–32 characters) is accepted;
no case conversion, whitespace trimming, numbering-format inference or repair is
performed. This subset is not a vendor guarantee about all account-number formats.

After operator-input and private-directory checks, the existing approved loader
reads the local ignored `.env`. The new frozen `PaperDiscoveryConfig` is a separate
transport capability: it allows **one account GET per invocation** only. It cannot
be passed to `AlpacaPaperReadOnly`, or used for orders/positions. The same audited
TLS connection, literal Paper host, bounded response, no-redirect/no-proxy/no-retry
transport and guarded JSON/credential checks are reused. The normal transport still
requires its expected UUID. No placeholder UUID is supplied to bypass that rule.

Missing/malformed fields, ambiguous JSON, sensitive payloads or an exact account-
number mismatch fail before any UUID is accepted. A canonical, nonzero UUID is
required. Discovery validates identity fields only, not balances, full account
schema, readiness for trading or reconciliation. Success means consistency with
the operator's expected account number over the TLS response; it is **not
independent authentication of broker identity**, proof that a credential is a
Paper-only key, or authorization to execute. Other account fields are discarded.

The sole local record is `.paper-identity/account.json`. The directory is mode
`0700`, the owner-only regular file is `0600`, and both must belong to the current
OS user. Symlinks, hardlinked files, unsupported schemas, duplicate keys, oversized
records and less restrictive modes are rejected. The whole directory is Git
ignored, and the helper checks that the destination is ignored before access.
Publication uses a private temporary file, fsync and an exclusive atomic name
link; an existing pin is never overwritten. A failed write cannot be consumed as
a partial JSON record. No raw response, account number, credential, financial data
or identifier is written to stdout/stderr. Only the UUID, fixed host, schema version
and account-number-match label are retained in the private file.

All cooperating bootstrap, identity-read and cleanup operations acquire the same
nonblocking exclusive `fcntl.flock` on `.paper-identity/.identity.lock`. This stable
regular file is owned by the current user with mode `0600`; links, unsafe modes
and a changed named inode at acquisition are rejected. The lock covers the whole
directory context, including bootstrap's absence check, account GET and publication,
or cleanup's read/check through unlink/fsync. A stale cleanup cannot overlap a new
publication. Contention or lock errors fail closed with fixed configuration
diagnostics, without waiting or automatic retries. An operator may explicitly
retry after the current operation ends. Closing the descriptor or exiting the
process releases the lock; the lock file itself is never removed by these commands.

Use this pin in the existing smoke test, without any identifier in command history:

```sh
PYTHONPATH=src uv run --offline --no-sync python -m alphaforge.paper.readonly_smoke \
  --allow-paper-get --paper-host paper-api.alpaca.markets --use-local-paper-identity
```

This option is mutually exclusive with `--expected-account-id`. The pin is read
and validated before credentials are loaded, then passed as `PaperReadConfig`'s
expected UUID. Every existing account-identity match remains in force. There is
no automatic bootstrap-to-smoke network chain. No first-use authenticated request
was performed during development.

To remove the pin locally without network access or credentials:

```sh
PYTHONPATH=src uv run --offline --no-sync python -m alphaforge.paper.readonly_bootstrap \
  --forget-local-identity
```

The cleanup command removes only the validated private fixed file; it never
contacts a broker, follows a symlink or changes financial state. The ignored
directory and stable lock file remain. Never manually remove/replace the lock
file or directory while any process may be using them: doing so can create separate
lock domains. After an interrupted filesystem operation, `.pending-*`
files are never used as identity pins; inspect/remove leftovers locally without
printing their contents before removing the directory. A pin is local operator
configuration, not signed evidence: a malicious process running as the same OS
user can alter it. POSIX permissions assume a trusted local filesystem and user;
ACLs, root, hostile filesystem behavior, memory zeroization and power-loss
durability are not guaranteed. Advisory lock guarantees require all participating
processes to use this helper and the same stable local filesystem path; NFS,
uncooperative same-user programs and malicious filesystem replacement are outside
the guarantee. Normal publication failures are tested; broad
filesystem failures can prevent cleanup and require operator intervention.

### Configuration and endpoint isolation

The default `AlpacaPaperReadOnly()` is offline. Calls return typed `OFFLINE`
failures without constructing a connection. A future operator must explicitly
provide `PaperReadConfig(enabled=True, credentials=..., account_id=...)`, including
a known expected account UUID. Credentials are in-memory `Credentials` instances
from the existing audited verification code. Only its validators/security guard
are reused; the adapter itself never calls the `.env` loader. Config/credential representations
hide keys, secrets and account IDs. No real credential environment variables/files,
real account or authenticated endpoint was accessed while implementing/testing this phase.

The built-in `PaperHTTPTransport` uses standard-library `HTTPSConnection` to the
literal host `paper-api.alpaca.markets`, port 443, with a default certificate- and
hostname-validating TLS context. There is no base-URL argument, proxy environment
lookup, redirect handler, caller-supplied headers or live-origin fallback.
`ReadRequest` permits only exact `Endpoint` enum values and `GET`, and is checked
again immediately before transport. The only paths are:

| Operation | Request | Meaning |
| --- | --- | --- |
| Account | GET /v2/account | Expected account identity, status, cash, buying power and restriction flags |
| Orders | GET /v2/orders | Explicit open/closed/all selection; ascending ID-cursor traversal |
| Positions | GET /v2/positions | Current open long positions; no closed-position history |

There are no write-method implementations. Connect timeout defaults to 3 seconds;
socket read/write timeout after connection is 10 seconds, both configurable within
(0, 60] seconds. These are socket inactivity limits,
not a hard end-to-end deadline; DNS/system TLS behavior and a slowly progressing
response may exceed them. Bodies are bounded to 2 MiB, including injected fake
responses. Content-Length mismatches/oversize responses fail closed. There are no
automatic retries, including on 429 and 5xx; callers must decide any later read.
Injected transports are trusted application/test code, not an untrusted plugin
sandbox. They must honor the same no-logging/no-forwarding contract.

### Typed observations and validation

`paper.readonly_models` defines immutable `AccountView`, `OrderView`,
`PositionView`, `OrdersQuery`, `PaperReadConfig`, `ReadRequest` and `Observation`.
These views deliberately have no default representation containing private broker
identifiers. Identifiers remain explicitly accessible to authorized callers;
calling `asdict`, logging field values or persisting observations is outside this
library's no-logging guarantee.

Amounts and quantities use exact Decimal parsing, including original JSON number
tokens; no binary float conversion occurs. Values are bounded to 38 digits,
exponents -18 through 18, and nonnegative magnitudes at most 1e18. Required positive
quantities/prices reject zero. NaN, Infinity, negative balances, fractional-exponent
overflow/underflow and missing fields fail closed rather than becoming zero.
Negative-margin balances, short positions, notional-only orders, complex order
classes/legs and assets outside SPY, QQQ, NVDA, AMD and MSFT are unsupported. This
conservative observation subset is narrower than Alpaca's complete account model;
unsupported values return errors, not partial successful datasets.

Account status and boolean restriction flags are observations; a successful read
with trading_blocked/account_blocked/trade_suspended_by_user is marked restricted.
Transfer blocking is preserved separately, without implying it blocks trading.
Only USD is supported. Orders retain broker/client/asset identity, side, type,
exact quantities, fill average price and original lifecycle timestamp strings.
All lifecycle timestamp keys are required, with explicit null for events that
have not occurred. Submitted quantity-based simple market, limit, stop,
stop-limit and trailing-stop orders are supported. Unknown statuses/types and
contradictory quantities or lifecycle timestamps are rejected. No remote status
is translated into a local order transition.

For zero filled quantity, an explicit null or zero `filled_avg_price` is accepted;
zero remains Decimal zero with its reported precision, rather than becoming an
invented execution price or silently turning into null. A positive filled quantity
requires a finite positive average price. The field itself is always required.

The supported status/event timestamp compatibility policy is explicit:

| Observed status | Permitted non-null terminal timestamp |
| --- | --- |
| filled | filled_at |
| canceled | canceled_at |
| expired | expired_at |
| replaced | replaced_at |
| rejected | failed_at |
| calculated | filled_at, only with fully filled quantity; otherwise none |
| Other recognized statuses | None |

All terminal timestamp **fields** remain required, but their values may be null,
including for terminal statuses. Do not fabricate missing event times. A populated
time must match the status and lie between submission and update. CALCULATED
supports the documented filled-or-done-for-day settlement state. Unknown statuses
and unsupported combinations fail closed. This conservative policy does not infer
a remote transition history from nullable fields.

Timestamps require explicit offsets. UTC `datetime` provides a convenience view;
original up-to-nine-digit fractional-second strings are retained, and integer
nanoseconds are used for lifecycle ordering, pagination and exclusive filters.
The original RFC 3339 offset must contain hours 00–23 and minutes 00–59 before
datetime normalization; invalid offsets are rejected, not silently carried.
Observation/retrieval time is the local UTC response-processing time, not an
exchange event time, vendor freshness certificate or historical availability
claim. Naive or regressing local clocks fail closed.

### Pagination, identity and completeness

Orders use explicit status, `direction=asc`, `nested=false`, bounded page size
(default/max 500) and `after_order_id`, retaining tied submission timestamps.
Symbol and side filters are validated against returned rows. Duplicate broker or
client IDs, regressing submission times, incompatible status filters, malformed
pages and page-budget exhaustion fail closed. The default limit is ten pages;
the configurable maximum is 100 pages. A full page always requires another
request, including a final empty page. Any later-page or ending identity-check
failure raises `ReadOnlyError` with the number of validated pages; it does not
return an empty/partially successful order observation.

The official API prohibits combining ID cursors with `after`/`until`. Therefore
`OrdersQuery.after`/`until` are exclusive **local** filters after exhaustive ID
pagination of the selected status/symbols/side. They are never sent with the
cursor and do not reduce network traversal. Large histories may exceed the page
budget even for a small time interval; this is an explicit failure, not truncation.
`open` selects nonterminal lifecycle statuses; `closed` selects filled, canceled,
expired, replaced and rejected. `done_for_day`, suspended and stopped are not
treated as permanently terminal; incompatible vendor classification is rejected.

Collections are bracketed by account GETs, each checking the expected UUID.
`Observation` retains the identity-response hashes, exact page-byte SHA-256
hashes, query, account ID and request interval. Changed balances between the
identity reads are allowed and do **not** establish consistency. `atomic` and
`reconciled` are always false. `pagination_exhausted` means only that traversal
ended with a short page; for account/positions it means their unpaginated request
returned. It does not certify that the vendor did not omit records. Concurrent
orders, status changes or fills can race reads; there is no vendor snapshot token,
freshness threshold, event sequence, trusted fill/fee ledger or broker reconciliation.
Hashes identify captured bytes, not authenticated market truth or a durable audit
archive. Successful GETs cannot rearm the offline core, clear its Kill Switch,
import broker orders into SQLite or authorize historical execution.

### Failure and privacy contract

`ReadOnlyError.code` distinguishes offline/missing credentials, forbidden requests,
401 authentication, 403 authorization, 429 rate limits, 5xx, other HTTP errors,
redirects, timeout, TLS, connection, malformed/ambiguous JSON, invalid data,
unsupported observations, unsafe credential echoes, identity mismatch, incomplete
pagination and clock errors. Messages contain fixed codes only. Error bodies,
redirect locations and raw authenticated requests are not logged or returned.
The existing credential guard scans complete successful response bytes before
JSON normalization, including nested/duplicate/mixed-escaped material. Invalid
Unicode or duplicate keys fail closed. This module creates no artifacts, whether
the read succeeds or fails. Callers must protect returned private account fields
and must not log traceback locals or custom transport internals.

### Phase 3B-B2 entry criteria

Before any future Paper reconciliation work: independently audit endpoint/privacy
isolation, then explicitly authorize bounded authenticated Paper reads; verify
actual provider schema, ID-cursor behavior, account restrictions and timestamp
semantics using an eligible account. Design durable reconciliation for local
versus broker IDs, uncertain outcomes, fills/fees/cancellations and snapshots that
change between requests. Define freshness and operator-enablement rules, broker
capability restrictions and tests before connecting any observations to execution.
This phase implements none of that reconciliation or order-writing functionality.

Official references consulted 2026-11-08 UTC (public documentation only):
[account](https://docs.alpaca.markets/us/reference/getaccount-1),
[orders and ID-cursor parameters](https://docs.alpaca.markets/us/reference/getallorders-1),
[positions](https://docs.alpaca.markets/us/reference/getallopenpositions),
[provider enum definitions](https://github.com/alpacahq/alpaca-py/blob/master/alpaca/trading/enums.py),
[order model and nullable fields](https://github.com/alpacahq/alpaca-py/blob/master/alpaca/trading/models.py),
[RFC 3339 offset syntax](https://www.rfc-editor.org/rfc/rfc3339.html#section-5.6).
Documentation is not evidence that runtime responses satisfy these contracts.

## Phase 3B-B2: read-only reconciliation reports

`paper.reconciliation.reconcile()` is an offline comparison function. It accepts
explicit frozen `LocalSnapshot` and `RemoteSnapshot` values, an injected
`evaluated_at`, and a `ReconciliationPolicy`. It does not acquire observations,
load credentials, open SQLite, import fills, change orders/reservations, or touch
the Kill Switch. There is no network/CLI integration in this phase.

The model module defines `OrderBinding`, `EndpointFailure`, `LocalSnapshot`,
`RemoteSnapshot`, `ReconciliationPolicy`, `Finding` and `ReconciliationReport`.
The report's aggregate priority is ERROR > MISMATCH > INDETERMINATE > MATCHED:

| Outcome | Meaning within the declared report scope |
| --- | --- |
| MATCHED | The specific compared input facts are consistent; never complete-account certification |
| MISMATCH | A bound identity, supported order term or incompatible final outcome contradicts its counterpart |
| INDETERMINATE | Missing/stale evidence, incomplete acquisition, evolving snapshots or incompatible semantics prevent a conclusion |
| ERROR | Invalid/ambiguous input or a failed read invalidates the requested operation |

Scopes are `IDENTITY` (expected account UUID only), `ORDERS` (identity plus scoped
order comparisons), and default `FULL` (also account/position limitations). A narrow
IDENTITY report can be entirely MATCHED. Current FULL reports always include
INDETERMINATE facts for non-atomic acquisition, offline Mock origin and incompatible
balance semantics unless superseded by ERROR/MISMATCH. `atomic`,
`account_wide_reconciled`, and `trading_authorized` are always false in every scope.
No consumer may infer authorization from MATCHED; there is no execution adapter.

### Local persisted-state boundary

Use `capture_local(already_open_core, account_id=expected_uuid,
captured_at=explicit_time, bindings=explicit_bindings)` with an already-owned
`DurablePaperCore`. This narrow helper takes its existing owner RLock, reads the
immutable order/mock-event properties, and records recovery/Kill Switch flags.
It performs no SQL or replay and deliberately does not infer current positions.
It uses the private owner lock solely to avoid a torn multi-property capture;
future changes to that lock/accessor contract require regression review.

Do not call `DurablePaperCore.open()` merely to obtain a read-only report: open
performs durable recovery and writes its journal. The comparison layer never does
so. An owner can also explicitly supply validated `LocalSnapshot` records from its
existing validated export. `recovery_complete` records recovery status, not fresh
account state or permission to trade. The current local engine is a MockBroker
simulation with no real broker identity history.

Local order IDs (`paper-...`) and idempotency keys are not Alpaca UUIDs/client IDs.
Each `OrderBinding` must explicitly supply a local order ID, remote client order
ID, and optional known broker UUID. Missing bindings or broker UUIDs are unknown;
the engine never guesses from string similarities or silently treats a key as a
client ID. A binding is caller-supplied evidence, not authenticated provenance.

### Acquisition, chronology and supported comparisons

`RemoteSnapshot` takes the existing typed `Observation` values, an explicit
`orders_complete` acquisition assertion (default false), and optional typed
`EndpointFailure` values. It takes no API client or callable. Order comparisons
require the captured `OrdersQuery` and explicit traversal completion; a missing
record is always INDETERMINATE, even after pagination. Neither an empty response
nor an ALL query proves all-time history completeness. An endpoint failure cannot
be converted into an empty successful result. Duplicated IDs/client IDs, duplicate
positions, malformed models and records outside the stated query are ERROR.
Empty local/remote order sets do not constitute positive order reconciliation
evidence. Known acquisition failures in the requested scope remain ERROR even
when stale local state prevents comparison.

Expected account identity is mandatory. A mismatching account quarantines the
related comparisons. Snapshots are aged from acquisition **start**, not merely
completion, against a positive maximum age (default 30 seconds, maximum 5 minutes).
Future observations and malformed timestamps are invalid. Record retrieval times
must lie within acquisition intervals. Historical order event times may be old;
fresh retrieval is not a vendor freshness certificate. Missing/changed account
bracket hashes produce an explicit unknown; equal hashes do not establish an
atomic snapshot or prove that no intermediate activity occurred.

Supported bound-order facts are identity, symbol, side, limit-order type, requested
quantity, supported lifecycle state and cumulative fills. Local submitted maps to
remote new/accepted/pending_new; partial, filled, canceled and broker-rejected
states have explicit counterparts. Conflicting supported terminal outcomes are
contradictions. Open-to-final or changing cumulative fills remain INDETERMINATE
because observations can be from different moments. Replaced orders need lineage
not present in the current view: replaced/pending-replace identity and term changes
are not declared contradictory without that lineage. Expiry/daily pause/pending cancel
and other unsupported states remain unknown. An unacknowledged/uncertain local
submission remains explicit and is never retried. Unconsumed local mock events
are flagged rather than imported. Extra remote orders are unexpected activity,
not automatically adopted into local state.

If filled quantities agree, exact rational multiplication compares local cumulative
notional with reported average price times quantity. Example: 2 shares at 99.505
correspond to 199.010 gross notional. Decimal context precision cannot create
agreement through rounding. An unequal average remains INDETERMINATE because
broker averaging/correction precision is not independently established. Fees are
not inferred from average prices. The current `OrderView` does not retain limit
price or fees, so those facts are explicitly unknown. Local request creation,
mock events and broker lifecycle clocks are not silently assumed equivalent;
cross-source event-time equivalence remains unknown while each source's timestamp
and lifecycle consistency is validated.

### Local event evidence and snapshot facts

All supplied local events are checked **before any comparison**. Event IDs and
global sequences must be unique and the tuple must be in sequence order. Times
must be nondecreasing, no earlier than the order's creation and no later than
capture. Quantities must fit the request and never decrease. Existing Phase 3A
`TRANSITIONS` govern lifecycle transitions: a terminal order cannot reopen, an
acknowledgement cannot recur, and each fill event must increase cumulative quantity.
Duplicate deliveries belong outside this canonical event history; both identical
and conflicting duplicates are rejected rather than counted twice.

`BrokerEvent` retains the existing MockBroker contract: partial/final fill events
carry an incremental execution price and fee; acknowledgement, rejection and
cancellation quantities are status observations, not additional fills. An initial
acknowledgement (or immediate broker rejection), followed by no gaps in the
supplied global sequence through the compared order prefix, supports recomputing
that order's totals. Interleaved events for other orders do not create a gap.
Exact Decimal arithmetic uses the existing isolated 80-digit financial context;
there is no settlement quantization. Sum `(new cumulative quantity - previous
quantity) * fill_price` and incremental fees, then compare to the snapshot's
quantity, gross notional and fees. For example, `99.123456 + 98.654321 = 197.777777`
and fees `0.01 + 0.02 = 0.03`. A subsequent cancellation contributes neither the
two shares again nor additional fees. Average-price checks use exact cross
multiplication, avoiding a rounded quotient.

Contradictory histories/aggregates yield ERROR with no surviving MATCHED findings.
`local_history=MATCHED` means only that the supplied uninterrupted Mock history
supports the corresponding snapshot prefix and its totals. It does not prove
authenticity, unseen later activity, broker fee equivalence or account-wide
reconciliation. Missing histories, legacy suffixes, sequence gaps and missing
trailing events produce `local_history=INDETERMINATE`; no omitted execution or
price is invented. Legacy objects missing fields required by the existing typed
contract are invalid input (ERROR), not silently upgraded with defaults.

A valid history can extend beyond the local consumed prefix. Such unconsumed
events remain INDETERMINATE, are never imported, and suppress affected lifecycle
and fill-average MATCHED claims. With missing/incomplete history, existing
snapshot-to-snapshot equality findings can still describe the supplied field
values; the separate unknown `local_history` explicitly prevents treating them
as fully verified execution history. Missing remote fees and replacement lineage
remain unknown regardless of local history consistency.

Truncation does not erase financial facts already proved by the supplied Mock
execution details. For each distinct fill whose cumulative quantity is no greater
than the local snapshot's filled quantity, the comparison validates a lower
bound. A consecutive predecessor in the supplied global sequence proves the
exact execution delta. A suffix or gap proves only that the execution contains
at least one whole share; its cumulative quantity must not be multiplied by its
price as though it were the execution delta. Known minimum execution quantities
times their recorded positive execution prices are summed. Any remaining shares
contribute only the contract minimum positive price tick (`0.000001`) to the bound,
not an invented observation. Interleaved known orders do not create a gap. Events
with greater cumulative quantity belong after this snapshot and are excluded.

Each eligible fill's fee is a distinct incremental charge under the existing
`BrokerEvent` contract: nonnegative, cent-representable and required. Sum those
known charges even when a gap makes execution quantities unknown. The snapshot's
gross notional and fees cannot be below these bounds. For example, one known
share costing 100 cannot be followed by a four-share total of 99; a known .50
charge cannot become a total .25. Such contradictions return ERROR without
surviving MATCHED findings, even if the remaining history is missing. Passing a
bound does not establish exact totals or upgrade incomplete history to MATCHED.
A caller-created default zero is an assertion of a zero Mock charge, not proof
that an upstream provider reported a fee. Absent remote fees are never imported
into this local field by the comparison layer.

These bounds concern unsigned per-order **gross execution notional**, for either
side. They make no claim about signed position cash flows, net sale proceeds,
settlement balances, current prices, broker buying power or average-price trends.
Rebates, negative fees, trade corrections/busts and other fee adjustments are not
supported by the current Mock contract; they must not be coerced into zero fees
or new fills. Malformed/unsupported typed local events fail closed as ERROR.
Remote fees remain unobserved, and replacement lineage remains INDETERMINATE.
A future correction/rebate contract requires separately reviewed applicability
rules before these nonnegative incremental bounds can be used with it.

Positions require explicit caller attestation of compatible whole-share long
holding semantics and a fresh holdings timestamp. Equal quantities can establish
only that those observed values agree. Differences/missing holdings remain unknown
without a common broker sequence; unexpected remote symbols are flagged. Market
values and average entry prices are not substituted for a local cost-basis ledger.
Cash, equity, broker buying power and local pending-order reservations are never
equated. Capture does not project holdings from fills, settle fees/dividends or
fabricate prices. The current core does not maintain such a settlement ledger.

### Auditability and future entry criteria

Reports contain immutable findings, explicit scope/evaluation time/age policy and
SHA-256 fingerprints of local input, remote input and policy. JSON serialization
is deterministic for identical inputs, including caller Decimal contexts. It uses
fixed reason codes, symbols and hashed order references; raw account/client/order
IDs, exception messages and financial values are omitted from the report. Hash
pseudonyms are not encryption; retain underlying snapshots privately if authorized
auditors need to reproduce the comparison. Nothing is persisted automatically.
Captured page hashes and input fingerprints establish integrity only; they do not
authenticate vendor truth, prove pagination assertions or protect against a
malicious caller manufacturing valid typed observations/bindings. Frozen records
are not a Python sandbox. Same-input determinism is not a market-truth claim.

Phase 3B-B3 requires separate approval and an independent audit first. Prerequisites
include durable authenticated broker/client-ID provenance, consistent read-only
export, broker event sequence/stream gap detection and common snapshot cuts,
replacement/cancellation lineage, explicit fee/average precision, compatible
holdings/settlement/corporate-action semantics and a separately reviewed recovery
policy. No report currently clears a Kill Switch, changes recovery status or
authorizes submission. Phase 2C historical admission remains unchanged.

## Architecture and data flow

| Component | Responsibility |
| --- | --- |
| Existing backtesting models | Reuse Side, OrderRequest, whole-share/price/money validation and isolated 80-digit Decimal arithmetic |
| Existing Portfolio | Optional explicit account-snapshot bridge and independent accounting tests; no ledger rewrite |
| paper.models | Immutable typed intents, orders, quotes, holdings, account snapshots, USD limits, events and audit entries |
| paper.broker.Broker | Submit/cancel/event-sequence interface for a future reviewed adapter |
| paper.broker.MockBroker | Deterministic in-memory accept/reject, explicit fill generation, cancel acknowledgments and failure injection |
| paper.core.OfflinePaperCore | Serialized idempotent submission, risk reservations, event validation, local kill and audit history |

Flow: explicit fresh account -> local initialization -> explicitly disable initial
Kill Switch -> create intent/key -> validate/reserve -> attempt mock submission ->
consume ordered broker events -> invalidate account on fills -> explicitly supply
new reconciled account before submitting again. No strategy or BacktestEngine is
connected to this path. Phase 2C historical `run`/`run_research` preflight and Phase
2D descriptive RESEARCH_ONLY restrictions remain unchanged.

`AccountState.from_portfolio` reads the existing ledger's snapshot. Its session,
UTC observation time, sequence and buying power are all explicit. It neither
invents settled funds nor applies paper fills to the ledger. Nonzero dividend
receivables are unsupported in this bridge and rejected. There is no second cost
basis, realized/unrealized P&L or corporate-action ledger in the paper package.

## Minimal offline example

```python
from datetime import UTC, datetime, timedelta
from decimal import Decimal

from alphaforge.backtesting.models import OrderRequest, Side
from alphaforge.backtesting.portfolio import Portfolio
from alphaforge.paper import (
    AccountState,
    MockBroker,
    OfflinePaperCore,
    OrderIntent,
    PaperLimits,
    Quote,
)

at = datetime(2026, 11, 9, 15, tzinfo=UTC)  # Explicitly synthetic timestamp.
ledger = Portfolio(Decimal("2000"))
account = AccountState.from_portfolio(
    ledger,
    session=at.date(),
    revision=1,
    through_sequence=0,
    observed_at=at,
    buying_power=Decimal("2000"),
    quotes=(Quote("SPY", Decimal("100"), at),),
)
limits = PaperLimits(
    max_order_notional=Decimal("500"),
    max_position_exposure=Decimal("1000"),
    max_gross_exposure=Decimal("1500"),
    allowed_symbols=("SPY",),
    max_state_age=timedelta(seconds=30),
)
broker = MockBroker()
core = OfflinePaperCore(broker, limits, session_id="authored-example", clock=lambda: at)
core.initialize_fresh(account)
core.set_kill_switch(False)
intent = OrderIntent(OrderRequest("SPY", Side.BUY, 4), Decimal("100"), Decimal("1"))
order = core.submit(intent, "client-key-0001")
partial = broker.fill(order.order_id, 1, Decimal("99"), Decimal("0.25"), at)
core.receive(partial)
core.set_kill_switch(True)  # Does not send any cancellation.
core.cancel(order.order_id)  # Explicit mock-only cancellation of the remaining 3 shares.
audit_json = core.audit_json()  # Caller-owned in-memory export; no file is written.
```

After the partial fill, another submission fails closed until a newer account
snapshot is supplied. The original `ledger` above is deliberately not mutated by
`receive`. Consumers must not present its old cash as post-fill cash. Tests drive
the existing ledger independently with authored fills and assert these results:

| Fill | Shares | Price | Fee | Cumulative shares | Cumulative notional | Cumulative fees |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 1 | 1 | 99 | 0.25 | 1 | 99 | 0.25 |
| 2 | 2 | 100 | 0.50 | 3 | 299 | 0.75 |
| 3 | 1 | 98 | 0.25 | 4 | 397 | 1 |

Independent expected cash: 2000 - 397 - 1 = **1602**. Fee-inclusive basis: **398**.
Four shares marked at 100 imply unrealized P&L **2**, realized P&L **0** and
equity **2002**. No dividend, split or settlement assumption is added to this path.

## Lifecycle and identities

| Current state | Permitted next state |
| --- | --- |
| CREATED | SUBMITTED or REJECTED |
| SUBMITTED | PARTIALLY_FILLED, FILLED, CANCELED or REJECTED |
| PARTIALLY_FILLED | PARTIALLY_FILLED with strictly increasing cumulative quantity, FILLED or CANCELED |
| FILLED / CANCELED / REJECTED | None |

CREATED and every risk outcome are audited. SUBMITTED means the local attempt has
been reserved/sent, not necessarily acknowledged. The first broker SUBMITTED
event records acknowledgment without reopening the order. Fill fees are incremental;
quantities are cumulative, bounded by the original whole-share request. Exact
event-ID replay is a no-op on financial/order state and is audited. Changed-ID
replays with no quantity progress, changed payload under an existing event ID,
gaps, stale sequence numbers, future/regressing timestamps, unknown orders and
illegal transitions halt new submissions and require reconciliation. There is no
silent buffering, dropping or automatic state repair.

Events must equal the concrete mock's captured journal record and arrive in its
strict global sequence. This is process-local integrity, not vendor authentication.
Late fills after a terminal cancel/reject are not automatically booked: the core
halts for reconciliation. Such races need a richer durable adapter/ledger design
before any external paper broker is enabled.

Client idempotency keys are required nonsecret ASCII identifiers (1-64 characters),
bound to immutable economic intent. Keys are reserved before broker calls; rejected
attempts also retain their key. Same key/same intent returns the latest record,
including after terminal resolution; changed intent raises KEY_CONFLICT. A fresh
decision after a risk rejection needs a new key. IDs are deterministic within an
explicit session namespace. A reentrant process lock serializes core operations;
the mock also serializes journal writes. Concurrent same-key calls make one broker
submission. Ordering of independently concurrent requests depends on arrival order.

## Risk contract

All limits and financial inputs are explicit. Financial API values require Decimal;
floats, strings, booleans, nonfinite, negative, over-precision and unsupported
exponents are rejected. Prices must be exactly representable at six decimals, fee
budgets/actual fees at cents. Other cash/exposure amounts retain up to 24 fractional
digits, with at most 32 coefficient digits and the existing 1e18 absolute bound.
Whole-share quantities are bounded by 1e9, including projected holdings plus buys.
Arithmetic does not inherit caller Decimal context. No rounding repairs an input.

- Account revision, event coverage, cash, unreserved buying power, holdings and
  quotes must be supplied. Holdings/quotes are unique and use the initial five
  US equity/ETF symbols. Buying power cannot exceed cash; no margin is enabled.
- Account and all needed marks must be fresh, aware UTC, nonfuture observations.
  Configured maximum age is positive and at most five minutes. Clock exceptions,
  unknown/naive or regressing time stop submissions; unknown audit time is null.
- A newer account must cover the latest consumed journal sequence; no event may
  remain unconsumed in the mock. Every fill invalidates the old snapshot. Revision
  and sequence are consistency attestations, not proof that supplied balances are
  true or economically reconciled. The offline caller owns that reconciliation.
- Only whole-share **limit orders** are modeled. The buy limit caps execution
  price; the sell limit is a minimum. Each intent includes an explicit total fee
  budget. Actual fills outside those terms/budget or the order notional cap halt.
- Per-order, per-position and gross caps are **absolute USD amounts**, not the
  backtest engine's percentage limits. Per-order checks use max(mark, limit).
  Pending buys reserve remaining shares times limit plus all unspent fee budgets.
  Pending sales reserve shares and fees; they lend no proceeds, sellable bought
  shares or freed exposure capacity to another request.
- Buy exposure includes current holdings and every pending buy using max(mark,
  limit). All symbols must satisfy the position cap. Gross must satisfy its USD
  cap and conservative equity after unspent fees/adverse buy premiums. Favorable
  prices or anticipated sale proceeds are not credited. This can reject feasible
  orders deliberately. Checks precede broker acceptance, under the process lock.
- Sales may reduce passive USD-cap breaches without fully curing them. They still
  require allowed symbols, fresh state, per-order cap, reserved shares and upfront
  fee buying power. They cannot add long exposure; no automatic liquidation occurs.

The account contract assumes no external orders/funding changes and unreserved
cash/buying power before this core's local reservations. A future adapter must
normalize vendor-held reservations and settled funds; passing already-reserved
vendor buying power unchanged could double-reserve it. No implicit capital,
position, current mark, market session, liquidity or settlement policy is supplied.

## Kill Switch, failures and recovery

Starts **enabled**. Explicit fresh initialization and disabling it are required.
While enabled, new requests are locally REJECTED; replaying an old key sends
nothing. Existing orders remain open and their fills must still be processed.
An explicit mock cancel is permitted while killed or after account invalidation,
once prior events are consumed. Enabling the switch sends no cancel command and
never claims broker-side cancellation. If a cancel response is lost, the order
remains locally unresolved and the core halts rather than claiming success.

Definite mock rejection is terminal. Any exception around submission/cancellation
means **unknown outcome**: retain the identity and open reservation, enable the
Kill Switch, invalidate account state and fence further submissions. No automatic
transport retry occurs. Later event replay does not automatically clear this fence.
KeyboardInterrupt/SystemExit during either transport operation are propagated only
after that in-memory fence is set. Abrupt process death still has no durable fence.
Fill snapshots are invalidated before the event sequence advances. An interruption
during event-state/audit commit fences the core rather than exposing old balances.
Clock/protocol failures likewise require recovery. Exception payloads and generic
broker text are not logged; audit reasons are fixed codes. Do not put credentials
in IDs/keys. Audit entries include intent, limits, snapshots, event identity/time,
state, quantity/notional/fees and decision codes; JSON emits financial values as
strings. Audit export is not a completion/authentication manifest.

**The Phase 3A `OfflinePaperCore` API remains memory-only.** Audit, keys,
reservations and mock orders disappear with the process. Reattaching a new core
to an already attached mock is refused. A new object starts killed/uninitialized;
explicit `initialize_fresh` is only for a NEW isolated experiment, never restart
recovery. A newly created mock has no memory of previously accepted keys: explicit
fresh sessions can accept the same key again. Session namespaces must not be reused
as a substitute for persisted identities. There is no crash-safe exactly-once,
cross-process idempotency, durable audit guarantee or broker-side recovery claim.
Phase 3B-A adds the separate `DurablePaperCore` facade below; opting into it is
required to obtain its local SQLite guarantees. Existing Phase 3A callers retain
their original behavior.

## Phase 3B-A: durable offline sessions

`DurablePaperCore.create(path, limits, session_id=..., clock=...)` exclusively
creates a new `.sqlite3` file. It never overwrites an existing session.
`DurablePaperCore.open(path, clock=...)` requires an existing, valid database;
missing/corrupt/incompatible state never falls back to creating fresh capital.
Both return context managers. The public order/account/Kill Switch methods reuse
the existing core. `mock_fill(...)` authors a durable offline event, and
`receive(event)` consumes it separately. `mock_events`, `mock_submit_calls`,
`orders`, `audit` and `audit_json()` provide read-only observations.

Order records expose `remaining_quantity`, `reserved_cash`, `reserved_shares`
and `reserved_fees`. Open buys reserve remaining quantity times limit, open sales
reserve remaining shares, and both reserve unspent fee budget. Terminal records
reserve zero. These are materialized for consistency checks; the unchanged core
still computes risk from current holdings, marks and pending orders. A persistence
hook runs immediately before the existing mock submit/cancel calls. No second
risk engine, cash ledger, basis calculation or settlement implementation is added.

### Database and transactions

Schema version **1** is in `PRAGMA user_version`, with a fixed application ID.
There is no automatic migration. Unsupported versions, unexpected schemas,
duplicate keys, noncanonical encodings, invalid typed values and failed integrity
checks are rejected. Decimal values are exact tagged strings; tuples, records,
enums, integers, booleans and timestamps preserve type identity. No floats,
dynamic imports, pickle or executable deserialization are used.

| Table | Content |
| --- | --- |
| header | Immutable initial limits, session ID, clock, mock failure mode and initial state |
| journal | Ordered START / PREPARED / BROKER / DONE / INTERRUPTED / RECOVERY records, inputs, fixed outcomes and SHA-256 chain |
| checkpoint | Last committed complete core/mock state and audit history |
| orders | Stable IDs, unique client keys, typed records and remaining cash/share/fee reservations |

Every journal append, checkpoint replacement and complete order/reservation
projection is one `BEGIN IMMEDIATE` transaction. A result is returned only after
its relevant commit succeeds. The phases of a submit/cancel are deliberately
separate transactions:

1. START commits the command, arguments and observed UTC time.
2. Risk/state checks run in the existing core. Before transport, PREPARED commits
   the accepted order identity, key, reservation and audit events together.
3. The concrete in-memory MockBroker runs. BROKER independently commits its event,
   journal/order state and fixed result before the result is given to the core.
4. The core validates the event. DONE commits its resulting lifecycle, reservations
   and audit. Risk rejections and fixed validation errors also commit DONE.

`mock_fill` has a BROKER transaction and a later, separate receive transaction.
There is **no single atomic transaction across SQLite and MockBroker**. A volatile
mock mutation before BROKER commit is not a durable broker acknowledgment. Losing
that outcome retains uncertainty; it never permits a retry or reservation release.
The facade serializes its methods with a process lock. A lifetime advisory `flock`
lease rejects a second cooperating process/owner; SQLite lock waits are bounded
(default 0.1 seconds, configurable 0-5). A DB failure permanently fences the active
owner, activates its in-memory stop and raises a fixed `StorageError`.

### Recovery and uncertainty

Open validates the schema, SQLite integrity, contiguous journal/hash chain,
canonical typed records, checkpoint and order/reservation projection. It rebuilds
state by running recorded commands through the same state machine on a **new
private in-memory mock**, comparing every recorded boundary. Replaying a recorded
mock acceptance reconstructs history; it appends no new BROKER submission. An
absent broker record never invokes a submit/cancel, including during later opens.
Hashes detect consistency changes, not vendor truth or an authenticated history.

| Last durable boundary | Recovery behavior |
| --- | --- |
| No START | No accepted attempt exists |
| START or PREPARED without BROKER | Rebuild stable intent/key and conservative reservation; persist unresolved transport; never resend or automatically release |
| BROKER committed, DONE absent | Reconstruct the recorded result and complete local event handling without another durable broker command |
| Partial fill committed but not consumed | Consume the existing event once, preserve remaining reservations and invalidate the account |
| Known uncertain response with a committed mock acknowledgment | Reconcile that acknowledgment; retain the same order/key and require rearming |
| Missing cancel result | Retain the open reservation and unresolved fence; an earlier submit acknowledgment does not resolve a cancellation |
| Protocol/out-of-order/clock fault | Keep the recovery fence even when valid remaining events can be consumed |

### Fault classification and schema-v1 compatibility

`STALE_STATE` is a diagnostic code shared by ordinary stale account/quote rejection
and a genuine clock failure. Recovery uses the typed `AuditEntry.recovery_fault`
property rather than treating all historical occurrences as permanent failures.
It does not parse diagnostic messages or trust a caller-provided safe label.

| FaultKind | Recovery rule |
| --- | --- |
| STALE_INPUT_REJECTION | Nonfatal only for the precise recorded risk-rejection shape: REJECTED order, matching reason/creation time, no acknowledgment/fill/fees or unrelated context, validated by command replay |
| CLOCK / PROTOCOL / STORAGE | Block recovery; a recorded hard fault cannot inherit a false legacy halt flag |
| AMBIGUOUS | Block recovery; missing, conflicting or unrecognized fault provenance is never assumed safe |
| TRANSPORT_UNCERTAIN | Existing durable mock evidence and all unresolved-order/transport guards still determine whether reconciliation can finish |
| NONE | No fault classification; this does not bypass any account, Kill Switch, integrity or reservation check |

A refreshed account/quote snapshot can therefore resolve an ordinary stale-input
rejection before a later submission. If that later response is uncertain but its
mock acknowledgment was committed, recovery confirms it without resending and
preserves its reservations. Genuine clock/protocol faults remain fenced. Storage
errors still fence the active owner; corrupt or unverifiable database state is
rejected before a usable owner is returned.

SQLite schema **v1** and serialized AuditEntry fields are unchanged. The fault
classification is a derived property, not a new field inserted into old payloads.
Legacy RECOVERY records without `policy` are replayed using `RecoveryPolicy.LEGACY_V1`
to reproduce their original checkpoints exactly, including the original overly
conservative stale-code rule. After history validation, current recovery uses
`RecoveryPolicy.CLASSIFIED_V1` and appends that typed policy to new RECOVERY records.
Existing bytes and SHA-256 chains are not rewritten. Unknown policy versions or
malformed policy tags fail closed. Old application versions cannot read the new
policy enum; downgrade compatibility is not provided.

A frozen, explicitly synthetic legacy RECOVERY record from commit `582d9a2` tests
old header/prefix hashes, exact payload/digest preservation and repeated reopening
of mixed legacy/current history. Ambiguous legacy provenance is hard or rejected
by replay, never silently upgraded to safe. Structural recovery still leaves the
Kill Switch ON and account invalid; fresh account input and explicit enablement
remain required before accepting a new order.

An interrupted final command is recorded as INTERRUPTED. Recovery itself is
committed as RECOVERY before `open` returns. If that publication fails, no usable
owner is returned. An unresolved session can be inspected but cannot be rearmed;
there is no manual override, invented rejection or force-release API in this phase.
Corrupted state is rejected, not repaired into a plausible experiment.

Every successful reopen **persists Kill Switch ON** and invalidates the old account,
even when the last persisted switch was OFF. This is an intentional restart policy;
switch changes and the restart override are auditable. Open orders remain open and
can fill. After successful reconciliation, the caller must provide a newer,
fresh snapshot covering the journal, then explicitly disable the switch. Account
cash/holdings remain caller attestations, not authenticated or automatically settled
balances. `recovery_required == False` means structural recovery completed; fresh
account input and Kill Switch checks still apply before accepting a new order.

### Minimal durable example

```python
from pathlib import Path
from alphaforge.paper import DurablePaperCore

# Reuse the explicitly synthetic at/account/limits/intent from the example above.
directory = Path("data/paper")
directory.mkdir(parents=True, exist_ok=True)
path = directory / "authored-session.sqlite3"  # A new path, not an overwrite.
with DurablePaperCore.create(path, limits, session_id="durable-example", clock=lambda: at) as core:
    core.initialize_fresh(account)
    core.set_kill_switch(False)
    pending = core.submit(intent, "persistent-client-key")

with DurablePaperCore.open(path, clock=lambda: at) as restored:
    assert restored.kill_switch
    assert restored.orders[0].order_id == pending.order_id
    assert restored.submit(intent, "persistent-client-key") == pending  # No new submission.
    # Supply a newer reconciled AccountState before explicitly rearming.
```

### Storage assumptions and remaining limits

- macOS/Linux, standard-library SQLite, a trusted local directory, one stable
  database/lease path and cooperating owners. Keep the DB, any hot journal and
  lease together. Do not delete/replace the lease, copy active sessions or run from
  NFS/cloud-sync folders. Symlink final paths, hard-linked DBs and detected path
  replacement are rejected; this is not a hostile-filesystem/TOCTOU sandbox.
- Rollback journal mode DELETE and synchronous FULL are required. Durability relies
  on SQLite, OS/filesystem locking and truthful storage flushes. Tests cover actual
  process exits and transactional faults, not physical power loss or faulty disks.
  Preserve a failed file for diagnosis; do not replace it with a fresh session as
  a recovery procedure. Failed initial creation can leave an unusable file.
- IDs/keys are unique within one database. Copying a DB or creating another DB is
  not a global uniqueness service. Audit data and hashes are local integrity
  checks, not tamper-proof signatures or market-data admission evidence.
- Full checkpoint/audit copies and replay favor a small research session over
  throughput. Storage grows faster than a compact event-only journal. Canonical
  encoded values above 16 million characters are rejected; no compaction, retention,
  backup orchestration, schema migration or performance guarantee is implemented.
  A future state-machine change that cannot reproduce prior outcomes fails closed
  until a reviewed migration exists.
- Snapshot reconciliation remains the caller's responsibility. No new automatic
  ledger, external cash settlement, broker discovery, taxes or corporate actions
  are implemented. Existing financial and historical admission gates are unchanged.
- There is no network adapter, credential access or live fallback. This local mock
  reconciliation does not satisfy future Alpaca Paper recovery requirements.

## Future external paper adapter entry criteria

Broker describes normalized submit/cancel results and a journal sequence. Phase
3A rejects substitutes/subclasses instead of treating a mode label as permission.
A future Alpaca Paper adapter is **planned, not implemented or enabled**. Before
changing that boundary, require separate approval and independent review covering:

1. Independent Astra review of the state/risk/identity/failure cases in Phase 3A.
2. Durable order/key/event journal and atomic reservation/attempt recording;
   reconciliation of uncertain submissions, partial/cancel races and late fills.
3. Authenticated account/open-order/fill reconciliation, stable vendor client-ID
   mapping, fresh quotes, settlement/buying-power semantics and external changes.
4. Explicit paper-only endpoint/account isolation, no live fallback, scoped
   credentials/redaction and Kill Switch acknowledgment/cancellation semantics.
5. Broker API compatibility, timeout/rate-limit/reconnect behavior and separate
   reviewed ledger integration. Never silently reject or lose an actual broker fill.

Those criteria do not authorize any endpoint or credential access in Phase 3A/3B-A.
Markets/auctions, routing, market orders, TIF/expiry, shorting, fractional shares,
taxes, corporate actions, real fees/slippage/liquidity, funding and external broker
recovery remain unsupported. No financial performance claim is made.
