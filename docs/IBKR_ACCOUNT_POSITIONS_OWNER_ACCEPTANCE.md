# Account Positions: explicit single-user owner deployment acceptance

Status: changed runtime candidate; not merged, imaged, installed or authorized for
connection by this document. Historical audits/installations retain their exact
bytes and scopes. This boundary change requires directed review, CI, human merge,
then a matching new image and image/installation verification. Never relabel the
old source digest or old image as containing this change.

## Root cause and actual guarantees

The previous Bootstrap accepted a nonempty `reviewer` string and a `review_sha256`
matching local `review.txt`. The Gate checked string bounds, correspondence and
runtime scope. Neither performed identity authentication, verified a signature,
nor proved independent review. Documentation nevertheless required an externally
authenticated independent installed-deployment decision. The retained technical
ACCEPT explicitly excluded installed deployment, and installer PASS did not supply
that decision. Filling those fields with the owner or an invented reviewer would
have misrepresented authority, even though it could satisfy byte-level checks.

The explicit replacement is `SINGLE_USER_OWNER_ACCEPTED_PAPER_READONLY`:

| Role | What it establishes | What it does not establish |
| --- | --- | --- |
| Independent technical review | Findings on software, image and changed authorization boundary, retained with actual provenance and limitations | An independently authenticated human identity merely from a model/name/hash; owner acceptance; permission to connect |
| Owner deployment acceptance | Trusted local custodian knowingly accepts exact artifacts, reports, path/UID, policy and read-only scope through a fresh controlling-TTY interaction | Independent reviewer identity, approval of an Attempt, Broker or trading permission |
| Per-attempt operator approval | Existing fresh session/claims, one-use Attempt and final real TTY intent approval within existing windows | Retry, reconnect, broader APIs or any order permission |

The owner is trusted in the existing same-user macOS model. Root, arbitrary code
executed by the trusted owner, owner forgery, or automation impersonating the owner
are outside containment claims. A TTY receipt is custody evidence, not biometric
or cryptographic human authentication. Codex must never enter the real acceptance
or final per-attempt approval phrase. No new UID, PF, root launcher or Seatbelt
requirement is introduced. Test-only network denial remains verification tooling.

## Fixed installation inputs

After human merge, rebuild/verify the complete new immutable image from the merged
source. Preserve the old installation and all historical evidence before any
owner-authorized replacement; no in-place source edits or old-record migration.
The fixed account-database home path remains
`~/Library/Application Support/AlphaForge/R1-AccountPositions-V1/`.

Retain the complete `candidate.dmg`, full `image-manifest.json`, read-only `image/`
and fixed `bootstrap.py`. Copy the SAME manifest-verified
`image/artifact/tools/ibkr_account_positions_once.py` bytes also to
`accept-deployment.py`; both must match the image. All controlling ancestors must
be canonical, owned by root/current user and not group/other writable; root must
be current-user 0700 outside Git. Trusted files must be single-link regular files
with no write bits (normally 0400). Python remains 3.12.16, SDK 1052.1, protobuf
7.36.2. The owner verifies image/interpreter correspondence before executing it;
Python cannot attest retrospectively to its own startup.

Retain three exact, original technical reports (not acceptance templates):

```text
deployment-review-evidence/software.txt  # existing software findings, original scope
deployment-review-evidence/image.txt     # matching new-image verification/acceptance
deployment-review-evidence/boundary.txt  # independent directed review of this change
deployment-review-evidence.json
```

The index has exactly the three keys `software`, `image`, `boundary`. Each has
exactly `sha256` (of the corresponding retained bytes) and `provenance` (nonempty
source/channel description, including actual verification limits). This index is
prepared from real evidence after those reports exist; it is not an independent
identity certificate. Bootstrap reads/hashes all reports, retains their source
descriptions, and labels them `RECORDED_PROVENANCE_NOT_IDENTITY_PROOF`. The owner
must examine the reports and their applicability, including the prior-source
review plus this delta review and matching new image verification. Hashing arbitrary
text cannot prove technical acceptance. Existing original full bundles remain
retained alongside these exact report copies. Missing reports fail closed.

## Actual owner operation (no Broker access)

In an ordinary foreground macOS Terminal, the owner runs only:

```sh
"$HOME/Library/Application Support/AlphaForge/R1-AccountPositions-V1/image/python/bin/python3.12" \
  -I -S -B "$HOME/Library/Application Support/AlphaForge/R1-AccountPositions-V1/accept-deployment.py"
```

The shell paths locate the fixed entry; the program derives its own path from the
system account database and rejects alternate paths, arguments/interpreters or
missing isolation flags. It verifies all image entries, both entrypoint copies,
DMG, source digest, evidence and custody before showing the complete binding and
owner statement on `/dev/tty`. The owner has 120 seconds to inspect and type the
fresh exact phrase. No stdin, environment, CLI, file or agent response substitutes
for that interaction. The tool rechecks the installed binding before publication.

Successful acceptance writes `owner-acceptance.json` first and
`accepted-release.json` last, exclusively with fsync/readback and mode 0400.
The receipt retains UTC start/acceptance times, UID, full binding, statement,
nonce and original TTY response. Keep it private; do not paste its response into
Git or chat. The schema-2 release has exactly:

`schema_version`, `policy`, `uid`, `decision`, `owner_acceptance_sha256`,
`image_manifest_sha256`, `artifact_sha256`.

Decision is the explicit owner-acceptance kind, never bare `ACCEPTED`.
There is no `reviewer` field. Internal Gate `review_sha256` remains a legacy field
name for the receipt/evidence-chain digest, not reviewer authentication;
`deployment_custodian` records the owner role explicitly. Scope digests consequently
bind the new receipt while retaining all existing enforcement and expiry checks.

The tool refuses existing receipt/release/Attempt paths, including symlinks, and
never overwrites history. On interruption/publication failure, stop and preserve
all partial evidence for inspection. Do not rerun by deleting records; a partial
or invalid release must never be interpreted as successful owner acceptance.
The tool never creates Claims/Attempt, imports the runtime Gate, installs anchors,
constructs a socket, or makes any Broker request. It does not launch Bootstrap
after acceptance. A successful receipt without Attempt/Claims remains blocked.

## Runtime boundary is unchanged

The owner must separately confirm the specific new version before any connection.
Then current Paper login, settings, PID/UID/start/listener, nonzero non-Master
client, historical Attempt/lease state and fresh Claims must be checked. Existing
Attempt maximum ten-minute window, dual clocks, consumption/revocation, final owner
TTY approval and lease/session enforcement remain. Negative-ID binding conveys no
permission; `global_binding_state=UNKNOWN` remains required.

Only native hello/startApi, Account Summary (`All`, `NetLiquidation`, approved
request ID, USD), its cancellation, Positions, its cancellation and safe disconnect
are permitted. No order/config/binding API, retry/reconnect, Live fallback or
funding/execution/trading/SELL authority is added. No connection is authorized by
this revised candidate, tests, reviewer report or owner deployment receipt alone.
