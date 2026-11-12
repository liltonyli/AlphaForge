# IBKR Paper read-only wire adapter V1

Status: implementation for a future separately reviewed activation; no actual
TWS connection is authorized or performed. Paper execution and all Live trading
remain **NO-GO**. Independent Astra High audit is pending.

Base: `911979e3b03638e3d17e6438a434e3e692f7ffbf`, verified as origin/main.
Branch: `feature/ibkr-paper-readonly-wire-v1`.
Worktree: `/private/tmp/alphaforge-ibkr-wire-v1`.

## Stage A feasibility decision

GO for a disabled wire implementation and controlled fake-socket validation.
There is no public activation issuer, CLI, environment override or automatic
connection. A future reviewed launcher must independently establish operator
Paper-session/Read-Only evidence and authorize an exact endpoint/account/client
scope. Python method restrictions are not an OS sandbox. Local leases constrain
cooperating AlphaForge processes, not unrelated IBKR clients or hostile code.

The official SDK 1052.1 connect lifecycle creates Connection, sends the API hello,
negotiates server version/time, starts EReader, calls startApi and connectAck.
Its Connection.sendMsg uses one send call, and its connect handshake ignores the
rest returned by comm.read_msg. A safe seam must supply complete writes and exactly
one bounded frame per handshake read, retaining any coalesced remainder. The SDK
reader queue also needs count/byte bounds and shutdown handling. Defaults cannot
simply be attached to the previous in-memory sink.

The implementation binds the official connect code object's globals to owned
Connection/Reader/Decoder factories without editing the SDK or patching global
modules. Official request encoders and decoder behavior remain in use. The SDK's
unbounded run loop is replaced only by a bounded transport dispatch pump, never
a second Collector, observation reducer or execution state machine.

The previous runtime needs only a protected port construction seam, a truthful
written-to-transport dispatch outcome, and handling of one genuine native
connectionClosed callback during intentional shutdown. Its default memory-only
construction and tests remain unchanged. The Collector, Bridge, Reducer and
their conservative callback compatibility rules remain unchanged.

Read-Only configuration readback exists through reqConfigProtoBuf at server
version >=219 with optional ConfigResponse.api.settings.readOnlyApi. Missing and
false are distinct from present true. This is corroborating configuration data,
not independent Paper authentication. Configuration updates are forbidden.
Current financial Bridge policy rejects protobuf hooks, including configuration
callbacks, rather than falsely certifying a snapshot. An installed TWS version
or its negotiated capabilities is not inferred from a label or port number.

Sources: [IBKR connection lifecycle](https://interactivebrokers.github.io/tws-api/connection),
[configuration readback](https://www.interactivebrokers.com/docs/tws-api/doc/setting-management),
[readOnlyApi field](https://www.interactivebrokers.com/docs/tws-api/protobuf/api-settings-config).

## Implemented boundary

`PaperReadOnlyWireAdapter` is inert on construction. `connect()` and
`start_offline()` refuse activation, including context-manager entry. The private
handoff consumes a single-use capsule scoped to the complete immutable Collector
configuration. Only a private controlled-test issuer is supplied. A future real
issuer must independently validate operator evidence, its freshness and scope;
the capsule's evidence hash is not validation of that evidence. No credential,
operator evidence or real activation issuer is supplied in this revision.

The real Socket implementation exists: AF_INET/SOCK_STREAM, explicit connect,
bounded timeout, complete send loop, framed receive and physical descriptor close.
It is behind that unissued real activation. The development verifier only uses
socket-shaped objects, rejects real socket instances in the test handoff, denies
all Python socket audit events and runs inside a network-denied OS child sandbox.
Trusted Python callables can perform arbitrary actions; the test handoff is not
a transport sandbox or a real-runtime authorization mechanism.

The official SDK `connect` bytecode negotiates rather than accepting a caller's
server version. The owned factories replace its Connection, EReader and Decoder
references locally, leaving official module globals/source unchanged. The hello
advertises the SDK's exact v100..226 range; malformed handshakes and negotiated
versions outside it fail. News or callbacks before the two-field handshake are
unsupported and retained as INCOMPLETE. `connectAck` and the single local
`connectionClosed` during shutdown are genuine SDK lifecycle callbacks, not
invented server messages. `nextValidId` is evidence only, never an execution permit.

The unchanged coordinator sends `startApi`, `reqAccountSummary(All,
NetLiquidation)`, `cancelAccountSummary`, `reqPositions`, `cancelPositions`, and
`reqAllOpenOrders`. Its existing method/context/message-ID/count/byte gates remain
in force before framing and Socket writes. The six frames may use official
classic or protobuf encoders depending on the actual negotiated version.
Order placement/cancellation, global cancellation, whatIf, automatic binding,
configuration requests/updates, SDK run and manual connect are unavailable through
the approved interface. ClientId=0 and Live endpoints remain forbidden by config.

Native EReader reads exactly one complete bounded frame at a time into a bounded,
nonblocking queue. The caller drives `pump()` to decode up to 64 acquired packets
using the official decoder's classic or protobuf dispatch. A packet silently
dropped by the SDK without a callback is an explicit failure. Native callback
objects flow through the existing Bridge, Collector and financial Reducer, which
are unchanged. Direct callback injection has no wire provenance and invalidates
the observation. No second reducer or financial/execution state machine exists.

The raw trace retains original received chunks and outbound packets, UTC and
monotonic acquisition times, sequence, operation, written-byte count and write
completion. Callback sources are independently frozen by the existing Bridge.
Request windows use acquisition sequence, not the later decoding time; a packet
acquired before its request's write-begin cannot certify that request. The write
must have completed before decoding a response. This admits replies arriving
while send completes, but does not prove server causality. A concurrent reader
may interleave write-completion and receive records differently on independent
runs. Replay preserves the recorded order and bytes; identical callback streams
produce identical typed evidence, without normalizing away original ordering.

Ownership combines the existing process-fenced local clientId lease, epoch and
single connection generation. Request IDs are never reused within an adapter.
They are scoped to that one leased connection, not a global IBKR reservation.
Positions/open-orders have no native reqId; an acquired request window cannot
distinguish every unsolicited but otherwise matching callback. Account, clientId,
orderId, permId, conId and summary reqId retain their native meanings. In
particular, `reqAllOpenOrders` covers API orders and cannot establish complete
account-wide exposure or the absence of manual/unreported orders.

Bounds: TCP connect/server handshake at most two seconds within the existing
10-second default observation deadline (config maximum 60 seconds); the subsequent
startApi write shares that overall deadline; per-read timeout at most 50 ms;
per-send timeout at most 250 ms; cleanup write deadline observation-deadline plus
250 ms; reader join 200 ms. Frames are at most 65,536 body bytes, framing buffer
at most 69,636 bytes, queue at most 64 packets/262,144 bytes, raw evidence at most
2,048 records/1,048,576 bytes, plus the existing callback and outbound bounds.
Short/zero writes, EOF, malformed frames, lost ownership, resource exhaustion and
clock/deadline failures invalidate. Reader failure physically closes the Socket
even if the caller stops driving pump. No reconnect, retry or Live fallback exists.

Subscriptions are cancelled before advancing and outstanding cancellation is
attempted on failure. Encoder entry is fenced before physical disconnect;
ownership is released only after the descriptor is proven closed. A physical
close failure retains the lease and requires operator intervention; it cannot
publish COMPLETE. Undecoded packets or partial bytes at shutdown also prevent
COMPLETE, with their raw trace retained. No application can promise to observe
bytes that the peer never delivered before local disconnect. COMPLETE denotes a
supported historical prefix, not a current connected session or Paper readiness.
Late callbacks, expiry and subsequent boundary violations invalidate the current
report without rewriting earlier evidence. Public reports redact account/raw
payloads, identify controlled-test evidence, and never grant execution permission.
SDK connect/reader/decoder/OrderDecoder/utils.decode logging is locally suppressed
using owned function globals, including copied dispatcher entries. DEBUG logging
is exercised against raw identity/balance/order fields without changing official
SDK module globals. The private raw trace itself remains sensitive acquisition
evidence and is never printed or committed.

## Compatibility and first-connection blockers

Supported classic ingress: connectAck, nextValidId, managedAccounts,
accountSummary/accountSummaryEnd, position/positionEnd,
openOrder/orderStatus/openOrderEnd, error and connectionClosed. Tests exercise
negotiated versions 200, 201 and 226 with explicit synthetic peers; classic input
at 226 is a controlled test, not proof of modern TWS's normal input encoding.

The following real patterns remain explicitly INCOMPLETE:

- Native protobuf hooks and their classic dual dispatch, including account,
  position, order, next-ID, errors and configuration responses. Source protobuf
  bytes and callbacks are retained; no duplicate suppression weakens the Bridge.
- Legitimate OpenOrder without OrderStatus; missing market-cap price on older
  servers; missing end markers, status/order mismatches, updates after an ended
  subscription, and callbacks outside supported acquisition windows.
- Duplicate managedAccounts/end-marker evidence and unsupported account-bearing
  callbacks. Duplicate nextValidId is supported; duplicate policy remains the
  audited reducer's policy. No missing status, balance, fee or end marker is filled.
- News before negotiation, unsupported messages, malformed/incomplete packets,
  SDK no-callback drops, transport loss and connectivity errors. There is no
  connection recovery or multi-instance reconciliation.

`reqConfigProtoBuf` needs MIN_SERVER_VER_CONFIG=219. In the actual generated SDK
schema, absent api/settings/readOnlyApi and explicit readOnlyApi=false differ
from present true (`HasField`). All three cases are checked. This revision does
not add a config request to the outbound allowlist or adapt the config callback;
no installed TWS version, API configuration or Read-Only state was observed.
Unknown/false cannot elevate permission, and even present true cannot authenticate
Paper or authorize trading. A future readback extension requires separate review.

Before a separately authorized real read-only connection, an independently
reviewed activation issuer/launcher must establish fresh operator evidence of the
actual Paper session, exact pinned DU/DUR account, actual TWS build, configured local
endpoint and enabled Read-Only API/no automatic binding. It must stage and verify
the pinned SDK/protobuf/Python environment, deny conflicting runtime facts, reserve
a nonzero cooperative client lease and one generation, define pump/deadline and
shutdown supervision, and specify handling of unsupported protobuf/config and
request-provenance gaps. A port number, account prefix, nextValidId, evidence hash
or config response alone is insufficient. Local leases cannot exclude unrelated
IBKR clients. SDK restrictions are not an OS-enforced sandbox. No real activation
is approved by this implementation or by its developer test results.

## Reproducible SDK and developer verification

No project dependencies, lockfile or installed SDK are changed. Reuse the prior
opt-in verifier's staging scheme: verify all 235 official Python files and setup,
copy to an isolated temporary import root, re-verify, test, remove the stage.
SDK 1052.1 / Python 3.12.16 / protobuf 7.36.2 are asserted in the verifier. SDK
manifest SHA256 (sorted JSON, indent=2, final newline):
`247f7add3b71f03bdc740a5b301f16e0a0879f698185f657edabc595f5f88fee`.
setup.py SHA256:
`ef55192032fa02225870cbc335cb91c10cf7ed037537d976a9a1164e69a267a4`.
No vendor copy, wheel build, SDK patch or project-wide dependency is required.
Future activation still requires verified SDK provisioning, not arbitrary imports.

Verification commands use the existing locked development environment with
`PYTHONPATH=src`, `uv run --offline --locked --no-sync`. The real-SDK command is:

```sh
/usr/bin/sandbox-exec -f /private/tmp/alphaforge-ibkr-runtime-evidence/offline.sb \
  /usr/bin/env -i PATH=/usr/bin:/bin PYTHONDONTWRITEBYTECODE=1 \
  /Users/tonyli/Desktop/AlphaForge/AlphaForge/.venv/bin/python -I \
  tools/verify_ibkr_wire.py \
  --sdk-source '/Users/tonyli/Applications/TWS API 1052.01/source/pythonclient'
```

The local external Seatbelt profile denies `network*`, credential/keychain reads,
reads under the user's home except the project, Python runtime and official SDK,
and writes outside `/private/tmp`. The verifier also installs a socket audit denial
before SDK import and clears the process environment. This profile is existing
local verification infrastructure, not a real-runtime security claim or an audit
scratch file added to the repository. Its exact rules are reproduced below for
review/recreation on this single-Mac target:

```scheme
(version 1)
(allow default)
(deny network*)
(deny file-read-data
  (require-all
    (subpath "/Users/tonyli")
    (require-not (subpath "/Users/tonyli/.local/share/uv/python"))
    (require-not (subpath "/Users/tonyli/Desktop/AlphaForge/AlphaForge"))
    (require-not (subpath "/Users/tonyli/Applications/TWS API 1052.01/source/pythonclient"))))
(deny file-read-data
  (subpath "/Library/Keychains")
  (subpath "/private/var/db/ConfigurationProfiles")
  (literal "/Users/tonyli/Desktop/AlphaForge/AlphaForge/.env")
  (subpath "/Users/tonyli/Desktop/AlphaForge/AlphaForge/.aws"))
(deny file-write* (require-not (subpath "/private/tmp")))
```

All verification is developer verification. Independent Astra High acceptance is
pending. Final counts and exact commands are recorded in `docs/PROGRESS.md`.
