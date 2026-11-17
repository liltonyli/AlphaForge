# First real Paper TWS connection preparation — 2026-11-16 Pacific

## Follow-up: minimum blocker resolution, not a new software audit

This follow-up distinguishes present implementation requirements from necessary
safety properties. No production code or deployment authority was changed. The
historical preparation inventory below remains valid for its original bytes; any
accepted patch requires a new image/fingerprint and deployment review.

### Deployment work that does not require changing core modules

- The owner can be the installation custodian and operator; an independent
  reviewer accepts the exact private bootstrap, installation procedure, OS policy
  and narrow code changes. A separate company or authorization platform is not
  required. Owner self-review does not replace the independent decision.
- Inventory known API clients and their configured IDs for this TWS session;
  select one positive integer (101 is only a candidate, not reserved), exclude
  clientId 0 and any configured Master ID, and record a private reservation for
  this session/attempt. Other clients must not claim it during the attempt. Keep
  the existing lease acquisition inside the authorized gate; never delete a lock
  file to make an ID appear free. lsof lists TCP connections, not IBKR Client IDs.
  Local inventory plus lease proves only local cooperative exclusivity. Server
  acceptance is observed during the one approved attempt; error 326, timeout or
  ambiguous bootstrap consumes the attempt and stops, without trying another ID.
  See [IBKR error codes](https://www.interactivebrokers.com/docs/tws-api/doc/error/codes).
- Keep the pinned 1052.1 source/setup, Python 3.12.16 and protobuf 7.36.2. Before
  connection, verify those bytes and the TWS build/settings, the hello/decoder
  supported range, required request schemas and feature minimum. Installed SDK
  `MIN_SERVER_VER_CONFIG=219` and `MAX_CLIENT_VER=226` are directly inspectable
  offline. IBKR's [2026 release notes](https://www.ibkrguides.com/releasenotes/prod-2026.htm)
  list get-config support from 10.43 and protobuf Python 7.36.2 for 10.52. This
  supports feature-level preflight for 10.50.1h, not certification of an observed
  native version or successful readback. A differing SDK/TWS release label alone
  is not proof of incompatibility; no upgrade or downgrade is justified here.
- Install only a fixed, admin-controlled bootstrap/supervisor and read-only image,
  with fixed executable/argv/imports, scrubbed environment, no startup hooks or
  arbitrary-script/module mode, the existing TTY, bounded ps/lsof access and exact
  private write locations. The existing offline profile is not a production
  candidate until its ps failure is resolved. The real endpoint exception must
  belong only to the accepted entrypoint; test alternate scripts, imports and
  interpreter launches with synthetic endpoints under independent review.
  A root-owned launcher alone does not constrain other local processes. The
  reviewer must also accept and verify actual control of other clients. If this
  host cannot enforce the association, deployment remains blocked: use a small
  accepted controlled execution environment or separately review a contract
  change. Do not claim that chmod, PF port rules alone, or Seatbelt around generic
  Python meets process-specific enforcement. Runner UID must still match TWS UID.
- Authenticate the independent decision through the accepted private custody
  procedure; install the two existing R1 bindings together under their lock just
  in time, with one attempt, fixed claims/evidence root, expiry and STOP handling.
  No public approval-file loader or new credential/signature service is needed.

### Two narrow code/contract corrections for the present first-attempt workflow

1. **Listener identity is not remote-access policy.** `*:7497` identifies a
   wildcard bind, not whether a remote client can establish an accepted API
   session. IBKR describes
   [localhost-only](https://www.interactivebrokers.com/campus/?p=203269) as a
   restriction to applications on the same machine; it does not promise a literal
   loopback bind. Current `_observe_local` conflates those properties. With this
   unchanged TWS configuration, a deployment-only operation cannot make its exact
   string comparison pass. Propose a narrowly reviewed R1 observation change:
   retain PID/UID/start/executable/unique-listener ownership, preserve the actual
   bind address and family in evidence, and separately fix the client destination
   to 127.0.0.1:7497. A wildcard listener is acceptable only under a separately
   accepted localhost-only policy and enforceable nonlocal ingress restriction
   covering IPv4/IPv6 and relevant interfaces. Do not merely add `*` to an allowlist
   or relabel it loopback. Ambiguous ownership/family/listeners still fail. No real
   remote-reachability probe is needed or authorized in this preparation task;
   validate the policy with synthetic services and configuration evidence.
2. **Authorize a version policy before connect; observe the exact version during
   that same attempt.** Current `_Claims`, real scope and config boundary require
   an exact number before the handshake, although the transport already obtains
   `negotiated_version` from the server hello. Without trusted prior exact-version
   evidence this creates an unnecessary first-attempt dependency. Propose a narrow
   real-gate scope/evidence change: preapprove the existing supported interval
   219–226 and required config-readback feature; bind the actual negotiated integer
   once to the same attempt/lease/generation before startApi/config dispatch.
   Preserve the original approved scope/digest and deadline; record the observed
   binding separately rather than mutating approval or renewing acquisition.
   Unsupported/missing/malformed version stops before further API sends. Existing
   bootstrap/account correspondence must still complete before reqConfigProtoBuf.
   No new handshake, preliminary connection, fallback launcher or retry is needed.
   This follows IBKR's documented
   [handshake negotiation](https://www.interactivebrokers.com/docs/tws-api/doc/connectivity/establishing-an-api-connection).
   The exact number is protocol evidence, not authenticated Paper identity.

These changes affect R1 observation and approval/evidence semantics, so they need
targeted independent acceptance. Keep SDK, Socket, Handshake, Lease, message
allowlists, time bounds and trading modules intact; use existing observation and
negotiation hooks. Limit tests to the changed decisions and their original safety
bindings, including negative cases; do not reopen unaffected M1–M6/R1 audits.

### Automatic binding and final prerequisites

Do not change the negative-ID checkbox. IBKR documents that it controls numbering
for bound orders; reqAutoOpenOrders is restricted to clientId 0. The positive-ID
R1 path has no reqAutoOpenOrders or reqOpenOrders permission. This proves a local
call restriction, not global absence of binding by other clients. See
[IBKR API settings schema](https://www.interactivebrokers.com/docs/tws-api/protobuf/api-settings-config)
and [order binding](https://interactivebrokers.github.io/tws-api/open_orders).
The reviewer must clarify the existing `automatic_binding=OPERATOR_ATTESTED_OFF`
claim's scope. If it means this attempt never requests binding, accept evidence
from the fixed positive-ID/allowlist/other-client plan without inventing a UI
toggle. If it demands global account/session state, it remains UNKNOWN: any
replacement with an attempt-scoped claim is an explicit additional narrow
contract/schema amendment, never a silent attestation change.

Before the first real connection: complete the two accepted corrections and their
focused checks; install the independently accepted fixed bootstrap and enforceable
OS policy; regenerate and verify the immutable artifact; retain durable private
evidence and history; reserve the client ID; refresh the owner's Paper/settings
claims and OS process identity; resolve automatic-binding claim semantics; issue
the single short-lived deployment binding; record the literal one-shot command
and cleanup plan; then obtain separate explicit operator authorization and the
existing TTY confirmation. Actual server version and final server-side Client ID
acceptance belong to this single bounded attempt, not a prior discovery connection.
All connection/execution gates remain NO-GO until these prerequisites are met.

## Original preparation record

**FIRST REAL READ-ONLY CONNECT: NO-GO.** This is an operational preparation
record, not deployment acceptance or a connection permit. Funding Admission,
Paper Execution and Live Trading remain **NO-GO**. No Broker connection, settings
write, order, cancellation, reconnect or retry occurred. No spending, commit,
push, PR or merge occurred. Production source and `uv.lock` are unchanged.

## Verified baseline and inherited acceptance

Local HEAD and GitHub `main` both equal
`c6f2d987cf2bc74835b5da6e5cceb814f44e7ac1`.
[PR #69](https://github.com/liltonyli/AlphaForge/pull/69) is merged; its independent
R1-OPS-01 acceptance is inherited, not reopened or reproduced here.
[Post-merge CI #127](https://github.com/liltonyli/AlphaForge/actions/runs/44030295027)
is a **push/main** run for that exact SHA, completed **success** at
2026-11-17T06:26:24Z (2026-11-16 22:26:24 Pacific). Frontend verification completed
success at 06:19:18Z; Tests and Ruff completed success at 06:26:23Z. This is the
main run, not PR run #126 or earlier base CI.

The specialized workflow/status connectors returned empty lists. Authenticated
GitHub REST reads through the existing GitHub connector supplied the actual run
and job results. Browser access was unavailable. Evidence is retained privately
in `github-ci.json`; no credentials were retrieved.

The existing [R1 runbook](IBKR_R1_REVIEWED_READONLY_CONNECTION_V1.md), deployment
contract, `_Claims`, `_observe_local`, SDK provisioner, evidence writer and lease
requirements were reviewed for installation inputs. No M1–M6/R1 audit was rerun.
Earlier runbook status paragraphs are historical; this dated report records the
current preparation state without rewriting those audit records.

## What exists, and what is accepted

Private preparation root:
`/private/tmp/alphaforge-r1-first-connect-prep-20261116` (owned, mode 0700).

| Item | Actual status |
| --- | --- |
| Merged R1 and R1-OPS-01 software | Present at the verified base; prior software acceptance inherited |
| Source snapshot | 136 exact committed files: every `src/**/*.py`, `tools/**/*.py`, `pyproject.toml`, `uv.lock`; no source edits |
| Official SDK source | Existing local 1052.1 source copied; 235 Python files and setup pin verified by the existing provisioner |
| Runtime/dependencies | Copied Python 3.12.16, protobuf 7.36.2, and the existing lock-matching import dependency closure; no download or installation into the project |
| Read-only candidate image | `AlphaForge-R1-c6f2d987.dmg`, UDRO, 143439397 bytes; checksum valid; 5501 entries match the private manifest, with no extra/missing entries |
| Image filesystem protection | Read-only mount verified; write-open rejected with EROFS; image subsequently detached |
| Offline OS profile | `verification/offline.sb` applied during checks; denies all networking, shell exec and artifact/runtime writes |
| Private reserved input/evidence directories | `preflight-reserved/` and `evidence-reserved/`, canonical, owned, 0700, empty; no real attempt allocated |
| Production Bootstrap / Issuer | **NOT INSTALLED**; `_APPROVED_ISSUER` and `_ACCEPTED_DEPLOYMENT` remain None |
| Production OS entrypoint/network association | **NOT INSTALLED / NOT ACCEPTED** |
| Independent deployment acceptance | **ABSENT**, explicitly confirmed by the owner |

Source fingerprint (existing R1 algorithm):
`d8494006338acb8f69113a9df2250e4bf9496ec5a917f15436dfbcf068800bc8`.

Final image SHA-256:
`157e58f60788f08b3156a549e05ddf2c3e13478dc9991885fc2f39839294a11e`.

SDK source/setup SHA-256 respectively:
`247f7add3b71f03bdc740a5b301f16e0a0879f698185f657edabc595f5f88fee` /
`ef55192032fa02225870cbc335cb91c10cf7ed037537d976a9a1164e69a267a4`.

The working venv has editable `.pth` paths and is unsuitable as the production
import root. The candidate excludes `.pth`, stale bytecode and editable imports;
verification used isolated `-I -S -B` Python with explicit candidate source and
dependency paths. Existing imports require pandas/exchange_calendars via package
initializers; these were retained rather than changing accepted code. Versions
and complete file hashes are in `preparation.json` and `bundle-manifest.json`.

Read-only media protects mounted bytes, not selection of a trusted image. The
owner can replace the image or chmod staging outside the sandbox. No authenticated
custody, immutable production mount selection, supervisor or anti-rollback
acceptance is implied. The temporary directory is not durable retention.

## Current TWS facts and unresolved requirements

Class A means operator observation/attestation; B means local OS observation;
C means native protocol checks, unavailable without a future authorized attempt;
D means independently authenticated Broker identity, not established by R1.
The final B snapshot was acquired at 2026-11-17T06:38:00Z. The owner did not
supply an exact UTC observation timestamp for the A statements; they must be
refreshed for the gate's 30-second preflight window, not backdated into claims.

| Requirement | Current evidence / disposition |
| --- | --- |
| TWS process | B: PID 96404, UID 501, started 2026-11-17T06:22:03Z; executable is the local Trader Workstation app's JavaApplicationStub. Snapshot only; refresh before acceptance and after TTY approval. |
| Listener | B: `lsof -nP -a -p 96404 -iTCP:7497 -sTCP:LISTEN -FpnTf` reports one `n*:7497`, LISTEN. **BLOCKED**: unchanged R1 requires exactly `n127.0.0.1:7497`. No TCP probe was made. |
| Paper login / identity | A: owner confirms current Paper Session / Account identity. Exact account/session/generation remain private and have not been supplied to or verified by the gate. D remains UNKNOWN. |
| TWS build | A: owner reports Build 10.50.1h, Nov 16, 2026 4:02:08 PM. App bundle metadata is not treated as native server version. |
| Socket clients / Read-Only API | A: ON / ON in current UI; not independently proven by API or OS metadata. |
| Port / localhost-only | A: 7497 / ON. This does not override the B wildcard-listener mismatch or prove reachability restrictions. |
| Download open orders on connection | A: OFF. |
| Maintain and resubmit on restored connection | A: OFF. Future matching response must explicitly report false; missing/unsupported stays UNKNOWN. |
| Negative-number order IDs | A: ON. This is not proof that automatic binding is enabled or disabled. |
| Automatic binding | **UNKNOWN** as confirmed by owner. R1 still requires `OPERATOR_ATTESTED_OFF`; do not manufacture that claim. |
| Master API Client ID | A: blank. |
| Nonzero reserved clientId | **NOT RESERVED / NOT VERIFIED**; owner must inventory other clients and choose one unused nonzero ID, separately from requestId. |
| SDK | B/local integrity: fixed 1052.1 source/setup and Python/protobuf pins pass existing staging. No native compatibility claim. |
| Exact server version | **UNKNOWN**. R1 requires an exact declared integer 219–226 and rejects negotiated mismatch. Do not infer it from 10.50.1h or probe it in this task. |
| Prior attempts / other clients | **UNKNOWN**. Existing local lease directory was observed but no lease was acquired, cleared or deleted. Directory existence or an empty new evidence root proves no global history. |

The supported R1 path permits API hello, protobuf startApi 271, one
reqConfigProtoBuf 308, matching response 310, and local close. It does not permit
reqAutoOpenOrders, reqOpenOrders, orders or configuration updates, and it requires
a positive clientId. That limits this attempt's calls; it does not establish all
other clients' behavior or replace the existing automatic-binding attestation.
The independent deployment reviewer must resolve the attestation's evidence for
this session; changing its semantics requires a separate, narrow review.

IBKR's [clientId documentation](https://www.interactivebrokers.com/docs/tws-api/doc/order-management/master-client-id)
distinguishes clientId 0 and Master Client ID. Its
[setting-management documentation](https://www.interactivebrokers.com/docs/tws-api/doc/setting-management)
distinguishes configuration readback from updates; this task authorizes no updates.
The generic [API setup page](https://www.interactivebrokers.com/docs/tws-api/doc/api-settings)
includes disabling Read-Only for broader API use; **do not apply that instruction**
to this task. Read-Only stays ON. IBKR recommends matched TWS/API versions in its
[download guidance](https://www.interactivebrokers.com/docs/tws-api/doc/download-the-tws-api);
that guidance does not certify this 10.50.1h/1052.1 pair. No SDK or TWS upgrade is
performed or authorized by this report.

## Minimum viable trusted installation for a personal project

The owner states that no accepted deployment custodian, Bootstrap/OS procedure or
deployment acceptance record exists. Prior independent Astra software review is
not that acceptance. No reviewer identity or permit has been invented.

**The existing contract does not require a separate custodian person.** The owner
can act as installation custodian and final operator once an independent reviewer
accepts that procedure. It does require independent acceptance; one person acting
as developer, installer and self-reviewer cannot satisfy that requirement alone.
No enterprise authorization service, new issuer framework or trading engine is
needed. The smallest additional delivery is one private, reviewed installation
procedure, one fixed bootstrap and one enforceable host/supervisor policy.

| Owner may execute | Independent reviewer must accept |
| --- | --- |
| Nominate themselves as custodian and retain the actual review record privately | Custodian identity/procedure, independent review provenance and precise scope |
| Install the accepted read-only image/runtime/SDK and verify hashes before import | Exact image/dependency/bootstrap bytes, canonical production root, import isolation and replacement protection |
| Reserve one nonzero clientId; collect fresh private claims and UI observations | One attempt plan, policy, claims identity, evidence root, consumption/history and STOP handling |
| Apply the reviewed local OS/supervisor configuration | Actual enforcement associating network authority only with the immutable bootstrap and governing other clients |
| Install a just-in-time binding following the accepted procedure | How acceptance is authenticated before installation, expiry/revocation and replay prevention assumptions |
| Give separate connection authorization and enter the existing account/TTY phrase | This does not replace independent deployment acceptance or authenticate Broker identity |

Minimum Bootstrap behavior, using only the existing R1 objects:

1. Before application import, authenticate the independent decision through the
   accepted local review/custody procedure and verify exact image, bootstrap,
   Python/dependency/SDK bytes and canonical mount. A digest provided by the
   caller is not approval. The present report is not that procedure's acceptance.
2. Use fixed isolated imports and fixed arguments. Install the exact
   `_ReviewedIssuer` and `_AcceptedDeployment` together under `_DEPLOYMENT_LOCK`,
   then call the existing `config_readback_gate.main`. No general command runner,
   shell, arbitrary module, environment enable flag or alternate entrypoint.
3. Bind the accepted reviewer/reference, source root/fingerprint, issuer/evidence
   root, complete claims identity, one attempt/deployment ID, purpose
   `config_readback_once`, UTC acceptance/expiry of at most ten minutes and
   revocation state. No real record is constructed now: current claims are
   incomplete and any present ten-minute grant would expire before readiness.
4. Preserve consumption across denial/failure/restart and deliver local revocation
   under the existing lock without waiting on transport while holding it. If
   revocation cannot reach the process, use the accepted STOP procedure; a changed
   document alone is not a signal. No restart policy, retry or fallback.

The prepared `offline.sb` deliberately grants **zero** network authority. Simply
adding a 127.0.0.1:7497 allow rule to a generic Python sandbox would let arbitrary
Python launched with that policy inherit the same permission; it is not the
accepted entrypoint association. Nor do read-only media, `-I`, chmod, shell aliases,
port defaults or a promise not to launch other clients supply that association.

The production supervisor must fix executable, argv, environment, image and
import roots; deny alternate scripts/modules/interpreters and unauthorized child
execution under that network permission; protect policy and mount replacement;
restrict the one endpoint; and establish the agreed control of other clients.
R1 also requires TWS UID == runner UID: moving only the runner to another user is
not a compatible shortcut. The ps/lsof probes, controlling TTY, SDK temporary
staging, evidence writes and existing lease root must remain usable.

**Host enforcement is currently BLOCKED**, not solved by this offline profile.
The minimum next review must determine whether a small existing macOS supervisor
and OS policy can enforce those conditions on this host. The owner can install it
after that acceptance. If it cannot prevent alternate interpreter entry with the
same permission, stop: use an independently accepted isolated local execution
environment or seek a separately reviewed, narrowly scoped deployment-contract
revision. Do not silently weaken R1 or build a large authorization platform.

## Focused verification and independent handoff

`verification/result.json`: **11 developer checks passed** under effective macOS
network denial and scrubbed environment, using the copied Python with `-I -S -B`.
Checks cover synthetic IPv4/IPv6 bind denial, forbidden shell execution, synthetic
credential read denial, source write/chmod and runtime-write denial, pre-import
hash inventory, unchanged R1 fingerprint/absent anchors, existing SDK staging,
and private empty directory modes. Python socket/DNS audit denial was installed
before application/SDK imports. No connect/send was used even as a canary.

`verification/image-result.json`: image checksum and all 5501 paths verified;
read-only mount and EROFS write denial observed. The mount was detached afterward.
These checks do not test a production allow rule, other-process exclusion, actual
TWS handshake or Broker identity. No full regression suite or new acceptance is
claimed. No affected software boundary was edited.

Failures are retained in `verification/history.txt`: default sandbox denied ps,
nested Seatbelt installation and image creation; separately approved read-only /
deny-network operations succeeded. The first dependency-minimal image failed on
missing pandas and remains `incomplete-v1.dmg`, explicitly not deployable. The
lock-matching closure fixed the candidate and the complete verification passed.
No automatic approval review rejection occurred.

A later OS-probe compatibility check under `offline.sb` rejected `/bin/ps` with
EPERM despite the intended executable exception. This additional failure is
retained; the offline policy is **not production-compatible or accepted**. The
final ps/lsof snapshot was obtained in a separately approved read-only invocation
with Python socket audit denial, not claimed as a pass under that policy. This
does not change the 11 earlier checks' narrow results. Final repository Ruff lint,
Ruff format (282 Python files) and Git diff whitespace checks passed. Product
source/tools/tests/lock diffs are empty; no unaffected pytest suite was rerun.

Independent acceptance has **not been obtained**. The owner has confirmed the
missing external process; a developer cannot create its own independent decision.
The handoff scope is only the new private Bootstrap/installation/OS policy,
dependency image, actual host denial evidence and one-shot plan. Inherit prior
M1–M6/R1/R1-OPS-01 decisions; do not commission another broad software audit.

## Retention, cleanup, command and next actions

Keep preparation manifests, CI evidence, verification results and incomplete
candidate history. The owner must choose durable private local custody outside
Git/cloud sync before production; `/private/tmp` may be purged. Use owner-only
0700 directories and 0600 evidence/acceptance files, verify storage encryption and
backup access, and record who may read them. No raw account/settings evidence
belongs in chat, GitHub or repository documentation. No automatic retention
deletion is scheduled. Empty reserved directories are preparation only, not an
accepted evidence root or proof of no unresolved attempt.

For the future accepted attempt, preserve original `intent.json`, `approval.json`,
`raw.json`, `result.json`, or whatever subset exists on failure, plus file hashes,
acceptance/claims/OS snapshots and STOP outcome privately. Missing files remain
missing; never manufacture success evidence. No attempt directory/root rollover,
lease unlink, evidence deletion or retry is a cleanup action.

Normal cleanup is the existing physical transport close, native close/reader stop
and lease release, with evidence persisted. Check each separately; an exit code
alone is not proof. Connect timeout remains at most two seconds, acquisition at
most ten seconds, reader join 200 ms, cleanup allowance 250 ms. Failed/uncertain
cleanup retains the existing fence. Stop on changed claims, wildcard listener,
unknown binding/server, expired/revoked authority, missing response or persistence
failure. Preserve partial-wire/unknown-remote-effect evidence; send no cancellation.
Do not stop TWS or modify its settings as an automatic recovery step. If emergency
termination is needed, the owner/custodian uses the independently accepted local
process-stop procedure and records that cleanup was not proven; no restart follows.

**Exact approved real connection command: UNAVAILABLE.** There is no installed
accepted bootstrap, canonical production mount, complete claims or production
network policy. Direct `tools/ibkr_config_once.py` is default-disabled, and legacy
launchers are not substitutes. A runnable command is intentionally not fabricated.
Once accepted, record the literal supervisor/Bootstrap invocation, fixed paths,
image/policy hashes, clientId/requestId and attempt ID privately; it must dispatch
only the existing gate with its fixed `--preflight`, `--sdk-source` and
`--evidence-dir`. It must then require the existing separate TTY confirmation.

Next actions, in dependency order:

1. Owner obtains a targeted independent deployment reviewer and nominates the
   owner-custodian procedure. Review this concrete candidate and the missing
   fixed-bootstrap/OS enforcement design; no network permission before acceptance.
2. Resolve the wildcard-listener conflict without a connection or silent gate
   change. Localhost-only UI filtering and literal loopback binding are different
   facts. Any necessary TWS setting change or R1 contract amendment is a separate
   authorized task, with targeted acceptance if a security boundary changes.
3. Owner reserves/verifies a nonzero clientId and privately supplies current
   session/generation, unresolved-attempt history and acceptable evidence for
   automatic binding and exact server/build compatibility. Refresh process facts;
   never invent a server number or use a preliminary connection to discover it.
4. Independently accept and install only the narrow production procedure/policy;
   verify its negative entrypoint/permission cases offline with synthetic fixtures.
   Complete durable evidence custody and the concrete cleanup/STOP plan.
5. Only when all prerequisites are resolved, produce the exact command and request
   **separate explicit operator approval for one real read-only connection**.
   This task and the owner's UI observations grant no such approval. STOP here.
