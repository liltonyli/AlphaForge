# R1 reviewed read-only connection preparation

Status: R1-AUD-01 HIGH remediation, pending independent Astra High targeted re-audit.
The independent audit rejected `b2679a38ea1f621a0bf348bc20e4d0128c1dcd1c`:
Security Acceptance FAIL, PR DELIVERY NO-GO. This history is preserved; developer
remediation is not independent acceptance. Neither a
reviewed issuer nor an accepted deployment is installed. No real connection is
authorized by this patch. Funding Admission, Paper Execution and Live Trading
remain **NO-GO**. This is Phase 1, zero-spend offline development.

## Baseline and inspected contracts

Base: `0c92e3aea520b591f75f0758a39d4dfd800c760f`. Local main, origin/main and the
GitHub connector's current `main` commit matched. PR #67 is merged to this SHA.
The workflow-runs and combined-status connectors returned empty lists; this is
**not evidence of successful post-merge CI**. Public unauthenticated GitHub API
fallback returned 404. Post-merge CI is UNKNOWN and must be verified externally
before deployment acceptance. No credentials were retrieved for that fallback.

A clean independent worktree was created at
`/private/tmp/alphaforge-ibkr-reviewed-readonly-connection-gate-v1`, on branch
`fix/ibkr-reviewed-readonly-connection-gate-v1`. Main and prior history are
preserved. There is no push, PR or merge in this task.

Inspected H1 config evidence/readback/real-gate contracts; M1 admission, M2 Paper
readiness, M3 financial coverage, M4 supervised lifecycle, native persistence,
M5 reconciliation and M6 recovery contracts. Their diagnostic results cannot
supply authentication, funding, execution, SELL, inventory credit, reservation
release or recovery authority. Existing Socket, official SDK staging, bootstrap,
callback correspondence, lease and original evidence publication are reused.
The original R1 changed only the existing real gate, its direct tests and
documentation. R1-AUD-01 additionally requires the narrow shared transport
authorization context described below; no legacy authorization policy changes.

## Deployment acceptance boundary

The old `_ReviewedIssuer(review_sha256, evidence_root, policy)` alone is no longer
sufficient. `_reviewed` requires BOTH the exact installed issuer instance and an
installed `_AcceptedDeployment`. Both module globals remain `None` in this source.
There is no public installer, acceptance-file parser, environment override,
preflight field, command-line switch or TTY phrase that can populate them.

The separately accepted deployment record fixes:

- Independent reviewer identity and unique deployment identity.
- Exact issuer digest, thereby fixing review reference, policy and evidence root.
- Canonical source deployment root and artifact fingerprint.
- All original connection claims except their observation timestamp: exact
  account, host/port/profile, clientId, requestId, process/start/owner/executable,
  TWS instance/build, session/generation, settings attestations, SDK/server and
  timeout. The required `resubmission=OPERATOR_ATTESTED_OFF` claim is separate
  from automatic binding. Final approval may reaffirm these claims but may not change them.
- One fixed attempt UUID, purpose `config_readback_once`, explicit UTC acceptance
  and expiry with at most ten minutes of deployment validity, and revocation state.

The fingerprint hashes the sorted path-to-SHA256 map of every `.py` under `src`
and `tools`, plus `pyproject.toml` and `uv.lock`. Paths must be canonical and
non-symlinked; file count, individual bytes and total bytes are bounded. This
includes the gate, shared safety code and older launchers. SDK source/setup pins
remain separately enforced by the original SDK provisioner. The fingerprint is
recomputed at authorization checkpoints; an altered artifact or deployment root
fails. Its encoding is the existing function's sorted JSON mapping, hashed as
UTF-8, including the default JSON separator spaces.

**A hash is correspondence, not proof of review.** The trusted installation action
is external and must itself be independently accepted. Before the first real
attempt, the authorized deployment custodian must:

1. Obtain independent acceptance of this exact code artifact, the selected
   operator-attested policy and the single-attempt operational plan. Verify the
   current base CI and all remaining prerequisites. Retain the acceptance record
   and actual reviewer/custodian identities outside the repository.
2. Prepare a canonical private, immutable source deployment and verified pinned
   Python/dependencies/official SDK. Verify artifact contents BEFORE importing
   them in a fresh isolated process. Exclude stale bytecode, alternate import
   roots, unreviewed startup hooks and concurrently writable deployment code.
3. Have a separately reviewed, private bootstrap install the exact issuer and
   accepted deployment objects together in that process, then call this existing
   gate's `main`. The bootstrap must authenticate the acceptance through the
   organization's independently accepted review/deployment procedure; it may not
   construct approval from a caller-supplied digest. Its own immutable artifact,
   identity, revocation procedure and mapping to this deployment fingerprint must
   be included in that external acceptance. No such bootstrap or acceptance is
   supplied or installed by this task.
4. Pin the exact empty owned 0700 evidence root, attempt and connection tuple.
   Invoke only this gate in isolated Python with the existing `--preflight`,
   `--sdk-source` and `--evidence-dir` inputs, then obtain the separate real TTY
   approval described below. Those paths select inputs, not authority.

This is a narrow deployment handoff contract, not a credential service, digital
signature verifier or trading issuer. Trusted arbitrary Python can replace module
state; disk hashing does not attest already loaded bytecode. Immutable deployment
and verified pre-import bootstrap are required trust assumptions, not capabilities
proved by these tests. A copied or rolled-back trusted bootstrap together with
removed evidence cannot be excluded by a local Python gate. Such deployment
control is an external acceptance prerequisite; no global anti-rollback claim is
made.

Removing either installed binding, marking the accepted record revoked, changing
its contents or allowing it to expire rejects subsequent authorization checks.
Cooperating local installation/revocation must acquire the gate's existing
`_DEPLOYMENT_LOCK` and replace or clear the immutable binding while holding it.
The lock may protect only the short local state update: the revoker must not wait
for a socket, adapter, lease or callback while holding it. The R1 action guard
acquires it nonblocking and fails terminally on contention; it never waits,
retries or extends an acquisition deadline. See the ordering and limitations below.
Revocation must reach the current process; changing a separate document alone is
not a revocation signal. No public runtime revocation API is added. The custodian
must retain evidence and stop the process if live revocation cannot be delivered.
Already sent bytes cannot be recalled; no cleanup operation sends a cancellation.

Each deployment ID is consumed before review, including denial/timeout/failure.
The existing exclusive per-attempt directory persists across process restarts;
any prior/unknown root entry stops the run. No deletion, root rollover, retry or
new attempt is an authorized recovery action. A future attempt needs its own
independent decision and preserved history; this patch provides no waiver.

## Two-phase authorization and original evidence

1. **Operator review: strictly less than 120 seconds.** Initial claims must pass
   the original 30-second freshness rule. Initial local OS observations are
   validated and retained with the original claims, deployment/issuer records,
   SDK pins, exact directory, nonce and review dual-clock bounds in `intent.json`.
   No Adapter, Bridge or client lease exists in this phase. Both exact account
   confirmation and the full `REAFFIRM ALL CLAIMS AND APPROVE ONE REAL PAPER
   CONFIG READBACK <attempt> <intent-digest>` phrase share this deadline.
2. The phrase explicitly reattests every original claim at final approval time.
   The original timestamp is preserved in `intent.json`; the reaffirmed claims
   are separately timestamped and retained. Reattestation is class A, never an OS
   observation or authenticated Broker fact. Unknown/changed settings mean deny,
   not silently update the tuple. A fresh post-approval OS observation must match
   the initial process identity, be no older than two seconds and follow final
   approval. Deployment, evidence root, review persistence and dual clocks are
   rechecked. Failure consumes the attempt without creating an acquisition scope.
3. **Acquisition: at most ten seconds.** Only after those checks, issue the one
   acquisition interval and construct the existing Adapter/Bridge and lease.
   Their construction, request encoding, approval persistence and operation count
   against this interval. They are never reset. Real scope v2 binds the original
   review digest, deployment digest and existing ReadbackScope contents. The
   original offline ReadbackScope encoding is unchanged.
4. `approval.json` retains the final approval UTC/monotonic time, original review,
   reaffirmed claims digest, full acquisition intent/scope, fresh observation,
   lease epoch and adapter generation. Exact persisted `intent.json` and
   `approval.json` are checked before access. There is no second evidence store.
   Original raw/result persistence and failure quarantine remain unchanged.

Both phases use strict UTC and monotonic bounds and at most 250 ms elapsed-clock
agreement. This tolerance does not extend either deadline. A new scope cannot be
issued after review expiry, and approval cannot extend a consumed scope. H1-RG-01
retains its strictly valid monotonic relation sample and complete binding guard.
R1-AUD-01 adds a final no-filesystem deployment/acquisition check after that guard's
lease reads, then repeats the final decision under the deployment lock around
construction/connect/every send, including short-write continuation. Authorization
failure is terminal; clock recovery does not rearm it.

Connect remains at most two seconds, reader join at most 200 ms and physical
cleanup allowance 250 ms. Each local command remains bounded by one second and
its enclosing phase deadline. Filesystem/kernel calls are not hard real-time
operations; freshness/expiry is rechecked after work. Cleanup continues after
expiry without authorization to send. Unproven physical close, reader shutdown
or lease release retains the existing fence and prohibits another attempt.

## First-real-attempt preflight and minimal runbook

All real-environment rows below are currently **UNKNOWN/BLOCKED**. No actual TWS,
account, settings, credentials or private Broker evidence was accessed.

| Required external prerequisite | Evidence class and required decision |
| --- | --- |
| Current Paper login, exact account/session/generation and authorization | A: operator rechecks; authenticated account/session association would be D and is not established by this gate |
| Current TWS PID, uid, executable, startup and exact listener | B: macOS ps/lsof checkpoints; current host behavior must be verified externally |
| Actual TWS build, host 127.0.0.1, port 7497, nonzero reserved clientId | A build/client attestations plus B listener and C negotiated native checks; no endpoint or account switching |
| Read-Only API ON, automatic binding OFF | A exact-session UI/settings attestation; this configuration response does not independently prove Read-Only API ON |
| Maintain/resubmit orders on reconnect disabled | A pre-attempt policy verification; C matching response must explicitly report false; true is negative, missing/unsupported is UNKNOWN |
| Official SDK/TWS/server compatibility | Original 1052.1 source/setup hashes, Python 3.12.16, protobuf 7.36.2, exact server 219–226; native mismatch blocks; actual build compatibility remains unverified |
| Canonical private evidence root and no unresolved earlier attempt | B local directory/lease checks plus A historical attestation; no Broker-wide history completeness proof |
| Reviewer/custodian and current immutable deployment acceptance | Independent external acceptance/install procedure above; a hash or preflight JSON is insufficient |
| Explicit authorization for this one real read-only connection | Separate task authorization, followed by exact TTY approval; this development request grants neither |

Once independently accepted and separately authorized, the operator first verifies
all rows and the cleanup/stop plan, the custodian installs only the reviewed
single-attempt binding, and the operator reviews `intent.json` and rechecks all
claims before typing the exact account and phrase. The gate performs one bounded
connection/bootstrap/config query and closes it. Preserve all four original
private files and inspect physical close, native close, reader stop, lease release,
matching response and persistence before declaring operational evidence complete.
Any failure, uncertainty, changed prerequisite or unsupported response means STOP
and preserve evidence. Do not retry, switch endpoint/account, invoke the old
handshake launcher, delete an attempt or modify TWS settings as a workaround.

The only native operations remain API hello, startApi 271, one reqConfigProtoBuf
308 and matching response 310, plus local physical close. No orders, cancellations,
subscriptions, configuration writes, retry or reconnect are introduced. Real wire
provenance stays `REAL_WIRE_UNAUTHENTICATED`; successful readback does not establish
D, H1 admission or any financial/execution permission. All authority fields remain
false.

## Verification and audit handoff

See the R1 entry in `PROGRESS.md` for actual commands, counts, failures and final
results. Developer verification is not independent acceptance. External logs,
OS-denial profile, runner and manifest are retained in
`/private/tmp/alphaforge-r1-verification`. Synthetic identities and FakeSocket only.

Independent Astra High review should challenge deployment installation assumptions,
wrong/stale/revoked bindings, artifact/claim mismatch, review-to-acquisition races,
original/final evidence linkage, consumed IDs/receipts, strict expiry, old-launcher
separation, H1-RB-01 loss handling and H1-RG-01 final-sample protection. The artifact
is ready for review only after local verification; real activation remains blocked
by independent acceptance, post-merge CI evidence, private bootstrap acceptance,
current real prerequisites and separate authorization.


## R1-AUD-01 HIGH: final authorization after evidence and lease work

The rejected implementation validated deployment identity/revocation/expiry at
the beginning of `_check_authorization`, then read the evidence directory and
approval/intent files. Its final H1-RG-01 guard checked the acquisition lifetime,
not the independent deployment lifetime. An expired/revoked deployment could
therefore still construct, connect or send while the acquisition receipt remained
valid. Subsequent failure/cleanup did not recall that action.

The original independent scripts, report, logs and synthetic regular evidence
files are preserved byte-for-byte under
`/private/tmp/alphaforge-r1-aud01-remediation/original/`; original FIFO/symlink
metadata is recorded without reading FIFOs. Originals remain untouched in
`/private/tmp/alphaforge-r1-independent-audit`. On the rejected HEAD, all ten
original assertions failed: expiry and revocation at construction, connect, API
hello, startApi and config request. The unchanged assertions pass after the fix.
Final verification counts and failure history are recorded in PROGRESS.md.

The existing real activation now applies this ordering at every protected action:

1. Preserve initial issuer/artifact/scope, terminal-state and evidence-root checks.
   Revalidate original approval/intent bytes, scope digest, operator receipt,
   account/session/clientId/generation and claims. Construction retains the fresh
   local process probe and consumed one-construction marker.
2. Validate fresh claims and the lease/receipt, then re-run `_reviewed` AFTER
   evidence work to verify the accepted artifact and installed binding again.
3. Run the unchanged complete `_ConfigBoundary._check_binding`, including all
   lease filesystem checks and H1-RG-01's strict final relation sample.
4. Run `_final_authorization`: no filesystem, process probe or lease I/O. Require
   the original installed deployment object and issuer, unchanged scope-bound
   deployment/issuer digests and purpose, exact scope/approval/lease associations,
   consumed receipt, terminal-state guards and fresh strict deployment UTC plus
   acquisition UTC/monotonic intervals and <=250 ms clock agreement.
5. `authorized_io` acquires the existing deployment lock **nonblocking**, repeats
   step 4 with fresh samples, and holds the lock across exactly the constructor,
   connect or individual send call. Release in `finally`, even on a syscall error.
   The full evidence/artifact/lease I/O occurs outside this lock, so a cooperating
   revoker can establish revocation while those reads are in progress. Failure or
   contention latches authorization rejection, grants no retry and leaves normal
   physical cleanup and existing failure fencing in charge.

The minimal shared dependency is `wire_transport._Activation.authorized_io` and
the two connect/send call sites. Those sites own the actual syscalls and previously
separated the authorization return from the action without any revocation lock.
The base context calls the SAME original `check_authorization` hook once and adds
no legacy policy, permission or lock. Only the real R1 override holds the existing
R1 deployment lock. Socket implementation, SDK encoder/decoder, request allowlist,
write evidence/ordering, native callbacks and cleanup bounds are unchanged.

| Timing situation | Guarantee and limitation |
| --- | --- |
| A: installed invalidation/expiry is established during evidence/artifact/lease work, before the final action decision | Reject the next action; all ten original probes and final-binding probes cover this. Exact scope/receipt checks remain in force. |
| A: cooperating local revoker applies the change before the action obtains the deployment lock | The final locked check observes the changed/absent/revoked binding and rejects. If the revoker still holds the lock, fail closed without waiting. |
| B: action already holds the lock and enters the syscall while a cooperating revoker requests the lock | The current operation precedes establishment of that local revocation. The revoker applies it after release; later actions must fail. Request time is not falsely called applied-revocation time. |
| B: wall-clock expiry after the last sample, including the scheduling gap or during a blocking syscall | No future-clock/OS atomicity claim. Already-started work may finish or be uncertain; subsequent authorization must fail. Tests never infer no transmission from a later failure. |
| B: external authority changes without delivering it through the accepted local mechanism, or trusted Python ignores the lock | Not atomically enforced by this gate. No cross-process/distributed revocation guarantee; accepted bootstrap and delivery/stop procedure remain prerequisites. |
| C: a prefix was transmitted before invalidation | Preserve partial-write/unknown-remote-effect evidence; no next write, reconnect, renewed approval or retry. Failed physical/reader/lease cleanup retains the existing fence. |

Artifact hashing establishes source correspondence under the required immutable
pre-import deployment. It cannot atomically exclude a privileged external file
change or attest loaded code/dependency binaries. Local lock serialization does
not authenticate an external authority or create an account-wide Broker fence.

## R1-OPS-01 MEDIUM: legacy operational paths remain outside R1

This inherited finding remains **OPEN / external deployment blocker**. Disabling
R1 does not disable networking throughout this repository. The unchanged public
`tools/ibkr_handshake_once.py` -> `activation_gate.main` and
`tools/ibkr_scoped_once.py` -> `scoped_acquisition.main` have their own operational
operator gates. They can issue `_Activation(test_factory=None)` and construct a
real socket independently of both R1 globals after their own TTY/preflight/SDK
checks. They cannot consume R1 approval or issue the R1 config request.

Independent controls, rerun with only FakeSocket and OS network denial, retain:

- Handshake: 127.0.0.1:7497, API hello and Classic startApi 71; OBSERVED.
- Snapshot: the same endpoint, hello/71, account-summary 62, positions 61 and
  all-open-orders 16, with subscription cleanup 63/64; SCOPED_SNAPSHOT_COMPLETE.
  These are read-only queries/subscription cancellations, not cancelOrder.
- Both report execution_authorized=false with both R1 globals absent. This is
  real-capable code demonstrated through synthetic transport, not a TWS test.

A first-real-R1 deployment must technically restrict network-capable launch to
one independently accepted immutable bootstrap, deny old-launcher/fallback and
arbitrary-interpreter entry under that network permission, and separately govern
other processes/clients. Deleting launcher filenames or merely writing a runbook
is insufficient: their importable modules and a generic interpreter remain paths.
The accepted supervisor/OS process policy must make the allowed-entry-point and
network-permission association enforceable and independently test it. No such
supervisor policy is installed or certified by this patch.

If that external restriction cannot be established, a separate explicitly reviewed
legacy deactivation is necessary before real deployment. The smallest code option
is to reject production `_Activation.open_socket` with `_factory is None` for
legacy handshake/snapshot purposes; real R1 has its distinct override. Its review
must cover both legacy public launchers, their native SDK verifiers, wire/activation/
scoped/handshake/lease/cleanup regressions and controlled-factory isolation. That
would intentionally change legacy operational authorization, so it is identified
here rather than silently implemented in this HIGH repair. The narrow shared
context hook in this patch does not claim to close the MEDIUM.

Four trust layers remain separate: (1) software binding and race validation,
(2) authenticated independent deployment/bootstrap acceptance, (3) operator
permission for one actual TWS connection, and (4) independent Broker identity
facts. Synthetic tests establish only software behavior for layer 1. Reviewer
names, hashes, local records and the mutex establish none of layers 2–4. Both
real trust anchors remain None, no self-approval is installed, and all operational,
funding/execution/Live gates remain NO-GO pending their separate prerequisites.
