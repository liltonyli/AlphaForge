# Directed acceptance import boundary review

Outcome: no actionable security findings in this narrowly reviewed import-path
fix. The source change addresses the identified isolated-startup dependency gap
without changing deployment acceptance, TTY approval or runtime authority. This
report does not accept a new image or installation and grants no connection.

## Scope and provenance

A separately delegated Codex reviewer inspected the delta against
`718d36ddd2457563ec8cf6231d1ad9d0955081b8` in the
`account-positions-acceptance-imports-worktree` worktree. Scope was the one changed
production import-path statement and explanatory comment in
`tools/ibkr_account_positions_once.py`, plus the new fresh-process regression in
`tests/test_ibkr_account_positions_acceptance.py`. Relevant unchanged image
verification, acceptance sequencing and transitive import sources were read to
assess the boundary. This is not a repeat full-module audit.

The parent reported an actual owner acceptance failure before the phrase and a
read-only installed `-I -S -B` diagnosis: installation binding passed, then terminal
support import failed on missing `pandas`, with no receipt/release/Attempt created.
The reviewer did not independently access that installed deployment or retry its
acceptance entry. Source inspection confirms the reported dependency chain:
`activation_io` imports `observations`, which imports `backtesting.models`; package
initialization imports `backtesting.engine`, which imports `pandas`.

The earlier synthetic tests ran in an already initialized application/test
process and therefore did not establish clean isolated-startup behavior. Their
passing results and the previous source review did not detect this operational
defect. The new test specifically removes that blind spot.

This review is independently performed technical work within the same agent
system, not an authenticated independent human identity or deployment decision.
The reviewer changed only this report, did not spawn further agents and did not
alter production code or historical evidence.

## Assessment

The fixed acceptance entry prepends `[IMAGE / "artifact/src", IMAGE /
"dependencies"]` in the same order as the existing runtime bootstrap. This occurs
after complete `installation_binding` verification and existing-history refusal,
and after environment clearing. The added path is fixed inside the manifest-
verified read-only image; it is not derived from a caller argument, `PYTHONPATH`,
working directory or site configuration. Source retains precedence over packaged
dependencies. Existing `-I -S -B`, interpreter/path/custody, full inventory/hash
and bootstrap self-correspondence requirements remain unchanged.

This deliberately makes the already packaged transitive dependencies available
to terminal-support initialization. It does not invoke site initialization or
enable `.pth` processing. It does not move imports ahead of image verification,
remove the real terminal interaction, create an approval fallback, invoke the
runtime Gate or change any receipt, Attempt, Claims, allowlist, lease or expiry
logic. Dependencies are trusted reviewed image code under the existing model;
the fix does not establish a new sandbox against that code.

The regression starts a new interpreter with `-I -S -B`, confirms that pandas,
NumPy, AlphaForge and pytest are not already loaded, supplies an intentionally
untrusted `PYTHONPATH`, and executes the actual acceptance import sequence.
Its audit hook rejects any socket event and intercepts `/dev/tty` before the
actual open. Success requires exactly one intercepted terminal-open attempt,
zero socket attempts, pandas/NumPy loaded from the mapped dependency location,
no runtime Gate import and no receipt/release/Attempt files. It supplies no owner
response and deliberately expects acceptance to remain blocked.

The synthetic image maps dependencies to the test environment's `purelib` and
patches installation custody verification. Consequently this regression checks
clean-process import-path behavior, not the completeness, hashes, custody or
mount characteristics of an actual packaged image. Actual rebuilt-image
verification remains separate and necessary.

## Exact reviewed bytes

SHA-256 values:

| Item | Digest |
| --- | --- |
| `tools/ibkr_account_positions_once.py` | `7fe3cef6466c5ccd0db682960c7a36ebde20686cb99bdcbb52d6fc292ce549e4` |
| `tests/test_ibkr_account_positions_acceptance.py` | `52e00efe5f8207287554cf37ff9bd28e10fbc0237420a1f19c85e31a3494a0cc` |
| Binary diff against the stated base, restricted to those two paths | `8aadff5a6c79c7a1c003a8a080894a60095f0d449c641c4a465a5c4b14a66872` |
| Complete source artifact digest using the Gate's source inventory and JSON encoding | `a1c77ba621f89568e24c1bb3620096a8a3540f73276c42317dcdb0c086685d16` |

The source artifact digest covers `src/**/*.py`, `tools/**/*.py`,
`pyproject.toml` and `uv.lock`; it is not a DMG or installation digest. This audit
and progress documentation are excluded from it.

## Independently observed verification

The reviewer independently ran only
`test_fresh_isolated_acceptance_imports_only_packaged_dependencies` from the
acceptance test file using the existing Python 3.12.16 environment and worktree
source. The pytest launcher used `-I -B`, disabled plugin autoload and cache, and
installed a Python audit hook denying `socket.*`. Its child used the test's
additional `-S` and its own socket/TTY audit hook. The entire process tree ran
under macOS `sandbox-exec` with `(deny network*)` and denial of installed
AlphaForge writes, using the existing offline profile from the parent validation
directory.

Observed result: **1 passed in 1.03 seconds**, with one dependency deprecation
warning about NumPy timedelta units in `exchange_calendars`. `git diff --check`
also passed. The original-code failing regression and broader affected suite
were parent-reported work, not independently rerun by this reviewer.

Independent raw evidence was preserved outside the worktree and outside the
parent's validation output files:

| Evidence | SHA-256 |
| --- | --- |
| `/private/tmp/alphaforge-acceptance-import-review-independent.log` | `07922fff427c005298d0d28386b6c826bc9f3340d7d5c1d6fd9926deb3637ff2` |
| `/private/tmp/alphaforge-acceptance-import-review-independent.xml` | `4a85ac4c1a5a45cceb0b8cdf40637355947bc091afbbce21f725ae003b140110` |

Temporary fixture directory:
`/private/tmp/alphaforge-acceptance-import-review-independent`.
No standalone driver script was created; the launcher was an inline Python
command and the regression child source is retained in the reviewed test file.
Temporary evidence may require archival by the parent for long-term retention.

No real terminal was opened or answered, no receipt/release/Attempt or Claims
were created, no production installed entry was executed, and no Broker access,
installation mutation, image acceptance or merge occurred in this review.
