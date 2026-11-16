# Offline crash recovery and execution reconciliation V1

Status: M6-AUD-01 HIGH remediation, pending independent Astra High targeted re-audit.
The independent audit rejected `5ea2618506bb5d72e936c6b4d719b270f9a8df44` with
**Security Acceptance: FAIL / PR DELIVERY: NO-GO**. That verdict is preserved;
developer corrections do not constitute independent acceptance. No accepted
financial policy, Phase 2 approval or real execution readiness is asserted. Funding Admission, Paper Execution and Live Trading are
**NO-GO**.

## Verified base and scope

Base: `592ad985e05994b2ef5647658755659937fd7c1b`. GitHub main matched it, PR #66
was merged, and post-merge push CI run
[43975832879](https://github.com/liltonyli/AlphaForge/actions/runs/43975832879)
completed successfully, including Tests and Ruff job `133679423717`. The original
worktree and new worktree were clean before coding. Independent branch:
`feature/ibkr-crash-recovery-reconciliation-v1`; worktree:
`/private/tmp/alphaforge-ibkr-crash-recovery-reconciliation-v1`.

This module is **assessment only**. It neither opens a production Broker connection
nor executes recovery actions. Existing explicit `SimulationRecovery` remains the
separate synthetic canonical restart path. The assessment does not append restart,
INTERRUPTED, Stop, approval, order or native receipt records. SQLite may perform
its existing rollback-journal housekeeping when opened; this is not an OS read-only
SQLite reader. The module never deletes sidecars, truncates a journal or repairs
an invalid checkpoint.

## Existing infrastructure and remaining integration gap

| Inspected implementation / contract | Reused behavior or boundary |
| --- | --- |
| `paper/storage.py` | Exclusive cooperating local file lease; schema v2; hash chain, sequence, SQL materialization and checkpoint validation; FULL synchronous transactions |
| `paper/durable_execution.py` | Canonical exact intent/key/approval replay; existing interrupted-prefix restoration; no external transport during historical playback |
| `paper/pinned_storage.py`, Pinned Execution Infrastructure | Independent expectation model; canonical path and file guards reused through `local_inventory`; M4 is not an accepted pinned-opener profile, so no profile expansion or writable promotion is added |
| `paper/dispatch_control.py` | Existing Stop/admission ordering stays unchanged; no new arbitration or rearm |
| `paper/reconciliation.py` | Local correspondence is not authenticated remote history; no MATCHED-to-permission conversion |
| `paper/recovery_get.py` | Controlled supplied HTTP lookup does not prove safe retry; its Alpaca schema and credential boundary are not repurposed for IBKR |
| `paper/owner_session.py` | Volatile consumed permits and explicit canonical restart remain authoritative; HTTP-v2 owner/session is not adapted into a new IBKR issuer |
| `ibkr/native_persistence.py`, Native Persistence Recovery V1 | Original registration, receipts, acquisition bounds, provenance, generation/request/capture prefix checks, replay, quarantine and immutable reservation/transmission claims |
| `ibkr/native_reconciliation.py`, Native Fill/Fee Reconciliation V1 | Existing Module 5 `_project` and public invariant/capture correspondence checks; exact execId deduplication, partial fills, cumulative gaps, delayed/orphan/conflicting fees |
| `ibkr/supervised_lifecycle.py`, Supervised Order Lifecycle V1 | `_SimulationCore` full semantic replay and existing `_apply_interrupted`; `initial_binding` supplies the established fictional UUID/Paper-account association |
| `ibkr/runtime_lease.py` | Local per-client ownership is not account-wide identity/fencing; assessment does not acquire a live runtime client or invent a new epoch |
| Risk / Kill Switch / reservation core | No changes. No native-to-ledger booking, balance update, inventory credit, SELL permission or reservation-release call |

The missing integration was an auditable cross-journal assessment with exact local
order/owner correspondence, separate uncertainty dimensions and no cached public
verdicts. The initial candidate added one production module without changing shared replay.
M6-AUD-01 below corrects that insufficient trust boundary in the existing durable
core. It reuses HTTP-v2's framing and actual-prefix verification mechanism with
each original profile's grammar; it does not impose HTTP-v2's second declaration
on legacy/M4. Decoder, state machine, schemas and financial contracts are unchanged.

## API and evidence lifetime

`assess_crash_recovery(RecoveryContext(...))` returns `CrashRecoveryReport`.
Construction issues no capability and does not acquire an owner. Every access to
findings, aggregate/dimension outcomes, local reservation/transmission, native
reconciliation or JSON reacquires and revalidates the underlying journals. There
is no cached validity bit, report acceptance token or caller-supplied finding list.
An empty/directly constructed report without supported evidence is INVALID.

The caller must independently retain the original `ExecutionBinding`, canonical
private root, expected current epoch, expected M4 plan commitment, expected profile,
and optional journal tips. Native evidence additionally requires its entire original
`NativeJournalBinding`, original `Policy`, replay limits and pinned wrapper context.
These are local registration expectations, **not authentication**. They must not be
silently replaced with values read from a rejected database. The M4 legacy fake
profile is accepted only when explicitly selected; the default is the current M4
admission profile. Other profiles and unsupported context versions fail closed.

Both files must be distinct canonical `.sqlite3` paths directly inside the declared
owned private 0700 root outside Git. Existing single-link, regular-file, 0600,
ownership and no-symlink checks apply to database and persistent lock files. Local
input is bounded to 64 MiB; native journal retains its stricter 32 MiB and existing
receipt/payload bounds. The implementation holds the local journal lease while
opening/replaying the native journal, then checks revisions before releasing both.
Nonblocking contention fails closed. This gives cooperating local consistency,
not an atomic two-database transaction or hostile-filesystem protection.

The local replay is a disposable storeless `_SimulationCore`. The existing replay
checks full committed history and proves the actual incomplete execution prefix
before accepting its checkpoint, then applies the tail in memory using its original
conservative recovery semantics. It never returns that replica or its private
historical handles. No `open`, `_operate`, `restart`, `refresh`, dispatch, approval
or rearm operation is exposed by the recovery report.

The native journal replays every committed receipt with original capture bytes,
source hashes, provenance and generation. Module 5 projects that replay under its
original limits/wrapper and rechecks capture/event/snapshot correspondence. Exact
PreparedOrder includes order/client/key/intent/side/quantity/limit/fee/preparation
time. Native identity includes account/clientId/orderId/permId/conId/symbol and
exact execution execId. Source orderRef is never treated as a local idempotency key.
Native acquisition owner remains the original M4 `initial_binding`; after an
explicit canonical restart the current expected epoch changes, but original native
provenance is never relabeled with the new epoch.

Repeated JSON is deterministic for unchanged journals, context and explicit UTC
evaluation time. Reads after deletion, corruption, lease acquisition or changed
registration fail closed. Evaluation time is an explicit diagnostic input, not a
trusted time oracle or live monitor. Reopening never renews native acquisition age.
A returned Module 5 object is a detached historical evidence projection under its
own revalidation contract, not a continuing lease on the files.

## Findings and permanent fences

Reports separate local journal integrity, interrupted transaction state, local
owner expectations, cross-journal correspondence, committed native evidence,
fill and commission coverage, original-source freshness, status consistency,
remote transmission uncertainty, account history, financial/inventory uncertainty,
persisted Kill Switch, external fencing limitations and required independent review.

All remote outcome, account history, financial, external fencing and authorization
dimensions remain at least INDETERMINATE. A local consistency dimension can be
CONSISTENT_UNVERIFIED, but aggregate success/permission is impossible. Exceptions
produce fixed INVALID diagnostics without private exception text.

`execution_fenced=true` means **this assessment interface cannot execute**.
`persisted_kill_switch` separately reports whether the verified committed checkpoint
contains Kill Switch ON. A crash can leave a prior OFF checkpoint even if a dead
process had fenced its volatile state. That case is BLOCKED with
`durable_stop_not_established`; the report does not pretend it persisted a Stop.
A pending tail remains INDETERMINATE even if an earlier checkpoint was killed.
Existing explicit M4 recovery starts killed and invalidates old handles. It is
regression-tested separately and never invoked automatically by assessment.

Consumed consent identities stay in canonical history. No permit is reconstructed
for a caller, no order is resubmitted and no UNKNOWN becomes authenticated success.
A PREPARED declaration or admission-without-response remains POTENTIALLY_SENT under
existing M4 restoration even when a synthetic test knows emission did not happen.
Before a local declaration, absence of a record proves nothing about other clients
or unrecorded remote activity. A local BROKER_CONFIRMED value is explicitly only a
simulated result; remote outcome remains unknown in every case.

Full native fills and all observed commissions do not establish authenticated
Broker confirmation, final fees, complete account history, settled cash or sellable
inventory. A terminal native status remains identity-only under the accepted native
projection; numeric status comparison requires a separately accepted contract.
Module 5's exact deduplication, correction quarantine and fee subtotals are reused.
Missing fees stay missing, explicit zero stays zero, delayed fees can improve local
association but never release a claim. Native/local transmission or reservation
contradictions block the correspondence and suppress the returned native projection.
The local reservation property is the historical canonical projection, including
any legacy definite-denial semantics; it is never release authority. The underlying
native file retains its full original claim even if the local projection conflicts.

Public JSON contains only fixed enums and fixed Boolean flags. It excludes accounts,
IDs, hashes, filenames, raw captures, amounts, counts and timestamps. Authentication,
funding, execution, trading, SELL, inventory credit, reservation release, remote
outcome/history/finality verification and account-wide fencing flags are false.
Boolean use raises TypeError; the existing permit registry cannot consume a report.

## Crash-point matrix

All fixtures are explicitly synthetic. A–H use the canonical M4 core seams;
existing full `SupervisedSimulation` regressions independently exercise the outer
M1–M4 checks and actual Stop/admission ordering. J also has real subprocess exit
coverage in the reused native suite, not merely an exception simulation.

| Point | New test / affected regression | Expected evidence and result |
| --- | --- | --- |
| A Before approval persistence | `test_lifecycle_crash_matrix[A]` | Incomplete authorize START; no recreated approval/permit |
| B After approval persistence, before use | matrix `[B]`; `test_explicit_restart_before_unused_approval_preserves_consumption` | Original consent retained; restart empties handles and rejects old permit/report |
| C Before intent persistence | matrix `[C]` | START-only prepare; no fabricated order/reservation |
| D After PREPARED declaration | matrix `[D]` | Memory restoration POTENTIALLY_SENT; cash/fee claim retained |
| E After admission, before emission | matrix `[E]`; M4 remediation `test_crash_after_admission_before_emission_is_unknown` | No emission in fixture, but declaration cannot prove NOT_SENT |
| F After possible emission, no response | matrix `[F]` | One fictional emission, no response; unknown and no replay send |
| G After uncertain Broker-like response | matrix `[G]` | Committed malformed BROKER response stays uncertain |
| H After simulated execution observation | matrix `[H]` | Existing response validation may recover simulated confirmation; real outcome unknown, reservations retained |
| I Before commission | `test_I_missing_delayed_duplicate_fees_and_native_sources` | Exact duplicate fill folds once; delayed fee changes association only |
| J During native commit | `test_J_K_uncertain_native_commit_before_publication[False]`; native `test_process_exit_around_sql_transaction_retains_claims[uncommitted]` | Prior committed prefix; sidecars left to SQLite, no manual cleanup |
| K Commit before publication | J/K `[True]`; native subprocess `[committed]` | Actual committed receipt recovered, no success inferred from interrupted caller |
| L Publication/cleanup | `test_L_publication_and_cleanup_failure_do_not_modify_journals` | JSON publication failure has no journal effects; cleanup failure invalidates assessment |
| M Restart/replay | `test_M_replay_interruption_releases_lease`; native interrupted replay tests | No application write; lease released after interruption |
| N Owner release/reacquisition | `test_N_restart_reacquisition_old_permit_and_epoch`; runtime lease and pinned regressions | Concurrent opener rejected; stale epoch rejected; explicit restart killed, no sends |

Additional new tests cover hash/sequence/checkpoint/profile/semantic corruption,
rehashed impossible commands, original native source changes between public reads,
wrong owner/session/client/account/database/lease/intent, native generation,
missing history, expiry and clock rollback, copied paths, restored snapshots with
and without an independent tip, coherent deterministic repeated reads, exact
original provenance after explicit restart, conflicts and invalid report use.

## Owner, clone and rollback limits

| Scenario | Supported local finding | Unsolved boundary |
| --- | --- | --- |
| Same owner, repeated assessment | Exact binding, epoch, hash/replay and no application mutation | No execution owner/capability issued |
| Explicit canonical restart | Expected current epoch must change; original native owner retained | Caller must independently retain updated registration; assessment never refreshes it |
| Stale epoch/session/lease or wrong root/path | INVALID against supplied/persisted registration | Cannot independently authenticate the supplier |
| Concurrent cooperating opener | Lease acquisition fails closed | Locks do not govern other paths/hosts/Broker clients |
| Copied directory at a new path | Original canonical path fails | Coordinated rewriting of every claim is not authenticated |
| Old snapshot with independently retained newer tip | Tip mismatch rejected | If all supplied local pins roll back together, offline replay can be internally valid |
| Same-path replacement / cross-host clone | External limitations remain INDETERMINATE | No persistent inode anchor for M4 or trusted monotonic authority is added |
| Unknown external orders/activity | Account history and remote outcome remain unknown | End markers and client scope are not account-wide completeness |
| Native fill vs local reservations | Exact claim comparison, no booking/release | No accepted current complete account reservation inventory or settlement authority |

A new accepted operational recovery contract and trusted external authority are
required for monotonic owner registration, cross-host/account fencing, complete
history, authenticated order outcome and any restoration of execution. Neither
SQLite nor local admission is atomic with Broker network behavior. There is no
global exactly-once promise. See the separate
[Real Paper Read-Only Connection Gap Matrix](IBKR_REAL_PAPER_READONLY_GAP_MATRIX.md).

## Independent audit handoff

This is developer evidence, not an independent audit. The exact final local HEAD,
file hashes, command selections, OS profile and logs are recorded in PROGRESS and
`/private/tmp/alphaforge-m6-verification/`. Review should independently challenge:

- Both lease lifetimes, cleanup failures and no application mutations on assessment.
- M4 historical/interrupted semantics, including the difference from HTTP-v2.
- Original owner vs restart epoch, canonical path/root and caller-held tip limits.
- Repeated public reads after source corruption, partial commits or contention.
- Native/local contradictions and M5 capture correspondence under original limits.
- Fixed public diagnostics, directly constructed requests and permit misuse.
- The distinction between interface fencing, committed Kill Switch and global fencing.

No independent Astra High acceptance of this remediation has been received. No push, PR,
merge, Broker connection, real issuer, spending or paid service is part of delivery.


## M6-AUD-01: semantic proof before checkpoint trust

The original independent fixture starts from a valid incomplete dispatch declaration,
appends a second PREPARED with a valid hash chain and matching SQL checkpoint, and
optionally changes killed or epoch in that second marker. The prior `_replay`
assigned the last marker's state directly to `_persisted`, while
`_apply_interrupted` restored only the first declaration and could ignore the
second. Module 6 then read killed/epoch from the unproved checkpoint. This was a
HIGH recovery-integrity defect despite permanently false execution flags.

The earliest common semantic boundary is `DurableExecutionCore._replay`, called
by `_load_history` before checkpoint acceptance, ordinary startup recovery writes,
pinned writer promotion, storeless inventory inspection or M6 result publication.
`StateStore.validate_rows` remains responsible for SQL shape, chain and materialized
rows only; it cannot validate profile-specific command history. No SQL schema,
codec, journal bytes or database baseline is rewritten by the fix.

Existing HTTP-v2 helpers and prefix verifier now live in `paper/execution_trace.py`.
`guarded_http` reuses them with its unchanged v2 grammar. The shared durable core
selects the following original single-declaration profiles explicitly:

| Profile | prepare START arity | Legal dispatch intermediate prefixes |
| --- | --- | --- |
| `offline-fake-execution-v1` | 2 | empty; PREPARED; PREPARED then BROKER |
| `offline-supervised-slot-admission-v1` | 2 | empty; PREPARED; PREPARED then BROKER |
| `offline-single-order-coordination-v1` | 3 | empty; PREPARED; PREPARED then BROKER |
| `offline-single-order-http-v1` | 3 | empty; PREPARED; PREPARED then BROKER |
| `offline-single-order-http-v2` | 3 | empty; declaration; declaration + decision; declaration + admitted decision + BROKER |

For every profile, prepare allows at most one PREPARED, refresh at most one BROKER,
and authorize/kill/revoke/context/account/restart/fence_owner allow no intermediate
markers. START has exactly command/tuple args with the command's original arity.
Dispatch order ID and concrete positive integer handle, and refresh identity/time,
retain their exact grammar. The pending dispatch handle must identify the original
order's existing private grant. No new grant is issued by this check.

PREPARED has exactly state/clocks/stops, except v2's second marker additionally
contains its original decision tuple. BROKER adds exactly response/at; HTTP
records must correspond to SUBMIT or LOOKUP as appropriate. DONE has exactly
state/clocks/stops/outcome/rearms; INTERRUPTED has only state. Canonical state
field sets, tuple/datetime/bool trace types, UTC times, response encoding, cumulative
trace prefixes, decision version/order/generation/types and denied-decision/BROKER
relationships remain checked. RECOVERY, duplicate/reordered/extra markers or
incompatible payloads are rejected, never dropped or normalized.

Structural legality is necessary but insufficient. At a marker-bearing incomplete
boundary a disposable storeless replica reconstructs the already verified preceding
history and runs the **same canonical command and adapter** to the exact final
committed barrier using only recorded clocks, Stop/admission samples and private
playback. Each barrier must match its complete payload/state. All trace and marker
queues must be consumed exactly there. Early return, impossible Stop branch, extra
samples, missing samples or fabricated killed/epoch/revision fail verification.
The existing private barrier-completion exception retains the actual persisted
snapshot before exception cleanup can alter the disposable replica.

Only that verified snapshot can establish `_persisted`; `_load_history` then
compares it with the SQL checkpoint. A START-only tail has no recorded effects and
uses the independently replayed preceding state. Already committed INTERRUPTED
groups are checked before applying their original recovery semantics. Previously
verified groups are reconstructed without recursively repeating their verifiers;
framing checks remain active. No caller transport, fresh clock, live G decision,
new owner or permit is used as historical evidence.

Legacy fake/M4 idempotent prepare is a deliberate compatibility detail: it can
emit a PREPARED acceptance with zero clock samples. This is allowed only by the
single-declaration prepare grammar, and actual execution still has to reproduce
it. The existing idempotency regression initially caught an overstrict extracted
minimum-clock check; its assertion remains unchanged and now passes. HTTP-v2's
existing trace grammar and admission-decision requirement are preserved.

M6 now checks expected epoch/time and reports persisted Kill Switch from the
semantically verified `_persisted` snapshot, **before** in-memory conservative
interrupted recovery. The three distinct facts remain:

1. Verified historical Kill Switch ON: supported by actual committed history.
2. Assessment execution-fenced: this interface cannot execute, always true.
3. Kill Switch persistence unverified: invalid/unavailable history, never ON.

For readable history rejected at semantic or registration validation, every
integrity/owner/Stop outcome is INVALID and the transmission accessor conservatively
returns POTENTIALLY_SENT. That value means a send cannot be excluded, not that a
valid local handoff was reconstructed. Invalid amounts remain uncertified (`None`);
original reservations/liabilities remain unchanged in the forensic journal and
release/booking/SELL flags stay false. Missing/unreadable evidence still supplies
no recovered transmission value. No failed report is a retry or approval token.

Original audit scripts/assertions and all three saved databases remain unchanged.
New independent deterministic cases additionally challenge single-marker fabricated
state, invalid ordering/types/arity/identity/trace consumption, semantically invalid
checkpoints and earlier INTERRUPTED history, legal Stop/restart and idempotent
prepare, plus v2 missing/duplicate/denied admission decisions. Every rejected
synthetic file is checked for no application write, no caller transport request,
no owner returned or restart/approval operation, and retained original liabilities.
Actual counts, the retained compatibility failure, warning investigation, and final
verification artifacts are recorded in PROGRESS.md.

This correction proves program/history correspondence, not source authentication,
complete remote history, account-wide fencing, coherent anti-rollback or remote
exactly-once execution. Prefix reconstruction can add replay cost; no new bounds
or performance guarantee is claimed. Independent targeted re-audit is required.
