# First Paper read-only connection: local unblock delivery

Historical privileged-deployment candidate. The owner has since authorized the
[single-user V1 replacement](IBKR_SINGLE_USER_READONLY_V1.md) for targeted review.
Keep this report as historical evidence; its privileged installation commands
are not the current proposed deployment. No replacement acceptance is implied.

Date: 2026-11-16 Pacific. **FIRST REAL READ-ONLY CONNECT: NO-GO.**
Funding Admission, Paper Execution and Live Trading remain **NO-GO**.

This is one local implementation/acceptance package on
`fix/ibkr-first-readonly-unblock`, worktree
`/private/tmp/alphaforge-ibkr-first-readonly-unblock`, based on
`c6f2d987cf2bc74835b5da6e5cceb814f44e7ac1`. GitHub main was rechecked and matched.
The exact final local HEAD and file hashes are in the external handoff manifest
and delivery response. No push, PR or merge. The prior readiness report and all
earlier evidence are preserved; the old image is not the deployment of this patch.

## Actual implementation

| File | Change |
| --- | --- |
| `src/alphaforge/ibkr/config_readback_gate.py` | Preserve actual listener address/family and process identity; require independently accepted restriction evidence and live PF checks for wildcard; allow unknown pre-handshake server number under a fixed policy; bind native version once to scope/lease/generation |
| `src/alphaforge/ibkr/config_readback.py` | Narrow version-validation hook; offline scopes still require an exact version; use validated actual version in configuration evidence; add version observation to original raw publication |
| `src/alphaforge/ibkr/deployment.py` | Bounded read-only live PF verifier; no firewall installation or mutation |
| `tools/ibkr_bootstrap_once.py` | Fixed-location, no-argument bootstrap; root-controlled acceptance/image verification, process confinement, host-probe checks before installing existing R1 objects, SIGTERM revocation/cleanup |
| `tests/test_ibkr_first_connect_unblock.py` | Synthetic listener/PF/version/handshake/bootstrap/cleanup tests |
| `tests/test_ibkr_config_real_gate.py` | Add lsof family to synthetic observation and an explicit FakeSocket-only peer fixture hook |
| `tools/verify_ibkr_config_real_gate.py` | Include the new cases in the existing opt-in verifier |

Socket, SDK provisioner, native Handshake, Lease, M1–M6, order/execution modules
and `uv.lock` are unchanged. No new message is allowed: hello, startApi 271,
one reqConfigProtoBuf 308, matching response 310 and local close only.

### Listener and effective ingress

The destination remains AF_INET / `127.0.0.1:7497`. The observation retains exact
PID, UID, start time, executable, one owning listener descriptor, state, family
and actual bind address. `*:7497` is neither remote-access evidence nor proof of
loopback isolation. It is accepted only if all of these hold:

1. The installed accepted deployment binds both the exact effective PF rule hash
   and independently reviewed localhost-only evidence hash. The current claim
   also attests localhost-only ON. A UI checkbox or arbitrary hash alone cannot
   install these trust anchors.
2. Live kernel PF status is Enabled. The effective main rules begin with these
   normalized quick rules, and the entire rule listing matches the accepted hash:

   ```text
   block drop in quick on ! lo0 inet proto tcp from any to any port = 7497
   block drop in quick on ! lo0 inet6 proto tcp from any to any port = 7497
   ```

3. The interface listing has no non-loopback skip flag or unknown annotation;
   `lo0 (skip)` is allowed. Existing nonlocal TCP 7497 states reject because state
   matching can precede a new block rule. Canonical unrelated TCP states and
   loopback states are allowed; unknown TCP/NAT formats fail closed. No state is
   flushed. IPv4 and IPv6 are covered, not just an observed physical interface.
4. Rules and enabled status are rechecked after the state/interface reads.
   Observation identity includes the policy hash and interfaces; changes between
   the existing checkpoints stop the attempt.

The verifier uses only these fixed read-only operations via `sudo -n`:
`/sbin/pfctl -s info`, `-s rules`, `-v -s Interfaces`, `-s states`.
Each command is bounded by one second and the enclosing deadline. There is no
`pfctl -f/-F/-e/-d/-k`, password prompt, dynamic command or policy repair. A narrow
accepted privileged observation mechanism is required; no sudoers entry was
installed. Concurrent administrative PF mutation must be excluded by the accepted
custody procedure. This is not an atomic kernel-policy lease and cannot recall
bytes already sent.

**Actual host results:** `/sbin/pfctl -s info` could not read `/dev/pf` (permission
denied). `sudo -n /sbin/pfctl -s info` required a password. Candidate rule syntax
passed `pfctl -nf`; `pfctl -nvf` emitted exactly the two expected normalized rules.
Both were dry runs, with no rule load. Effective host ingress is **NOT VERIFIED**;
no firewall policy or new network authority was installed. Do not replace the
host's existing ruleset with the two-line sample or flush states as a shortcut.

### Actual server version within the one approved attempt

Real preflight now accepts `server_version: null`. This means unknown, not zero
or an invented observation. The real scope v3 explicitly fixes accepted versions
to 219–226; SDK 1052.1/source/setup pins remain mandatory. Existing exact-version
claims continue to work and mismatches still reject. Offline scope encoding and
exact-version behavior remain unchanged.

The existing transport parses the native hello. Before the startApi frame can be
sent, the real boundary validates the integer against the policy and binds
`(original scope digest, lease epoch, generation, actual version)` once. Subsequent
protected actions reject a changed native version or binding. The approved scope,
approval bytes and acquisition deadline are never rewritten or extended. Account
and original bootstrap checks still precede the single config request. Unsupported
versions, malformed/incomplete bootstrap, timeout or collision terminate this
attempt without a config request, reconnect or alternative client ID.

The original `raw.json` now also carries `version_observation`, including the
actual integer and real binding. Configuration claim/response validation uses
that actual version. No second evidence store is introduced; failed publication
still invokes the original H1-RB-01 quarantine behavior. Version evidence remains
`REAL_WIRE_UNAUTHENTICATED`, not independently authenticated Paper identity.

## Bootstrap installation and independent acceptance contract

**Nothing is installed at `/Library/AlphaForge/R1`.** The source is a candidate,
not an issuer. Running it from the worktree, passing arguments or setting an
environment variable cannot activate it. No real acceptance record is generated.

The owner may be both custodian and operator. Independent acceptance must cover
the exact code/image and the installation/OS procedure. The fixed root-owned,
non-writable installation is the external trust anchor: its contents must be
installed only after the custodian authenticates that independent decision. A
reviewer name, a digest, or a root-created document is not itself independent
review. A dishonest/compromised privileged custodian remains outside this local
Python trust boundary. There is no cryptographic review service or claim that
arbitrary trusted Python is sandboxed by module globals.

Fixed layout (canonical, non-symlinked replacement-controlling parents):

```text
/Library/AlphaForge/R1/
  bootstrap.py                  # exact tools/ibkr_bootstrap_once.py bytes
  installation.json             # one independently accepted installation record
  review.txt                    # retained actual independent decision
  entrypoint-acceptance.txt      # actual host entrypoint/other-client acceptance
  localhost-evidence.bin        # independently reviewed current local-only evidence
  image-manifest.json           # exact image file/symlink inventory
  image/                       # protected read-only mount
    artifact/{src,tools,pyproject.toml,uv.lock}
    python/                    # pinned complete Python 3.12.16
    dependencies/              # pinned dependencies; no pth/pyc/editable imports
    sdk/                       # exact SDK source/setup pins
```

The trusted installation files are root-owned, regular single-link files with
write bits removed. Directory replacement is root-controlled; the image root is
root-owned and mounted read-only. The interpreter and bootstrap must themselves
be verified by the custodian before launch: a running interpreter cannot attest
its own earlier startup. `-I -S -B` suppresses environment/user/site/startup hooks.
The bootstrap verifies the complete manifest before importing application/SDK
code, its own correspondence with the image copy, independent-record hashes,
UID, claims, validity and artifact. It then installs the existing issuer and
accepted deployment together under `_DEPLOYMENT_LOCK`, only after host probes
work. Runtime SDK staging and the existing R1 checks remain in charge thereafter.

`installation.json` has exactly `RECORD_FIELDS` from the bootstrap: schema version,
runner UID, actual reviewer/deployment IDs, one attempt, acceptance/expiry, review,
image-manifest, artifact, claims, effective-ingress, localhost-evidence and
entrypoint-acceptance hashes, private preflight/evidence paths and revocation state.
No caller-supplied path selects this record. The validity interval remains at most
ten minutes. The gate rechecks claims at the 30-second preflight window and
requires the separate original TTY approval. Immutable custody must prevent
rollback/root rollover and concurrent code/policy replacement. No generic runtime
installer or automatic acceptance writer is provided.

### Enforced confinement versus unresolved host deployment

The bootstrap applies a fixed Seatbelt profile before application import. This
Mac accepts `localhost:7497` in the OS network matcher, not literal
`127.0.0.1:7497`; the gate still uses only AF_INET 127.0.0.1. The OS exception is
local TCP 7497, potentially both address families. Inbound/bind and other outbound
destinations are denied; shell/Python re-exec is denied, with only fixed OS probes
listed. Writes are limited to accepted private evidence, original lease storage,
SDK staging and terminal/null devices. Private inputs are canonical/owned with
0700 directories and a separate 0600 preflight file. The native sandbox API is
deprecated/platform-specific; initialization failure blocks rather than falling
back to an unconfined run.

**Actual host canaries:** custom confinement initialized; IPv4 and IPv6 ephemeral
binds, synthetic file write/chmod, shell exec and Python exec were all denied.
`lsof` on the canary process worked. `ps` exec failed with EPERM. This Mac's
`/bin/ps` and `/usr/bin/sudo` are setuid; the sandboxed probe path is therefore
not usable as prepared. The bootstrap explicitly checks this before installing
either trust anchor. No unrestricted child, broader exec allowlist, removed
sandbox or password prompt was used to evade it.

This proves negative confinement of the current process, **not** effective PF
ingress, permission to connect to the allowed endpoint, or exclusion of unrelated
host processes. A root-owned launcher alone cannot prevent another unsandboxed
interpreter/client using TWS. Independent acceptance must verify actual fixed
entrypoint/other-client controls. Present files do not establish those controls.
The remaining host solution must provide an accepted non-setuid process probe and
strictly read-only privileged PF observation compatible with confinement, plus
the external entrypoint control. No such helper/supervisor is claimed installed
or verified here. Do not grant unrestricted sudo, pass a writable PF device to
the runner, or use a document/hash as a substitute. If this Mac cannot provide
that narrow mechanism, stop and separately accept a controlled execution
environment or a specific deployment-contract change. R1's TWS/runner UID equality
is unchanged; simply running the whole bootstrap as root is prohibited.

## Client ID and external preflight

Proposed candidate: **101**, NOT reserved or proven free. Owner inventories current
TWS API clients and their configured IDs, excludes 0 and the Master ID, and records
one private reservation for this session/attempt. lsof cannot identify IBKR client
IDs. Do not create/delete a lease manually: the original gate acquires its existing
local lease within the one approved acquisition. Local lease/inventory is not
Broker-wide exclusivity. Error 326, timeout, missing bootstrap or conflicting
binding means STOP, preserve evidence, no alternate ID or retry.

Owner UI observations remain A: Paper confirmed, build 10.50.1h, Read-Only/socket
clients/localhost-only ON, port 7497, reconnect resubmit OFF. Exact private account,
session/generation and history still require current private preflight; D identity
remains UNKNOWN. SDK/build feature compatibility can be checked before connect;
the actual negotiated version is observed only inside the authorized attempt.
The negative-order-ID checkbox is not automatic-binding state. The unchanged
`automatic_binding=OPERATOR_ATTESTED_OFF` claim must have independently accepted
session/attempt evidence; do not silently change its semantics or assert UNKNOWN
as OFF. No account or private Broker contents were read during this task.

## Actual verification and one targeted acceptance package

External evidence root: `/private/tmp/alphaforge-r1-unblock-verification`, mode 0700.
It contains exact commands, profiles, logs, synthetic fixtures/canaries and final
hash inventory. It is temporary review storage; the owner must transfer needed
material to durable private custody before production. No generated evidence is
tracked in Git.

- Final focused selection: **424 passed**, zero failures/skips, one pre-existing
  threaded-fork DeprecationWarning, 37.11 seconds. Covers new listener/PF/native
  version/bootstrap cases and existing real-gate, readback, configuration evidence
  and lease tests. Includes H1-RB-01 loss/publication, H1-RG-01 final-sample expiry,
  R1 deployment revocation/expiry races, account/session/client binding, unexpected
  operations, partial sends, incomplete bootstrap, collision and failed cleanup.
- The changed opt-in verifier was also executed under the same OS denial:
  **239 passed in 30.75 seconds** (a subset, not an additional distinct total).
  Repository-wide Ruff check and format check passed (286 files formatted);
  `git diff --check` passed. No remote CI for this unpushed candidate is claimed.
- All test processes used OS `deny network*`, scrubbed environment, isolated
  Python, synthetic claims, FakeSocket and Python socket/DNS audit denial. OS
  network/credential/write canaries were checked before application tests.
- Native host canaries and PF dry parsing have the limited results above; there
  was no positive endpoint-connect test, no TWS observation beyond already-known
  metadata, no global other-client enforcement test and no real acceptance.
- Committed lock synchronization succeeded with `uv sync --locked --offline`
  using the existing local cache. Python 3.12.16, pytest 9.2.0, Ruff 0.17.4 and
  protobuf 7.36.2; no download, SDK reinstallation or lock change.

Failures are not erased: fresh temporary-cache sync lacked pandas/hatchling until
the existing cache was used; first gate run was 73 failed/119 passed because new
tuple-valued observations did not round-trip through persisted JSON. Converting
that field to its canonical JSON list fixed the mismatch. The next gate/new
selection passed 219; later 35 new cases and 418 affected cases passed before the
last additions. Final 424 supersedes those counts, not their sum. Initial Seatbelt
compilation rejected the literal IPv4 matcher; supported localhost syntax compiled
and negative canaries passed, while the setuid ps blocker remained. Effective PF
verification remains blocked by privilege. No automatic approval-review rejection
occurred; no independent acceptance is fabricated.

The independent reviewer receives this single branch/diff, exact final HEAD,
source/changed-file hashes, candidate profile/rules, final logs and preserved
failure history. Scope: new wildcard restriction correspondence, one-attempt
version policy/observation binding, private bootstrap/custody and actual host
enforcement limitations. Inherit unaffected M1–M6, H1, R1 and R1-OPS-01 acceptance;
review only changed dependencies and the new boundary. Developer tests are not
that independent decision.

## Exact candidate invocation, cleanup and STOP

The following is the fixed installation invocation, **NOT APPROVED TO RUN now**:

```sh
/usr/bin/env -i PATH=/usr/bin:/bin:/usr/sbin:/sbin \
  /Library/AlphaForge/R1/image/python/bin/python3.12 -I -S -B \
  /Library/AlphaForge/R1/bootstrap.py
```

Do not substitute `uv run`, a workspace interpreter, an alternate script or the
legacy launchers. The gate's preflight/SDK/evidence arguments come only from the
fixed accepted installation. No installation record, real attempt ID, approved
command authorization or current account/session is supplied by this document.

Before any real launch: independently accept the exact patch and host mechanism;
make PF checks and bounded process probes work inside confinement; verify actual
entrypoint/other-client restrictions; regenerate the root-controlled immutable
image/manifest; establish durable 0700/0600 evidence custody; reserve/check client
101 or another specifically approved nonzero ID; refresh private claims and
settings evidence; install only the accepted short-lived binding; obtain separate
explicit operator permission; then use the existing real account/TTY confirmation.

Normal cleanup remains physical close, native close, reader stop and lease release
with the original evidence publication. Independently inspect those outcomes and
the matching response; process exit alone proves no success. Preserve whatever
subset of intent/approval/raw/result exists, including quarantined result and
partial-wire uncertainty. Never fill missing evidence, delete an attempt or lock,
roll over an evidence root, reconnect, retry, send a cancellation or change TWS
settings to recover. Any future attempt requires another independent decision.

For revocation, the custodian verifies the recorded bootstrap PID/start identity
and signals **that process only** with SIGTERM (`kill -TERM <verified-bootstrap-pid>`).
The handler marks the installed binding revoked under the original lock and
raises interruption into existing cleanup; bindings are cleared on exit. Editing
installation.json alone does not revoke a running process. A syscall already
entered cannot be recalled. If cleanup is unproven, preserve the existing fence
and evidence, investigate locally; no automatic restart or forced lease release.
Do not signal TWS or use a broad process-name kill command. Forced termination,
if ultimately required by the owner, leaves cleanup UNKNOWN and authorizes no retry.
