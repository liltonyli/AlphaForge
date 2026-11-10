# Offline Owner Session and one-time permit

PR #29 adds a volatile orchestration layer over the exact existing pinned HTTP-v2
coordinator. It grants **one synthetic fake-HTTP attempt only**. No authentic Paper
evidence admission, real GET/POST, protected operator identity, CLI or production
transport activation is implemented. This contract requires hand-authored synthetic
databases, observations and policy bounds. Ordinary reports or source labels do not
establish financial or execution authority.

## Lifecycle and exclusive ownership

`OfflineOwnerSession.open(anchor, clock=..., transport=FakePaperHTTP())` is the
only construction path. OBSERVER and PINNED_OWNER are internal opening stages;
the returned Session is RECOVERY_ONLY. Existing `open_pinned` validates independent
external pins and complete recovery before returning one coordinator. That same
coordinator and writer lease remain exclusively owned by the Session. There is no
coordinator adoption/export API, second writer or schema migration. Copying or
serializing a Session is rejected.

### Exclusive fake transport attachment

FakePaperHTTP registers **every** attached HTTP adapter, including legacy callers,
under a unique opaque object identity bound to the exact adapter, coordinator and
immutable account/database/path registration. An initialization scope is registered
before SQLite work. A Session can claim its exclusive volatile lease only when no
attachments, initializations or other lease remain. Neither the last diagnostic
host nor a caller's closed flag establishes exclusive ownership. Pinned opening
checks the account/database/path and binds the exact host; after restart it also
pins the actual owner object. Public coordinator entry points cannot supply that
private Session opening capability.

Dispatch/query context identifies the actual registered adapter. Every fake send
and query validates that registration, current owner/epoch, live core and exact
order binding. Routing never uses the mutable diagnostic `_host` pointer. The host
setter cannot register a new caller, and changing it among live legacy callers
does not redirect any operation. Response evidence is per attachment. Retained
fake handoff receipts are scoped to the complete account/database/path binding,
not just client_order_id; the inherited recovery search sees only its own receipts.
Explicit restart of that same database may reuse those in-memory receipts. Outside
a caller context, sent-list access is aggregate test diagnostics only; raw send or
query without a validated context rejects. A token alone is not a caller capability.

Legacy sharing remains supported with exact caller attribution; it is not exclusive
account ownership. Two independent legacy databases can still explicitly authorize
their own synthetic attempts. A Session cannot claim either one's transport while
any attachment remains. The new contract prevents *reassignment-caused* duplicates,
not independent clients or database clones from authorizing orders elsewhere.

The metadata lock never acquires W/T/G or performs I/O/callbacks. Initial attachment
checks happen before inherited dispatch checks. At the actual send/query boundary,
metadata acquisition is **nonblocking**: contention or invalid binding fences the
actual caller rather than adding a wait after final authorization/G admission.
An admitted interrupted attempt remains POTENTIALLY_SENT, even with zero fake sends;
it is never blindly retried. G remains the v2 Stop/handoff linearization point.

Close first marks its exact attachment CLOSING under M, then waits for W and
unregisters after writer close succeeds. It cannot allocate/enqueue more replies
while CLOSING. The one attempt selected before close may finish for its original
caller while close waits for W; it cannot transfer its reply. All other allocations
retire immediately. Failed close keeps a CLOSING registration until explicit cleanup.
Double/stale close cannot release another caller. Failed initialization fences and
removes only attachments created by that attempt. Merely fenced cores retain their
attachment. No destructor, garbage collection or last-host scan releases ownership.
Private replay transports detach at their command boundary; existing Clock/Stop
samples, journal formats and replay decisions are unchanged.

This is a bounded in-process synthetic lifecycle contract, not account-wide
ownership, authenticated provenance, durable broker idempotency or cross-host
fencing. Trusted Python can mutate internals; attachment objects are not a sandbox.

### Attachment-scoped response slots

Request routing alone does not establish response ownership. Nonempty
`FakePaperHTTP(submissions=..., lookups=...)` and `transport.script(...)` reject,
including on a sole attachment. Empty construction/compatibility calls remain
supported. No unowned queue exists. After canonical prepare, trusted synthetic
fixtures allocate explicitly:

```python
slot = coordinator.reserve_response(Operation.SUBMIT)
transport.script_for(slot, synthetic_reply)
# Existing readiness, permit, authorization and dispatch gates still apply.
```

`script_for` constructs a transport-private response value **before acquiring M**.
HTTPReply snapshots both status and the exact raw body; HTTPFault snapshots code
and potentially_sent using the existing fault validator. A fresh wrapper breaks
the caller's mutable object alias. Exact immutable bytes/scalars/HTTPCode members
may be reused; no Slot, Attachment, Owner, Permit or Transport is copied. Parsing,
raw-response hashing, broker evidence and journal results all use this one snapshot.
The caller's original object is never modified or read again at consumption.

HTTPReply's existing malformed built-in scalar fixtures (None/bool/int/float/str/
bytes) remain uncoerced for the original parser to reject where appropriate.
Raw JSON is not parsed, normalized or reserialized at allocation. Existing parser
size/semantic limits remain in force, including oversized-byte negative fixtures.
Containers, bytearray/memoryview, subclasses and arbitrary field objects have no
snapshot contract and reject before publication without invoking copying or
serialization hooks. Invalid HTTPFault fields fail the existing constructor's
validation; incomplete/unsupported models reject with the fixed snapshot error.

Only after snapshot construction succeeds does M revalidate exact slot membership,
current attachment generation/ACTIVE state, owner binding and RESERVED state, then
publish the snapshot and QUEUED state together. Close, claim or another producer
winning during construction prevents publication; no overwrite or requeue. Failed
construction leaves the allocation unchanged. This guarantees independence after
successful return; it does not promise an atomic view under concurrent reflective
input mutation, or protection against arbitrary access to private transport state.

The concrete response model lives in `http_response_slots.py`; it is volatile and
has no journal codec tag. Each identity-registered ResponseSlot has one immutable
binding: transport object, opaque attachment, exact adapter/core, full canonical
account/database/path, owner object/epoch, operation, canonical PaperOrder and
client ID, materialized HTTP method/target/query/body, and an attachment-local
allocation/attempt number. Copying, deserializing, reconstructing or matching a
digest cannot create registry membership. Same client ID or identical payload
across two databases does not make their slots interchangeable. Response JSON may
omit account_id under the existing parser contract; ownership comes from the
explicit synthetic allocation, never from that absence, a source label or a hash.

| Slot state | Meaning and permitted next step |
| --- | --- |
| RESERVED | Bound allocation, no reply; one `script_for` moves it to QUEUED |
| QUEUED | Exactly one authored reply/fault; only its original attempt may claim it |
| CLAIMED | Reply removed from the allocation; parsed once outside M in a fresh one-response SyntheticOrderHTTP |
| RESULT_READY | Parsed HTTPAttemptV2 bound to that allocation; exact issued-result identity required for delivery |
| DELIVERED | Adapter accepted that slot's result; no second claim/delivery; broker validity and durable confirmation still use canonical validators |
| NO_REPLY | Its own empty allocation reached handoff; uncertain envelope, no broker body, no borrowing or retry |
| INTERRUPTED | Claim/handling/delivery interrupted; any received facts remain explicitly untrusted under existing envelope rules |
| RETIRED | No enqueue, claim or reuse; raw queued reply cleared; record/delivery diagnostics may remain |

An attempt selects the earliest unconsumed slot **within its exact attachment and
operation** before final dispatch checks. A RESERVED earlier slot yields NO_REPLY;
it cannot skip to a later QUEUED reply. If no slot exists, a new empty slot is
reserved for that attempt. A denied attempt retires its selected allocation without
HTTP submission. Repeating dispatch uses the existing stable result, never another
POST. Sequential identical GETs require distinct slots and result identities.
The same authored HTTPReply input may be used for multiple slots; each call fixes
its own values at allocation. Single-claim applies to allocation identity, not byte
uniqueness or Python identity of the caller's input.

Before retaining broker facts, the adapter verifies live registration, bound
request fields/digest, slot record identity and the exact issued result object.
It then reuses the existing lifecycle, quantity, amount and chronology checks and
BROKER journal barrier. A slot is not a broker identity certificate or a permit.
DELIVERED means the result reached the adapter, not that SQLite confirmation
succeeded. Failed persistence retains the canonical fail-closed recovery behavior.

Attachment lifecycle is OPENING -> ACTIVE -> CLOSING -> RETIRED. Opening/closing
attachments cannot allocate or enqueue slots. Close retires all allocations once
its in-flight operation finishes. Reopening the same database creates a new
attachment generation/owner; every recovery query requires a newly authored slot.
Slots and raw scripted bodies are never persisted. Replay reads only the existing
HTTPExchange/HTTPAttempt/HTTPAttemptV2 journal evidence, never live slots or scripts.
Mixed historical formats retain their prior semantics; no schema, marker grammar,
Clock/Stop trace or recovery decision changes. Imported old journals cannot
retroactively prove which fixture allocated their responses.

| Mutable state | Owner and synchronization | Lifetime / retirement |
| --- | --- | --- |
| Attachment registry and OPENING scopes | Exact transport, M | Explicit factory success/failure and close; no last-host/GC inference |
| Session lease | Transport, exact anchor/host/owner, M | Exclusive claim before SQLite; exact release after writer close |
| ResponseSlot -> ResponseAllocation registry | Transport, M; identity membership | One attachment generation; raw reply cleared at claim/retirement |
| Allocation state, record, delivered bit | Exact bound attempt, M | At most one enqueue, claim and delivery; terminal states never reused |
| Per-thread caller/selected slot | Exact adapter under W, thread-local; selected attachment pointer under M | Operation context; cleared in finally, including failure |
| Attachment last exchange | Exact attachment, M; W/T serialize operations | Diagnostics/legacy envelope fixtures; never chooses a reply |
| Retained fake sent receipts | Exact account/full database/path; W/T, metadata registration under M | May support same-database fake restart; never response ownership |
| Aggregate HTTP/sent histories | Transport, T | Diagnostics only, no response selection or account-wide idempotency |
| SyntheticOrderHTTP parser queue/cache | Fresh one-response parser under its own lock | One claimed slot; no shared mutable parser |
| Playback evidence | Private replay transport, canonical recorded command | Persisted evidence only; detached after command |
| Orders, reservations, permits, journal/checkpoint | Existing canonical core and W/T/A/O/G contracts | No new ledger, authorization or recovery authority |

Lock order remains W -> T -> A -> O -> G. M never acquires these locks and is not
held during SQLite, clocks, parsing, serialization, callbacks or waits. Reservation
materializes wire fields before M. Enqueue needs only M, so it can proceed for Y
while X holds T parsing its own reply. Actual send/query and reply claim acquire M
nonblockingly after final checks; contention fences the caller, preserving the
committed prefix. Post-handoff result metadata may acquire M without starting any
new send. Same-thread nested GET/POST is rejected before another START append.
Close releases M before waiting for W. The existing G decision remains authoritative:
Stop wins first => no submission; admission wins first => at most one submission,
and later Stop cannot declare it NOT_SENT. Missing/uncertain replies retain the
existing cash/fee reservations and consumed permits. Definite pre-admission denial
still follows the existing canonical cancellation/release rule.

The optional FakePaperHTTP `before_handoff=FakePause(...)` mode is excluded from
this Session before database opening and at subsequent context checks. That pause
can time out before a recorded gate sample; the existing HTTP-v2 replay cannot
represent that optional test failure. No historical protocol change is attempted.
Transport-lock contention remains supported; tests may instrument bounded barriers
at the existing methods without using this unsupported timeout mode.

| Operation | Transition and requirements |
| --- | --- |
| open | OBSERVER → PINNED_OWNER → RECOVERY_ONLY; restart invalidates old internal handles, advances owner epoch and leaves Kill Switch ON |
| validate_current | → CURRENT_STATE_VALIDATED; assert actual store revision/checkpoint, owner/transport identity, no orders/holdings/reservations, no pending recovery or control fault; refresh only the canonical account's unchanged balances through the existing freshness command |
| rearm | → EXPLICIT_REARM; deliberate call to existing durable Kill Switch OFF, with current evidence/expiry/risk checks and no pending Stop |
| challenge | → AWAIT_CONFIRMATION; freeze exact current scope and return a detached immutable display value; no operator wait happens under the writer lock |
| confirm | → AUTHORIZED_ONCE; exact challenge ID, nonce and scope digest, rechecked current state/expiry, then opaque registry-backed permit issuance |
| run_once | → CONSUMED before preparation; one private continuation executes existing prepare/authorize/dispatch and retains the native result |
| fault, Stop or close | → FENCED; destroy private grants/challenge/continuation; no consumed permit is restored |

`SyntheticSessionPlan` reuses ReadinessRequest/Evidence/Policy and adds an explicit
idempotency key, synthetic evidence-session identity and synthetic financial/session
expiry bounds. Every supplied evidence stamp must explicitly be SYNTHETIC, including
the old local claim before replacement. All ordinary imported captures are rejected.
New local evidence is derived from the current empty canonical inventory after
freshness renewal, with its actual account revision and checkpoint hash. It captures
Kill Switch **ON** before the separate rearm, as the existing Readiness contract
requires. READY remains an informational precondition, not a rearm command or permit.

No balance, settlement, price or fee is fabricated. Balance imports, existing orders,
positions, reservations and uncertain recovery block the first-attempt scope.
Strict Funds/fee, SIP, risk and historical gates remain unchanged. The synthetic
`financial_expires_at` is an explicit fixture boundary, not authenticated policy
approval or settled-cash proof. Contract B cannot supply FundsEvidence or permits.

## Scope, confirmation and capability identity

The challenge displays the complete synthetic account/environment/operator scope,
database and owner incarnation/epoch, Session ID, journal tip/checkpoint, account and
adapter revisions, DispatchControl generation/state, full request/evidence/policy,
idempotency key, deadlines and all expiry bounds. Decimal encoding preserves the
original representation: `100` and `100.00` are different scopes. Display is intended
for synthetic fixtures only and must not be used as a public real-account diagnostic.
Routine repr/error output omits scope data and uses fixed errors.

The caller receives the challenge after W is released, inspects it, and submits a
`SyntheticConfirmation(challenge_id, scope_sha256, nonce)`. confirm reacquires W and
revalidates state after the response, including after potentially expensive evidence
assessment. There is no `approved=True`, caller-supplied currentness digest or callback
that waits for human input. Challenge/confirmation matching demonstrates local
synthetic consistency, not authenticated real-world operator identity. Caller hashes
cannot create registry membership.

OneTimePermit has no payload or serializable state. Its identity must be present in
the Session's private grant registry; copies, subclasses, reconstructed objects,
public records, pickling and repeated use cannot provide authority. At most one
challenge/permit is outstanding and there is no reset/reissue path within a Session.
The public `run_once(permit)` accepts no alternate order/account/policy/key arguments.
Public Session/challenge/native reports remain `trading_authorized=False`.

Expiry is the earliest of challenge creation + 15 seconds, original readiness and
evidence expiry, explicit synthetic financial/session expiry, owner expiry, order
deadline and session cutoff. Since confirmation cannot precede challenge creation,
this is also no later than confirmation + 15 seconds. Confirmation never refreshes
the challenge. UTC and monotonic equality at expiry are rejected independently.
Clock sampling brackets the UTC callback with monotonic reads, requires progression
and bounds interval disagreement to an explicit 1 ms resolution allowance. Naive,
unavailable, backward or inconsistent clocks fence the Session. Deterministic tests
inject a matched synthetic clock pair; default monotonic time is real monotonic_ns.
Clocks are trusted bounded local callbacks, never human-input handlers or a sandbox.

## Private continuation and transaction boundaries

Under the one existing writer lock W, run_once validates registry membership and the
entire current scope, irreversibly consumes the permit, and activates a private grant
continuation. It then:

1. Checks current Stop/control/owner/context and UTC/monotonic bounds.
2. Calls the existing prepare with its privately retained exact plan/key.
3. Requires START/PREPARED/DONE, unchanged journal prefix, exact command arguments,
   canonical PreparedOrder/binding and complete semantic replay/materialization.
4. Advances the private expected journal/checkpoint to that legitimate new state.
5. Creates the existing internal synthetic CoordinationApproval for the exact new
   binding and remaining outer expiry, then calls existing authorize.
6. Verifies START/DONE, exact args/outcome and canonical replay, and advances again.
7. Calls existing dispatch and verifies its outcome-specific legal suffix through
   the existing HTTP-v2 replay. The result remains the native coordination report.

The original pre-prepare journal/account/control binding is not reused as a permanent
comparison after known durable commands. Each exact transition is validated before
the next stage; unrelated commands or in-memory changes fence. The old pre-prepare
zero-inventory evidence supports only this specific known preparation, as already
defined by the canonical coordinator. There is no second reservation ledger or new
financial state machine. Replay replicas are the existing non-writing verifier.

The injected core clock callback also checks the active outer deadline/context after
all existing dispatch locks. It produces no additional journal clock samples. Once
the original G admission has won, later Stop/expiry cannot revoke it or classify it
NOT_SENT; post-admission observation may continue under the existing semantics.
Historical replay consumes recorded clocks and never invokes this Session callback.
No persistent permit markers, grammar changes or reinterpretation of old histories
are introduced. SQLite commands and fake handoff remain separate boundaries.

Any failure in the Session's core-clock callback (UTC source, monotonic source,
ordering, deadline or attachment check) fences the actual core before unwinding,
including the bound core during opening. An inherited adapter may catch the error
for volatile cleanup, but the existing `_operate` failed-core gate cannot append
DONE with missing Clock/Stop samples. No timestamp or substitute sample is invented.
Cleanup failure cannot restore the permit, certify durable Stop or bypass fencing.

Recovery uses only the last valid committed START/PREPARED/BROKER prefix and the
unchanged versioned verifier. A START before declaration has no handoff evidence;
declared/admitted unknown outcomes retain reservations and conservative sent state.
Committed valid BROKER evidence can be validated during replay, while restart still
keeps Kill Switch ON and has no outer permits. Completed valid DONE remains valid
even if a later caller-side result fails. Previously stored semantically invalid
DONE/trace histories remain rejected before candidate acceptance or recovery writes;
they are not repaired, normalized or reinterpreted by this patch.

## Stop, faults and recovery

Stop sets the local rejection latch and calls the existing G registration before
waiting for W. Under W it checks that the current store/checkpoint and volatile
snapshot are coherent, then uses the existing kill command and ticket completion
attestation. True is returned only for successful durable completion. A failed commit
or untrusted volatile snapshot returns False and fences; it does not serialize a bad
snapshot merely to claim Stop succeeded. `close()` attempts Stop and releases the
lease; callers needing a durable receipt must check `stop()`'s Boolean separately.

Stop before admission prevents fake submission. Stop after admission cannot undo
the admitted attempt; at most one fake request occurs, with uncertain outcomes still
POTENTIALLY_SENT. No callback/I/O is performed under G. Existing W/T/A/O/G and G-release-
before-W ordering is retained. Human confirmation is outside W; trusted clock callbacks
are checked for reentrancy, and nested Session commands fence rather than journal a
new attempt. Failed continuation never restores its outer permit.

Outer challenge/permit/continuation are memory-only. Fault injection covers every
existing durable preparation/authorization/dispatch boundary and volatile issuance/
consumption. Reopening a new Session uses a new Session identity and owner incarnation,
has no old registry entries, defaults to RECOVERY_ONLY/Kill Switch ON and never runs
another attempt automatically. Existing keys/orders/reservations stay canonical;
uncertain or partially filled activity prevents new validation/rearm. Queries and
reconciliation outcomes do not create authority or disable Kill Switch.

## Limits and independent audit

The same trusted-one-Mac/account/canonical-database/cooperating-process assumptions
apply. Local lease ownership does not fence independent clones, hosts or other broker
clients. Protected operator/evidence/financial authorities, real transport admission,
cross-host fencing, terminal reservation release and broker balance synchronization
remain unimplemented. Private Python attributes and trusted callbacks are not an
adversarial in-process security boundary. Additional replay work is bounded by the
outer permit expiry; it does not extend validity or prove external truth.

Astra should independently challenge scope/Decimal mutation and aliasing, registry
forgery/copy/replay, stale owner/revision/control bindings, confirmation races, clock
failure under T contention, Stop before/after G, unknown responses, canonical suffix
validation, failure cleanup with corrupt memory, OS process interruption, legacy
replay compatibility and absence of any path to real HTTP/credentials. Developer
verification does not constitute independent audit approval.
