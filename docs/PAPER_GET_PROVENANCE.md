# Paper GET provenance admission — default-deny offline boundary

## Subsequent Single-Mac integration boundary

The [owned GET session](PAPER_TRADING.md#single-mac-owned-get-session) now provides
one concrete production consumer: an explicitly selected compatibility CLI branch
collects through the session's internally constructed existing real GET client,
retains its actual response association privately, and consumes an identity handle
directly into the existing Bridge. This is an in-process ownership/data-flow
guarantee under Tony's trusted-runtime assumptions, not a new authenticated issuer.
The old interfaces and outcomes below remain unchanged: no copied/historical report
is promoted, no authenticated EvidenceKind exists, and no execution admission opens.
No actual Broker or credential access occurs during offline development/tests.

PR #31 implements an **offline diagnostic admission boundary**, not a protected
collector, authentication service, new GET transport or credential platform.
Production authenticated-provenance admission is unimplemented and blocked.
No public fixture or outcome in this increment can authenticate Broker data.

## Three distinct trust levels

| Concept | Available evidence | What it cannot establish |
| --- | --- | --- |
| Declared context | Caller account/credential labels, generation, session, issuer label, hashes, state and local recovery assertions | Credential ownership, authentic issuer, real revocation state or actual broker acquisition |
| Collector-originated offline evidence | Existing PR #30 collector's retained request/raw response/interval, checked against its private capture and live process/thread/time state | Actual credentials, TLS acquisition or independent Broker authenticity |
| Authenticated Broker provenance | Requires future independently protected collection and credential/session authority | Not supplied by any current offline interface, registry, UUID, digest, source label or caller signature |

`DeclaredGETRegistration` v1 contains an issuer label, registration ID, declared
source/state, and the existing complete `RecoveryLookupContext`. These are claims.
There are no `trusted`, `authenticated`, credential secret, authority callback,
signature, transport or production-enable inputs. The state's ACTIVE value means
only that the caller did not declare revocation; it supplies no positive authority.

`assess_get_provenance()` defaults to INCOMPLETE without sampling clocks, collecting,
loading credentials, resolving a path or opening any connection/database. Supply
the original declaration, **independently obtained current declaration**, an existing
PR #30 report, and an explicit aware evaluation time. Optionally supply the exact
original `ControlledRecoveryGET` instance for a stronger offline consistency check.
This never calls collect(), issues a receipt retroactively or creates a new issuer.

The existing `RecoveryLookupReport` is the receipt carrier: it already binds the
original request, bounded exact bytes/fault, raw digest, response identifier,
collector instance, UTC/monotonic interval and declared recovery context. We reuse
its strict validator and the original collector's independent reconstruction/parser
instead of introducing another response parser or persistence/state machine.

## Supported scope and binding

This increment supports **one synthetic client-order-ID lookup**, not general
account observation or complete inventory. Its exact request remains the existing
`OrderHTTPRequest(Operation.LOOKUP, context.order)`:

- `https://paper-api.alpaca.markets` only;
- GET `/v2/orders:by_client_order_id?client_order_id=...`, no body or other params;
- exact expected canonical account UUID, asset, BUY whole-share Limit/DAY intent,
  client ID and optional expected broker ID;
- declared credential-context identity and positive generation, collection session,
  registration/exclusive credential expiry and bounded observation/collection age;
- canonical database identity/path, local order, owner/epoch, journal tip/sequence,
  checkpoint revision/hash and account revision.

Paths/owner/journal values remain caller-declared lexical comparison facts, never
disk reads or external-anchor verification. The report preserves original bytes;
the boundary does not reserialize them or derive a secret fingerprint. Acquisition
UTC and monotonic samples remain separate from nanosecond broker event timestamps.
No perfect local/Broker clock synchronization or original POST handoff is inferred.

The boundary checks actual nested runtime types, exact field sets, versions, enum
types, registration equality, request/context binding, UTC/monotonic collection
spans, exact expiry and report consistency. The original collector rechecks the
candidate against private captured inputs; candidate-provided digests never build
that oracle. A digest alone is neither receipt issuance nor source authentication.

An imported declaration remains IMPORTED_UNVERIFIED even if a synthetic collector
can reproduce the same bytes. Without an original collector, a structurally valid
report is merely UNVERIFIED. This branch is not a claim that the contained response
was parsed/collected by a protected issuer; callers can fabricate those data.

Existing `ControlledPaperGET` bundles, Bridge/Readiness, financial reports, READY,
MATCHED, CONSISTENT_UNVERIFIED and other unsupported values are not accepted as this
lookup's receipt. They keep their own informational/unverified contracts. Future
account/OPEN-orders/positions/asset/clock acquisition needs a separately reviewed
protected collection path, explicit per-request receipts and pagination/coverage
proof; a successful single-order lookup cannot substitute for any of those scopes.
Market Data quote provenance requires its own fixed data origin and feed scope;
it is not added to the Paper-origin-only boundary here.

## Outcomes, lifecycle and conservative semantics

| Outcome | Implemented meaning |
| --- | --- |
| UNVERIFIED | Structurally supported caller/imported receipt data; original collector has not established local issuance consistency |
| INCOMPLETE | Required input/receipt unavailable, declared state UNKNOWN, incomplete/failed collection, or catchable assessment interruption |
| INVALID | Malformed/unsupported model, binding/clock contradiction, original collector cannot revalidate, or process change during assessment |
| EXPIRED | Declared registration/credential or observation has reached its exclusive bound |
| REVOKED | A declaration says REVOKED, or a supplied collection result is locally revoked; not proof of independent revocation discovery |
| AUTHORITY_UNAVAILABLE | The original synthetic receipt passed same-collector checks, but no protected Broker authority exists |

Structural errors reject first. A well-formed revoked declaration vetoes; UNKNOWN
blocks. Changed issuer/registration/source/credential/session/account/local context
rejects before inspecting usable receipt content. Time gates veto expired or
rollback evidence. Only then can supported unverified data or a successful original
collector recheck reach UNVERIFIED/AUTHORITY_UNAVAILABLE. No precedence admits an
authenticated outcome, and successful HTTP or parser results never create one.

Actual local collector revocation also prevents its recheck even if declarations
say ACTIVE. Stale epoch/session/context declarations fail comparison against
independently current inputs. Replaying an old all-ACTIVE declaration cannot prove
revocation freshness: it can yield only unavailable authority, never authentication.
There is no durable revocation registry, issuer enrollment or resurrection protocol.

Expiry is exclusive. Fixed-offset aware datetime values are supported, while naive,
string, tuple or custom timezone substitutions reject. Both UTC and exact integer
monotonic duration constrain the receipt. Live rollback/freshness checks are reused
from the original collector; caller evaluation times do not authenticate clocks.

That collector's actual OS PID, volatile instance namespace and live Thread-instance checks
prevent fork/restart adoption of its retained proof. A new child-created collector
can only check its own explicit collection. The boundary also records its entry
PID and checks it after diagnostic construction; an observed mid-assessment fork
returns INVALID rather than publishing the tentative result. No callback or data
transformation follows that terminal process gate. This is not cross-host fencing,
a persistent process-incarnation authority or malicious same-process isolation.

The targeted thread-lifecycle repair binds to the actual originating Thread object,
not its recyclable numeric identifier, and requires that same supported thread to
remain alive. Original-thread exit cannot transfer currentness to a later Thread
with the same numeric ID. Standard Thread workers and the real main thread are
supported; dummy/foreign threads and custom subclasses fail closed. This addresses
the local lifecycle weakness tracked by Issue #32 without providing any protected
issuer, authentic credential registration or authenticated success outcome. It is
not a claim that other collectors or arbitrary Python runtimes have equivalent
thread-lifecycle guarantees. See CONTROLLED_RECOVERY_GET.md for the exact scope.

Reports and assessments are transferable **data**. Equal report copies may still
pass the original same-process collector's offline recheck. A copied/reconstructed
report without that collector cannot create issuance/currentness. Assessments have
no currentness capability and must not be reused as admission certificates. Their
fingerprints bind examined content only. Sanitized JSON labels currentness
NOT_ASSESSED and account_inventory_complete=false, suppresses identifiers, hashes,
raw bytes, account values and timestamps, and permanently sets authority_available,
authenticated, trading_authorized, retry_authorized and durably_confirmed to false.
Boolean conversion rejects. No claim of continuing validity after return exists.

404 stays evidence of that lookup's NOT_FOUND response only. Timeout, malformed
response or missing data do not prove NOT_SENT. No outcome authorizes POST retry,
releases cash/fee reservations, disables Kill Switch, applies fills, finishes
durable recovery or issues an operator permit.

## Future protected issuer dependency — explicitly not implemented

Before any authenticated provenance result is possible, independently reviewed
runtime infrastructure must establish all of the following:

1. A protected credential/session issuer owns the real credential registration,
   identity/generation and live revocation state. Caller-supplied registries,
   labels/hashes/signatures or private Python objects are insufficient. The current
   local credential loader and operator account pin are not that authority.
2. A controlled credential-bearing collector uses only approved GET methods,
   exact fixed origins/paths/parameters, TLS identity validation, bounded bodies,
   and no redirects, credential-forwarding proxies or implicit retries. It must
   bind the expected account to the actual credential registration and collection.
3. A verifiable authority-to-consumer channel binds the collector process
   incarnation/instance/session and fresh attempt to the exact request, response
   association, original bytes/digest, UTC/monotonic intervals and per-operation
   scope/completeness. Source integrity must be independent of caller assertions.
4. Current registration/revocation, credential rotation, process death, collection
   interruption, copies/replay and publication timing must be checked at that
   protected boundary. Monotonic clocks need explicit same-incarnation semantics;
   real broker clock uncertainty must not be silently replaced by simulated clocks.
5. Authenticated collection must remain separate from inventory completeness,
   financial admission, durable recovery, operator consent and execution authority.
   No provenance result alone may relax those gates.

This PR stops at that interface/dependency boundary. It implements no service,
IPC protocol, signing scheme, credential handling, authenticated GET, new permit,
SQLite change or automatic promotion of old receipts.

## Verification and unchanged execution boundaries

Synthetic tests challenge fabricated issuer/source labels, coordinated declarations,
changed epochs/sessions/accounts/orders/owners/journals, missing inputs, copies and
new collectors, forged hashes, actual runtime types, expiry/rollback, real fork and
interrupted assessment. They trap sockets, credential loading/.env, SQLite/durable
open, wire submission, Owner Session creation/rearm/permits and core submissions.
Actual commands/results are recorded in PROGRESS.md; developer tests are not an
independent Astra approval or evidence of real Alpaca authentication.

Contract A/B, SYNTHETIC execution admission, SIP quotation requirements, Owner
Session, One-Time Permit, pinned writer, Stop/Handoff, journal/codec/recovery,
reservations, Kill Switch, disabled real HTTP and historical execution gates remain
unchanged. No production integration consumes these diagnostics as authority.
