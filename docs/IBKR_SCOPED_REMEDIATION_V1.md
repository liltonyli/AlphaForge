# Scoped acquisition targeted remediation

Original Base: `426ecc34078d5e10a34bfa29e82ace40cfea15db`.
Rejected candidate: `9394f7dd32894942ff5d94b3149d193f60344ce3`.
Branch: `feature/ibkr-paper-scoped-readonly-acquisition-v1`.
The exact remediation HEAD and verification artifacts are delivered in the local
audit manifest and final handoff. Independent Astra High re-audit is pending.
Security Acceptance and PR Delivery are not asserted. Real Scoped Acquisition
and Paper Execution remain NO-GO for this development task.

## H1: complete Classic field consumption

Official SDK 1052.1 `Decoder.interpret` passes a fresh iterator to processor
handlers and does not inspect remaining fields. A valid Position prefix plus
an unexpected field therefore produced a callback and could complete the rejected
candidate. Its signature path instead compares parameter count and can return
silently. Neither callback occurrence nor decoder return proves packet validity.

Owned dispatcher entries now wrap the unchanged official Classic processors
and require exhaustion of the actual iterator. Signature entries validate exact
field count before callback dispatch. Underflow remains an SDK decoding failure;
unexpected leftovers are an explicit boundary failure. Packet ownership prevents
any new acquisition dispatch until the entire decoder call and validation finish.
All raw framing/payload evidence survives. There is no second protocol decoder,
Collector or financial reducer.

The exact Position-plus-trailing-field counterexample and the write provenance
counterexample were reproduced before modification against the rejected source
with official SDK/fake I/O; both incorrectly reached COMPLETE. The same cases
now reach INCOMPLETE. The SDK regression also mutates every admitted Classic
shape (next ID, managed accounts, error, summary/end, position/end, open order,
order status, open-order end) with extra/missing fields. Existing SDK decoder
branch semantics remain authoritative; required protobuf presence checks remain.

## H2: completed writes and ordered acquisition

`WriteReceipt` records `begin_record` and `completed_record` separately. A
completed record exists only after every send returned a valid byte count,
the deadline/lease checks passed, and the complete outbound evidence was stored.
Partial/failed writes have no completion record. Callback provenance requires
the packet's first acquired record to be strictly later than that completed
record. A later successful write cannot validate earlier acquired bytes.

FramedConnection serializes each bounded recv and its evidence commit with the
entire write and completion commit. A reader paused after acquisition cannot
lose ordering to a concurrent writer. Waiting writers precede new reads, avoiding
the starvation exposed by the first naive mutex implementation. The admission
wait is bounded by the existing acquisition/cleanup deadline. Reentrant synthetic
early ingress retains its original earlier sequence and fails provenance.

This establishes only local complete-write/acquisition ordering. Bytes that have
not yet been read have no acquisition timestamp; buffering in the kernel is not
proof of arrival after a request. No broker receipt, causal response, authenticated
Paper session or Read-Only setting is inferred. All original UTC/monotonic times,
sequence marks and raw chunks remain in the private native evidence.

## B1: distinct production-capable, default-disabled entry

`tools/ibkr_scoped_once.py` / `scoped_acquisition.main` is a separate scoped
launcher. It reuses the existing Handshake CLI infrastructure: private no-follow
preflight input, exclusive private evidence writer, real controlling terminal,
isolated pinned SDK provisioner, local lease reservation, sealed single-use
approval and retained-unfenced-run handling. Import/default construction is inert.
No connection was made with this entry during remediation.

The public launcher accepts only preflight, SDK source and evidence directory
paths. It does not accept an approval flag, fake factory, OBSERVED/MATCH result,
old handshake permit or environment authorization. The existing offline callable
still requires a controlled factory; it cannot silently select real networking.
The test-only private seams remain trusted Python, not hostile-code containment.

Production preflight JSON must contain exactly these fields:

```text
operation = "ibkr_paper_scoped_readonly_acquisition"
host = "127.0.0.1"; port = 7497; profile = "paper_tws"
account; client_id; timeout_ns; observed_at_utc; tws_build
paper_session; readonly_api; automatic_binding_disabled; client_id_checked
summary_req_id; order_client_ids; required_summary
```

Duplicate/extra fields are rejected. The account is one exact numeric DU/DUR pin,
not a credential or proof of Paper authentication. clientId is a positive native
integer, timeout is at most 10 seconds, accepted order client IDs are bounded to
eight unique IDs, and required summary entries to eight supported tag/currency
pairs. Existing CollectorConfig/reducer policy validates all values. Event/byte
bounds remain fixed. Missing or excess coverage fails closed, never truncates.

The preflight must be UTC and at most five minutes old; Paper/Read-Only are fresh
operator attestations and endpoint/binding/client checks must be explicit. The
gate reserves the exact client lease before writing/reviewing intent. Intent
binds full config, exact native requests, SDK pin, attempt ID, lease epoch,
transport mode and approval deadline. The operator confirms the exact account
through hidden input and types a fresh run-specific phrase:

```text
APPROVE ONE PAPER SCOPED SNAPSHOT <attempt-id> <intent-sha256>
```

The confirmation displays endpoint, build, clientId, native summary arguments,
positions/all-open-orders scope, accepted client IDs, timeout and cleanup. The
scope-specific approval has an explicit `snapshot` purpose, separate from
`handshake_only`, and binds generation/PID/config/lease epoch/expiry. Failed
claims are consumed. Approval and private intent must persist before a socket
constructor can run. The production handoff then uses the existing real socket
transport; controlled verification substitutes only that constructor with a fake.

The boundary rechecks exact active config, SDK clientId, purpose, generation,
activation identity, operator evidence, live lease and deadline at invocation and
outbound capture. Authorization failures latch the boundary closed. Native method
and outbound message-ID gates permit only startApi, reqAccountSummary,
reqPositions, reqAllOpenOrders and the two subscription cancels. No order
placement/modification/cancellation, automatic binding, config mutation or other
query is enabled. Native query arguments and request IDs are exact and single-use.

Acquisition remains serial with matching end markers and cancellation before the
next subscription. Cleanup has at most 250 ms extra plus the inherited bounded
reader join. If the autonomous reader already fenced at expiry, cancellation
uncertainty is explicitly INCOMPLETE; a failed cancel is never reported as success.
Physical socket closure, native close callback, lifecycle evidence and lease
release are required for scoped snapshot completion. Failed closure retains the
lease/adapter in the existing registry and the launcher holds for intervention.

Private intent/approval/raw/result files retain native bytes, callback pairs,
requests, dispatches, acquisition sequences and times. Evidence-write failure
cannot return success. Public output is redacted and reports identity/Read-Only
as UNKNOWN, financial completeness and execution authorization as false. A scoped
serial snapshot is not an atomic financial view or all manual/non-API orders.

The entry is technically capable of a future authorized run; running it requires
separate task authorization and independent review. Do not run it as part of
offline verification. No real Scoped Acquisition GO or Paper Execution GO follows
from this implementation, a fake test, OBSERVED or MATCH.

## Verification and security limits

Use committed uv.lock, Python 3.12.16, SDK 1052.1 and protobuf 7.36.2. Run the
existing SDK verifiers plus `verify_ibkr_remediation.py` with isolated Python in
the documented OS deny-network/private-directory profile. SDK verification
checks all 235 Python files/setup against the existing source pins and denies
Python socket audit events. Production issuer tests replace the module-local
socket constructor with a socket-shaped fake; no AF_INET/AF_UNIX socket is opened.
Tests cover confirmation/scope bypass, stale approval, request/client/message-ID
escalation, missing/trailing fields, early ingress, partial writes, concurrent
evidence commits, lost evidence and failed physical close. Final actual counts
are recorded in PROGRESS.md and the audit manifest; subcases are not inflated
into unittest method counts. Shared-component changes require the full suite.

The preliminary source reproduction command uses `--reproduce-rejected` on a
copy of the rejected tree with this verifier copied in. That flag changes test
expectations only; it is not an activation or production bypass. Normal regression
execution omits it and requires rejection of the two counterexamples.

Operator claims/local seals are not cryptographic identity or a same-user Python
sandbox. Leases coordinate AlphaForge processes, not every external API client.
Native evidence is bounded and buffered until final preservation; abrupt process
death can lose that memory and leave intent/approval only, with no successful
result. Real TWS behavior, authenticated Paper identity and verified Read-Only
configuration remain unestablished. Risk, Kill Switch, Contract A/B and execution
safety core are unchanged. No existing private broker evidence was accessed.
