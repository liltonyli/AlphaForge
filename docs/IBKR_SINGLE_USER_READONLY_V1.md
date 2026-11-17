# Single-user Paper read-only V1: targeted acceptance package

Historical V1 runbook. A local [V2 connection-binding contract](IBKR_SINGLE_USER_READONLY_V2.md)
candidate replaces the global automatic-binding assertion only for its new policy.
V1 images and acceptance records must not be relabelled or reused as V2 acceptance.

Status: **candidate, not independently accepted or installed; real connect NO-GO**.
Owner-authorized replacement policy: `single_user_paper_readonly_v1`.
Expected/main base: `c6f2d987cf2bc74835b5da6e5cceb814f44e7ac1` (rechecked).
Previous candidate: `b6c0a116a1ab959084c6e3d127973ee6ca5aa6fb`.
Continue `fix/ibkr-first-readonly-unblock`; no push, PR or merge. The final local
HEAD, patch and image hashes accompany the private handoff manifest.

## Explicit replacement of the operational trust contract

This version supersedes the privileged installation and network-exclusivity
requirements in the earlier R1 deployment documents **only after targeted
independent acceptance of this revision**. The owner's decision authorizes this
implementation, not that acceptance or a real connection. Historical documents,
candidate commits, rejected designs and all earlier evidence remain preserved.

The current macOS user is the trusted operator and custodian. Their account,
chosen interpreter and imported code are trusted; malicious same-user Python,
administrator replacement, review forgery by the trusted owner, global network
exclusivity and OS-wide rollback protection are outside this contract. The owner
must authenticate the independent decision through their established review
channel and install exactly what it accepts. A hash/name/`ACCEPTED` JSON value is
correspondence, not cryptographic authentication of a reviewer. No fabricated
decision, real approval record or real private claims are supplied here.

Removed prerequisites: dedicated UID, root-owned launcher, privileged PF observer,
PF UID policy, Seatbelt confinement, unique OS network entrypoint and repeated
independent review of each routine owner-prepared attempt. The proposed PF helper
module is removed; Git history preserves it. Normal same-user `ps`/`lsof` checks
remain, without trying to execute setuid tools inside a production sandbox.
Offline verification still uses effective full network denial.

Retained requirements:

- Fresh independent acceptance of this exact policy, source/runtime/SDK artifact
  and fixed local installation/launch procedure. Old policy records are rejected.
- Default-absent `_APPROVED_ISSUER` and `_ACCEPTED_DEPLOYMENT`; the approved fixed
  bootstrap must install both. Public gate argv, environment and a review digest
  alone cannot install authority. No new public activation switch or callable
  arbitrary-command installer exists.
- A read-only mounted complete image, exact manifest and source hashes, pinned
  Python 3.12.16/dependencies and original official SDK 1052.1 staging/hash checks.
- Fixed `127.0.0.1:7497`, Paper scope, same TWS/runner UID, exact PID/start/path and
  owning listener, account/client/session/generation consistency. A wildcard bind
  is recorded literally and accepted under current operator localhost-only
  attestation; it proves neither remote access nor isolation. Evidence explicitly
  says `NOT_ESTABLISHED_SINGLE_USER_POLICY` / `os_network_exclusivity=NOT_CLAIMED`.
- A separate short-lived attempt binding (maximum ten minutes), original fresh
  claims, 120-second TTY approval, approval consumption, all existing final
  expiry/revocation checks and local lease/fence behavior. Real scope is version 4.
- One TCP connect, existing hello/startApi, actual supported version 219–226
  validation, native account consistency, one config read request and cleanup.
  `server_version: null` is permitted before that same authorized handshake.
- Unchanged request allowlist, Risk/Kill Switch and trading prohibitions,
  H1-RB-01/H1-RG-01/R1-AUD-01 guards, uncertain-outcome handling and disabled legacy
  production entrypoints. No retry, reconnect, alternate client ID or Live fallback.

## Fixed local installation and review boundary

The bootstrap takes no arguments. It obtains the real user's home from the system
account database, not `HOME`, and accepts only this layout:

```text
~/Library/Application Support/AlphaForge/R1-SingleUser-V1/
  bootstrap.py                 # exact accepted tools/ibkr_bootstrap_once.py
  accepted-release.json        # actual authenticated independent acceptance binding
  review.txt                   # actual independent decision, never an invented template
  image-manifest.json          # complete bytes/symlinks of the accepted image
  attempt.json                 # owner-prepared one-attempt binding, not review authority
  image/                       # read-only mounted accepted image
    artifact/{src,tools,pyproject.toml,uv.lock}
    python/
    dependencies/
    sdk/
  private/preflight.json       # private current claims, mode 0600
  evidence/                    # fixed initially empty private root, mode 0700
```

Replacement-controlling ancestors must be canonical, owned by the current user
or root, and not group/other writable. Trusted files are non-writable regular
single-link files. `private/` and `evidence/` must be owned 0700 directories outside
Git. The mounted image must be read-only; chmod of a writable source tree alone
does not satisfy this check. The trusted owner can replace their own installation;
this policy explicitly relies on their custody rather than claiming otherwise.

`accepted-release.json` has exactly `RELEASE_FIELDS` in the bootstrap:
`schema_version=1`, `policy=single_user_paper_readonly_v1`, current `uid`, actual
`reviewer`, `decision=ACCEPTED`, `review_sha256`, `image_manifest_sha256` and
`artifact_sha256`. Only install this after authenticating the independent decision.
The reviewer accepts the actual image digest/inventory and this installation
procedure. The owner checks the complete image before executing its interpreter;
code cannot retrospectively attest its own startup. There is no self-referential
commit hash: the decision binds the final commit and its separately built image.

`attempt.json` has exactly `ATTEMPT_FIELDS`: `schema_version=1`, the same `policy`,
unique `deployment_id`, 32-hex `attempt_id`, UTC `not_before`/`expires_at` separated
by at most ten minutes, exact `claims_sha256` and `revoked=false`. Only the trusted
owner prepares this after separate first-connect permission. The claims digest
uses the existing `_claims_identity` encoding (all validated claim content except
`observed_at`). This is neither an independent decision nor permission to replay,
change accounts, delete history or reset evidence. No record-writer/enable command
is introduced. Dates, IDs, private account/session and hashes must be actual.

The bootstrap checks records, all image contents and its own image counterpart,
then imports only the fixed image source/dependencies in `-I -S -B` Python. It
checks fresh claims and artifact correspondence before installing both original
anchors under the existing lock and calling the unchanged gate flow. Gate-level
TTY approval and all subsequent correspondence/expiry checks still occur.
SIGTERM installs no new authority: it revokes the current binding and enters
existing interruption/cleanup handling. Anchors are cleared on exit.

## Concrete operator sequence (not authorized to execute now)

1. Obtain the one targeted independent decision for this exact candidate/image
   and policy change. Do not treat the earlier R1 audit as acceptance of this
   changed trust model. No unaffected M1–M6 review is requested.
2. Check the supplied image/manifest against that decision. Create the fixed
   private installation and copy the exact bootstrap, manifest and actual review
   records. Mount the accepted image read-only, without Finder/auto-open. For this
   owner the future mount and launch paths are exactly:

   ```sh
   /usr/bin/hdiutil attach -readonly -nobrowse -noautoopen \
     -mountpoint '/Users/tonyli/Library/Application Support/AlphaForge/R1-SingleUser-V1/image' \
     '/private/tmp/alphaforge-single-user-v1-verification/AlphaForge-SingleUser-V1.dmg'
   ```

   The current image is temporary review storage; preserve the accepted bytes
   in durable private custody before deployment, adjusting only the image-file
   source path to that accepted copy. No sudo, PF, UID or service installation.
3. Inspect current known local clients and reserve a nonzero client ID (101 is a
   candidate, not reserved/free). Do not probe Broker availability. The gate uses
   its existing local lease; error 326 or incomplete handshake means STOP, not
   another ID. Local inventory is not Broker-wide exclusivity.
4. Refresh private preflight from current UI and OS metadata. The known Paper
   login/build/settings remain operator observations, not independently
   authenticated Broker facts. Localhost-only must be `OPERATOR_ATTESTED_ON`;
   download-open-orders and resubmission must be `OPERATOR_ATTESTED_OFF`.
   Original automatic-binding and unresolved-history requirements remain. The
   negative-order-ID checkbox does not prove binding is off; never fill UNKNOWN
   with OFF. Use native handshake to learn the actual server version.
5. Obtain **separate explicit first-real-connection permission**. Prepare the
   current short-lived attempt and fresh preflight, preserve the accepted release,
   and use a real terminal for the exact original account/one-shot confirmation.
   The eventual invocation, not approved or executable as an installation now:

   ```sh
   /usr/bin/env -i PATH=/usr/bin:/bin:/usr/sbin:/sbin \
     '/Users/tonyli/Library/Application Support/AlphaForge/R1-SingleUser-V1/image/python/bin/python3.12' \
     -I -S -B \
     '/Users/tonyli/Library/Application Support/AlphaForge/R1-SingleUser-V1/bootstrap.py'
   ```

No workspace `uv run`, arbitrary script path, environment switch, file containing
only a digest or older `/Library/AlphaForge/R1` installation substitutes for this
accepted release. Current source trees remain default closed.

After the single attempt, verify original transport/native close, reader stop,
lease release and published evidence separately. Keep partial intent/approval/raw
and quarantined results, including uncertain transmission. For STOP, identify the
bootstrap PID/start identity and signal only it with SIGTERM; editing a record
does not revoke a running process. Never signal TWS, force-unlock/delete leases,
erase evidence, retry or reconnect. A forced exit leaves unproved cleanup UNKNOWN.
After confirmed process termination and evidence retention, the owner may detach
only the image mount; keep review, attempt and evidence records intact.

## Verification and handoff

Private package: `/private/tmp/alphaforge-single-user-v1-verification/`.
Targeted synthetic launcher/policy/listener cases and affected real-gate/readback/
configuration-evidence regressions: **411 passed in 33.64s**. OS network denial,
credential-canary/read-only-source denial, scrubbed isolated Python and Python
socket audit denial were verified before testing. No real Broker calls.
Initial 3 failures/408 passes are preserved: new claims-only fields had mistakenly
been added to a scope-mutation test; corrected that test placement and added
post-handshake claims mutation cases. Final formatting only added a blank line.
No full-suite or renewed independent-acceptance claim.

The candidate image reuses the earlier inventoried pinned runtime/dependencies/
SDK byte-for-byte, replacing only the source artifact. No download or lock change.
Actual UDRO mount verification matched the complete manifest, rejected a synthetic
write with EROFS, ran its relocated Python 3.12.16 and staged the pinned SDK. Both
the direct gate and uninstalled bootstrap returned BLOCKED; the image was detached.
Ruff check/format and `git diff --check` passed. Final SHA-256 inventory is in the
handoff manifest. No accepted-release, real attempt, credentials or private Broker facts
are packaged. Review scope is the versioned policy/issuer/deployment binding,
wildcard observation semantics and fixed local bootstrap/custody; inherit only
unaffected protections from earlier acceptance.

Funding Admission, Paper Execution, Live Trading and FIRST REAL READ-ONLY CONNECT
remain **NO-GO** pending the respective approvals; successful offline verification
does not change any of them.
