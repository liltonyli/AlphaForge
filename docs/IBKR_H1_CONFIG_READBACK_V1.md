# H1 Single-Use Paper TWS Configuration Readback V1

Status: **offline implementation; independent code/security audit pending**.
Base: `a86f58d694420374b030024dc1946ba0a22c9711` (PR #59 merge).
Purpose: `config_readback_once`. No real acquisition is authorized or enabled.
**Paper Execution: NO-GO. Live Trading: NO-GO.**

## Scope and reused boundaries

[config_readback.py](../src/alphaforge/ibkr/config_readback.py) implements an inert
adapter and `run_config_readback_offline`, which requires a controlled socket
factory. There is no production CLI, real configuration launcher, environment
activation switch, order sender or executable permit. The existing `_Activation`
rejects this purpose without a callable test factory both at construction and
socket creation, and rejects a real socket returned by that factory. Trusted
injected Python is not a sandbox; verification additionally denies OS networking.

The implementation reuses:

- Activation Gate's shared retained-run fence, redacted account-pin comparison and
  raw evidence serialization; Activation IO's controlling TTY convention and
  exclusive `PrivateEvidence` files; the existing `LocalClientLease`.
- `_HandshakeApproval`'s consume-before-validation, PID, generation, deadline and
  lease checks, with a separate purpose-specific content digest. Handshake and
  Snapshot approvals cannot authorize configuration readback, or vice versa.
- The existing handshake-only Collector, Runtime dispatch/physical-close flow,
  Wire's owned official EClient connect/reader/decoder and `FramedConnection`.
- The SAME Callback Bridge, native packet identity and original callback source
  bytes, and PR #59's [configuration validator](IBKR_H1_CONFIG_EVIDENCE_OFFLINE_V1.md).
- [sdk_source.py](../src/alphaforge/ibkr/sdk_source.py)'s pinned isolated staging;
  tests reuse `verify_ibkr_wire.FakeSocket`, with no second transport or decoder.

Only a protected SDK boundary profile seam was added to the shared memory port.
Its default `SIGNATURES` / `MESSAGE_IDS` dictionaries remain unchanged. The new
subclass has only `startApi`, `reqConfigProtoBuf` and local physical `disconnect`;
Handshake/Snapshot launchers and their runtime request permissions are unchanged.
The existing Collector still treats ConfigResponse as unsupported financial
snapshot evidence. After its validated handshake prefix, this adapter captures
configuration through its Bridge, without projecting configuration into the
financial reducer or claiming a complete account snapshot.

## Closed native protocol

The pinned official SDK **1052.1** is verified by the existing 235-file source
manifest `247f7add3b71f03bdc740a5b301f16e0a0879f698185f657edabc595f5f88fee`
and setup pin `ef55192032fa02225870cbc335cb91c10cf7ed037537d976a9a1164e69a267a4`.
The request's actual EClient annotation resolves `ConfigRequest_pb2.ConfigRequest`;
its descriptor fingerprint is
`891fb8a8c3809f0738c54f31a8dc85352a0fb96f2ac0bed9253af79457eae093`.
It contains exactly one optional int32 `reqId`. No configuration-write parameters
are accepted. The response schema fingerprints remain those checked by PR #59.

| Step | Allowed behavior / exact SDK compatibility |
| --- | --- |
| Connect | One controlled FakeSocket, pinned `127.0.0.1:7497`, nonzero reserved clientId, existing API bootstrap. |
| Start | One native Protobuf `startApi`, wire ID 271, after negotiation. |
| Bootstrap ingress | Only native nextValidId 209, managedAccounts 215 or error 204; existing paired callback validation and exact account pin. |
| Read | One `reqConfigProtoBuf`, `OUT.REQ_CONFIG=108`, wire ID **308**. Exact approved reqId and full framed-request SHA-256 checked before write. |
| Response | `IN.CONFIG_RESPONSE=110`, wire ID **310**, decoded by the official SDK into `configResponseProtoBuf`. |
| Close | Existing physical disconnect and bounded reader join, with native close/lifecycle evidence. No outbound cancel/query is needed. |

The closed negotiated interval is **219–226**, consistent with the pinned SDK's
`MIN_SERVER_VER_CONFIG=219` and maximum 226. Approval pins one exact expected
version inside that interval; the actual negotiated version must equal it before
startApi/config bytes pass the final gate. There is no Classic fallback. For the
fictional reqId 41 fixture, request payload is `08 29` and full framed packet is
`00 00 00 06 00 00 01 34 08 29`.

All other outbound SDK operations and wire IDs are forbidden, including
`updateConfigProtoBuf`, `placeOrder`, `cancelOrder`, account summary, positions,
orders, market data and other configuration requests. Duplicate invocation,
wrong bytes/parameters or a rejected dispatch permanently poisons the attempt.
There is no reconnect, automatic retry or second send after a failed/expired
approval. The purpose cannot invoke the existing real Handshake/Snapshot gates.

## Single-use scope, timing and durable evidence

`ReadbackScope` version 1 canonically binds purpose, attempt ID, approval ID,
Collector config digest (including Paper endpoint/account/clientId), the existing
Binding (account/session/owner and owner epoch, reserved lease epoch, context
revision/policy), TWS instance/build, connection generation, exact expected
server version, SDK version/source/setup pins, exact reqId/framed-request hash,
configuration generation/version, private evidence directory and both
monotonic/UTC issue and expiry times. Bounded typed inputs and canonical JSON
(maximum 8192 bytes) are required. The digest does not hash itself.

The offline runner reserves the lease before review and replaces the caller's
lease claim with the actual reserved epoch. Other owner/session fields remain
supplied claims. It verifies that the supplied evidence directory is the exact
owned `PrivateEvidence` inode and attempt directory. Durable intent precedes
hidden account confirmation and an exact, scope-hashed terminal phrase. Durable
approval precedes any socket creation. An exact content match or phrase is not
independent human/Broker authentication. Only the existing sealed process-local
receipt is consumed, once, before scope/lease/start validation; a failed claim
cannot retry. Exclusive attempt files prevent reuse at the same evidence path;
there is no new global approval issuer/consumer or database.

The entire acquisition budget is at most 10 seconds, **including intent writes
and operator review**, with connection budget at most 2 seconds. This deliberately
restricts the offline review window; future real usability needs separate design
acceptance rather than silently extending the bound. UTC and monotonic elapsed
times must agree within 250 ms, and expiry equality rejects. The existing cleanup
allowance is 250 ms and reader join at most 200 ms. Deadlines are checked around
I/O; this is not a hard real-time guarantee against arbitrary supplied Python,
OS scheduling or filesystem stalls. Post-acquisition evidence fsync is separate
from the network acquisition window.

Original response bytes and callback source/provenance remain in private
`raw.json`, together with dispatches, trace times, write completion, timeout/fault
codes, physical close and lease state. `intent.json`, `approval.json`, `raw.json`
and `result.json` use the existing exclusive 0700 directory/0600 file and fsync
rules, outside Git. Denied/expired review or approval-write failure cannot open a
socket; after an intent exists, the runner attempts a negative raw/result record.
A failed evidence write raises rather than returning success. There is no claim
that file persistence and Broker networking are atomic.

Acceptance happens after a complete packet/queue drain, never inside a callback.
The original response acquisition record must follow the completed request write;
decoding a pre-acquired response later cannot manufacture causality. Pending
partial ingress, trailing/duplicate packets, unexpected callbacks, reader faults,
missing native close, physical-close failures or unproven cleanup block success.
A closed descriptor with a live reader is insufficient: the new boundary retains
the lease until both fences hold. The runner also retains the adapter in the
existing shared unresolved-run fence; further gated attempts are blocked. There
is no automatic recovery/rearming. Process termination is not proof of Broker
state or recovery, and no real recovery design is accepted here.

## Observation semantics and limits

The PR #59 verifier compares the decoded callback with original payload bytes,
exact request/session/generation/configuration expectations and source digest.
It checks explicit `HasField` presence for `reqId`, `api`, `settings` and
`maintainAndResubmitOrdersOnReconnect` (Boolean field 31). It rejects malformed,
noncanonical, unknown-field and duplicate scalar encodings, duplicates (including
identical responses), mismatched source and stale/revoked/restarted/reconnected/
changed evidence. Canonical restrictions may reject actual TWS output; offline
compatibility does not prove real-session compatibility.

| Result | Acquisition / observation | Configuration assessment |
| --- | --- | --- |
| Exactly one complete explicit false, valid context and proven cleanup | May be `OBSERVED`, `acquisition_complete=true`, `EXPLICIT_FALSE` | `CONSISTENT_UNVERIFIED`, never H1 admission. |
| Exactly one complete explicit true, otherwise valid | May be complete `EXPLICIT_TRUE_NEGATIVE` | `BLOCKED`; setting is enabled. |
| Missing setting or required context | Incomplete / `UNKNOWN` | INDETERMINATE or rejection; absent default false is never disabled evidence. |
| Wrong request, duplicate, malformed, stale or uncertain cleanup | Incomplete / `UNKNOWN` | Fail closed, with fixed diagnostics. |

Reports separate acquisition completion, one-field observation, synthetic
unauthenticated provenance and H1 admission. Public output excludes account,
full configuration and raw sources. **Every report permanently has**
`funding_admitted=false`, `execution_authorized=false`, `trading_authorized=false`,
`authenticated=false` and `h1_admitted=false`, including a complete false result.
No M1 funding claim adapter or execution permit is produced. An acquisition
report is a historical attempt summary, not reusable current-session evidence;
restart, reconnect or relevant configuration change invalidates its scope.
No real change detector, current-session identity or Broker authentication exists.

## H1-RB-01 targeted evidence-loss remediation

The operator supplied an independent MEDIUM finding against rejected commit
`b63957ca863f01c2cdad672ecbaeec8b3ec16e55`. The developer reproduced both cases
before changing production code; that commit remains the remediation parent.
This is not a new independent acceptance or a redesign of acquisition authority.

| Fictional counterexample | Original retained evidence | Rejected result | Remediated result |
| --- | --- | --- | --- |
| A: original fixture with only `max_events=6` | Six captures: connectAck, two nextValidId callbacks, two managedAccounts callbacks and ConfigResponse; no close capture. Bridge: `event_bound_evidence_loss`. | OBSERVED, acquisition_complete=true, native_close_seen=true, problems=[]; same success persisted in result.json. | INCOMPLETE, acquisition_complete=false, native_close_seen=false; original Bridge code persists in diagnostics. |
| B: `Limits(record_bytes=256, total_bytes=400)` | First six sources occupy exactly 400 bytes (28+80+42+104+48+98). Close capture has source_bytes=0 and `source_bound_or_unsupported_evidence_loss`. | Same incorrect success, including persisted result.json. | INCOMPLETE, acquisition_complete=false, native_close_seen=false; original Bridge code persists in diagnostics. |

Initial pre-fix reproduction preserved the harness's one-second timeout for B;
a separate isolated recheck loaded the exact rejected Git object and used the
literal Limits default ten-second timeout. Both reproduced the identical error.
The final B regression uses the literal Limits constructor above. No event/byte
default was increased. Both repaired cases still show transport_closed=true,
reader_stopped=true and lease_released=true: physical cleanup does not repair
missing evidence. Their standalone configuration validation remains
CONSISTENT_UNVERIFIED, but cannot override the failed acquisition.

`_check_bridge` now latches Bridge/capture diagnostics into terminal adapter
faults during ingress, inspection, polling and final publication. Only the
expected incomplete financial projection is exempted: missing_next_valid_id and
inflight bootstrap pairing are provisional before handshake completion, and
unsupported_callback is expected for retained ConfigResponse outside the
financial reducer. After bootstrap the entire retained capture sequence must
match the frozen handshake prefix, captured configuration records and verified
native close. Unexpected, dropped, changed or invalid captures cannot hide behind
those financial-only diagnostics. An unavailable Bridge observation also denies.
A restored capture or repeated poll cannot clear a latched failure.

`native_close_seen` is set only after a newly appended, intact capture matches
callback identity, generation, sequence, local close context and an empty native
callback envelope, with no packet/message ownership ambiguity. Function invocation
alone is insufficient. A missing/corrupted/unverifiable retained close clears the
proof and denies acquisition. Physical descriptor/reader closure remains an
independent fact; existing lease/retained-run fencing is unchanged when either
physical fence is uncertain. There is no synthetic close callback or retry.

Private raw evidence now includes the original `bridge_problems`. Its `cleanup`
field is explicitly a PRE_PUBLICATION_CANDIDATE snapshot, not a persistence
acknowledgement. The existing PrivateEvidence store still owns exclusive files,
permissions and fsync; readback adds bounded byte-exact reopening checks of
raw.json and result.json through the owned directory fd. The runner polls again
after raw persistence and checks report equality after result persistence, so an
earlier immutable success candidate cannot conceal a later evidence failure.
Only then does it return the public result. In-memory adapter assessment alone
is not a file-publication acknowledgement.

A write/readback/final-state failure latches config_evidence_persistence_failed
and raises without returning success. If result.json was partially or fully
written without a successful acknowledgement, it is moved, preserving its bytes,
to private `result.unacknowledged.json` and the directory is fsynced. That file is
forensic evidence, **never an accepted final result**, even if parseable or showing
an earlier success candidate. No evidence is overwritten and no automatic
publication retry occurs. If quarantine itself cannot be confirmed, the fixed
config_result_quarantine_failed diagnostic requires separate recovery; neither
filenames nor JSON alone prove an acknowledged attempt after filesystem failure.
There is still no atomic Broker/file transaction or accepted real recovery path.

Regression coverage includes both persisted counterexamples, capture failure
before/during close, missing close, corrupt/unavailable retained evidence,
physical closure after loss, repeated polling, successful capture followed by
write/acknowledgement failure, corrupted persisted bytes, evidence loss during
publication, result reopening and normal-capacity success. All five admission
and authentication flags remain false in every assessment and result. Current
verification and pending independent targeted re-audit are recorded in PROGRESS.

## Verification and future prerequisites

The focused tool is [verify_ibkr_config_readback.py](../tools/verify_ibkr_config_readback.py).
Run it with isolated pinned Python and `--sdk-source` pointing at the official
1052.1 source, under macOS `sandbox-exec` denying `network*` and credential roots.
It stages verified source, supplies FakeSocket and denies all Python socket audit
events. Tests use a denied **fictional canary** to check OS file denial, never real
credential reads. Ordinary pytest explicitly skips SDK cases without that tool;
those skips are not compatibility PASS. Set `ALPHAFORGE_DENIED_CANARY` to a
new fictional file outside Git and add its exact resolved path to the OS profile's
`deny file-read*` rules. The verifier intentionally fails without this denial.
A reproducible invocation, after preparing that profile/canary, is:

```sh
ALPHAFORGE_DENIED_CANARY=/private/tmp/alphaforge-readback-denied-canary \
  sandbox-exec -f /private/tmp/alphaforge-readback-offline.sb \
  /path/to/locked-python -I tools/verify_ibkr_config_readback.py \
  --sdk-source '/path/to/official-1052.01/source/pythonclient'
```

The verification profile denied `network*`, reads under `.aws`, `.ssh`,
`.config/gh`, `Library/Keychains`, `.git-credentials`, `.netrc`, the main repo's
`.env` and the fictional canary. No real credential was opened to test denial.
Profiles and synthetic evidence are outside Git. Actual counts and shared-boundary
regressions are recorded in [PROGRESS.md](PROGRESS.md).

Before any separately authorized real readback: independently accept this code
and its exact real-acquisition design; review a future isolated real issuer and
narrow factory/launcher changes; explicitly approve one bounded GET-only
`reqConfigProtoBuf` attempt (GET-only is not HTTP); independently establish current
Paper account/session, TWS instance/build/Read-Only settings, owner/client lease,
SDK/server compatibility, evidence custody, clock mapping, invalidation and
physical/worker recovery. Do not change TWS settings to obtain evidence. Require
an independently audited current-session source binding, not ports, account
prefixes, matching reqId, operator phrases or hashes alone. Actual H1 is **not
observed** and Paper identity is **not independently established** today.

The [Supervised ADR](ADR_IBKR_SUPERVISED_PAPER_EXPOSURE_V1.md),
[Funding Decision ADR](ADR_IBKR_PAPER_FUNDING_DECISION_GATE.md),
[Contract A/B](FINANCIAL_TRUST_CONTRACT.md) and
[existing IBKR admission contract](IBKR_EXECUTION_EVIDENCE_ADMISSION_V1.md) remain
unchanged. V1.0 requires explicit per-order human approval; future automation is
an optional enhancement, version/timeline TBD. The overall financial trust model
remains PROPOSED / NOT ACCEPTED. D2/D4, complete liabilities/applicable fee bounds,
external orders, ownership and real recovery remain unresolved STOP gates.
Disabling resubmission does not cancel accepted Broker orders; unknown order state
requires reconciliation and justified conservative principal/fee/exit reservations.
Neither successful readback nor per-order approval closes those financial gaps.
No Paper or Live trading authorization is granted.
