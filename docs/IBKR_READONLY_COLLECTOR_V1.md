# IBKR Paper read-only collector boundary V1

Status: **synthetic transport only; independent Astra High audit pending**.
No actual TWS connection, account/credential access, order action or execution
authorization is implemented or authorized. IBKR Paper Execution and all Live
Trading remain **NO-GO**. No purchases, push, PR or merge are part of this task.

Base: `5bde838cb88391620df62a4d110db289d1a9fe2f`, independently confirmed as
latest origin/main before work. Branch: `feature/ibkr-paper-readonly-collector-v1`.
Worktree: `/private/tmp/alphaforge-ibkr-collector-v1`.
The existing audited `observations.py` and `callback_bridge.py` are reused without
modification. Alpaca, Contract A/B, Risk Engine, Owner Session, execution modules,
SDK sources, project dependencies and uv.lock are unchanged.

## What this collector does

`PaperReadOnlyCollector` owns a single initial snapshot attempt. Its default
`SyntheticTransport` only records immutable request intents; it cannot execute
SDK methods or network operations. No EClient, SDK import, socket, real transport
factory, runtime enable flag, discovery, Live fallback or arbitrary transport
implementation is accepted. Injected transport must be the exact concrete
SyntheticTransport type, unused and claimed once. Concurrent claim/start tests
verify one owner and one handshake. The request recorder is not a general
transport framework or a security sandbox for hostile Python code.

An explicitly supplied PaperEndpoint accepts only `127.0.0.1:7497`, profile
`paper_tws`, required Read-Only API and disabled automatic binding. Custom ports,
DNS hostnames, remote addresses, IPv6 and Gateway profiles are outside V1 scope;
Live defaults 7496/4001 are rejected. This allowlist prevents configuration
mistakes, **not** a real Live TWS configured on 7497. Labels, ports, DU/DUR format and
managedAccounts are not independent runtime authentication. Reports always carry
`evidence_kind="synthetic"` and `runtime_verified=False`.

Configuration requires one exact expected native Paper account pin, a nonzero
bounded connecting clientId, the summary reqId, and explicitly permitted order
clientIds. The original reducer validates account format, summary scope and
native identities. No account is selected, trimmed or normalized from callbacks.
An observed order clientId of zero can only be admitted by explicit policy; the
connecting clientId is never zero and there is no binding operation.

## SDK request contract and sequencing

The supplied, hash-verified SDK is 1052.1 with Python 3.12.16 and protobuf 7.36.2.
Its actual source was inspected without executing Testbed or creating a client.
Offline AST assertions checked these native parameter names:

| Native SDK method | V1 handling |
| --- | --- |
| `connect(host, port, clientId)` | Record one synthetic handshake intent with the explicit endpoint and nonzero clientId; never call SDK connect |
| `startApi()` | Not separately prepared: the inspected EClient.connect already calls startApi before wrapper.connectAck |
| `reqManagedAccts()` | Not prepared: managedAccounts is an initial connection callback; this SDK documents the explicit request as FA-only |
| `reqAccountSummary(reqId, groupName, tags)` | Record once after all handshake evidence; exact configured reqId, groupName `All`, only explicitly configured supported tags |
| `reqPositions()` | Record after the matching complete initial summary end; no native reqId |
| `reqAllOpenOrders()` | Record after initial positionEnd; no native reqId, no automatic binding |
| `disconnect()` | Record once on failure or explicit local disconnect; no native callback is fabricated |

AST inspection confirmed startApi on source line 534 precedes connectAck on line
535, exact method parameter lists, FA-only reqManagedAccts documentation and
reqAllOpenOrders' non-association semantics. The existing offline SDK verifier
independently checks the full previously validated 235-file source hash manifest
and actual wrapper/decoder compatibility. No SDK packaging or dependency change
was needed. Source hashes identify supplied local files, not authenticated vendor
download provenance.

The request stages are `new -> handshake -> summary -> positions -> orders ->
complete`; any invalidation is permanent for that collector. These are acquisition
windows, not a trading/execution state machine. Acknowledgement, valid nextValidId
and exact managedAccounts identity are all required before the first data request.
Supported interleavings of nextValidId and managedAccounts are tested. The original
reducer's stricter native ordering boundaries still apply; the collector never
reorders callbacks to make an unsupported pattern pass.

Only accountSummary has a native request ID in this request set. The configured
summary ID is used once per owned generation; matching data and end marker are
required. There is no API to issue another query, reuse an ID, restart or reconnect.
Position and open-order acquisition windows are serial, with their own required
end markers before advancing. Wrong-scope, unsolicited, repeated, early or late
callbacks invalidate rather than advancing another request. Native summary and
position subscriptions can continue after their initial end markers: V1 has no
ongoing-update support or subscription cancellation. Those updates remain
INCOMPLETE, and failure records a synthetic disconnect intent. Real subscription
cleanup and event-loop dispatch require a future separately audited adapter.

See [IBKR connectivity](https://interactivebrokers.github.io/tws-api/connection)
for initial callbacks and readiness, and
[IBKR Account Summary](https://www.interactivebrokers.com/docs/tws-api/doc/accounts/summary)
for group/tag semantics. `All` is an account group, not an account pin; single-account
admission is established by exact managedAccounts and every account-bearing
observation, not by changing the native request's group argument.

## Evidence, ownership and failure behavior

Every synthetic arrival is forwarded with original positional/keyword arguments
to the existing CallbackBridge **before** request routing. The bridge freezes the
ordinary SDK-shaped fields, native identities, callback sequence and monotonic
receipt metadata. Unknown, account-bearing and unsupported protobuf callbacks are
retained within its bounds and block COMPLETE. No callback body is silently
discarded to obtain a supported snapshot; explicit evidence loss is a failure.

Each collector allocates a positive generation under a process-wide lock and owns
one frozen CallbackSink. An old sink always routes to its original collector.
Explicit stale-generation ingress is retained with its original generation, never
projects new-generation facts and invalidates the receiving attempt. The allocator
does not wrap, and there is no callback-driven generation selection. This is
process-local ownership, not a durable cross-process allocator, native IBKR field
or authenticated transport provenance. A caller deliberately relabeling callbacks
or altering private Python internals is outside this boundary's trust claim.

The original reducer alone decides account/order/financial consistency and native
error policy. The collector uses its partial `faulted` result to distinguish a
fatal observation from a merely pending complete stream. Codes 1100, 1101 and 1102
all conservatively invalidate, record one disconnect and require a fresh collector;
restored connectivity never restores trust. They are not all claims of lost data:
the conservative treatment is deliberately stricter than the different native
messages described in [IBKR Message Codes](https://interactivebrokers.github.io/tws-api/message_codes.html).
No request is automatically retried and no reconnect exists.

Timeout and source/event budgets reuse the audited Bridge Limits: a common
deadline from collector construction (default 10 seconds, maximum 60), default
1,024 arrivals (maximum 4,096), 65,536 source bytes/record and 2,097,152 source bytes
total, with the bridge's structural and configurable hard limits. No callback or
request can extend the deadline. `poll()` detects idle expiry; expiry equality,
clock rollback, late callbacks, native closure and explicit disconnect prevent
future COMPLETE reports. There is no background timer or real socket to stop.
The request journal is capped at five entries: handshake, three queries and one
disconnect. Prefix replay and report hashing are bounded by the retained source;
these limits are not a claim that process RSS equals the source-byte budget.

Public CollectorReport contains only synthetic scope, generation/client metadata,
request intents, fixed diagnostic codes, callback count, a SHA-256 evidence digest
and row counts for a complete supported snapshot. Incomplete row counts are None,
never invented zeroes. It exposes no Policy, account ID, callback bodies, native
error text or raw snapshot. Account pins are omitted from config repr; the module
does not log or print. Original account-bearing evidence stays in private Bridge
memory and is intentionally separate from safe public diagnostics. The digest
binds captured source and acquisition metadata, not authenticated broker origin,
request transmission or financial truth. It is not a trading permission.

A returned immutable COMPLETE report describes its captured prefix and observation
time. A later disconnect, unsupported update or timeout invalidates the current
session/report without rewriting the earlier evidence. There is no execution
consumer, risk/ledger interface or account-wide exposure assertion.

## Explicit unsupported observations and real compatibility limits

- All `*ProtoBuf` callback variants, including the SDK's protobuf/classic dual
  dispatch, remain INCOMPLETE under the original bridge. Field presence is not
  inferred from classic decoder defaults.
- A legitimate openOrder without orderStatus remains
  `reducer:incomplete_orders`; no status or quantity is fabricated. Identical
  orderStatus duplicates are supported; other duplicates/cycles/out-of-order
  patterns retain the original reducer's conservative boundaries.
- Streaming updates after initial markers, unsolicited order events before the
  order request, reconnect recovery, models/FA/multiple accounts, manual/unbound
  orders, unsupported security types, executions and commissions are unsupported.
- Scope is `api_all`, not total liabilities, account-wide manual/order exposure,
  current spendable funds, real-time freshness, financial readiness or eligibility
  to trade. An empty supported snapshot is not proof of an empty real account.
- No native SDK event loop, EWrapper-to-collector socket adapter, authenticated
  handshake or TWS/Gateway server-version negotiation has been implemented or
  tested against a real session. The only transport is a synthetic recorder.

## Synthetic use and verification

```python
from alphaforge.ibkr.collector import (
    CollectorConfig,
    PaperEndpoint,
    PaperReadOnlyCollector,
)

# Fictional account. start() only records an in-memory handshake intent.
config = CollectorConfig(
    endpoint=PaperEndpoint("127.0.0.1", 7497, "paper_tws"),
    account="DU1234567",
    client_id=5,
    summary_req_id=41,
    order_client_ids=(5,),
)
collector = PaperReadOnlyCollector(config)
collector.start()
collector.callbacks.emit("connectAck")
collector.callbacks.emit("nextValidId", 300)
collector.callbacks.emit("managedAccounts", "DU1234567")
report = collector.poll()  # INCOMPLETE: the summary request is only recorded.
```

Tests use explicitly synthetic TWS/SDK-shaped inputs and assert actual requests,
outcomes, original source fields, redaction and negative cases. Complete frozen
callback evidence is replayed through a fresh collector's request scheduling and
the unchanged reducer, retaining byte-identical source bodies and the same native
economic facts while binding a distinct generation. The original trace is not
changed by mutating caller-owned objects. No printed PASS string is test evidence.
Actual commands/counts and dependency warnings are recorded in PROGRESS.md.

Before any first real Paper read-only socket connection: independent Astra High
audit of the exact delivered commit; separate explicit user authorization; a
separately audited narrow real adapter with outbound-operation restrictions;
independent Paper runtime/endpoint/version verification; exact account pin; a
reserved nonzero client ID; evidence Read-Only API is enabled and automatic binding
is disabled; provenance for issued requests, serial windows, decoder field
presence, UTC/monotonic receipt times, loss detection, source/output hashes and
freshness; and audited handling of protobuf/real callback patterns, subscription
cleanup and disconnect. Process-local generation metadata is insufficient by
itself. None of those runtime checks is claimed here. Execution remains NO-GO.
