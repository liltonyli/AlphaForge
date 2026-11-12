# IBKR Paper read-only runtime integration boundary V1

Status: offline SDK integration only; independent Astra High audit pending.
Paper execution and all Live trading remain **NO-GO**. No broker connection,
credentials, account access, Testbed, purchases, push, PR or merge is authorized.

Base: `b80aa7024bf843f4db835a510114de3792baf6e2`, confirmed as latest
origin/main. Branch: `feature/ibkr-paper-readonly-runtime-v1`.
Worktree: `/private/tmp/alphaforge-ibkr-runtime-v1`.

## Stage A: feasibility and safety decision

The defensible scope is **GO for offline SDK dispatch; NO-GO for a real socket**.
Paper TWS Stable 10.50.1g is the requested target, not an independently observed
runtime. No installation, login, TWS configuration or broker session was inspected.
The verified supplied source is SDK 1052.1, Python 3.12.16, protobuf 7.36.2.

1. EClient.connect constructs Connection, performs the version handshake, starts
   EReader, calls startApi and then connectAck. nextValidId/managedAccounts follow
   through decoder dispatch. No data request is safe on connectAck alone. Offline
   tests invoke startApi against an in-memory outbound gate and deliver synthetic
   native callbacks; they never invoke EClient.connect or EClient.run.
2. One unchanged Collector supplies its immutable callback sink/local generation,
   exact account policy, request ID and serialized initial acquisition windows.
   Runtime ownership additionally includes one random lease epoch and owning PID;
   the full identity is not merely the Collector's process-local integer.
3. A canonical per-user local directory and persistent per-client lock inode use
   nonblocking flock. Every dispatch checks the lease/PID/inode. Lock files are
   never unlinked during normal release. This coordinates cooperating AlphaForge
   processes across worktrees, not other IBKR programs or hostile same-UID code.
   A lease is never inferred from a PID file or callback. Restart acquires a fresh
   epoch; inherited/forked ownership is not valid authority.
4. The inspected handshake/summary API has no authenticated Paper-environment or
   Read-Only API attestation. DU/DUR shape, account pin, ports, application labels,
   serverVersion and nextValidId cannot supply it. Independent operator/runtime
   evidence for identity and enabled Read-Only API is a **real-connection blocker**.
   No booleans or caller labels upgrade verification. Generic trading setup docs
   may suggest disabling Read-Only; that instruction is inapplicable here and
   must not be followed. The setting must remain enabled.
   Importantly, the wider SDK **does** expose configuration readback:
   reqConfigProtoBuf(ConfigRequest(reqId)) requires MIN_SERVER_VER_CONFIG=219,
   and ConfigResponse.api.settings has a presence-bearing readOnlyApi boolean.
   It is a possible future corroborating setting observation from an independently
   established endpoint, not cryptographic/runtime authentication. Missing is not
   true; an explicit false must fail. This version neither requests configuration
   nor changes it, and configResponseProtoBuf remains unsupported/INCOMPLETE.
   Support on the requested 10.50.1g runtime has not been established by a real
   negotiated server version. It would be incorrect to claim the entire SDK has
   no read-only-setting field. See the official
   [setting management API](https://www.interactivebrokers.com/docs/tws-api/doc/setting-management).
5. The only SDK dispatch operations are startApi, reqAccountSummary, reqPositions,
   reqAllOpenOrders, cancelAccountSummary, cancelPositions and disconnect. A
   second outbound message-ID/context gate admits only their protocol messages
   into bounded memory; all other methods/frames are denied. TWS settings are not
   the sole order-transmission barrier. No generic socket writer exists here.
6. managedAccounts is automatic; explicit FA reqManagedAccts is unnecessary. The
   summary uses one exact native reqId and group All with configured tags. Position
   and open-order end markers have no reqId, so their initial windows cannot
   overlap or be reused. API-order scope is not total account exposure/liabilities.
7. Account summary and positions remain subscriptions after initial end markers.
   The adapter must call cancelAccountSummary(reqId) and cancelPositions before
   advancing, and attempt outstanding cleanup on every failure/interruption.
   Neither cancellation has an acknowledgement proving that queued updates have
   drained. Late callbacks are preserved and invalidate, not silently discarded.
8. SDK 1052.1 can dispatch protobuf hooks and classic hooks for one message.
   Existing Bridge/Reducer policy is unchanged: protobuf hooks remain INCOMPLETE;
   absent fields are never inferred from decoder defaults. Missing orderStatus is
   not manufactured. No ordering repair or second observation reducer is added.
9. The unchanged Bridge retains bounded immutable native source fields and order;
   the unchanged Collector gates handshake/requests. SDK dispatch records distinguish
   attempted calls and observed memory frames from actual broker issuance. Common
   deadlines cannot be extended by callbacks or cleanup. Replay is offline evidence
   validation, not authenticated origin or financial authority.
10. Errors, deadline, disconnect, unsupported callbacks, stale generations or lease
    loss invalidate. Codes 1100/1101/1102 require new evidence. Cleanup fences the
    SDK port before releasing ownership; no automatic reconnect or trust recovery
    exists. Completed observation prefixes remain historical, non-authorizing
    evidence; a closed current session cannot claim current COMPLETE readiness.

Sources: [account summary subscription and cancellation](https://www.interactivebrokers.com/docs/tws-api/doc/accounts/summary),
[positions subscription and cancellation](https://www.interactivebrokers.com/docs/tws-api/doc/accounts/positions),
[Read-Only API functionality](https://www.interactivebrokers.com/en/general/tws-notes-950.php).
Local SDK source, not generic website examples, determines exact 1052.1 signatures.

Trusted Python SDK classes/callables are **not a security sandbox**. The opt-in
official-SDK verification must run with process-level socket denial, and on the
target Mac with a separate OS network-denial profile. No test result authorizes
loading hostile Python or claiming that pure Python hooks contain it. A future
real adapter requires separately audited transport/OS controls and explicit user
authorization; this version has no enable-live/network toggle.

## Stage B: implemented boundary

`ReadOnlyRuntimeAdapter` composes the unchanged Collector. Its recorded connect
intent invokes only EClient.startApi against `OfflineSDKBoundary`, not connect.
All native EWrapper entries are validated/inventoried by the existing Bridge
factory and redirected to the Collector's original ingress, preserving callback
arguments and arrival order. No EWrapper default logging hook executes. Native
callbacks never carry an execution permit. A callback for a query without an
observed matching SDK memory frame invalidates, even if the synthetic Collector
had already prepared that request.

| SDK operation | Gate and lifecycle |
| --- | --- |
| startApi | Once; simulated connected memory port; no version/socket handshake |
| reqAccountSummary | Exact Collector reqId, group All, supported explicit tags; after all required handshake callbacks |
| cancelAccountSummary | Exact same reqId; attempted once before positions, or during failure cleanup |
| reqPositions | After summary end and successful cancellation encoding |
| cancelPositions | Attempted once before all-open-orders, or during failure cleanup |
| reqAllOpenOrders | After positionEnd and successful cancellation encoding; no binding |
| disconnect | Fences the memory port first; invokes SDK disconnect with conn=None, invalidates the current Collector, then releases the lease |

Every other EClient public operation is denied. Supporting constructor/request
helpers are gated to constructor/dispatch context; no socket connect or reader
loop can be entered through the boundary. Classic message IDs are official OUT
IntEnum values; protobuf uses those IDs plus 200. Only the six exact operation/ID
pairs can enter memory. Booleans, floats and string IDs are not coerced. SDKs that
swallow a denied-output exception still leave a latched violation, and a violation
after the last query still prevents a complete retained snapshot.

The output records contain the SDK's actual encoded payload and message ID, not
TCP framing, a server acknowledgement or evidence that a request reached TWS.
Classic and protobuf **outbound encoders** are tested separately from incoming
callback support. Simulated server versions 200 and 214 do not attest a real
server or the target TWS version. Configuration requests/updates are both denied.

Bounds reuse the existing Collector/Bridge event, source-byte and structural caps.
The SDK port additionally allows at most six frames, 65,536 bytes per frame and
262,144 bytes total, with a seven-entry dispatch journal including disconnect.
Data frames check the common monotonic deadline again at the output boundary,
including time spent inside SDK encoding. Cleanup cancellations remain allowable
after ordinary expiry while the outbound gate is healthy. A latched method/frame
violation denies further SDK output, including cleanup; failed attempts are
recorded and the memory port is still fenced. Cleanup falls back to explicitly older local diagnostic metadata
if the clock throws, records failure, and still fences/relinquishes the port.
No unbounded reader, retry, discovery, background reconnect or worker queue exists.

The canonical lease directory is `/tmp/alphaforge-ibkr-runtime-<uid>` (Mac /tmp
resolves to /private/tmp). It requires an owned 0700 directory, regular owned 0600
single-link lock files, no symlink following, close-on-exec FDs and validated
device/inode identity. Creation is exclusive, with a separate safe open-existing
path. The per-client key is deliberately stronger than an endpoint-specific key;
all cooperating AlphaForge processes share it across worktrees. A native reqId
is scoped to that exclusive client connection and used once in that generation.
Other client IDs remain separate namespaces. Generation ownership is the pair of
the Collector's local integer and the random lease epoch, fenced by PID and the
held OS lock. A forked child cannot validate or unlock its parent's ownership.
No PID file, stale lockfile contents, account label or elapsed wall time grants
ownership. File replacement invalidates; no stale owner unlinks a successor's
file. Hostile same-UID modification and noncooperating external API clients are
outside this advisory-lock guarantee. An inherited fork FD may conservatively
delay reacquisition until closed; it does not grant a child dispatch authority.

## Reports, replay and completion

RuntimeReport contains redacted Collector diagnostics, safe dispatch outcomes,
an output digest and the lease epoch. It never exposes native account IDs or
callback error bodies. Raw native evidence remains in the original private Bridge.
Config, incoming/outgoing bytes and program code are not authentication merely
because their hashes reproduce.

COMPLETE means an **initial historical observation prefix** passed the original
Collector/Reducer and the offline SDK dispatch/cleanup gates. `initial_snapshot`
retains that immutable prefix. The current Collector is locally invalidated on
cleanup, and no native connectionClosed event is invented. A new late callback,
timeout, invalid clock, lease loss or boundary violation makes the current report
INCOMPLETE without rewriting earlier evidence. `session_open`, `network_enabled`,
`paper_verified` and `readonly_verified` are always false. No current authenticated
session, financial readiness, complete liabilities, account-wide exposure or
execution authority follows from COMPLETE. A broker cancellation acknowledgement
is not fabricated: successful cleanup means only SDK cancellation payloads were
encoded and the memory port fenced.

Replay tests deliver frozen original callback bodies through a fresh owned
adapter and compare byte-identical native source, SDK output digests and original
reducer facts. New generations/lease epochs remain distinct. Missing orderStatus,
protobuf/classic dual dispatch, unsolicited/out-of-order callbacks, post-marker
subscription updates, manual/unbound orders, FA/models, executions and commissions
remain unsupported complete-snapshot patterns. Late queued updates after a cancel
are preserved and invalidate. No second reducer, risk engine or ledger was added.

## Offline verification and reproduction

The new pytest suites use synthetic SDK-shaped callbacks and actual local OS-lock
processes, including overlapping acquisition, kernel release on process exit,
unsafe filesystem paths, fork PID fences and stale releases. Their subprocess
IPC uses pipes; socket operations are denied. Tests verify cleanup on success,
failure, exceptions and user interruption, no missed deadline at SDK dispatch,
native IntEnum handling, forbidden methods/frames, redaction and replay.

The opt-in `tools/verify_ibkr_runtime.py` stages the supplied official source
without installing dependencies or changing the SDK. It verifies the 235-file
manifest hash `247f7add3b71f03bdc740a5b301f16e0a0879f698185f657edabc595f5f88fee`
and setup.py hash `ef55192032fa02225870cbc335cb91c10cf7ed037537d976a9a1164e69a267a4`.
Seven unittest cases assert exact source/runtime/import location, actual classic
EClient dispatch and cleanup payloads, actual protobuf outbound encoders, actual
decoder dual dispatch staying INCOMPLETE, configuration field presence, forbidden
methods/frames and IPv4/IPv6/Unix socket denial. No real connection is attempted.

On this Mac the runner was executed with `-I`, an empty environment except PATH
and bytecode control, a Python socket audit denial installed before SDK imports,
and this additional Seatbelt profile saved outside Git at
`/private/tmp/alphaforge-ibkr-runtime-evidence/offline.sb`:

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

```sh
/usr/bin/sandbox-exec \
  -f /private/tmp/alphaforge-ibkr-runtime-evidence/offline.sb \
  /usr/bin/env -i PATH=/usr/bin:/bin PYTHONDONTWRITEBYTECODE=1 \
  /Users/tonyli/Desktop/AlphaForge/AlphaForge/.venv/bin/python -I \
  tools/verify_ibkr_runtime.py \
  --sdk-source '/Users/tonyli/Applications/TWS API 1052.01/source/pythonclient'
```

The outer development sandbox initially disallowed sandbox_apply; explicit
escalation allowed launching this more restrictive child. The profile is a
host-specific test containment policy, not the future real-transport policy.
Socket allocation assertions validate Python audit denial; no real connection
was attempted to infer OS denial or Paper identity. Generated SDK copies, lock
files, credentials and runtime evidence are not committed. Actual final test
counts, commands and remediation observations are recorded in PROGRESS.md.

## Remaining conditions before any first real connection

Independent Astra High audit of the exact delivered commit and separate explicit
user authorization are required. A separately reviewed real socket/reader adapter
must establish OS/process and outbound-message controls without trusting arbitrary
Python injection; independently bind the listening process, endpoint, actual
TWS build and Paper login/session; verify enabled Read-Only API without disabling
it; bind exact account identity, exclusive lease and fresh generation; negotiate
actual server version and prove compatible field presence, bounded receipt times
and freshness; and establish real request transmission, cancellation/drain and
shutdown evidence. Configuration readback, if separately authorized and supported,
could corroborate a present true readOnlyApi field from the established endpoint;
it cannot replace endpoint/Paper identity verification and is not implemented in
this allowlist. No configuration update is permissible. Target 10.50.1g/version
compatibility has not been observed. A retained offline snapshot provides none
of that runtime authority. No auto-reconnect or execution permission may be inferred.
