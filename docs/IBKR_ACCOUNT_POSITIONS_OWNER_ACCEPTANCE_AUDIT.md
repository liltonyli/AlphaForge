# Directed owner acceptance boundary review

Outcome: no actionable security findings in the reviewed source delta under the
explicit trusted single-user owner/custodian model. This is a source review
outcome, not acceptance of an image, installation, owner decision or Broker run.
No corrective patch or fix-verification round was necessary.

## Scope and provenance

This report records a separately delegated Codex review of branch
`fix/account-positions-owner-acceptance`, relative to base
`c7cd1500b492ac83e5eab48e22ef799fe78cf86b`, in the dedicated owner-acceptance
worktree. The reviewer read `AGENTS.md`, the complete changed bootstrap, changed
Gate contract, focused tests (including untracked additions), procedure changes,
and the relevant existing terminal, artifact-binding and per-attempt Gate code.
The reviewer made no production-code changes and did not spawn further agents.

This is independently performed technical review within the same agent system;
it is not an authenticated independent human identity, signature or deployment
approval. The owner must evaluate the evidence and its provenance. Report hashes
prove correspondence only. This review is deliberately limited to the changed
owner deployment acceptance boundary, not a new full-module audit.

Reviewed snapshot, SHA-256:

| File | Digest |
| --- | --- |
| `tools/ibkr_account_positions_once.py` | `dcb8919639b9535b35c2e7d41758c6d1ead44dde1b82850100d5def06ecce961` |
| `src/alphaforge/ibkr/account_positions_gate.py` | `6a892ebe0de315bdc725289d8037826fd7ba166923ef3b9e2a82d03e0855fbbc` |
| `tests/test_ibkr_account_positions.py` | `973b4beaacc780922ece8d3c03eaf00e80dd8bc1ebbce18a73495eb5183387ae` |
| `tests/test_ibkr_account_positions_bootstrap.py` | `3089cdb53d7a9ce7093544845ca6eb031e103257f45d71e44e5176eb5eb10e2f` |
| `tests/test_ibkr_account_positions_acceptance.py` | `ffed4e9c94b814fa7ed6c8519b880a1a6b9b6151b28132d40e82c219dc412f32` |
| `docs/IBKR_ACCOUNT_POSITIONS_V1.md` | `da2f82e0f3e699d4672b49f4a3af6e7c9ef0426527f18bf48f1b6daea954952e` |
| `docs/IBKR_ACCOUNT_POSITIONS_OWNER_ACCEPTANCE.md` | `9972e9d7a99e110a14249851ca9a39c77a67095289043fa5eed51d48acd55ce5` |

The reviewed-files fingerprint is
`827b4c108c7ffb0c853bf136084a84a76bb2489f93e851be87f3b3a306baf63c`:
SHA-256 of the above path-to-digest mapping encoded using Python
`json.dumps(mapping, sort_keys=True, separators=(",", ":")).encode()`.
The binary tracked diff against the base, restricted to those paths, hashes to
`8480b2dd623e5631a799120e5f9831bbfc2082e09f0d79881a2e5533b12faedd`.
The file fingerprint also covers the two untracked additions omitted by that
tracked diff. This audit document and subsequent progress updates are excluded.

The complete source artifact digest, computed using the Gate's inventory of
`src/**/*.py`, `tools/**/*.py`, `pyproject.toml` and `uv.lock`, is
`01a081d96bd41b3646d63c6dd0ad6c3119a25c576394e45c427d6fa3cb77212c`.
This identifies source bytes only; it is not a new DMG or installation digest.

## Boundary assessment

- The release now explicitly identifies
  `SINGLE_USER_OWNER_ACCEPTED_PAPER_READONLY`, uses schema 2, and binds the owner
  receipt hash. Exact field/schema checks reject legacy `reviewer`/`ACCEPTED`
  records. The Gate's renamed `deployment_custodian` does not substitute the
  owner for an independent reviewer. Legacy internal `review_sha256` semantics
  are explained as receipt/evidence correspondence.
- The fixed entry requires macOS, non-root matching real/effective UID, the pinned
  isolated Python invocation, account-database installation path, owner 0700
  installation outside Git, protected ancestors/files and read-only image mount.
  Full image inventory and hashes are verified; both entrypoint copies must
  equal the manifest's audited bootstrap bytes. Receipt binding includes source,
  manifest, DMG, bootstrap, UID/path, fixed policy/scope and retained evidence.
- All three technical evidence roles are required, with exact report hashes and
  recorded provenance. Their content and independence are not authenticated by
  parsing or hashing; the procedure correctly assigns applicability evaluation
  to the trusted owner. Arbitrary report text cannot itself establish technical
  acceptance, and this limitation is explicit.
- The acceptance entry opens the existing `/dev/tty` terminal implementation,
  requires terminal foreground process-group correspondence, and uses a fresh
  random nonce plus complete binding digest. Exact response, bounded monotonic
  and UTC time, clock agreement, terminal close and a second installation binding
  check precede publication. There is no stdin/argument/environment/file-response
  alternative in this entry.
- Existing receipt/release/Attempt paths, including dangling symlinks, prevent
  acceptance. Publication uses exclusive/no-follow creation, restrictive mode,
  file and directory fsync, and protected readback, with the release written
  last. Failures preserve evidence rather than overwriting or automatically
  deleting it. Partial publication requires inspection; no rollback guarantee
  is claimed.
- Acceptance imports terminal support only and never invokes the production
  Gate, reads Claims, creates an Attempt, installs runtime anchors or constructs
  a Broker connection. A receipt alone cannot activate the normal bootstrap.
  The normal entry validates the bound receipt before loading fresh Attempt and
  Claims and before installing transient anchors.
- The runtime changes are the role-field rename and explanatory semantics;
  native request allowlist, endpoint/Paper scope, session observations, lease,
  expiry, dual-clock final TTY approval, consumption, revocation and cleanup
  remain in their existing enforcement paths. No new retry, order, Live or
  broader API capability was added by this delta.

## Independently observed verification

The reviewer ran only
`tests/test_ibkr_account_positions_bootstrap.py` and
`tests/test_ibkr_account_positions_acceptance.py` with the existing Python
3.12.16 environment using `-I -B`, worktree source paths, disabled pytest plugin
autoload and cache provider, and a separate temporary base directory
`/private/tmp/alphaforge-owner-review-independent`.

The process ran under the parent's inspected macOS sandbox profile containing
`(deny network*)` and an additional Python audit hook rejecting every `socket.*`
event. Result: **62 passed in 0.79 seconds**, with one dependency deprecation
warning concerning NumPy timedelta units in `exchange_calendars`. The first
attempt could not apply a nested macOS sandbox (`Operation not permitted`); the
identical deny-network test command then ran successfully through the authorized
execution path. This was an environment restriction, not a test failure.

These tests exercised synthetic receipts, terminal responses and installation
bytes, including denial/timeout/missing or background TTY, changed installation,
close failure, existing Attempt/history preservation, partial publication,
backward clock, malformed or mismatched receipt, altered evidence/image,
legacy schema and exclusive/symlink persistence rejection. Synthetic installation
fixtures bypass real custody and mount checks; those tests do not establish an
actual installed image or real human TTY interaction. Existing custody logic and
terminal implementation were also inspected directly. `git diff --check` passed.

The parent separately reported 161 focused pinned-SDK/FakeSocket tests and 355
affected historical regression tests passing under dual network denial, plus
Ruff/format checks. Those are parent-reported results, not reruns or independently
authenticated results of this reviewer, and are not the basis for the count above.

## Limits and required separation

The existing trust model excludes owner/root forgery and arbitrary code executed
as the trusted owner. A controlling TTY is not cryptographic human authentication
and cannot exclude same-user automation. No such stronger guarantee is inferred.

No production bootstrap or acceptance entry was executed, no real approval,
Attempt or Claims were produced, no Broker access occurred, and no old image or
historical evidence was modified by this reviewer. No image was built, installed
or accepted, and no merge occurred. A matching new image and its verification,
actual owner acceptance, and separate fresh per-attempt approval remain required.
The old source/image cannot be relabeled or reused as this revised boundary.
