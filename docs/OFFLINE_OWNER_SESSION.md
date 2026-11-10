# Offline Owner Session and one-time permit

PR #29 adds a volatile orchestration layer over the exact existing pinned HTTP-v2
coordinator. It grants **one synthetic fake-HTTP attempt only**. No authentic Paper
evidence admission, real GET/POST, protected operator identity, CLI or production
transport activation is implemented. This contract requires hand-authored synthetic
databases, observations and policy bounds. Ordinary reports or source labels do not
establish financial or execution authority.

## Lifecycle and exclusive ownership

`OfflineOwnerSession.open(anchor, clock=..., transport=FakePaperHTTP(...))` is the
only construction path. OBSERVER and PINNED_OWNER are internal opening stages;
the returned Session is RECOVERY_ONLY. Existing `open_pinned` validates independent
external pins and complete recovery before returning one coordinator. That same
coordinator and writer lease remain exclusively owned by the Session. There is no
coordinator adoption/export API, second writer or schema migration. Copying or
serializing a Session is rejected.

### Exclusive fake transport attachment

A Session claims one private volatile lease on its exact FakePaperHTTP object
before sampling its opening clock or touching SQLite. Another active Session,
account, database or owner incarnation cannot share that object. Public HTTP
coordinator create/open entry points have no lease capability and cannot rebind a
Session-owned transport. Pinned initialization receives the private token, checks
the account/database/path, and binds the exact host; after restart completes it
also pins the actual owner object. Failed initialization releases only its token.

Context/clock checks and the actual fake send/query boundary revalidate the lease,
host, adapter, account, database, owner identity/epoch and request order binding.
The host setter rejects reassignment while leased. Wrong attachment at handoff
fences the original owned core before recording an incorrectly attributed request;
an already admitted operation remains conservatively POTENTIALLY_SENT on recovery.

The attachment uses a short independent metadata lock, never held over SQLite,
clocks, callbacks, W/T acquisition or G decisions. T may acquire that lock during
handoff, but metadata operations never acquire T or W. Close shuts down the owned
writer before releasing its exact token. A closed core's stale lease may be retired
for synthetic restart/reuse; an old Session's later close cannot release the new
token. Reuse while the prior core is merely fenced, rather than closed, is rejected.
Unleased legacy playback retains its prior behavior. This opt-in local attachment
is not account-wide ownership, authenticated provenance or cross-process fencing.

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
