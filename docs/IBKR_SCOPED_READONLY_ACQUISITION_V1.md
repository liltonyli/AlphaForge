# IBKR Paper scoped read-only acquisition V1 — rejected offline candidate history

This document describes rejected candidate
`9394f7dd32894942ff5d94b3149d193f60344ce3`, which received Security Acceptance
FAIL, PR DELIVERY NO-GO and Real Scoped Acquisition NO-GO. The current remediation
contract, production entry and verification are documented in
`IBKR_SCOPED_REMEDIATION_V1.md`. Historical statements below do not describe the
remediated entry or constitute approval.

Base: `426ecc34078d5e10a34bfa29e82ace40cfea15db`.
Branch: `feature/ibkr-paper-scoped-readonly-acquisition-v1`.
The exact delivery HEAD is recorded in the final developer handoff and local
audit manifest; this document is part of that commit. Independent Astra High
review is pending. This is not real Scoped Acquisition GO or Paper Execution GO.

## Owned path and activation

`scoped_acquisition.run_scoped_offline` composes the existing Collector, Runtime,
Wire, Callback Bridge, observation reducer, operator preflight, private evidence
writer and local client lease. No second Collector, reducer, transport, financial
state machine or execution authority is introduced. Risk, Kill Switch,
Contract A/B and the execution safety core are unchanged.

The new adapter is inert by default. Its only issuer requires a controlled fake
socket factory. There is no real-wire scoped issuer, CLI or environment switch.
Do not invoke the existing real handshake launcher for this development task.
The supplied Python SDK/factory/terminal test seams are trusted code, not an OS
sandbox. Use the official SDK provisioner and network-denied verification below.

The gate reserves the exact nonzero clientId lease before review, writes a
private intent, asks for the exact pinned account through hidden input, and asks
for a fresh phrase containing the attempt ID and full intent hash. The private
intent includes endpoint, full CollectorConfig, native request arguments,
preflight claims, required SDK source hash, lease epoch and approval deadline.
The existing sealed single-use approval handoff is reused for exact config,
generation, PID, expiry and reserved lease binding. A failed claim consumes it;
there is no retry/reconnect or lease transfer. Preflight attestations must be
fresh, but are still operator claims rather than authenticated runtime facts.

The native SDK sequence is:

1. `startApi`, followed by exact managed-account and next-ID handshake evidence.
2. `reqAccountSummary(reqId, "All", exact_tags)` and matching summary end.
3. `cancelAccountSummary(reqId)`, then `reqPositions` and position end.
4. `cancelPositions`, then `reqAllOpenOrders` and open-order end.
5. Native disconnect, bounded reader join, physical fencing and lease release.

Requests/cancels are single-use, with independent method/message-ID gates and
exact typed request arguments. The acquisition deadline is at most 10 seconds;
cleanup has at most an additional 250 ms and the inherited bounded reader join.
Uncertain cancellation is reported as failure and still proceeds to physical
close. Failed physical fencing retains the lease and a strong adapter reference
in the existing retained-run registry; another gate cannot start in that process.

## SDK packet validation and compatibility

Full Wire snapshot acquisition now enables the existing typed pairing mechanism
for SDK 1052.1 bootstrap, account summary/end, position/end, open order,
order status and open-orders-end callbacks. The SDK's exact generated EWrapper
annotations determine admitted message types. Handshake-only retains its narrow
bootstrap inventory; default standalone Bridge/Runtime protobuf behavior remains
unsupported without an owned Wire packet.

Both native Protobuf and Classic captures survive in arrival order with packet
and message IDs. Only the matching Classic half routes/folds once. A pair must
have the right message ID, exact generated type, adjacency within one packet,
required native presence and matching typed source values. Decimal tuples and
float hex values also preserve signed-zero representation. Unknown protobuf
fields, missing halves, duplicate halves, conflicts and unsupported callbacks
fail closed. The original reducer continues to decide account, financial,
contract, order-identity and error consistency.

All protobuf fields consumed by the existing projection require presence,
including explicit zero/empty values and projected contract fields. In
particular `primaryExch`, order parentId and order-status numeric fields are not
filled from SDK defaults. The explicitly present OpenOrder outer orderId may
populate the SDK Order identity; a conflicting explicit nested orderId is rejected.
The existing optional empty error detail convention remains unchanged. Other
known SDK fields are retained privately without being promoted into new facts.
Conservative missing-field rejection is a compatibility limitation, not permission
to infer a missing financial fact.

Collector callbacks may prepare synthetic intents, but Runtime cannot drain
them while a Wire packet is in flight, including through reentrant polling.
The entire SDK decoder call, both halves and final pairing validation precede
the next acquisition dispatch. The Wire boundary independently denies an
acquisition invocation during decoding. A late decoder exception cannot issue
the next query. Cleanup may still fence a failed run.

Both representations need native request-write provenance. The packet's first
acquisition record must follow the completed matching request write. Preloaded
bytes cannot gain provenance merely by being decoded later. ReqId, account,
generation, client scopes and end markers remain enforced by existing layers.
These windows establish observed ordering, not authenticated causal responses.

## Evidence and report meaning

The existing `PrivateEvidence` writer uses exclusive 0700 attempt directories,
exclusive 0600 files outside Git, bounds and fsync. Intent and approval precede
fake transport activation. `raw.json` retains native wire bytes, partial-write
and lifecycle records with UTC acquisition times, both callback sources and
packet metadata, Collector request intents, actual dispatch outcomes, config
hash and lease epoch. `result.json` contains redacted diagnostics, scope/evidence
hashes and cleanup findings. An evidence write failure raises and returns no
successful result. Capacity exhaustion is explicit evidence loss, never eviction.
Collector evidence hashes now also bind packet/message IDs; historical hashes
must be interpreted using their producing source revision.
Runtime checks final close evidence before accepting a retained snapshot; lost
native close evidence or a missing native close callback blocks completeness.

`SCOPED_SNAPSHOT_COMPLETE` means this controlled fake initial request scope and
cleanup passed. It does not imply current data, an atomic account view, a full
financial/accounting snapshot, all manual/non-API orders, authenticated Paper
identity, verified Read-Only settings, or execution authorization. Reports keep
`paper_identity` and `readonly_api` as `UNKNOWN`, and `financial_complete` and
`execution_authorized` as false. Exact DU/DUR account matching is not Paper
authentication. No config-setting query, automatic order binding or order action
is authorized by this path.

Evidence is buffered in bounded memory until final preservation. Abrupt process
death can lose that memory and leave only earlier intent/approval files; no
successful result is then delivered. Hashes are integrity references, not
signatures or protection against hostile same-user Python. Leases coordinate
AlphaForge processes, not every possible external API client. Real TWS behavior,
authenticated identity, Read-Only configuration and production authority remain
unverified external blockers requiring separate review and authorization.

## Offline verification

Use the committed lockfile, Python 3.12.16 and protobuf 7.36.2. The SDK verifier
checks all 235 Python files and setup against the existing official 1052.1 pins,
stages a pristine import tree and asserts runtime versions. No SDK is committed.
Run these scripts with isolated Python inside an OS deny-network/credential-read
profile; each also denies Python socket audit events before SDK import:

```text
python -I tools/verify_ibkr_scoped.py --sdk-source <official-pythonclient>
python -I tools/verify_ibkr_wire.py --sdk-source <official-pythonclient>
python -I tools/verify_ibkr_wire.py --handshake-only --sdk-source <official-pythonclient>
python -I tools/verify_ibkr_bootstrap.py --sdk-source <official-pythonclient>
python -I tools/verify_ibkr_activation_gate.py --sdk-source <official-pythonclient>
python -I tools/verify_ibkr_callback_bridge.py --sdk-source <official-pythonclient>
python -I tools/verify_ibkr_runtime.py --sdk-source <official-pythonclient>
uv run --locked pytest -q
uv run --locked ruff check .
uv run --locked ruff format --check .
git diff --check
```

Synthetic tests cover complete Classic/Protobuf acquisition, absent projected
fields, conflicts and missing/duplicate halves, mutation of SDK source objects,
signed zero, packet-tail failure and reentrant polling, exact approval and lease
ownership, foreign/preacquired data, forbidden methods, deadline cleanup,
disconnect, evidence failure/loss and failed physical close. Final actual counts
and local verification evidence are recorded in `PROGRESS.md` and the handoff.
