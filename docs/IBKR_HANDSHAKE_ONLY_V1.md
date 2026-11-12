# IBKR Paper handshake-only activation V1

Status: disabled, offline development only. Independent Astra High acceptance is
pending. No real TWS connection, credentials, real account data, data query, order
operation, push, PR or merge is authorized by this milestone. IBKR Paper execution
and all Live trading remain **NO-GO**.

Base: `edfab63831ae52a0a8235b98e5e2a50e9824d4e2`, verified as exact local and remote
main. Branch: `feature/ibkr-paper-handshake-only-v1`. Independent worktree:
`/private/tmp/alphaforge-ibkr-handshake-v1`. Main, prior documentation, existing
worktrees and all three stashes are preserved. PR #42–46 and the real-connection
preflight are the reused architecture/audit baseline; their fake-socket verdicts
do not constitute independent acceptance of this new boundary.

## Implementation and stage boundary

`PaperHandshakeOnlyAdapter` composes the existing Wire/Runtime, the same Collector,
CallbackBridge, observation reducer and local client lease. It adds no second
transport, Collector, financial reducer or execution state machine. The public
connect/start/context paths remain disabled. A private one-shot approval handoff
describes a future reviewed launcher; only a controlled-fake issuer is shipped.
There is no real operator-approval issuer, public launcher, CLI or environment
switch. This revision does not authorize or publicly activate that future path.

The same Collector has a dedicated handshake-only mode. It still captures every
callback through the original Bridge before routing. Once connectAck, valid
nextValidId and exact managedAccounts evidence are present, it enters
`handshake_ready`; it never prepares account-summary/position/order requests.
Direct attempts to prepare those requests are rejected and latched invalid.
Its complete-snapshot reducer/marker requirements remain unchanged: a handshake
always has an INCOMPLETE financial snapshot. Default full acquisition is unchanged.

The Runtime construction seam selects that Collector mode. Separate coordinator,
SDK operation and final message-ID gates allow startApi only. The underlying
connection sends the protocol-required API hello; disconnect uses the existing
physical close path. The classic startApi ID is 71; the actual SDK uses protobuf
ID 271 from negotiated server version 213. Data queries, market-data requests,
configuration reads/updates, placeOrder/cancelOrder/global cancel, binding,
reqOpenOrders and whatIf order calls cannot be issued through the approved stage.
Native automatic callbacks are evidence only and never expand these permissions.

The general Wire handoff is purpose-bound. A handshake-only handoff includes its
generation and cannot be claimed by the full-snapshot adapter; existing snapshot
handoffs retain their previous behavior. This purpose prevents accidental reuse
through the old interface. Trusted Python can alter internals; it is not an OS
sandbox or protection from hostile code in the same process/user account.

## Approval and acquisition evidence

`OperatorPreflight` is inert data. It records the hash of the full pinned Collector
configuration and reviewed evidence, an explicit UTC observation time, actual TWS
build label, operator Paper/Read-Only attestations, endpoint confirmation,
disabled automatic binding and an external clientId check. No raw account,
credentials, .env content or screenshots are loaded by the boundary.

Missing/UNKNOWN/BLOCKED attestations, empty build/evidence, mismatched config,
future/non-UTC timestamps and evidence older than five minutes fail admission.
An explicit operator-approved decision is required in addition to those claims.
The private approval receipt is process-local, bound to the exact configuration,
purpose and connection generation, consumed once before lease/start, and bound
to the newly acquired lease epoch before any Socket opens. Its lifetime is at most
the configured handshake timeout, capped at ten seconds. Failed claim/start/lease
acquisition never grants a receipt retry. Epoch/time/ownership are rechecked at
the outbound boundary and before accepting a handshake prefix.

The receipt seal/hash and caller-provided attestations are not cryptographic or
independent Paper authentication. A future issuer must actually review operator
evidence and the explicit authorization before creating a real receipt. This
revision supplies no such issuer. Test receipts use fictional evidence and
socket-shaped objects only; supplying a real Socket instance is forbidden.

The existing framed transport optionally records connect-attempt/return and every
physical-close attempt/confirmation/failure in the bounded original WireTrace,
including UTC and monotonic times and sequence. Connect return means TCP connect
returned, not that Paper was authenticated. Trace evidence failure prevents an
accepted observation. A broken clock or exhausted trace cannot prevent physical
close. No exception/account text is copied into the public diagnostics.

`HandshakeReport.status=OBSERVED` requires a supported handshake prefix, exactly
one recorded connection attempt and return, matching successful close records,
the genuine SDK shutdown callback, physical closure, lease release and no latched
runtime/wire fault. It describes the acquired historical prefix and cleanup.
Nested Wire/snapshot status remains INCOMPLETE, `paper_identity` and `readonly_api`
remain UNKNOWN, and execution authorization remains false. No nextValidId value
is an execution permit. Late callbacks or later boundary violations invalidate
subsequent reports without rewriting the retained prefix hash.

Physical-close failure conservatively retains the lease; no acceptance, retry or
automatic force-release occurs. The operator must resolve it before a fresh run.
Local leases exclude cooperating AlphaForge processes only, not unrelated clients.
Acquisition/request windows preserve provenance but cannot prove every server-side
causal relationship. Unreceived peer data cannot be claimed as observed evidence.

## Read-Only readback and compatibility

The pinned official SDK 1052.1 exposes reqConfigProtoBuf at negotiated server
version >=219. ConfigResponse.api.settings.readOnlyApi is presence-aware: absent
api/settings/field differs from explicit false and present true. This setting can
corroborate API modification restrictions; it cannot authenticate a Paper session.
This stage never sends that request and implements no configuration modification.
An unsolicited config response is retained and makes the run INCOMPLETE, even
with readOnlyApi=true. Runtime Read-Only status remains UNKNOWN; explicit negative
operator evidence blocks admission. Unsupported/ambiguous API evidence grants
nothing. A later config-read phase needs its own request ownership and approval.

Supported input is the existing classic connectAck, nextValidId, managedAccounts
and reviewed native error handling, plus actual local connectionClosed. Official
protobuf bootstrap hooks nextValidIdProtoBuf (209), managedAccountsProtoBuf (215)
and errorProtoBuf (204) are supported only by this handshake adapter's narrow
Bridge opt-in. It obtains the actual generated message types from the verified
official EWrapper annotations, checks exact object types and field presence, and
rejects unknown protobuf fields. Both original callback captures are retained,
including packet/message IDs and arrival order; the classic representation folds
once through the existing reducer after exact value/type agreement with the
protobuf representation. A pair must be complete and adjacent within one decoded
packet. Missing, duplicate, conflicting, stale or unpaired halves fail closed.
No global protobuf support or synthetic alias callback is introduced.

Required fields are orderId; accountsList; and error id, errorTime, errorCode and
errorMsg. Only optional advancedOrderRejectJson uses the SDK's documented empty
default; its original presence remains in the serialized source. Account numbers
are never normalized or inferred. The existing reducer retains its precise
informational-error policy (2104/2106/2158 with reqId=-1 and empty reject detail).

Acceptance occurs in pump after the complete current SDK decoder call and the
bounded acquired queue drain, not inside a callback. At most 64 packets are
decoded per pump, within the unchanged event/byte limits and at-most-ten-second
approval deadline. An incomplete current pair is provisional only while its own
packet dispatch is active. Queue/buffer data still outstanding at physical close
prevents OBSERVED; there is no sleep or quiet-period claim. Unexpected evidence
loss during the native close callback also prevents OBSERVED, even if the earlier
handshake prefix was valid. Physical-close/lease protection is unchanged.

The developer reproduced the original server-226 failure against official SDK
1052.1 with fictional fake-wire messages before modification: the first protobuf
half caused unsupported_callback/collector_invalid and premature close, followed
by callback_after_finish, pending ingress and a generic boundary-violation flag.
The SDK verifier now asserts successful full paired bootstrap, including acquired
ManagedAccounts and informational errors, without any data/config/order query:

```sh
/usr/bin/sandbox-exec -f /private/tmp/alphaforge-ibkr-runtime-evidence/offline.sb \
  /usr/bin/env -i PATH=/usr/bin:/bin PYTHONDONTWRITEBYTECODE=1 \
  /absolute/path/to/locked/python -I tools/verify_ibkr_bootstrap.py \
  --sdk-source '/absolute/path/to/verified/pythonclient'
```

Use the documented OS/Python-denied verifier environment; all fixtures are
fictional and no private broker payload is a test fixture. Successful fake-wire
verification is developer evidence, not independent acceptance or a new real
connection authorization. Paper and Read-Only remain UNKNOWN; financial
completeness and execution authorization remain false.

Unsolicited account/order/position callbacks, duplicate managedAccounts, missing
nextValidId, pre-handshake news, unsupported packets and truncated frames also
prevent acceptance. Identical duplicate nextValidId is supported by existing policy.
The managedAccounts string must equal the pin exactly; no CSV/trailing-comma
normalization is introduced. Acquired but undecoded packets or partial bytes at
shutdown block OBSERVED, including a benign message arriving at that boundary.
There is no inferred quiet/drained period that certifies unseen peer traffic.

Tests cover actual negotiated encodings at 200, 201, 213 and 226. A controlled
server sending classic input at 226 does not prove real TWS compatibility. The
actual TWS build, server version, Paper account/session and Read-Only configuration
have not been observed. Default limits remain the existing bounded frame/queue,
event/evidence count and byte budgets. TCP/server negotiation has a two-second
bound; the complete handshake and startApi share the configured deadline, at most
ten seconds, including receipt lifetime and Collector acquisition time.

Official references: [configuration reads](https://www.interactivebrokers.com/docs/tws-api/doc/setting-management),
[readOnlyApi](https://www.interactivebrokers.com/docs/tws-api/protobuf/api-settings-config).
Configuration-update examples do not apply; Read-Only must remain enabled.

## Operator checklist before a future separately authorized run

1. Obtain independent acceptance of this revision and review the real approval
   issuer/launcher. No private test helper is a real-runtime approval mechanism.
2. Record fresh operator evidence of the actual logged-in Paper TWS session and
   exact single DU/DUR account number, never the Paper Trading Username; bind the
   complete configuration hash to that pin. A DU/DUR prefix, port number or
   successful socket handshake alone is insufficient.
3. Confirm actual TWS build, enabled Read-Only API, API Socket support at
   127.0.0.1:7497, no automatic binding, and appropriate master-client/automatic
   open-order-download settings. Unexpected automatic data must be retained and
   stop the run; do not silently ignore it or create an order to test the stage.
4. Select a nonzero clientId, check unrelated client conflicts and obtain the
   local lease. Verify pinned SDK source/setup integrity and Python/protobuf
   environment before constructing the adapter/short-lived receipt. Observe the
   actual negotiated protocol only in the future approved handshake; reject
   versions outside the SDK 100..226 range and unsupported callback patterns.
5. Explicitly authorize one handshake attempt, endpoint/account/client scope,
   maximum duration and permitted identity callbacks. Authorize no financial,
   market-data or configuration request. Maintain bounded pump/close supervision
   and private raw evidence handling outside Git; capture redacted final results.
6. On identity conflict/additional account, unsupported callback, invalid ID,
   disconnect/error, deadline, stale generation/epoch, lost lease or incomplete
   close evidence: stop, fence, preserve evidence and grant no further permission.
   A failed physical close retains the lease for operator intervention.
7. After successful cleanup, require separate authorization and a fresh run for
   later read-only queries. A handshake OBSERVED result neither authenticates
   Paper automatically nor authorizes execution or the full Collector pipeline.

## Reproducible offline verification

No SDK installation or project dependency/lockfile changes are needed. Reuse the
235-file source/setup verification and staging in `tools/verify_ibkr_wire.py`;
`--handshake-only` selects `tools/verify_ibkr_handshake.py` assertions in that same
temporary verified SDK environment. Existing Wire/Runtime/Bridge suites remain
separate regression runs. SDK 1052.1, Python 3.12.16 and protobuf 7.36.2 are asserted.

```sh
/usr/bin/sandbox-exec -f /private/tmp/alphaforge-ibkr-runtime-evidence/offline.sb \
  /usr/bin/env -i PATH=/usr/bin:/bin PYTHONDONTWRITEBYTECODE=1 \
  /Users/tonyli/Desktop/AlphaForge/AlphaForge/.venv/bin/python -I \
  tools/verify_ibkr_wire.py --handshake-only \
  --sdk-source '/Users/tonyli/Applications/TWS API 1052.01/source/pythonclient'
```

The existing external macOS profile denies all network and credential/keychain
reads, limits home reads to the project/Python/SDK, and denies writes outside
/private/tmp. The verifier additionally installs a Python socket audit denial
before SDK imports. Exact profile and SDK hashes are in the Wire V1 document.
No audit scratch files or real acquisition evidence enter Git. Final developer
test counts and full-suite justification are recorded in `docs/PROGRESS.md`;
they are distinct from pending independent acceptance.
