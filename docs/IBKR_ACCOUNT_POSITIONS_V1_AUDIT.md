# Account Positions V1 directed security audit

Date: 2026-11-18. Base: `53c0b45793dfb094b04e0f7f0cd0cd61edb5f674`.
Branch: `feature/ibkr-account-positions-v1`.
Independent reviewer: delegated `gpt-6-astra`, high reasoning, task
`/root/astra_security_audit`. One directed review of the completed module and
same-branch fix verification, including untracked files. No Broker/network access
or production edits were performed by the reviewer.

## Recommendation and exact scope

The reviewer found no unresolved exploitable product-security blocker and
recommended acceptance as a default-closed software candidate. This is NOT
image/installation acceptance, authenticated human deployment approval, owner
approval for a real connection, financial admission or trading authority.

Reviewed source artifact SHA-256 (all src/tools Python, pyproject.toml, uv.lock):
`91c353421c798db2a908442d4e82d6cf2edf6a249660e523345da4909bbbdf42`.
This digest is newly computed for this candidate; it is not a V2 image hash.
Docs/tests are outside that production digest and are included in the review diff.

The review checked exact operations/arguments/protobuf bytes, no order/config or
binding APIs, one-shot scope/attempt/deployment and dual-clock authorization,
current session/lease identity, raw native callback pairs and request windows,
End IDs, duplicate/foreign/late data, empty positions, cleanup fences, persistence
readback/redaction, unchanged full-snapshot semantics and no trading authority.

## Finding and same-branch repair

AP-AUD-01: The new bootstrap unsafe-parent test inherited an assumption that the
default temporary root was world-writable. On macOS `/private/var/folders/...`
this need not hold, producing a false failure. The reviewer reproduced it.
The test now creates an explicitly synthetic parent with mode 0777, independent
of its temporary root. This was a test portability issue, not an authorization
bypass. The reviewer verified the repaired test.

The implementation also explicitly rejects repeated connectAck/nextValidId/
managedAccounts in the new profile. This requirement is local to the new profile;
the historical collector semantics remain unchanged. The final audit included
this change and the unknown negotiated-version binding tests.

## Actual verification

Reviewer independently executed the two new test files: 59 passed, 64 skipped.
The skips required the opt-in pinned SDK fixture and are not passing evidence.
Reviewer also executed `git diff --check` successfully. The reviewer did not
independently execute the SDK verifier; the following are implementer results:

- Locked environment: `uv sync --locked --offline` succeeded using the local
  cache, Python 3.12.16 and the committed lock. No dependency/lock change.
- Final new profile, pinned SDK, FakeSocket, OS network/credential denial and
  Python socket audit denial: **99 passed in 20.90s**.
- Historical R1 V2 real-gate/first-connect pinned SDK regression under the same
  denial controls: **258 passed in 38.56s**.
- Final affected generic regression: **886 passed, 357 skipped in 4.03s**;
  one existing exchange_calendars/NumPy deprecation warning. Skips are explicit
  opt-in SDK cases; the generic run is not evidence for those skipped cases.
- Ruff: `ruff check .` passed; `ruff format --check .` reported 296 files formatted.
- Whitespace: `git diff --check` passed.

Initial attempts were not reported as successes: running the SDK verifier without
`-I` was rejected by `isolated_mac_required`; a historical verifier without its
OS-denied canary failed; an old unsafe-parent regression failed under the default
macOS temp root. The corrected runs supplied the documented isolation/canary and
`/private/tmp` regression root. The new unsafe-parent test was independently fixed
rather than relying on that root. Linux CI was not executed locally; macOS-only
native verification and Linux-compatible generic tests remain distinct.

Reproduction used `.venv/bin/python -I tools/verify_ibkr_account_positions.py`
and the existing verifier `tools/verify_ibkr_config_real_gate.py`, with the pinned
SDK source, `ALPHAFORGE_DENIED_CANARY`, and `sandbox-exec` denying all networking
and credential reads. This OS policy exists only for offline testing; production
keeps the R1 single-user trust model. All Broker observations were synthetic.

## Remaining limitations and external acceptance

The reviewer recommended, without blocking software acceptance, directly extending
new-profile tests for partial sends, stuck readers, failed cancellations and
revocation immediately before a send. Existing shared/R1 tests cover those
primitives, but independent policy copies create future maintenance risk.

No new immutable image has been built or installed. A trusted custodian still
must authenticate independent review, bind the new source to a new full image
manifest, accept the new installation, issue a fresh unused Attempt and authorize
one exact real Paper collection. No previous V2 approval/hash/Attempt is valid.
Actual TWS callback behavior and the selected account's holdings remain unobserved.
Unsupported holdings/currencies and unexpected callbacks fail closed. One local
user/root remains trusted; local hashes do not authenticate the Broker or reviewer.

## Single-module PR preparation

Suggested title: `feat(ibkr): add gated Paper account and positions snapshot v1`

Suggested description:

> Add a separate account_positions_v1 acquisition profile for one native Paper
> connection, Account Summary and Positions only. Completion requires matching
> account/generation, both native End callbacks, exact request bytes and proven
> cleanup, without synthesizing order completion or granting trading authority.
> A distinct fixed bootstrap and deployment/approval anchors preserve historical
> R1 V2 evidence and default denial. Verified with 99 pinned-SDK synthetic tests,
> 258 historical pinned-SDK regressions, 886 generic affected tests and Ruff.
> Independent Astra High directed review found no unresolved product-security
> blocker. Image/installation acceptance and owner-approved real collection remain
> outstanding; no Broker connection occurred.

At audit completion, the module was prepared for one PR. Changes were local and
uncommitted; no push, GitHub PR creation, merge, image installation or real Paper
operation had been performed. Subsequent delivery is recorded in PROGRESS.md and
the GitHub PR; this paragraph describes the audit milestone, not current Git state.
The patch includes the implementation, tests, deployment contract, this audit
record and PROGRESS update. See IBKR_ACCOUNT_POSITIONS_V1.md for the exact allowlist
and adversarial acceptance checklist.
