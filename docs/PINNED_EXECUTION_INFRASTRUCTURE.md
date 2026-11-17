# Pinned writer and shared fake handoff infrastructure

PR #28 is **offline infrastructure only**. It implements no full Owner Session,
operator challenge, new outer permit, real evidence admission, network activation
or CLI. Existing synthetic permits exercise the simulation. SYNTHETIC admission,
SIP readiness, strict Funds and separate spending-cap contracts are unchanged.

## Independent writer acquisition

`ExecutionOpenAnchor` is an externally retained, non-execution-capable expectation:
schema/profile, account/database UUID, canonical path, database/lock device and
inode, operator/deployment, owner identity/epoch, exact journal sequence/digest,
checkpoint hash, account revision, registration verification/expiry and collection
limit. It is caller-trusted registration, not authentication or anti-rollback
authority. Its repr omits fields. No credentials are accepted.

1. The observer releases its own lease normally; no descriptor/lease is transferred.
   `StateStore.acquire_pinned` opens the existing lock read-only, verifies pins,
   acquires nonblocking exclusive `flock` and retains it throughout writer lifetime.
2. It opens the source read-only with `O_NOFOLLOW`. Existing filesystem guards
   require canonical secure directory, ownership, restrictive permissions, regular
   single-link files, bounded size, DELETE-mode SQLite header and no sidecars.
3. `read_candidate` deserializes fd-derived bytes into literal `:memory:` SQLite.
   Preflight never gives a source pathname to SQLite. Exact schema/version,
   application ID, journal chain, checkpoint, materialized orders/reservations and
   every external binding must match. No writable connection or `_expected` exists.
4. `DurableExecutionCore.open_pinned` validates full deterministic replay with a
   storeless replica, including interrupted-tail validation. No recovery writes or
   baseline promotion occur. The exact issued candidate, unchanged source digest,
   path/lock and valid acquisition time are required for private acceptance.
5. Only after acceptance does ordinary writable SQLite open under the retained
   lease; exact source rows are checked again before baseline promotion. Canonical
   recovery/restart reuse that lease, with revision/time checks bracketing startup.
   Old permits are invalidated, incarnation advances, fresh evidence is required
   and Kill Switch remains ON. Historical replay never calls the supplied backend.

Pinned `read()` cannot adopt a different baseline. `assert_revision` compares
rather than promotes state. Registration expiry is exclusive; collection duration
is inclusive at its explicit limit (at most five seconds). UTC ordering and real
monotonic elapsed time are checked. Clock callbacks remain trusted local code.
These are bounded startup guarantees, not indefinite validity after return.

Preflight rejection creates no SQLite writes/sidecars. Failure **after acceptance**
can leave committed recovery/restart records and returns no usable owner. Subsequent
startup needs independently retained pins for actual committed state. Never refresh
pins from an untrusted database to make a mismatch pass. No production registration
or protected external anchor-refresh service is added; tests retain synthetic
writer-side pins only.

The observer remains memory-snapshot-only and nonmutating, also for the new profile.
The writer is intentionally writable after acceptance and uses canonical-path
SQLite under advisory locking. This does not sandbox a malicious same-user process
replacing files despite the lock. Supported operation is one trusted local Mac,
secure directory, authoritative database and cooperating local processes. Local
locks do not fence another database copy, host or independent broker client.

## Shared decision and actual lock order

`GuardedHTTPPaperCoordinator` explicitly selects `offline-single-order-http-v2`.
SQLite schema v2, canonical order/risk/reservation state, HTTPAttemptV2 and broker
observation validators are reused. Public reopen requires an anchor. Legacy fake-v1,
coordination-v1 and HTTP-v1 ordinary-open/replay semantics are unchanged. No migration
or rewriting of old journal bytes/hashes occurs.

`DispatchControl` owns short non-reentrant lock G. Stop registration and one-attempt
handoff admission linearize at their respective state updates under **the same G**.
Generation, stopped/fenced state, identity tickets and attempted order IDs live
there. Concrete native strings prevent subclass hashing callbacks. No clocks,
callbacks, SQLite, serialization, transport work or blocking waits execute under G.

Dispatch nests **W → T → A → O → G**: canonical writer command lock, fake transport
lock, authorization gate, ownership guard, shared decision lock. The initial A
entry lookup releases A before waiting for T. Final readiness/identity/permit/
deadline/session/policy/owner checks happen after T/A/O acquisition. G then arbitrates
Stop. Legacy control lock C is used by rearm under W (W → C → A). Stop takes and
**releases G**, then takes/releases C for the old stop signal, then waits for W.
It holds neither G nor C while waiting for W; no reverse nested G edge is added.

| G ordering | Result and emission | Durable Stop |
| --- | --- | --- |
| Stop first | DENIED/NOT_SENT, zero fake HTTP POSTs; a completed v2 admission denial retains canonical cash/fee reservations | Ticket stays pending while W is occupied |
| Admission first | Potentially sent; at most one emission. Later Stop cannot relabel it NOT_SENT | Stop registers during later persistence/transport work and waits for W without G |
| Decision persistence fails | No emission; earlier declaration remains conservatively unresolved, reservations retained, coordinator fenced | Never retry |
| Stop persistence fails | ERROR; ticket remains pending and control fenced | Never report successful completion |

**Admission is the v2 local fake handoff linearization point**, not proof of a POST.
After G is released, a decision barrier commits before the inherited fake sent-list
append/HTTP simulation. Delay between admission and emission is possible: later
Stop cannot undo earlier admission. Authorization is consumed at this admission
point. No physical real-network rollback, zero-width check/transmission window or
SQLite/transport atomicity is claimed. Legacy profiles keep sent-list semantics.

Tickets are not durable receipts. Completion requires successful canonical command
completion and an actual committed Kill Switch ON checkpoint. Failure leaves a
pending/fenced control. Restart creates stopped control, invalidates old permits
and persists Kill Switch ON; tickets/generations are not distributed fencing tokens.
Rearm requires its captured generation, no pending tickets/fence and all existing
explicit rearm conditions. Stop during rearm defeats the generation check.
Reentrant writer callbacks fence instead of nesting journal command groups.

## Versioned replay and crash behavior

The v2 trace is START → PREPARED declaration → PREPARED decision → optional BROKER
→ DONE. The minimum canonical decision tuple is `(1, order_id, generation, admitted)`;
it is also retained in the checkpoint. Unknown versions, malformed types, identity
or state mismatches fail closed. Existing codec/schema/hash formats are unchanged.
Replay consumes recorded decisions/rearm outcomes, never live G admission/rearm.

### Strict HTTP-v2 marker grammar

HTTP-v2 performs a complete structural pass over the journal before canonical
semantic replay and before pinned candidate acceptance. It also validates an
interrupted group before removing any marker or restoring its state. Hashes and
matching external tips do not substitute for this semantic validation. Malformed
history is rejected, never repaired, normalized, discarded or auto-migrated.

Every group starts with exact `START {command, args}` and ends with exact `DONE`
or `INTERRUPTED`, or is the final incomplete group at EOF. The legal intermediate
sequences are profile/command-specific:

| Command | Legal intermediate markers (each listed prefix may end at EOF) |
| --- | --- |
| prepare | none, or one PREPARED acceptance |
| dispatch | none; PREPARED declaration; declaration + PREPARED admission decision; declaration + admitted decision + BROKER |
| refresh | none, or one BROKER query observation |
| authorize, kill, revoke, context, account, restart, fence_owner | none |
| RECOVERY | Never legal in this profile; it is emitted by a different core |

The declaration/acceptance envelope is exactly `{state, clocks, stops}`. Admission
adds only `decision`, the version-1 native tuple already specified above. BROKER
adds only `response` and `at`; it must describe SUBMIT for dispatch or LOOKUP for
refresh. Denied admission cannot be followed by BROKER. DONE has exactly
`{state, clocks, stops, outcome, rearms}`, with exact `{value, error}` outcome.
INTERRUPTED has only `{state}`. Traces require concrete tuple/datetime/bool types,
compatible cumulative prefixes, UTC timestamps and canonical state field sets.
Duplicate serialized keys continue to be rejected by the unchanged closed codec.
Missing, extra, reordered, duplicated and substituted markers fail closed.

Interrupted dispatch restoration additionally binds the original issued handle
to its order, account, database, prepared owner/epoch and intent. An admission
decision requires the recorded final policy/session/revision and unrevoked,
unexpired approval/owner, using the existing approval and readiness validators
at the **recorded** decision time. A declaration alone does not prove final
authorization or transmission. Canonical replay still verifies exact state,
reservations, outcomes and retained observations; there is no second financial
or order lifecycle implementation. Historical private playback handles are not
new public permits, and no live owner is returned on rejected history.
Even a START-only dispatch tail must name its original issued handle/order. A
legitimate repeat can have an existing result and no new declaration; it remains
recoverable without a second handoff.

These checks apply only to HTTP-v2. Legacy profiles, schema v2, codec, journal
bytes and prior replay semantics are unchanged. A correctly encoded untrusted
broker response remains a supported quarantined outcome; that is distinct from
an invalid journal marker. Conservative POTENTIALLY_SENT recovery, reservations,
no-resend behavior, pinned acquisition and the G arbitration mechanism are preserved.

### Complete interrupted-prefix trace verification

Field types, cumulative prefixes and an ordered final timestamp are insufficient:
an interrupted declaration can otherwise claim Stop observations never made by
that execution path, or omit/append clock reads without changing the saved state.
HTTP-v2 therefore verifies the **actual execution prefix** before candidate
acceptance, recovery writes, durable epoch advancement or public owner return.

The structural pass still validates the entire journal first. Canonical replay
then processes groups in order. For each marker-bearing interrupted group, a
separate storeless replica reconstructs the already-verified preceding groups and
checks their exact state against the pre-command snapshot. It runs the same
`_invoke`/adapter code using only recorded clocks, Stop observations, admission
decisions and private HTTP playback. Its clock callback rejects any fresh sample.
The caller's transport, current thread's live Stop state and live G arbitration
cannot supply historical evidence.

Each existing barrier compares its complete actual payload/state against the
recorded marker. At the last committed barrier, **all** clock, Stop, rearm and
marker queues must be consumed exactly. A private playback-only exception stops
that disposable replica at this precise boundary, before response validation or
exception cleanup can obscure the boundary state. Reaching a different branch,
denying early, exhausting a queue or leaving samples unconsumed rejects the
history. Only after this proof may the existing canonical interrupted recovery
restore state and apply its conservative outcome. No sample-count table or second
financial/lifecycle engine is introduced.

| Persisted prefix | Required proof |
| --- | --- |
| START only, any supported command | No Stop/clock arrays are encoded here; invented fields fail the closed grammar. No unrecorded command effects are inferred. Original conservative restart rules apply |
| prepare PREPARED | Actual readiness/risk/acceptance path must reach that barrier with exact state and consumed samples |
| dispatch declaration | Actual claim/clock/ownership path must reach the first barrier; Stop samples from later checks cannot be inserted here |
| dispatch admission | Actual final readiness/authorization checks consume the recorded clock/Stop sequence before the recorded G decision; an impossible Stop observation cannot reach admission |
| dispatch or refresh BROKER | Actual submit/query playback, acquisition sample, projection and observation barrier must match, including receipt restoration when applicable |
| INTERRUPTED | Validate the original represented prefix before applying its canonical recovery state; older interrupted groups are checked in order, not trusted solely because later records exist |
| DONE, all supported commands | Existing complete command replay must consume every recorded queue and reproduce exact outcome/state |

No uniform Stop count is assumed: for example, a legal G-before-C Stop registration
can deny admission while the last sampled Stop value is false. The recorded G
decision is replay input, not re-derived from today's control state. This contract
does not authenticate that input or reconstruct unrecorded Stop registrations.
Clock order follows actual program consumption, including supported fail-closed
outcomes; it is not a claim of real broker/local clock synchronization.

The verifier never writes or returns its private owner/handles. Earlier interrupted
groups need not recursively spawn more verifiers when reconstructing a previously
validated prefix; the primary ordered replay has already checked them. Additional
prefix reconstruction costs time/memory as interrupted history grows. Existing
source-size/acquisition limits remain enforced and are not extended; sufficiently
long histories may fail closed. Work after the last persisted barrier remains
unproved, so unknown sends retain reservations and never trigger blind retries.

| Last committed facts | Recovery |
| --- | --- |
| No dispatch declaration | Canonical rules; never invent handoff evidence |
| Declaration only | Unresolved/POTENTIALLY_SENT; PREPARED proves neither submission nor NOT_SENT |
| Admitted decision, no BROKER | POTENTIALLY_SENT even if actual death preceded emission; retain identity/key/reservations and block retry |
| Denied decision, no DONE | Explicit NOT_SENT denial; keep reservation and stopped state pending separate accounting work |
| BROKER | Existing response/chronology/retained-evidence validation; malformed/unknown outcomes stay quarantined |
| DONE/INTERRUPTED | Exact state/outcome/trace/materialization replay, then canonical restart killed with old permits invalid |

SQLite still atomically updates journal/checkpoint/orders/reservations. Neither G
nor SQLite is atomic with fake transport. There is no exactly-once remote execution,
account-wide fencing, retry, new cancellation workflow, uncertain reservation
release or balance import. Known pre-admission failures that never reach a v2
decision retain canonical NOT_SENT handling; legacy risk accounting is not rewritten.

Tests exercise external pins, unchanged-balance history gaps, same/cross-process
contention, inode/path/symlink/hardlink/sidecar rejection, preflight byte nonmutation,
schema/hash/materialization corruption, rehashed invalid decisions, expiry/rollback,
process death before acceptance and after decision/BROKER/DONE, recovery interruption,
repeated restart, both race winners, pending Stop, failed persistence, concurrent
rearm, lock waiting, duplicate attempts and reentrant callbacks. Synthetic network
and credential traps apply. Developer tests do not constitute independent approval.

Independent Astra review should challenge lock scopes, admission/emission timing,
ticket completion, candidate promotion, interrupted replay, recovery-commit failures,
anchor lifecycle and all legacy profiles. Full Owner Session/challenge/outer permit,
protected anchor lifecycle, authenticated financial/evidence authority and real
transport admission remain separate unimplemented work requiring new authorization.


## M6-AUD-01 shared replay integrity correction

The historical HTTP-v2-only statements above describe the original pinned milestone.
M6-AUD-01 subsequently exposed a HIGH defect in the single-declaration profiles:
a duplicate PREPARED tail could supply an unproved final checkpoint even though
recovery consumed only the first declaration. Rejected M6 HEAD:
`5ea2618506bb5d72e936c6b4d719b270f9a8df44`; independent verdict FAIL / NO-GO.

The existing framing helpers and storeless prefix proof are extracted to
`paper/execution_trace.py`. HTTP-v2 still uses the same declaration + decision
sequence, decision-to-BROKER constraints, trace consumption and pinned preflight.
Legacy fake, coordination-v1, HTTP-v1 and supervised M4 now use their **own**
single-declaration grammar and actual canonical prefix replay before accepting
an incomplete checkpoint. No migration, additional historical decision marker,
financial state machine or changed valid recovery outcome is introduced.

The proof occurs in the durable semantic replay boundary before ordinary recovery
writes and before pinned candidate promotion. A malicious hash-valid/checkpoint-valid
marker cannot manufacture Stop or epoch progression. Legal legacy idempotent prepare
may have an empty clock trace; the actual command must reproduce it. Existing v2
missing/duplicate-decision, Stop, trace and preflight rejection tests remain in the
affected regression selection. M4 is still **not** added to the accepted pinned
opener profile set. See `IBKR_CRASH_RECOVERY_RECONCILIATION_V1.md` for the exact
profile matrix, proof semantics and pending independent targeted re-audit boundary.
