# Offline IBKR native evidence persistence and recovery V1

This milestone imports already captured native evidence into a local journal.
It cannot acquire data, dispatch or cancel orders, issue permits, clear a Kill
Switch, book fills, settle fees, release reservations or complete execution
recovery. Paper Execution and Live Trading remain **NO-GO**.

## Storage boundary and reuse decision

Before changing production code, inspected `paper/storage.py`, `codec.py`,
`durable_execution.py`, `fake_execution.py`, `pinned_storage.py`,
`local_inventory.py`, the IBKR Bridge/Reducer and evidence/admission contracts.
The minimum safe extension is an **isolated evidence profile** on the unchanged
`StateStore` schema v2, not an IBKR profile of `DurableExecutionCore`.

`ibkr/native_persistence.py` uses the existing exclusive lifetime file lease,
canonical codec, journal hash chain, SQLite FULL synchronous transactions,
checkpoint comparison and revision checks. It requires a fresh file, an owned
0700 directory outside Git and owned single-link 0600 database/lock files.
It performs no migration. Existing Fake and Alpaca files are incompatible with
this profile; the Fake-only execution core rejects the new header. Existing
financial ledger, risk, idempotency and Kill Switch code is unchanged.

The SQL `orders` materialization remains empty. The journal does **not** own
cash/shares or create another order state machine. Its header retains one
externally supplied `PreparedOrder`, idempotency key, `Reservation` and declared
`Transmission`. The unchanged `OrderRecord` reservation projection checks that
the supplied claim covers the entire intent and fee budget. This is a minimum
claim check, not financial admission or a claim on actual funds. No later native
event reduces these immutable values or upgrades the transmission claim.

## Registration and bounded import

`NativeJournalBinding` pins version 1, a canonical `.sqlite3` path, the existing
IBKR `Binding` (account/session/clientId/owner epoch/lease/database/revision/policy),
local intent/key, one `NativeOrderIdentity`, full reservation claim, original UTC
acquisition start, required history start and a maximum age of at most five
minutes. Policy, generation, query reqId, limits and Protobuf replay capability
are also pinned in the header. Opening requires the complete original registration;
the file cannot supply its own replacement registration. Changed intent/key,
identity, ownership, path or replay policy is rejected.

`NativeReceipt` imports a cumulative immutable `NativeObservation` prefix with
versioned `Provenance`, explicit evaluation time and optional history coverage
claims. The source hash covers original capture bytes and source metadata, not
caller-supplied events/snapshots. Source bytes are hex wrapped through the existing
codec without numeric conversion. Receipt order, original callback generation,
sequence, acquisition nanoseconds, packet/message IDs and original Classic tokens
or Protobuf presence evidence survive restart. No native timestamp is reinterpreted
as a local UTC timestamp. Whole transport frames remain external evidence: this
journal preserves Bridge captures and reported packet-validation failures, not a
second wire log or proof that a packet was physically received/fully decoded.

There are at most 32 committed receipts and 8,000,000 canonical payload bytes per
file, a 32 MiB opening bound, existing Bridge record/total/event limits and codec
bounds. Unsafe/unencodable or oversized input fails with the existing fixed
`StorageError` and fences the current owner. It is never truncated into successful
evidence. A bounded contradictory receipt is retained with fixed quarantine
diagnostics. A failed append has an uncertain commit outcome until the file is
closed and reopened; the old owner cannot continue recording.

## Deterministic replay and uncertainty

The new `callback_bridge.replay_native_captures` uses the existing native
projection, Protobuf/Classic pairing, raw Classic presence validation and
`observations.replay`/Reducer. There is no alternate fill reducer. It validates
capture bounds, timestamps, exact sequence/generation and packet ID/message ID
consistency. For Classic native callbacks it requires the retained pre-SDK raw
field capture. Existing H1 absent-versus-zero checks and M1 single-End/query
lifecycle checks still apply.

F1 remediation additionally requires each supported Classic packet (3/11/55/59)
to contain exactly one raw capture immediately followed by its corresponding
callback. Packet ID/message ID/generation and source ordering must agree. A
closed correspondence check covers every raw field, callback parameter type,
float bits, Decimal exponent and retained SDK constructor member, including
unprojected contract/commission metadata. Missing members are rejected, never
filled with defaults. The four pinned shapes are checked against the official
1052.1 decoder: changing raw fields alone quarantines; decoding those changed
fields with the SDK produces the matching native values accepted by this check.
It constructs no financial event or SDK decoder during recovery and cannot accept
arbitrary message shapes. The unchanged Reducer separately decides whether the
corresponding native values are supported.

The same check runs in native Bridge observations and again when the existing
journal `_apply` imports sources for append or reopen. A caller-supplied consistent
snapshot/hash is insufficient. Fixed `native_classic_correspondence` diagnostics
quarantine contradictions while retaining both byte sources. Older contradictory
journals with an accepted consistent checkpoint fail replay/checkpoint comparison
and cannot open; there is no automatic repair, migration or checkpoint rewrite.
Tests preserve their original bytes. Internally matching raw/callback forms remain
claims: an attacker supplying two coherent forgeries is not authenticated by this
consistency check.

F2 remediation validates the complete existing type-tagged source grammar before
constructing dictionaries or SDK-like objects. Duplicate member names are rejected
even when identical or located in unprojected metadata. Type tags, payload arity,
Boolean/None spelling, canonical numeric and hex strings and structural/byte bounds
must match the encoder. Bare JSON objects/numbers/constants cannot hide coercions;
all callback/raw envelopes must have tuple args and dict kwargs. No malformed
Boolean becomes False, no extra payload is ignored and no duplicate member can
overwrite its predecessor. The fixed diagnostic is `source_encoding_invalid`;
raw Classic validation also retains its existing fixed failure diagnostics.
Original source bytes, including contradictory forms, remain unchanged in receipts.
This validation is not financial admission: canonical nonfinite/unset values may
be retained as data while existing semantic/financial checks still reject them.

F3 follows the pinned SDK's `utils.decode(Decimal)` lexical semantics in all four
native Classic Decimal slots: orderStatus filled/remaining and execution
shares/cumQty. Exactly `2147483647`, `9223372036854775807`,
`1.7976931348623157E308` and `-9223372036854775808` decode to the SDK's Decimal
UNSET value, `Decimal(2**127 - 1)`. A normal Decimal made directly from these tokens
does not correspond. Alternate ordinary numeric spellings are not inferred to be
sentinels. The comparison retains exact type and Decimal representation. Empty
fields remain forbidden by H1; explicit zeros retain their representation. An
unset execution quantity remains unusable by the unchanged Reducer; orderStatus
is still only identity evidence, never fill accounting. No sentinel becomes zero,
financial completeness or permission.

Protobuf import requires explicitly supplied verified SDK `EWrapper` generated
types. Recovery itself constructs no SDK client, decoder or transport and cannot
query the Broker. Omitting/changing the registered replay capability cannot open
the file. The source label and supplied wrapper are not credentials or identity
authentication; the official pinned SDK is independently exercised offline by
the verification tool.

Every open replays all committed prefixes and compares the recomputed checkpoint.
Journal hash failure, checkpoint mismatch or registration mismatch rejects the
open. Exact retry of the latest receipt is a no-op. New captures remain retained
even if their identical execId/fee observations fold semantically. Reusing an
evidence ID with changed contents, rewriting a capture prefix or conflicting
account/client/session/order/fee evidence quarantines the journal. Quarantine is
monotonic across committed receipts and cannot be cleared by a clean prefix.
No cross-file or account-global idempotency claim is made.

Missing fees remain `None` and INCOMPLETE. Delayed fees for observed executions
can restore internal consistency. Conflicting fees/corrections and unsupported
execution-correction relationships remain quarantined. Explicit native zero is
preserved separately from absence. A commission's presence never proves finality.
`orderStatus`, End markers and consistency do not prove complete fill accounting,
complete history, terminal order status or absence of other obligations. Existing
query-owned late Details are rejected, while supported async reqId=-1 and delayed
commissions remain valid.

History coverage is only a supplied claim. Missing/gapped coverage is INCOMPLETE;
contradictory intervals quarantine. Even internally consistent claimed coverage
always reports `history_coverage_verified=false`. UTC freshness uses the supplied
evaluation time and the original acquisition anchor, never reopen time. It is a
deterministic check, not a trusted clock or independent cross-clock attestation.

SQLite commits journal and checkpoint together. Process exit before commit leaves
the previous state; exit after commit replays the full committed receipt. Interrupted
replay makes no application writes and releases the file lease. SQLite may process
or retain a rollback sidecar according to its own recovery rules; this module
never deletes sidecars. It never guesses the Broker's outcome, automatically
resends an order or completes a pending external operation. All supplied cash,
share and fee claims remain retained across restart, including partial/unknown
outcomes and quarantine.

## Result and external blockers

`RecoveryReport` is not truth-testable. Its status describes consistency of local
evidence only. Every result explicitly has `execution_authorized=false`,
`execution_fenced=true`, `recovery_required=true`, no reservation release, no
verified Broker outcome, no verified fee finality and no verified history coverage.
Public JSON omits account/order/exec IDs, file paths, amounts and native source.
The private file is neither encrypted nor cryptographically authenticated.

The file lease protects cooperating writers at one stable local path. It is not
an account-wide fencing service or protection against hostile filesystem owners,
DB clones/rollback or cross-host writers. Private mode checks do not supply a
hostile-filesystem sandbox. Invalid bounded receipts persist their quarantine;
rejected/uncommitted input stays outside the accepted journal, with the current
owner fenced and every subsequent recovery still execution-fenced.

External blockers remain: independently authenticated Paper identity/permissions,
complete financial/liability/order history and local reservation ownership,
trusted clock/acquisition attestation, supported fee finality/correction semantics,
reviewed execution and reconciliation integration and separate operator approval.
This milestone provides no positive funding or execution admission. It cannot be
used to switch off Read-Only API settings or remove the Fake-only execution guard.

## Verification

`tests/test_ibkr_native_persistence.py` uses fictional sources and private temporary
SQLite files. It covers duplicate/conflicting executions, fees/corrections, identity
and key mismatches, stale/partial/unknown observations, incomplete history, retained
BUY/SELL claims, source rewriting, bounds, file permissions/lease, hash/checkpoint
tampering, interrupted replay and real subprocess exit before/during/after commit.
The existing Fake core rejects this profile without touching its data.

`tools/verify_ibkr_native_execution.py --sdk-source <official-pythonclient>`
adds Classic and paired Protobuf persistence/restart/delayed-fee verification with
the official pinned SDK 1052.1, fictional FakeSocket packets and socket audit denial.
F1 verification also runs under macOS Seatbelt `(deny network*)`, including all
52 Classic raw positions, retained callback member types, missing/extra callbacks
and Protobuf pairing. `--f1-only --reproduce-f1` selects the rejected expectations
and must run against rejected production source; it is not a production bypass.
`--f1-synthetic-journals <fresh-synthetic-directory>` retains the eight fictional
old-candidate journals in reproduction mode. Against remediated source without
that mode it only verifies those known synthetic journals are rejected unchanged.
Actual command results are recorded in `PROGRESS.md` after local verification.
`--f23-only --reproduce-f23` reproduces the F2/F3 assertions against rejected
production source. `--f23-only --f23-synthetic-journals <known-fictional-directory>`
verifies the three retained pre-remediation synthetic journals reject unchanged.
These verifier-only flags confer no runtime capability or authorization.
Independent Astra High review is still required; no new independent acceptance
is claimed here.
