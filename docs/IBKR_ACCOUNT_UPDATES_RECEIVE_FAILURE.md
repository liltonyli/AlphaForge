# Account Updates receive and cleanup failure

## Scope and binding

The Owner's one authorized read-only observation is spent. This investigation
performed no Broker connection, probe, retry, observation, order, BUY Slot access,
TWS change, lease removal, dependency upgrade, or paid action. Development and
independent incremental review use separate Astra High agents. This is a repair
of the existing diagnostic, not a new research phase or trading authority.

Deployed commit: `bd2ef5ae1748ac4ea4345c5d83fc4136dc873e65` (merged PR #81).
Source digest: `f1e82907679e2f5e57dcf88738ef23d08fc864045a73399585c4ba295b142b4c`.
The original checkout still matches this source pin. A separate repair worktree
and branch preserve the deployed checkout, merged commits, previous audits, and
the original workspace's uncommitted edits.

Read-only inspection selected the unique complete AccountUpdatesV1 attempt using
profile, source and deployment digest, scope/approval hash, account/client/session
binding, and UTC bounds. Directory modification order was not the selection rule.
Intent equals raw scope; approval binds its canonical digest; result binds raw
and wire digests. The deployment digest also matches the original checkout,
interpreter, SDK source and source pin. No account number or amount is reproduced.
Recorded runtime: Python 3.12.16, official SDK 1052.1, protobuf 7.36.2.

| Original artifact | SHA-256 |
| --- | --- |
| intent.json | `01bc8a66efb04c0dc08f9d1d0dfaf31d32344282fd3f8465b1f4ee76e6775c03` |
| approval.json | `b72f52059bdd0dff5bba73978fabd735ab8abc4c2728bec871dffb98d7f40aff` |
| raw.json | `82dd7239dd4f1019f402fc0bc4d0e58e1391327a2b8d7b4e0cd83cff92e0af0c` |
| result.json | `d98719f68f03567bfe30aa777d7acfe629da8dbb9e31cfe07a29633ab0b47b77` |

Hashes, sizes, modes, inodes and modification times remained identical after
inspection and replay. Originals were opened read-only. Local redacted structural
evidence and scripts are retained at
`/private/tmp/alphaforge-account-updates-failure-evidence/`; private raw evidence
is neither copied to this repository nor committed.

## Local process and connection snapshot

Read-only `ps -axo pid,ppid,lstart,stat,comm` and `lsof -nP -iTCP:7497` found TWS
PID 31646 listening on `*:7497`, no client connection to that port and no matching
collection Python process. Unrelated editor Python-environment helper and Java
processes were distinguished from a collection process. The snapshot record was
saved at 2026-11-23 04:15:37 UTC (2026-11-22 America/Los_Angeles). Sandboxed `ps`
was denied; the subsequent read-only elevated snapshot succeeded. No connection
was opened to test availability. No process termination or lease deletion is
indicated by this snapshot. Current absence does not prove run-end cleanup.

## Actual sequence and limits of causality

Actual first failure: **INDETERMINATE**. The deployed queue records only
`wire_queue_rejected`, losing its subtype, occupancy and failure timestamp. The
public problems array is sorted, not chronological. Neither exact queue occupancy
nor the ordering of a consumer/session failure versus queue rejection can be
recovered conclusively. Independent review reached the same evidence limit.

The following events are observed, in acquisition/callback time relative to
2026-11-23 04:08:45.013737 UTC:

| Event | Relative time / evidence |
| --- | --- |
| API hello complete | 52.338500 ms, wire record 2 |
| Server handshake received | 82.989125 ms, record 3; version 226 |
| startApi complete | 144.362291 ms, record 5 |
| Session and informational ingress | records 6-11 |
| Initial Account Updates subscribe complete | 209.763541 ms, record 13 |
| Account Updates ingress | records 14-49, 256.187791-267.533708 ms |
| Last retained AccountValue callback | application packet 38, 268.312625 ms |
| First physical close attempt / confirmed | 04:08:45.281994 / .282111 UTC |
| Native connectionClosed callback | 279.386750 ms |
| Second physical close attempt / confirmed | 04:08:45.293079 / .293089 UTC |
| Evidence capture completed | 04:08:45.301126 UTC |

There are 49 wire records, including 43 raw receives totaling **6,185 bytes**.
All reconstruct into **120 complete frames**, including one handshake and 119
application frames: one nextValidId, one managedAccounts, five error messages,
and **112 AccountValue** messages. There is no incomplete frame suffix in the
retained wire stream. This does not mean runtime queues/buffers were empty.

The retained callbacks cover **38 application frames** (7 session/information and
31 AccountValue), each with its native and classic callback: 76 callbacks plus
connectAck and connectionClosed, totaling 78. The fixed SDK reproduces this
38-frame prefix byte-for-byte. Full retained ingress has **81 complete application
frames without corresponding saved decoder callbacks**. Their split among the
queue, the rejected extracted packet, and the connection buffer was not recorded;
an exact distribution would be speculation. No accountDownloadEnd appears in the
retained stream. Anything not acquired from the socket remains unknown.

The entire acquired stream is far below 262,144 bytes, so the byte queue limit
was not reached. The single-reader framing path is compatible with valid packet
provenance, and deterministic synthetic bursts reproduce the 64-message fail-fast
defect. This confirms a design defect worth fixing, but is not a historical
measurement that the real queue reached 64 or that source validation failed.
An unexpected exception subtype cannot be reconstructed from the generic code.

Initial subscribe demonstrably completed. No unsubscribe write-begin or outbound
record exists. `cash_dispatch_failed` is consistent with the later unsubscribe
attempt being rejected by the already failed boundary, not an initial subscribe
failure. Reader termination, receive/capture failure, failed cancellation and
incomplete native evidence can follow queue rejection; their exact first-cause
ordering is not asserted from the sorted problem list.

## Independent cleanup dimensions

Physical socket closure has two successful lifecycle confirmations and no failed
close record. Native connectionClosed is retained. `wire_reader_stopped` shows
the owned Reader exited unexpectedly; there is no independent timestamped join
receipt, although `wire_reader_not_joined` is absent. Pending ingress is explicitly
reported. Unsubscribe write completion is false, and no acknowledgment is provided
by this protocol. Complete cleanup and the composite transport_fenced flag remain
false. A closed descriptor must not be confused with complete cleanup.

Existing offline analysis reproduces EVIDENCE_REJECTED/NATIVE_EVIDENCE_INVALID.
Record and complete-frame validation pass; whole-stream callback correspondence
fails with `callback_mismatch`. `missing_tags=[]` in that rejected report is not
proof that financial fields were present or adequate. No settlement date text is
converted to current cash, funding admission, or execution authorization.

## Verification and delivery

The original-byte inspection/replay ran with fixed SDK verification and a Python
socket audit denial; the final replay also ran under macOS `deny network*`, denial
of real BUY Slot reads and denial of writes to all AlphaForge private state.
The 38-frame prefix check is explicitly partial forensic evidence, never a
substitute accepted dataset or a rewritten historical result.

The confirmed synthetic defect is repaired with deadline-limited producer
backpressure. The queue retains the **64-message / 262,144-byte** limits. One
already extracted frame can wait outside the queue within the existing 65,536-byte
frame bound. Its source remains retained on failure. Capacity release wakes the
producer, which rechecks shutdown, session violation and deadline before enqueue.
There is no unbounded queue, eviction, retry, source-check bypass, or changed
request/permission scope. Existing total wire and callback evidence limits remain.

The existing queue exposes bounded high-water/wait/residual counts and a fixed
rejection code. Close now independently attempts SDK disconnect, physical
disconnect, Reader join and residual assessment; an earlier exception cannot skip
later stages, and exceptions still fail the run. Unexpected Reader exit fences
the descriptor. Raw/result/CLI separately expose `socket_fenced`, `reader_joined`,
`native_close_seen` and `residual_ingress`, alongside the existing cancellation and
conservative composite cleanup flags. Pending data is not cleared to claim success.

Frozen developer verification:

| Check | Actual result |
| --- | --- |
| Pre-fix deterministic burst reproduction | 17 passed, 1 failed, 2.72 s |
| Account Updates, cash/Summary, launcher and queue matrix | 187 passed, 18.27 s |
| Fixed-SDK bootstrap verifier | 20 passed, 1.532 s |
| Fixed-SDK generic wire verifier | 30 passed, 2.356 s |
| Ruff lint / format / diff whitespace | Passed; 349 Python files formatted |

All developer verifier runs used OS network denial, Python socket audit denial,
fixed SDK, FakeSocket and synthetic temporary evidence/leases. The developer's
initial claim that its OS profile denied the real macOS private-state directory
was incorrect and was withdrawn: that profile denied a different `.local/share`
path. It did not protect `Library/Application Support/AlphaForge`. The independent
review uses the correct real private-state denial; these are distinct executions.
The developer summary explicitly retains this correction.

The test matrix includes the retained **112-value / 119-application-frame** shape
with fictional data and no download end, plus a larger completed 140-additional-value burst,
fragmented/coalesced frames, controlled slow consumption, message/byte capacity,
source mismatch, callback/Reader failure, cancellation/close failure and residual
evidence. A no-end synthetic stream remains NOT_COMPLETED after successful
transport cleanup. Outbound assertions retain a single open and only hello,
startApi, one subscribe and at most one unsubscribe; no order or automatic retry.
The shared bootstrap verifier was updated to use the queue snapshot and verify
deadline/shutdown failure under backpressure instead of assuming fail-fast overflow.

New repair source digest:
`ae0b910d6e0074485b388b562653b68cb84485222fe9baf29b19281a88df1230`.
This is not an approved observation digest. Existing runtime Python 3.12.16 and
protobuf 7.36.2 were reused without installation; all 40 installed locked dependency
versions match `uv.lock` (the Windows-only colorama dependency is absent on macOS).
No lock, SDK or deployment was changed.

Independent Astra High frozen review passed with no unresolved finding: 202 tests
(187 affected, 3 I/O ordering, 12 independent adversarial) passed in 18.89 s, plus
20 bootstrap and 30 generic wire cases. See the unchanged
[review report](IBKR_ACCOUNT_UPDATES_RECEIVE_REVIEW.md) for scope, source fingerprints,
commands and actual network/private-state controls. PR/CI delivery is recorded
separately after submission. Real repaired behavior remains unverified;
no additional observation is authorized by this repair.
