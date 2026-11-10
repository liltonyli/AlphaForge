# Offline controlled order-recovery GET

PR #30 supplies a **synthetic, read-only, non-authorizing observation contract**.
It has no runnable CLI, network transport, credential loader, database discovery,
SQLite access, durable recovery integration or execution adapter substitution.
Nothing here enables real Alpaca GET or POST.

## Interfaces and scope

- `RecoveryLookupContext` v1 declares the exact existing Paper order and local
  comparison context. Constructing it does not verify those facts externally.
- `RecoveryGETResponse` v1 binds one explicit synthetic reply/fault to the context
  fingerprint and the existing `OrderHTTPRequest(Operation.LOOKUP, order)`.
- `ControlledRecoveryGET(context=None, responses=(), clock=None, monotonic=None)`
  defaults to OFFLINE. A configured instance owns at most one response and one
  explicit `collect()` attempt, including failed/interrupted attempts.
- `is_current(report, current_context)` requires independently supplied current
  facts. It is a same-instance consistency/freshness check, never a permit.
- `revoke()` irreversibly revokes this volatile collector only. It does not revoke
  broker activity or alter any durable order, owner, authorization or Kill Switch.

The supported order remains the existing `PaperOrder` subset: US equity/ETF,
whole-share BUY, simple Limit/DAY, no replacements or extended-hours execution.
The exact origin, method, path, client-order-ID encoding and GET query come from
existing wire contracts: `https://paper-api.alpaca.markets`, GET
`/v2/orders:by_client_order_id?client_order_id=...`, no body or other parameters.
Caller-provided request objects must be exactly equal to that generated request.
There is no arbitrary URL/transport/credential argument or runtime activation switch.

## Explicit context and data ownership

Required context fields include schema version, Paper environment/origin, expected
canonical account UUID, credential-context label/epoch, collection session ID,
registration/expiry and credential expiry, maximum observation age/collection span,
canonical PaperOrder (including exact client ID/asset/intent), optional known broker
ID, local order ID, full ExecutionBinding (account, full database ID and path), owner
ID/epoch, journal sequence/head hash, checkpoint revision/hash and account revision.

Paths are checked **lexically** for absolute normalized form. The collector never
resolves, stats or reads them and never reconstructs omitted facts from a database.
Journal/checkpoint/owner values are caller assertions for comparison, not verified
journal integrity or ownership fencing. Credential context is a label, not actual
keys or authenticated provenance. Context fingerprints bind supplied content only.

The constructor strictly validates and detaches context/order/intent/request and
response wrappers. Immutable atoms may be reused; the caller's dataclass wrappers
are not retained. The previously audited response snapshot helper is reused.
Exactly one HTTPReply/HTTPFault is permitted (or zero for a missing-response test),
with exact concrete types, field sets, typed fault values and a bytes body no larger
than the existing MAX_RESPONSE_BYTES (2 MiB). Duplicate/extra scripts, unknown
versions, malformed runtime graphs and unsupported nested types fail closed.
No caller copy/serialization hooks or mutable containers form part of the contract.

## Collection and observation facts

A collection captures a synthetic acquisition interval using injected UTC and
nanosecond monotonic test clocks around consumption of the retained fixture. A
fresh one-response `SyntheticOrderHTTP` and `PaperOrderHTTPClient.lookup()` reuse the
existing JSON/order parser, exact Decimal handling, nanosecond broker timestamps,
identity/asset/side/quantity/limit/DAY/status checks and optional known broker ID.
Only the additional mandatory account_id presence and simple-order metadata checks
are layered over that parser. No second order parser, risk engine or ledger exists.

The base lookup parser tolerates absent account_id. **This contract does not:** an
otherwise matching response lacking it is INCOMPLETE, with no published OrderView.
It cannot infer account identity from the requested client ID or dummy parser
credential context. Present inconsistent identity or unsupported order semantics
are INVALID. Unknown inert vendor fields may remain in the exact raw bytes; they
supply no authority. Unsupported lifecycle/replacement/asset fields are rejected by
the existing parser. Partial fills, pending cancellations and supported terminal
states may be described as unverified facts, never applied to canonical accounting.

A report retains the exact request, detached context, response ID, exact raw
response/fault, raw bytes digest, wire diagnostic code, optional parsed OrderView,
UTC acquisition interval, monotonic bounds, expiry, findings and volatile issuer
namespace. Raw bytes are never normalized or reserialized. Broker event timestamp
strings remain distinct from local acquisition times. No handoff time is invented;
there is no comparison to an unknown original POST or promise of real broker/local
clock synchronization. Existing parser future/stale timestamp checks remain in force.

All reports permanently expose `authenticated = false`, `durably_confirmed = false`,
`trading_authorized = false` and `retry_authorized = false`. Boolean conversion rejects.
Sanitized `to_json()` excludes account/order IDs, paths, raw response, credential
labels and prices; it labels currentness NOT_ASSESSED, previous POST disposition
UNKNOWN and durable recovery completion false. Serialization is diagnostic, not
collection registration or a substitute for currentness.

## Outcomes and precedence

| Outcome | Meaning |
| --- | --- |
| OFFLINE | No configured context, clocks/credentials/protocol are not invoked |
| OBSERVED_UNVERIFIED | Required fields match the declared context within a bounded synthetic observation; no authenticity or durable conclusion |
| NOT_FOUND | This particular synthetic GET returned 404; no negative existence or POST-transmission proof |
| INCOMPLETE | Missing reply/account field, timeout, connection/TLS/429/5xx/other HTTP failure, interruption or clock ambiguity; no usable observation |
| INVALID | Invalid input graph/version/binding/request, unsupported/contradictory data, malformed JSON, or an attempted repeat/reentrant/wrong-thread collection |
| EXPIRED | Context/credential/report time budget elapsed, or existing parser rejected stale event evidence |
| REVOKED | This collector was explicitly locally revoked |

Precedence is phase-specific and fail-closed. Existing local revocation wins first;
preflight structural/thread/reentry errors return INVALID before collection. Default
OFFLINE and already-used rejection do not sample clocks. During collection, final
revocation/time/clock checks veto **every** parsed outcome: REVOKED, known EXPIRED or
INCOMPLETE/CLOCK is returned rather than publishing a report with invalid timing.
With valid timing, parser contradictions/malformed/unsupported fields are INVALID,
stale fields EXPIRED, query failures/missing evidence INCOMPLETE, and only then can
404 or matching facts yield NOT_FOUND/OBSERVED_UNVERIFIED. A failed timing gate drops
the tentative complete candidate; it does not manufacture successful evidence.

**404, timeout or any successful GET never permits POST retry.** The report contains
no claim that a previous POST was NOT_SENT. A terminal observation cannot release
cash/fee reservations, apply fills, disable Kill Switch or finish durable recovery.

## Currentness, clocks and restart

Fixed-offset aware datetime objects are supported and normalized for comparisons;
naive/string/tuple/custom-clock-domain values reject. Context lifetimes, maximum age
and collection spans are explicit, capped at five minutes, with span <= age. There
are no fabricated balances/fees/market observations or freshness defaults.

Monotonic samples are exact nonnegative bounded integers; UTC sampling is bracketed
by monotonic reads. Known UTC/monotonic rollback makes clock validity fail closed.
Both clocks bound collection duration (equality at maximum span is allowed). Expiry
is exclusive at the earliest context/credential/start-plus-age bound and is enforced
by UTC **and** monotonic elapsed time, including when UTC stops advancing.

The candidate report is constructed/validated before a terminal clock gate that
covers parsing, copying and constructors. Publication linearizes at that final
sample and scalar validity checks, immediately before returning the candidate.
There is no continuing validity guarantee after return or immunity to thread
scheduling; a consumer must check currentness when it uses this observation.

Currentness strictly validates the candidate's actual types/content, not its flags
or supplied digest. It independently rechecks the current account, credential/session,
order, database, owner and journal/checkpoint context against the private snapshot.
Then the existing protocol parser **re-evaluates the privately captured response at
its original acquisition times**, and the complete rebuilt report is compared with
the candidate. Changed findings/outcome/raw body/forged hashes/nested projections
cannot create currentness. A final live clock sample follows all that work. This
reparsing is pure in-memory validation, not a new collection or HTTP attempt, and
it never consumes a live queue or assigns new acquisition evidence.

Do not supply `report.context` as a substitute for independently current local facts.
A caller lying about all current inputs can create a consistent unverified simulation;
this API does not authenticate journal tips, reviewer/credential provenance or revocation
freshness. Equal copies of a legitimate report are data, not identity capabilities.

A collector is **process/thread-instance confined**, rejects reentrant GET collection
and introduces no shared ownership locks. Its constructor captures `os.getpid()` directly,
before input validation. There is no caller-provided process identity or automatic
PID adoption. An inherited collector rejects collection as INVALID and currentness
as false in a forked child, before parsing or clock callbacks; inherited local
revocation is also rejected. A child must explicitly initialize its own collector
and explicitly collect its own synthetic observation. The new issuer cannot attest
a parent's report, including a report transferred through serialization.

The process identity is checked at collection/currentness entry, around injected
clock sampling, before response reconstruction, and at the terminal publication or
currentness gate. A process change observed during construction, validation or clock
callbacks prevents successful publication. No callbacks, response parsing or report
transformation follow the terminal process check. The gate describes a local check
immediately before return, not a continuing lease after return. Collector copying
and serialization are explicitly rejected; reports remain transferable unverified
data, not transferable currentness capabilities. This is not distributed ownership,
cross-process revocation, PID-namespace coordination or protection against arbitrary
private-state mutation by in-process Python code.

The constructor also retains a strong reference to the actual originating
`threading.current_thread()` object. Ownership requires that exact object to be
the current thread and still alive; a recycled numeric thread identifier is never
sufficient. Only the real main-thread singleton and exact standard `Thread`
instances are supported. Dummy/foreign threads and custom Thread subclasses reject
before copying supplied context or sampling clocks; overridden/unreliable lifecycle
methods are not accepted as ownership evidence.

Process and thread-instance/liveness checks cover construction completion,
collect/currentness/revoke entry, clock samples, response reconstruction and the
terminal publication/currentness gate. Only the original live owner clears its
in-flight bookkeeping in exception/finally cleanup. A foreign context cannot clear
that state or revoke the collector. Same-owner clock errors/interruption preserve
the existing failure and irreversible single-attempt behavior. Owner loss during
an operation leaves no new usable proof; inherited/forked state cannot be adopted.
After the creating thread exits, retain the report only as unverified data and use
a new collector for a later thread's explicit collection. No continuing ownership
or validity lease is promised after return. These checks rely on the supported
stdlib threading runtime, not protection against arbitrary in-process monkeypatching.

A restart/new collector has no prior volatile
proof. Even after an explicit fresh collection, its different issuer namespace
rejects the old report. Replayed scripts across changed declared sessions/epochs
reject; duplicate scripts in one attempt reject. Detecting a deliberately replayed
fixture across fully caller-controlled fresh collectors is not an authenticated
anti-replay service. New collection must always be explicit; no retries are automatic.

Catchable interruptions return INCOMPLETE and consume the attempt; hard process
exit publishes nothing. No file, permit, lease or durable state needs recovery.
Future durable admission/integration, actual broker GET, protected provenance and
cross-process/concurrent operation require separately reviewed work.

## Synthetic usage

```python
request = OrderHTTPRequest(Operation.LOOKUP, context.order, context.paper_origin)
step = RecoveryGETResponse(1, context_fingerprint(context), "fixture-1", request, synthetic_reply)
collector = ControlledRecoveryGET(context, (step,), clock=utc_clock, monotonic=monotonic_ns)
report = collector.collect()
current = collector.is_current(report, independently_supplied_current_context)
# current only describes unverified observation consistency; never authorize POST.
collector.revoke()
```

No credentials are accepted. Fixed synthetic placeholders satisfy the existing
parser/secret-guard signatures only. Trusted injected clocks are test code, not a
sandbox. Arbitrary malicious in-process Python/private-state manipulation is outside
the guarantee. No readiness, financial, Contract A/B, SIP/SYNTHETIC, permit, risk,
reservation, Stop/Handoff, pinned writer, schema, codec or historical gate changes.

## Acceptance evidence

See PROGRESS.md for actual commands/environment/results. Tests cover complete
request/response binding, missing identities, HTTP errors and malformed data,
partial/terminal observations, nanosecond/future/stale timestamps, context changes,
report/type/hash mutations, input alias detachment, expiry, monotonic/UTC rollback,
delayed constructors and currentness work, local revocation, reentry/thread rejection,
hard process exit, actual fork before/during/after collection and currentness,
new child initialization, repeated child exits, collector serialization rejection,
no real backend/POST, and canonical SQLite bytes/journal/checkpoint/
reservations/Kill Switch non-mutation under access traps. This is developer evidence,
not an independent Astra approval or permission for real Paper execution.

Fork probes execute in fresh single-threaded subprocesses with bounded child
cleanup and network/credential/SQLite/POST traps. Only fork-specific cases skip
on platforms without `os.fork()`; ordinary collector and serialization tests run.
Thread probes use bounded real workers with a controlled equal-numeric-ID seam,
including exited and active owners, sequential lifetimes and publication failures.
A real `_thread`/DummyThread probe runs in a fresh bounded subprocess so its dummy
registration cannot pollute the parent test process. No new thread-authority token,
global registry or authenticated collector is introduced.
